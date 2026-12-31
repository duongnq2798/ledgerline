import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { describe, expect, it } from "vitest";
import record from "@/content/record.json";
import { pct } from "@/lib/board";
import { MINER_COMMAND } from "@/lib/config";
import { parseShareStory, parseSpecimen, roles, shareStory, specimen, type ShareStory } from "@/lib/content";
import { homeLive, receiptVerdictFor } from "@/lib/home";
import { verifyCommand } from "@/lib/judge";
import { gapNote } from "@/lib/transcript";
import type { Leaderboard, RoundIndex } from "@/lib/parse";
import type { Live, RoundStamp } from "@/lib/vps";
import {
  diffParts, exactCopyEvidence, fieldMark, fleetSentence, floorsAtZero, floorsInOneCluster, glyphFor, matchCells, receiptExplainer,
  payoutSentence, receiptRows, revenuePath, shareMoral, shareSentence,
} from "@/lib/words";

/** The page's text with the tags taken out: a command shown as flag groups (F14) reads whole. */
const shown = (html: string) => html.replace(/<[^>]+>/g, "").replaceAll("&quot;", '"');
const file = (n: string): any => JSON.parse(readFileSync(`content/${n}`, "utf8"));

const stamp = (round: number, word: RoundStamp["stamp"]["word"], basis: RoundStamp["basis"] = "verdict"): RoundStamp => ({
  round,
  stamp: { word, detail: "d" },
  basis,
  check: null,
  checked: basis === "verdict",
  fetchedAt: basis === "unconfirmed" ? null : "2026-12-13T10:00:00Z",
});

describe("matchCells", () => {
  it("maps stamps (newest first, as getRecentStamps gives them) to words and round links, newest last", () => {
    const cells = matchCells([stamp(137, "MATCH"), stamp(136, "MISMATCH"), stamp(135, "NOT CHECKED", "none"), stamp(134, "NOT CHECKED", "unconfirmed")]);
    expect(cells).toEqual([
      { round: 134, word: "NOT CONFIRMED", href: "/rounds/134" },
      { round: 135, word: "NOT CHECKED", href: "/rounds/135" },
      { round: 136, word: "MISMATCH", href: "/rounds/136" },
      { round: 137, word: "MATCH", href: "/rounds/137" },
    ]);
  });

  it("is empty for no stamps", () => {
    expect(matchCells([])).toEqual([]);
  });

  it("gives every word its own glyph, so colour never carries the verdict alone", () => {
    expect((["MATCH", "MISMATCH", "NOT CHECKED", "NOT CONFIRMED"] as const).map(glyphFor)).toEqual(["✓", "✗", "·", "?"]);
  });
});

describe("verifyCommand", () => {
  it("is the one-line uvx command, with the round", () => {
    expect(verifyCommand(135)).toBe(
      'uvx --python 3.12 --from "ledgerline[chain] @ git+https://github.com/duongnq2798/ledgerline" ledgerline verify --round 135',
    );
  });

  it("leaves --round out when the round is unknown (verify then takes the newest)", () => {
    expect(verifyCommand(null)).toBe(
      'uvx --python 3.12 --from "ledgerline[chain] @ git+https://github.com/duongnq2798/ledgerline" ledgerline verify',
    );
  });
});

describe("payoutSentence (F1: why the operator keeps its share)", () => {
  it("says the payout rule and that the copies add nothing, from the committed story", () => {
    // ledgerline/score/weights.py winner_pool_weights: 40% to the top cluster, 60% by cluster
    // skill^3, a cluster's skill is its best member's, members split equally.
    expect(payoutSentence(shareStory)).toBe(
      "Why the operator still has 70.9%: a cluster is paid once, at its best member's skill. The top cluster gets 40% of " +
        "the miners' emission, and the other 60% is split across clusters in proportion to skill cubed. vlm's cluster has " +
        "the highest skill and is the top one; its five hotkeys split what one of them would earn alone, so, at the " +
        "precision shown, the four copies add nothing.",
    );
  });

  it("follows the data, and says nothing it cannot derive", () => {
    const s = structuredClone(shareStory) as ShareStory;
    // The operator's hotkeys split across clusters: no claim.
    s.after = { ...s.after, rows: s.after.rows.map((r) => (r.role === "noisy copy" ? { ...r, cluster: 9 } : r)) };
    expect(payoutSentence(s)).toBeNull();
    // vlm-b holds 40% or more, so it could be the top cluster: no claim.
    const t = structuredClone(shareStory) as ShareStory;
    t.after = { ...t.after, operatorShare: 0.55, vlmBShare: 0.45 };
    expect(payoutSentence(t)).toBeNull();
    // The operator is top but its skill share is not above vlm-b's: no "highest skill".
    const u = structuredClone(shareStory) as ShareStory;
    u.after = { ...u.after, operatorShare: 0.68, vlmBShare: 0.32 };
    expect(payoutSentence(u)).toBeNull();
  });
});

