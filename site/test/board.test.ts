import { describe, expect, it } from "vitest";
import { groupByCluster, pct, shares, sortRows } from "@/lib/board";
import type { LeaderboardRow } from "@/lib/parse";

const row = (uid: number, o: Partial<LeaderboardRow> = {}): LeaderboardRow => ({
  uid, hotkey: `5${"A".repeat(46)}${uid}`.slice(0, 48), coldkey: "", cluster: null, clusterSize: null,
  winnerPool: false, skill: 0, emaSyn: 0, rounds: 1, medianLatencyS: null, weightU16: null,
  docs: 8, validDocs: 8, reasons: [], ...o,
});

describe("shares", () => {
  it("normalises weighted rows to 1 and leaves null weights null", () => {
    const s = shares([row(1, { weightU16: 30000 }), row(2, { weightU16: 10000 }), row(3)]);
    expect(s.get(1)).toBeCloseTo(0.75);
    expect(s.get(2)).toBeCloseTo(0.25);
    expect(s.get(3)).toBeNull();
  });
  it("all-null weights give all null", () => {
    expect([...shares([row(1), row(2)]).values()]).toEqual([null, null]);
  });
  it("all-zero weights give null, not NaN", () => {
    expect([...shares([row(1, { weightU16: 0 })]).values()]).toEqual([null]);
  });
});

describe("groupByCluster", () => {
  it("groups members, sums shares, orders by share, keeps singletons", () => {
    const rows = [
      row(11, { cluster: 1, clusterSize: 2, winnerPool: true, skill: 0.99, weightU16: 20000 }),
      row(15, { cluster: 1, clusterSize: 2, winnerPool: true, skill: 0.99, weightU16: 20000 }),
      row(12, { skill: 0.98, weightU16: 30000 }),
      row(4, { cluster: 2, clusterSize: 1, skill: 0, weightU16: 0 }),
    ];
    const g = groupByCluster(rows);
    expect(g.map((x) => x.key)).toEqual(["c1", "uid-12", "c2"]);
    expect(g[0]!.share).toBeCloseTo(40000 / 70000);
    expect(g[0]!.rows.map((r) => r.uid)).toEqual([11, 15]);
    expect(g.flatMap((x) => x.rows)).toHaveLength(4);
    expect(g[0]!.winnerPool).toBe(true);
    expect(g[1]!.cluster).toBeNull();
  });
  it("all-null weights: no group has a share, no row disappears, ties go by skill", () => {
    const rows = [row(1, { skill: 0.5 }), row(2, { cluster: 7, skill: 0.9 }), row(3, { cluster: 7, skill: 0.1 })];
    const g = groupByCluster(rows);
    expect(g.map((x) => x.share)).toEqual([null, null]);
    expect(g.map((x) => x.key)).toEqual(["c7", "uid-1"]);
    expect(g[0]!.rows.map((r) => r.uid)).toEqual([2, 3]);
  });
  it("mixed winner_pool flags and null weights inside one cluster", () => {
    const rows = [
      row(1, { cluster: 1, winnerPool: true, weightU16: 100 }),
      row(2, { cluster: 1, winnerPool: false, weightU16: null }),
      row(3, { weightU16: 100 }),
    ];
    const g = groupByCluster(rows);
    expect(g.flatMap((x) => x.rows)).toHaveLength(3);
    expect(g.find((x) => x.key === "c1")!.winnerPool).toBe(true);
    expect(g.reduce((a, x) => a + (x.share ?? 0), 0)).toBeCloseTo(1);
  });
});

describe("pct and sortRows", () => {
  it("formats", () => {
    expect(pct(0.4994)).toBe("49.9%");
    expect(pct(null)).toBe("—");
  });
  it("sorts by share then uid", () => {
    const rows = [row(1, { weightU16: 1 }), row(2, { weightU16: 3 }), row(3)];
    const s = shares(rows);
    expect(sortRows(rows, "share", s).map((r) => r.uid)).toEqual([2, 1, 3]);
    expect(sortRows(rows, "uid", s).map((r) => r.uid)).toEqual([1, 2, 3]);
  });
  it("sorts by skill and does not mutate the input", () => {
    const rows = [row(1, { skill: 0.1 }), row(2, { skill: 0.9 })];
    expect(sortRows(rows, "skill", shares(rows)).map((r) => r.uid)).toEqual([2, 1]);
    expect(rows.map((r) => r.uid)).toEqual([1, 2]);
  });
});
