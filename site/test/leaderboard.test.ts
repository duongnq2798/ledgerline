import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { boardState, boardView, pct } from "@/lib/board";
import { parseLeaderboard, type Leaderboard } from "@/lib/parse";
import { weightsCaption } from "@/lib/words";

const fixture = (): Leaderboard => {
  const p = parseLeaderboard(JSON.parse(readFileSync("test/fixtures/leaderboard.json", "utf8")));
  if (!p.ok) throw new Error(p.reason);
  return p.data;
};
const board = (o: Partial<Leaderboard> = {}): Leaderboard => ({ ...fixture(), ...o });

describe("weightsCaption", () => {
  it("names both rounds when they are the same", () => {
    expect(weightsCaption(board({ round: 135, weightsRound: 135 }))).toBe("Weights set at round 135; clusters from round 135.");
  });
  it("adds the visible note when the rounds differ", () => {
    expect(weightsCaption(board({ round: 136, weightsRound: 135 }))).toBe(
      "Weights set at round 135; clusters from round 136. Clusters may have changed since the vector was set.",
    );
  });
  it("falls back to the status wording when weights_round is absent", () => {
    const b = board({ round: 72, weightsRound: null, weightsStatus: "set" });
    expect(weightsCaption(b)).toBe("Weights in round 72: submitted on chain.");
    expect(weightsCaption(board({ weightsRound: null, weightsStatus: "none" }))).toMatch(/^Weights in round 72: /);
  });
});

describe("boardView on the fixture", () => {
  const b = fixture();
  const roles = { [b.rows[0]!.hotkey]: "honest VLM" };
  const v = boardView(b, roles);

  it("shows every row exactly once", () => {
    const uids = v.groups.flatMap((g) => g.members.map((m) => m.row.uid)).sort((a, c) => a - c);
    expect(uids).toEqual(b.rows.map((r) => r.uid).sort((a, c) => a - c));
    expect(v.rows).toHaveLength(b.rows.length);
  });
  it("puts the cluster with the highest share first, and its subtotal is the sum of its members", () => {
    const shares = v.groups.map((g) => g.share ?? -1);
    expect(shares).toEqual([...shares].sort((a, c) => c - a));
    for (const g of v.groups) {
      const sum = g.members.reduce((a, m) => a + (m.share ?? 0), 0);
      expect(g.share).toBeCloseTo(sum, 12);
    }
    // cluster 2 holds four copies at 43388 each; the singleton (65535) is the other weighted group
    expect(v.groups[0]!.cluster).toBe(2);
    expect(v.groups[0]!.members).toHaveLength(4);
  });
  it("labels each group with its cluster, members, share of emission and winner pool", () => {
    expect(v.groups[0]!.label).toBe(`Cluster #1 · 4 members · ${pct(v.groups[0]!.share)} of emission · winner pool`);
    const single = v.groups.find((g) => g.cluster === 3)!;
    // numbered by displayed rank, not by the validator's cluster id
    expect(single.label).toBe(`Cluster #2 · 1 member · ${pct(single.share)} of emission`);
  });
  it("mutes zero-skill zero-weight rows but keeps them", () => {
    const zero = v.rows.filter((m) => m.muted).map((m) => m.row.uid).sort();
    expect(zero).toEqual([3, 4, 5, 6]);
    expect(v.groups.at(-1)!.share).toBe(0);
  });
  it("attaches a role only when the hotkey is known", () => {
    const known = v.rows.find((m) => m.row.hotkey === b.rows[0]!.hotkey)!;
    expect(known.role).toBe("honest VLM");
    expect(v.rows.filter((m) => m.role !== null)).toHaveLength(1);
  });
  it("says so when no row has a weight", () => {
    const none = boardView({ ...b, rows: b.rows.map((r) => ({ ...r, weightU16: null })) }, {});
    expect(none.groups.every((g) => g.share === null)).toBe(true);
    expect(none.groups[0]!.label).toContain("no weight set");
    expect(none.rows).toHaveLength(b.rows.length);
  });
  it("labels a row without a cluster", () => {
    const one = boardView({ ...b, rows: [{ ...b.rows[0]!, cluster: null, clusterSize: null }] }, {});
    expect(one.groups[0]!.label).toMatch(/^No cluster · 1 member/);
  });
});