describe("shareSentence", () => {
  it("is built from the committed JSON's values", () => {
    const raw = file("share-story.json");
    const story = parseShareStory(raw);
    expect(story.ok).toBe(true);
    if (!story.ok) return;
    const b = raw.before, a = raw.after;
    expect(shareSentence(story.data)).toBe(
      `When noisy was linked, the operator's total share fell from ${pct(b.operator_share)} to ${pct(a.operator_share)}, ` +
        `and vlm-b's rose from ${pct(b.vlm_b_share)} to ${pct(a.vlm_b_share)}.`,
    );
    // The module's parsed copy is the same file.
    expect(shareSentence(shareStory)).toBe(shareSentence(story.data));
  });

  it("follows the data: directions and the lead clause are not fixed", () => {
    const s = structuredClone(shareStory) as ShareStory;
    s.before = { ...s.before, operatorShare: 0.5, vlmBShare: 0.5, noisyLinked: true };
    s.after = { ...s.after, operatorShare: 0.6, vlmBShare: 0.4 };
    expect(shareSentence(s)).toBe(
      `From round ${s.before.round} to round ${s.after.round}, the operator's total share rose from 50.0% to 60.0%, and vlm-b's fell from 50.0% to 40.0%.`,
    );
    s.after = { ...s.after, operatorShare: 0.5, vlmBShare: 0.5 };
    expect(shareSentence(s)).toMatch(/operator's total share stayed at 50\.0%, and vlm-b's stayed at 50\.0%\.$/);
  });
});

describe("evidence from the share story", () => {
  it("counts floor miners paid nothing", () => {
    expect(floorsAtZero(shareStory.after)).toBe(shareStory.after.rows.filter((r) => r.role.startsWith("floor") && r.share === 0).length);
  });
});

describe("receiptRows", () => {
  it("returns the first `max` fields in the document's reading order and the rest, losing none", () => {
    const { shown, rest, remainder } = receiptRows(specimen, 6);
    expect(shown).toHaveLength(6);
    expect(remainder).toBe(specimen.fields.length - 6);
    expect(rest).toHaveLength(remainder);
    const all = [...shown, ...rest].map((f) => f.name);
    expect([...all].sort()).toEqual(specimen.fields.map((f) => f.name).sort());
    expect(new Set(all).size).toBe(all.length);
    expect(shown[0]!.name).toBe("seller.name");
  });

  it("puts the one wrong field of the committed specimen in the first six", () => {
    const wrong = specimen.fields.filter((f) => f.score < 1);
    expect(wrong.length).toBeGreaterThan(0);
    const { shown } = receiptRows(specimen, 6);
    for (const w of wrong) expect(shown.map((f) => f.name)).toContain(w.name);
  });

  it("keeps fields it has no place for, after the known ones, in file order", () => {
    const s = structuredClone(specimen);
    s.fields = [{ name: "zz.custom", miner: "1", truth: "1", score: 1 }, { name: "total", miner: "2", truth: "2", score: 1 }, { name: "aa.custom", miner: "3", truth: "3", score: 1 }];
    expect(receiptRows(s, 2)).toEqual({ shown: [s.fields[1], s.fields[0]], rest: [s.fields[2]], remainder: 1 });
  });

  it("shows everything when max covers it", () => {
    const { shown, remainder } = receiptRows(specimen, 100);
    expect(shown).toHaveLength(specimen.fields.length);
    expect(remainder).toBe(0);
  });
});

