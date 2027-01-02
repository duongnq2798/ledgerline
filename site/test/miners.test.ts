import { describe, expect, it } from "vitest";
import type { Desk, DeskMiner, History, Who } from "@/lib/desk";
import { failure, findMiner, firstPlace, gapsOf, groupsOf, meanOf, median, meaning, ordinal, pctOf, sheetOf, silent, speedFactor, speedOf, tally, uidOf } from "@/lib/miners";

const who: Who[] = [
  { uid: 3, hotkey: "F", name: "OCR only", kind: "floor" },
  { uid: 8, hotkey: "C", name: "exact copy", kind: "copy" },
  { uid: 11, hotkey: "V", name: "VLM", kind: "honest" },
  { uid: 16, hotkey: "A", name: "outside miner", kind: "outside" },
  { uid: 16, hotkey: "B", name: "outside miner", kind: "outside" }, // took the uid over later
];
const docs: [string, string][] = [
  ["receipt.v2", "clean"],
  ["commercial_invoice.v1", "hard"],
];
const row = (at: number, skill: number, share: number, cluster: number, scores: number[], times: number[], why: string[] | 0 = 0): DeskMiner => [at, skill, share, cluster, scores, times, why];
const desk = {
  fetchedAt: "2027-01-02T00:00:00Z",
  first: 1,
  open: 12,
  newest: 12,
  rounds: [
    { r: 10, f: "v6", b: 300, d: docs, m: [row(0, 0, 0, 0, [300, 300], [700, 720]), row(3, 5000, 1_000_000, -1, [1000, 0], [500, 2000], ["", "timeout"])] },
    { r: 11, f: "v6", b: 500, d: [docs[1]!, docs[0]!], m: [row(0, 0, 0, 0, [500, 500], [700, 720]), row(4, 9000, 1_000_000, -1, [900, 1000], [400, 600])] },
    { r: 12, f: "v6", b: 300, d: docs, m: [row(1, 8000, 200_000, 1, [800, 700], [500, 500]), row(2, 8000, 200_000, 1, [800, 700], [500, 500]), row(4, 9500, 600_000, -1, [1000, 1000], [400, 600])] },
  ],
  who,
  past: [],
  chain: [],
} as unknown as Desk;
const history = {
  from: 1,
  to: 3,
  asked: 0,
  answers: 0,
  formulas: [],
  miners: [{ uid: 7, hotkey: "OLD", role: null, score: [500, 600, null], skill: [1, 1, null], share: [0, 0, null] }],
} as unknown as History;

describe("uidOf", () => {
  it("takes a plain uid and nothing else", () => {
    expect(["0", "16", "65535"].map(uidOf)).toEqual([0, 16, 65535]);
    expect(["", "016", "-1", "65536", "1e3", "16 ", "abc"].map(uidOf)).toEqual(Array(7).fill(null));
  });
});

describe("findMiner", () => {
  it("gives a re-used uid to the hotkey that held it last", () => {
    expect(findMiner(desk, history, 16)).toMatchObject({ kind: "live", at: 4, last: { r: 12 } });
  });
  it("finds a miner whose last round is not the newest", () => {
    expect(findMiner(desk, history, 3)).toMatchObject({ kind: "live", at: 0, last: { r: 11 } });
  });
  it("knows a miner only the record holds, and a uid nobody had", () => {
    expect(findMiner(desk, history, 7)).toMatchObject({ kind: "past", last: 2, who: { hotkey: "OLD" } });
    expect(findMiner(desk, history, 99)).toEqual({ kind: "none" });
  });
});

describe("groupsOf", () => {
  it("adds a cluster's shares and lets the original lead its copy", () => {
    const [first, second] = groupsOf(desk, desk.rounds[2]!);
    expect(first).toMatchObject({ place: 1, share: 0.6, lead: { uid: 16 } });
    expect(second).toMatchObject({ place: 2, lead: { uid: 11 }, skill: 0.8 });
    expect(second!.share).toBeCloseTo(0.4);
    expect(second!.members.map((m) => m.who.uid)).toEqual([11, 8]);
  });
  it("gives no place to a group without a share", () => {
    expect(groupsOf(desk, desk.rounds[0]!).at(-1)).toMatchObject({ place: null, lead: { uid: 3 } });
  });
});