describe("boardState", () => {
  it("sorting leaves the grouped view, names the sort, and marks only that header", () => {
    const st = boardState("share", true);
    expect(st.grouped).toBe(false);
    expect(st.statusText).toBe("Sorted by share, highest first, clusters not grouped.");
    expect(st.aria).toEqual({ uid: "none", share: "descending", skill: "none" });
    expect(boardState("uid", true).aria.uid).toBe("ascending");
    expect(boardState("skill", true).statusText).toBe("Sorted by skill, highest first, clusters not grouped.");
  });
  it("regrouping from a sorted state restores the grouping, clears every aria-sort and the grouped status", () => {
    const sorted = boardState("skill", true);
    const regrouped = boardState(null, true);
    expect(sorted.grouped).toBe(false);
    expect(regrouped.grouped).toBe(true);
    expect(regrouped.aria).toEqual({ uid: "none", share: "none", skill: "none" });
    expect(regrouped.statusText).toBe("Grouped by cluster, highest share first. Choose UID, Share or Skill to sort every row on its own.");
  });
  it("before hydration the status does not invite a press", () => {
    expect(boardState(null, false).statusText).toBe("Grouped by cluster, highest share first.");
  });
});

describe("the leaderboard page's story link", () => {
  it("names what the replay document records (round 133), and links the after round's page", async () => {
    const { vi } = await import("vitest");
    vi.resetModules();
    vi.doMock("@/lib/vps", () => ({
      getLeaderboard: async () => ({ ok: false, url: "http://vps.test/leaderboard.json", reason: "fetch failed" }),
    }));
    const { renderToStaticMarkup } = await import("react-dom/server");
    const { shareStory } = await import("@/lib/content");
    const { default: LeaderboardPage } = await import("@/app/leaderboard/page");
    const html = renderToStaticMarkup(await LeaderboardPage());
    vi.doUnmock("@/lib/vps");
    // No data, no line on the desk; the rest of the page still reads.
    expect(html).not.toContain("Highest share of the weight");
    expect(html).toContain("public files are not reachable");
    expect(html).toContain("Link check and the recompute of round 133");
    expect(html).not.toContain(`Replay of round ${shareStory.after.round}`);
    expect(html).toContain(`href="/rounds/${shareStory.after.round}"`);
    // F3: the same legend and meaning as the home page (one component, one set of words).
    const { shareLegend, shareMoral } = await import("@/lib/words");
    for (const [term] of shareLegend(shareStory)) expect(html).toContain(`<dt>${term}</dt>`);
    expect(html).toContain(shareMoral(shareStory)!.replaceAll("'", "&#x27;"));
  });

  it("words the seed as README §Seed does, in the note and the drand glossary entry", async () => {
    const { vi } = await import("vitest");
    vi.resetModules();
    const data = fixture();
    vi.doMock("@/lib/vps", () => ({
      getLeaderboard: async () => ({ ok: true, url: "http://vps.test/leaderboard.json", fetchedAt: "2026-12-13T10:00:00Z", data }),
    }));
    const { renderToStaticMarkup } = await import("react-dom/server");
    const { default: LeaderboardPage } = await import("@/app/leaderboard/page");
    const html = renderToStaticMarkup(await LeaderboardPage());
    vi.doUnmock("@/lib/vps");
    expect(html).toContain("so the drand pulse is what makes each round");
    expect(html).not.toContain("together with one of its pulses");
    expect(html).not.toContain("seed is committed with a");
    expect(html).toMatch(/Highest share of the weight set at round \d+/);
  });
});

describe("the first line of the ledger", () => {
  const b = fixture();

  it("is the cluster with the highest share, told by its most skilled member", async () => {
    const { leaderOf } = await import("@/app/leaderboard/Leader");
    const view = boardView(b, {});
    const top = view.groups[0]!;
    expect(leaderOf(view)).toMatchObject({ uid: top.members[0]!.row.uid, who: "run by someone else", linked: 3, share: top.share });
    const ours = boardView(b, { [top.members[0]!.row.hotkey]: "honest VLM" });
    expect(leaderOf(ours)!.who).toBe("ours, honest VLM");
  });
  it("names the round its weight was set in, not the newest one", async () => {
    const { Leader } = await import("@/app/leaderboard/Leader");
    const { renderToStaticMarkup } = await import("react-dom/server");
    const text = (round: number, weightsRound: number) =>
      renderToStaticMarkup(Leader({ view: boardView(b, {}), round, weightsRound })!).replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
    expect(text(1067, 1065)).toContain("weight set at round 1065 Skill, answers and latency: round 1067");
    expect(text(1068, 1068)).not.toContain("latency: round");
  });
  it("names nobody when there are no rows or no weight", async () => {
    const { leaderOf } = await import("@/app/leaderboard/Leader");
    expect(leaderOf(boardView({ ...b, rows: [] }, {}))).toBeNull();
    for (const weightU16 of [null, 0]) expect(leaderOf(boardView({ ...b, rows: b.rows.map((r) => ({ ...r, weightU16 })) }, {}))).toBeNull();
  });
});