describe("fieldMark", () => {
  it("is a tick only at score 1.0", () => {
    expect(fieldMark(1)).toEqual({ ok: true, glyph: "✓", score: null, label: "correct" });
  });

  it("is a cross with the score to 2 decimals otherwise", () => {
    expect(fieldMark(0.8974358974358974)).toEqual({ ok: false, glyph: "✗", score: "0.90", label: "partly wrong, score 0.90" });
    expect(fieldMark(0)).toEqual({ ok: false, glyph: "✗", score: "0.00", label: "wrong, score 0.00" });
  });

  it("never prints 1.00 beside a cross", () => {
    expect(fieldMark(0.996).score).toBe("0.99");
  });
});

describe("diffParts", () => {
  it("isolates the letters that differ (the committed specimen's misread)", () => {
    expect(diffParts("9 Hoeun-daero, Busan 48939, South Korea", "9 Haeun-daero, Busan 48939, South Korea")).toEqual({
      pre: "9 H", a: "o", b: "a", post: "eun-daero, Busan 48939, South Korea",
    });
  });

  it("handles an insertion, a deletion and equal strings", () => {
    expect(diffParts("abc", "abxc")).toEqual({ pre: "ab", a: "", b: "x", post: "c" });
    expect(diffParts("aaa", "aa")).toEqual({ pre: "aa", a: "a", b: "", post: "" });
    expect(diffParts("same", "same")).toEqual({ pre: "same", a: "", b: "", post: "" });
  });
});

describe("homeLive (VPS down or partial)", () => {
  const down = <T>(url: string): Live<T> => ({ ok: false, url, reason: "fetch failed" });
  const base = "http://vps.test:8100";

  it("keeps nothing live when every read fails, and lists what is missing", () => {
    const live = homeLive({ base, roles: {}, board: down("b"), index: down("i"), gateway: { state: "not-open" }, stamps: [] });
    expect(live.chip).toBeNull();
    expect(live.newestRound).toBeNull();
    expect(live.cells).toEqual([]);
    expect(live.verdicts).toBe(0);
    expect(live.sources).toEqual([]);
    expect(live.fetchedAt).toBeNull();
    // F11: a gateway that is not open is not an evidence figure.
    expect(live.figures).toEqual([]);
    expect(live.missing.map((m) => m.url)).toEqual(["i", "b"]);
  });

  const index: Live<RoundIndex> = {
    ok: true, url: `${base}/rounds/index.json`, fetchedAt: "2026-12-13T10:00:00Z",
    data: { entries: [135, 136, 137].map((round) => ({ round, endBlock: round * 10, sha256: "a".repeat(64) })), dropped: 0 },
  };
  const board: Live<Leaderboard> = {
    ok: true, url: `${base}/leaderboard.json`, fetchedAt: "2026-12-13T10:01:00Z",
    data: {
      round: 135, weightsStatus: "set", weightsRound: 135, dropped: 0,
      rows: [{
        uid: 11, hotkey: "h", coldkey: "c", cluster: 0, clusterSize: 5, winnerPool: true, skill: 0.98765, emaSyn: 0.99,
        rounds: 50, medianLatencyS: 3, weightU16: 100, docs: 8, validDocs: 8, reasons: [],
      }],
    },
  };

  it("takes the chip from the newest stamp with a verdict, and counts verdicts", () => {
    const stamps = [stamp(137, "NOT CHECKED", "none"), stamp(136, "MATCH"), stamp(135, "MATCH")];
    const live = homeLive({ base, roles: {}, board, index, gateway: { state: "not-open" }, stamps });
    expect(live.chip).toEqual({ round: 136, word: "MATCH", fetchedAt: "2026-12-13T10:00:00Z", newest: false });
    expect(live.newestRound).toBe(137);
    expect(live.verdicts).toBe(2);
    expect(live.cells.map((c) => c.round)).toEqual([135, 136, 137]);
    expect(live.figures.map((f) => [f.label, f.value])).toEqual([
      ["Latest round", "137"],
      ["Miners scored", "1"],
      ["Top cluster skill", "0.9877"],
    ]);
    expect(live.sources.map((s) => s.label)).toEqual(["Latest round", "Miners and skill", "Self-check"]);
    expect(live.fetchedAt).toBe("2026-12-13T10:01:00Z");
    expect(live.missing).toEqual([]);
  });

  it("says not checked (word null) on the newest round when no stamp has a verdict", () => {
    const live = homeLive({ base, roles: {}, board, index, gateway: { state: "not-open" }, stamps: [stamp(137, "NOT CHECKED", "unconfirmed")] });
    expect(live.chip).toEqual({ round: 137, word: null, fetchedAt: null, newest: true });
    expect(live.missing.map((m) => m.label)).toEqual(["Self-check"]);
  });

  it("lists a failing gateway as missing, with its reason", () => {
    const live = homeLive({
      base, roles: {}, board, index, stamps: [],
      gateway: { state: "unreachable", reason: "timeout", fetchedAt: "2026-12-13T10:00:00Z", stale: false, url: "http://gw.test" },
    });
    expect(live.missing).toEqual([{ label: "Gateway", url: "http://gw.test/health", reason: "timeout" }]);
    expect(live.figures.map((f) => f.label)).not.toContain("Gateway");
  });

  it("shows the Gateway figure only when the gateway is open", () => {
    const health = { budgetLeftToday: 42 } as never;
    const live = homeLive({
      base, roles: {}, board, index, stamps: [],
      gateway: { state: "open", health, fetchedAt: "2026-12-13T10:02:00Z", url: "http://gw.test" },
    });
    expect(live.figures.at(-1)).toEqual({ label: "Gateway", value: "Open", note: "42 miner calls left today" });
    expect(live.sources.map((x) => x.label)).toContain("Gateway");
    expect(live.missing).toEqual([]);
  });
});