describe("tally", () => {
  it("counts answers, failures and full scores, and keeps a missed round as a gap", () => {
    const t = tally(desk, 3);
    expect(t).toMatchObject({ rounds: 1, asked: 2, valid: 1, perfect: 1, score: 0.5, base: 0.3, median: 12.5, read: 1 });
    expect(t.skills).toEqual([0.5, null, null]);
  });
  it("names why a document has no answer", () => {
    expect([0, 1].map((d) => failure(desk.rounds[0]!.m[1]!, d))).toEqual(["", "timeout"]);
    expect(failure(desk.rounds[0]!.m[0]!, 0)).toBe("");
  });
});

describe("sheetOf", () => {
  it("puts each document under its type and condition, clean first", () => {
    const rows = sheetOf(desk, 4);
    expect(rows.map((r) => `${r.tier} ${r.doc}`)).toEqual(["clean receipt", "hard export"]);
    expect(rows[0]!.cells).toEqual([[], [1], [0]]);
    expect(rows[0]!.mean).toBe(1);
    expect(rows[1]!.mean).toBe(0.95);
  });
  it("never names a copy as the best of a row", () => {
    const only = { ...desk, rounds: [{ ...desk.rounds[2]!, m: desk.rounds[2]!.m.slice(0, 2) }] } as Desk;
    expect(sheetOf(only, 1)[0]!.best).toMatchObject({ mean: 0.8, who: { uid: 11 } });
  });
});

describe("speed", () => {
  it("matches the scorer: free to 8 s, 5% off at 20 s", () => {
    expect([0, 8, 14, 20, 25].map(speedFactor)).toEqual([1, 1, 0.975, 0.95, 0.95]);
  });
  it("bins by the second and keeps a late answer in the last bin", () => {
    const v = speedOf(tally(desk, 3).turns);
    expect(v.bins[5]).toBe(1);
    expect(v.bins[19]).toBe(1);
    expect(v.median).toBe(12.5);
  });
  it("takes the median over the newest 20 rounds it was in", () => {
    const turns = Array.from({ length: 25 }, (_, i) => ({ round: desk.rounds[0]!, m: row(0, 0, 0, -1, [1], [i < 5 ? 1900 : 300]) }));
    expect(speedOf(turns)).toMatchObject({ median: 3, factor: 1 });
  });
});

describe("words", () => {
  it("writes places and shares", () => {
    expect([1, 2, 3, 4, 11, 12, 13, 21, 112].map(ordinal)).toEqual(["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "112th"]);
    expect([0, 0.0001, 0.018, 1].map(pctOf)).toEqual(["0.0%", "<0.1%", "1.8%", "100.0%"]);
    expect(median([])).toBeNull();
  });
  it("explains a code it knows, an HTTP status and anything else", () => {
    expect(meaning("timeout")).toBe("No answer in 20 seconds");
    expect(meaning("418")).toContain("error");
    expect(meaning("odd")).toContain("refused");
  });
});

describe("meanOf", () => {
  it("never rounds a lost point away", () => {
    expect([1, 0.9996, 0.9504, 0, null].map(meanOf)).toEqual(["1.000", "0.999", "0.950", "0.000", "·"]);
  });
});

describe("firstPlace", () => {
  const g = (uid: number, skill: number, share: number) => ({ key: `${uid}`, place: 1, lead: { ...who[3]!, uid }, members: [], skill, share });
  it("finds the holder when the 40/60 rule gives the shares, also when it is not the most skilled", () => {
    const sum = 0.9 ** 3 + 0.8 ** 3;
    const a = g(1, 0.9, (0.6 * 0.9 ** 3) / sum);
    const b = g(2, 0.8, 0.4 + (0.6 * 0.8 ** 3) / sum);
    expect(firstPlace([a, b])).toBe(b);
  });
  it("names nobody when another rule made the shares, or nobody has skill", () => {
    expect(firstPlace([g(1, 0.9, 0.5), g(2, 0.8, 0.5)])).toBeNull();
    expect(firstPlace([g(1, 0, 0)])).toBeNull();
  });
});

describe("what to fix", () => {
  it("names the document types a failure is limited to, and the widest gaps", () => {
    expect(tally(desk, 3).reasons).toEqual([{ code: "timeout", n: 1, docs: ["export"], median: 20 }]);
    expect(silent(tally(desk, 3).reasons)).toBe(true);
    expect(gapsOf(sheetOf(desk, 2)).map((r) => r.doc)).toEqual(["export", "receipt"]);
    expect(gapsOf(sheetOf(desk, 4))).toEqual([]);
  });
});