describe("homeLive's top figure (F1: never name a copy as the top miner)", () => {
  const base = "http://vps.test:8100";
  const index: Live<RoundIndex> = { ok: false, url: "i", reason: "x" };
  const hk = (role: string) => Object.entries(roles).find(([, r]) => r === role)![0];
  const copies = Object.entries(roles).filter(([, r]) => r.endsWith("copy")).map(([h]) => h);
  const row = (uid: number, hotkey: string, cluster: number | null, clusterSize: number | null, skill: number) => ({
    uid, hotkey, coldkey: "", cluster, clusterSize, winnerPool: cluster === 1, skill, emaSyn: skill, rounds: 9,
    medianLatencyS: 4, weightU16: 1, docs: 8, validDocs: 8, reasons: [] as [string, number][],
  });
  const boardOf = (rows: ReturnType<typeof row>[]): Live<Leaderboard> => ({
    ok: true, url: "b", fetchedAt: "2026-12-13T10:00:00Z", data: { round: 150, weightsStatus: "set", weightsRound: 150, dropped: 0, rows },
  });
  const top = (b: Live<Leaderboard>, r: Record<string, string> = roles) =>
    homeLive({ base, roles: r, board: b, index, gateway: { state: "not-open" }, stamps: [] }).figures.find((f) => f.label.startsWith("Top"));
  // The live shape: an exact copy leads the rows, the honest VLM is the cluster's fourth row.
  const live = boardOf([
    row(8, copies[0]!, 1, 5, 0.97221), row(9, copies[1]!, 1, 5, 0.97221), row(10, copies[2]!, 1, 5, 0.97221),
    row(11, hk("honest VLM"), 1, 5, 0.97219), row(13, copies[3]!, 1, 5, 0.9611),
    row(12, hk("honest VLM-b"), 3, 1, 0.93), row(3, hk("floor: baseline"), 2, 1, 0),
  ]);

  it("labels the value by cluster and names the honest member, counted from the data", () => {
    expect(roles[copies[0]!]).toMatch(/copy$/);
    expect(top(live)).toEqual({ label: "Top cluster skill", value: "0.9722", note: "uid 11 honest VLM + 4 linked hotkeys" });
  });

  it("never prints a copy's uid", () => {
    expect(top(live)!.note).not.toMatch(/uid (8|9|10|13)\b/);
  });

  it("counts hotkeys when no member has an honest role", () => {
    const noHonest = Object.fromEntries(Object.entries(roles).filter(([, r]) => !r.startsWith("honest")));
    expect(top(live, noHonest)).toEqual({ label: "Top cluster skill", value: "0.9722", note: "5 hotkeys in one cluster" });
  });

  it("names a lone honest miner without a linked count", () => {
    expect(top(boardOf([row(12, hk("honest VLM-b"), 3, 1, 0.93)]))!.note).toBe("uid 12 honest VLM-b");
  });

  it("says one linked hotkey in the singular", () => {
    expect(top(boardOf([row(8, copies[0]!, 1, 2, 0.9), row(11, hk("honest VLM"), 1, 2, 0.9)]))!.note).toBe("uid 11 honest VLM + 1 linked hotkey");
  });

  it("does not name a lone copy either", () => {
    expect(top(boardOf([row(8, copies[0]!, null, null, 0.9)]))!.note).toBe("1 hotkey, not in a cluster");
  });
});

describe("the committed data the home page renders without the VPS", () => {
  it("parses, so the build fails rather than render an empty receipt", () => {
    expect(parseSpecimen(file("specimen.json")).ok).toBe(true);
    expect(specimen.fields.length).toBeGreaterThan(0);
    expect(shareStory.before.round).toBeLessThan(shareStory.after.round);
  });
});

describe("the home page with the VPS down", () => {
  it("still renders the recorded run, the rules and the committed evidence, and says what is down", async () => {
    const { vi } = await import("vitest");
    vi.resetModules();
    const down = (url: string) => async () => ({ ok: false, url, reason: "fetch failed" });
    vi.doMock("@/lib/vps", () => ({
      getLeaderboard: down("http://vps.test/leaderboard.json"),
      getRoundIndex: down("http://vps.test/rounds/index.json"),
      getGateway: async () => ({ state: "not-open" }),
      getRecentStamps: async () => [],
      getDesk: async () => null,
      getStamp: async () => {
        throw new Error("not called");
      },
    }));
    const { renderToStaticMarkup } = await import("react-dom/server");
    const { default: Home } = await import("@/app/page");
    const html = renderToStaticMarkup(await Home());
    vi.doUnmock("@/lib/vps");
    const text = shown(html);

    // The sections, in the order of the working paper.
    const ids = ["h-hero", "h-rules", "h-board", "h-try", "h-record", "h-start", "h-evidence", "h-close"].map((id) => html.indexOf(`id="${id}"`));
    expect(ids.every((i) => i >= 0)).toBe(true);
    expect([...ids].sort((a, b) => a - b)).toEqual(ids);
    expect(html).toContain(">Check the validator&#x27;s math.</h1>");
    // The brief's main action is Run a miner: the first filled button.
    const firstPrimary = html.match(/<a class="[^"]*primary[^"]*" href="([^"]+)">([^<]+)<\/a>/);
    expect(firstPrimary?.[1]).toBe("/docs/mining");
    expect(firstPrimary?.[2]).toBe("Run a miner");
    // The one command, where the page tells people how to start, with its button and the script to read.
    const start = html.slice(html.indexOf('id="h-start"'), html.indexOf('id="h-evidence"'));
    expect(start).toContain(`<code>${MINER_COMMAND}</code>`);
    expect(start).toContain('aria-label="Copy the command that sets up a miner"');
    expect(start).toContain('href="/miner.sh"');

    // The signature: the recorded run with --chain, its excerpt in the tool's words, the whole run's counts.
    expect(text).toContain(`${verifyCommand(135)} --chain`);
    expect(text).toContain("chain_link: H^i(s_i) = the committed s_0");
    expect(text).toContain("31 checks: 29 ok, 2 skip, 0 FAIL");
    expect(text).toContain("Recorded 2026-12-12 19:44 UTC, Linux.");
    expect(html).toContain('role="switch" aria-checked="true"');

    // A's field diff on the committed specimen, the one partly wrong field marked.
    expect(text).toContain(`Round ${specimen.round}, document ${specimen.docIndex} of ${specimen.docCount}`);
    expect(html).toContain("<mark>a</mark>");
    expect(text).toContain("0.90");

    // The rules: every number from the published round-135 log.
    expect(text).toContain("27866d70f7a828e0…");
    expect(text).toContain("llr 15.94, 16 rare mistakes");
    expect(text).toContain("Answers at least 90% identical on at least 20 shared documents in the last 50 rounds.");
    expect(html).toContain("τ = ln 1000</code>");
    expect(text).toMatch(/not linked \(LLR 0\.52 on 46 shared rare mistakes, threshold 6\.91\)/);
    expect(text).toContain("The live perturbed copy changes only letter case, spacing and Unicode form");

    // The emission window: the committed share story.
    expect(text).toContain(`operator ${pct(shareStory.before.operatorShare)}`);
    expect(text).toContain("+9.7 points to vlm-b");

    // The try window: the recorded gateway call, labelled as recorded.
    expect(text).toContain("Recorded call · testnet");
    expect(text).toContain("uid 11 honest VLM");
    expect(text).toContain("no ground truth for an upload");
    expect(text).toContain("Path to revenue: gateway (not open yet) → API keys (when the gateway opens)");
    expect(text).toContain("No firm has agreed to a pilot yet.");

    // Down: the notice in place of the live desk, the board and the strip; no live chip, no live figure.
    expect(html.match(/The validator&#x27;s public files are not reachable/g)).toHaveLength(3);
    expect(text).not.toContain("Live on testnet");
    expect(text).not.toContain("Rounds published");
    expect(text).not.toContain("Top skill");
    // The dated record says when it was read.
    expect(text).toMatch(/The whole record, read \d{1,2} [A-Z][a-z]+ 202\d at round \d+/);
    expect(text).toContain(`at round ${record.round}`);
    // Limits at every width: the close's limits line is plain text.
    expect(text).toContain("Testnet only, netuid 697, unaudited.");
  });
});

describe("the home page with the VPS up", () => {
  it("shows the live chip, the strip and the published range; a down board stays a notice", async () => {
    const { vi } = await import("vitest");
    vi.resetModules();
    const at = "2026-12-13T10:00:00Z";
    const { buildDesk, roundFacts } = await import("@/lib/desk");
    const log: unknown = JSON.parse(gunzipSync(readFileSync("test/fixtures/round-000878.lite.json.gz")).toString("utf8"));
    const desk = buildDesk({
      index: { entries: [{ round: 878, endBlock: 1, sha256: "c".repeat(64) }], dropped: 0 },
      fetchedAt: at, facts: [roundFacts(log)!], words: new Map([[878, "MATCH" as const]]), roles: {},
    })!;
    vi.doMock("@/lib/vps", () => ({
      getLeaderboard: async () => ({ ok: false, url: "http://vps.test/leaderboard.json", reason: "fetch failed" }),
      getRoundIndex: async () => ({
        ok: true, url: "http://vps.test/rounds/index.json", fetchedAt: at,
        data: { entries: [{ round: 135, endBlock: 1, sha256: "a".repeat(64) }, { round: 136, endBlock: 2, sha256: "b".repeat(64) }], dropped: 0 },
      }),
      getGateway: async () => ({ state: "not-open" }),
      getRecentStamps: async () => [stamp(136, "NOT CHECKED", "none"), stamp(135, "MATCH")],
      getDesk: async () => desk,
      getStamp: async () => {
        throw new Error("not called");
      },
    }));
    const { renderToStaticMarkup } = await import("react-dom/server");
    const { default: Home } = await import("@/app/page");
    const html = renderToStaticMarkup(await Home());
    vi.doUnmock("@/lib/vps");
    const text = shown(html);

    expect(html).toMatch(/> · <\/span>latest checked round 135 · MATCH<\/span>/);
    expect(html).toContain('aria-label="Round 135: MATCH"');
    expect(html).toContain('aria-label="Round 136: NOT CHECKED"');
    expect(text).toContain("MISMATCH in rounds 135–136");
    expect(text).toContain("135 to 136");
    expect(text).toContain("2 rounds, 8 documents each");
    expect(text).toContain("Live: 1 MATCH of the newest 2 rounds.");
    expect(html.match(/The validator&#x27;s public files are not reachable/g)).toHaveLength(1);
    // The live desk is in the first HTML, so it is there before (and without) any script.
    expect(text).toContain("The subnet, right now");
    expect(html).toContain('href="/rounds/878"');
    expect(text).toContain("Round 878, every answer");
  });
});

describe("floorsInOneCluster (the shared-coldkey evidence)", () => {
  it("counts the floor miners when they all sit in one cluster, from the committed JSON", () => {
    const floors = shareStory.after.rows.filter((r) => r.role.startsWith("floor:"));
    expect(new Set(floors.map((r) => r.cluster)).size).toBe(1);
    expect(floorsInOneCluster(shareStory.after)).toBe(floors.length);
    expect(floorsInOneCluster(shareStory.after)).toBeGreaterThan(1);
  });

  it("is null when the floors are split, unclustered, or fewer than two", () => {
    const side = structuredClone(shareStory.after);
    const split = { ...side, rows: side.rows.map((r, k) => (r.role.startsWith("floor:") && k % 2 ? { ...r, cluster: 99 } : r)) };
    expect(floorsInOneCluster(split)).toBeNull();
    const none = { ...side, rows: side.rows.map((r) => (r.role.startsWith("floor:") ? { ...r, cluster: null } : r)) };
    expect(floorsInOneCluster(none)).toBeNull();
    let seen = false;
    const one = { ...side, rows: side.rows.filter((r) => !r.role.startsWith("floor:") || (!seen && (seen = true))) };
    expect(floorsInOneCluster(one)).toBeNull();
  });
});

describe("revenuePath", () => {
  it("calls the gateway live only when its health check is open", () => {
    const open = { state: "open", health: {} as never, fetchedAt: "t", url: "u" } as const;
    expect(revenuePath(open)).toBe("gateway (live) → API keys (live, issued by hand) → self-serve keys and mainnet (planned)");
    expect(revenuePath({ state: "not-open" })).toBe("gateway (not open yet) → API keys (when the gateway opens) → self-serve keys and mainnet (planned)");
    expect(revenuePath({ state: "unreachable", reason: "r", fetchedAt: "t", stale: false, url: "u" })).toMatch(/^gateway \(not answering\) → /);
    expect(revenuePath({ state: "failing", reason: "r", fetchedAt: "t", url: "u" })).toMatch(/^gateway \(health check failed\) → /);
    for (const g of [{ state: "unreachable", reason: "r", fetchedAt: "t", stale: false, url: "u" }, { state: "failing", reason: "r", fetchedAt: "t", url: "u" }] as const)
      expect(revenuePath(g)).toContain("API keys (when the gateway opens)");
  });
});

describe("receiptVerdictFor (stamps only for real verdicts)", () => {
  const index: Live<RoundIndex> = {
    ok: true, url: "i", fetchedAt: "t",
    data: { entries: [{ round: 135, endBlock: 1, sha256: "c".repeat(64) }], dropped: 0 },
  };
  it("stamps MATCH and MISMATCH, and NOT CONFIRMED for an unconfirmed read", () => {
    expect(receiptVerdictFor(135, index, stamp(135, "MATCH"))).toEqual({ kind: "stamp", word: "MATCH", label: undefined, sha: "c".repeat(64) });
    expect(receiptVerdictFor(135, index, stamp(135, "MISMATCH"))).toMatchObject({ kind: "stamp", word: "MISMATCH" });
    expect(receiptVerdictFor(135, index, stamp(135, "NOT CHECKED", "unconfirmed"))).toMatchObject({ kind: "stamp", label: "NOT CONFIRMED" });
  });

  it("presses no stamp when the round has no verdict yet, and says why", () => {
    const v = receiptVerdictFor(135, index, { ...stamp(135, "NOT CHECKED", "none"), stamp: { word: "NOT CHECKED", detail: "The validator's self-check has no result for this round yet" } });
    expect(v).toEqual({ kind: "none", note: "Round 135 has no self-check verdict: the validator's self-check has no result for this round yet." });
  });

  it("presses no stamp when the index is down or lacks the round", () => {
    expect(receiptVerdictFor(135, { ok: false, url: "i", reason: "x" }, null).kind).toBe("none");
    expect(receiptVerdictFor(136, index, null)).toEqual({ kind: "none", note: "Round 136 is not in the published index, so no stamp is shown." });
  });
});
