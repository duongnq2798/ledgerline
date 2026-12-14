import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { pct } from "@/lib/board";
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
  it("still renders the specimen and the share story, labelled with their rounds, and the down notice", async () => {
    const { vi } = await import("vitest");
    vi.resetModules();
    const down = (url: string) => async () => ({ ok: false, url, reason: "fetch failed" });
    vi.doMock("@/lib/vps", () => ({
      getLeaderboard: down("http://vps.test/leaderboard.json"),
      getRoundIndex: down("http://vps.test/rounds/index.json"),
      getGateway: async () => ({ state: "not-open" }),
      getRecentStamps: async () => [],
      getStamp: async () => {
        throw new Error("not called when the index is down");
      },
    }));
    const { renderToStaticMarkup } = await import("react-dom/server");
    const { default: Home } = await import("@/app/page");
    const html = renderToStaticMarkup(await Home());
    vi.doUnmock("@/lib/vps");

    expect(html).toContain(`alt="Commercial invoice, document ${specimen.docIndex + 1} of ${specimen.docCount} in round ${specimen.round}"`);
    expect(html).toContain(`Document score <span`);
    expect(html).toContain(`round ${specimen.round}, document ${specimen.docIndex + 1} of ${specimen.docCount}`);
    expect(html).toContain("seller.address");
    expect(html).toContain("partly wrong, score 0.90");
    expect(html).toContain(`Round ${shareStory.before.round}, noisy not linked`);
    // F3: the share story's after side is the specimen round, and is named so.
    expect(shareStory.after.round).toBe(specimen.round);
    expect(html).toContain(`The specimen round (${specimen.round}), noisy linked`);
    // F17: the move is said once, as the lead line; the percentages are on the bars only.
    expect(html).not.toContain(shareSentence(shareStory).replaceAll("'", "&#x27;"));
    const moral = shareMoral(shareStory)!.replaceAll("'", "&#x27;");
    expect(html).toMatch(new RegExp(`<p class="[^"]*moral[^"]*">${moral.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}</p>`));
    // F2: the fleet is the team's own (board down: no "All").
    const fleet = `<p class="measure">${fleetSentence(roles, null).replaceAll("'", "&#x27;")}</p>`;
    expect(html).toContain(fleet);
    // F18: the legend (operator, vlm-b, noisy, floor) comes before every use of the names; then the
    // fleet sentence, the moral, the bars, and the attack/defence table (F14: bars before table).
    expect(html).toMatch(/<dt>operator<\/dt><dd>vlm, the honest VLM, and its four copies/);
    const order = [
      "<dt>operator</dt>", "<dt>floor</dt>", fleet, moral, `Round ${shareStory.before.round}, noisy not linked`,
      `The specimen round (${specimen.round}), noisy linked`, "<th scope=\"col\" role=\"columnheader\">Attack</th>",
    ].map((x) => html.indexOf(x));
    expect(order.every((i) => i >= 0)).toBe(true);
    expect([...order].sort((a, b) => a - b)).toEqual(order);
    // F14: section order: the strip, then what stops gaming, then how a round works.
    const ids = ["receipt", "self-check", "gaming", "round", "market", "verify"].map((id) => html.indexOf(`id="${id}"`));
    expect(ids.every((i) => i >= 0)).toBe(true);
    expect([...ids].sort((a, b) => a - b)).toEqual(ids);
    // F6: one column name, also as the phone layout's cell label.
    expect(html).toContain('role="columnheader">Evidence (published rounds)</th>');
    expect(html.match(/data-label="Evidence \(published rounds\)"/g)).toHaveLength(4);
    expect(html).not.toContain("Live evidence");
    // F3: the committed evidence names its rounds.
    expect(html).toContain(`the evidence from published rounds ${shareStory.before.round}–${shareStory.after.round}.</caption>`);
    // F19: the perturbed copy is named, not counted as exact.
    expect(html).toContain(exactCopyEvidence(shareStory.before)!);
    // F20: the noisy evidence opens round 133's page first, and starts with a capital.
    expect(html).toMatch(/<a href="\/rounds\/133">Noisy linked from round 133<\/a>, by that link\s+alone \(<a href="[^"]+replay\.md">replay notes<\/a>\)/);
    // F7: the terms used on home, defined where they are used; LLR in words first.
    for (const t of ["hotkey", "coldkey", "LLR link", "floor miner", "drand", "commit-reveal", "tempo"]) expect(html).toContain(`<dt>${t}</dt>`);
    // Only terms the page's sections use: nothing in "What stops gaming" says uid.
    expect(html).not.toContain("<dt>uid</dt>");
    // ledgerline/score/llr.py is_linked: LLR >= tau and >= 10 informative values (shared rare wrong
    // values, counted per field, llr.py pair_evidence), over the 50-round window (mechanism.py).
    expect(html).toContain("linked when their shared rare mistakes are at least 1,000 times likelier from");
    expect(html).toMatch(/τ = ln 1000<\/code>\), with at least 10 such mistakes in the last 50 rounds\./);
    expect(html).toContain(
      "likelier from copying than by chance, with at least 10 such mistakes in the last 50 rounds. LLR is the log-likelihood ratio",
    );
    expect(html).not.toContain("informative documents");
    // F2: the identity rule's window; F3: correct answers count, so honest near-perfect miners link too.
    expect(html).toContain(
      "Identity rule: answers at least 90% identical on at least 20 shared documents in the last 50 rounds (8 documents a round).",
    );
    expect(html).toMatch(
      /Correct answers count too, so two honest miners that are almost never wrong are linked as well and split one share: in the\s+simulator, in every window at a per-field error of 0\.5% or less, in 20% at 1%, never at 2%/,
    );
    expect(html).toContain('docs/sim/results.md#identity-false-links-between-independent-honest-miners"');
    // F1: the payout rule, beside the bars.
    expect(html).toContain(payoutSentence(shareStory)!.replaceAll("'", "&#x27;"));
    // F5: the live perturbed copy is linked, and the limit says from where copies escape.
    expect(html).toMatch(/The live perturbed copy changes only letter case, spacing and Unicode form, which the comparison\s+ignores/);
    expect(html).toContain("so it is linked as an exact copy (400 of 400 documents identical in round 135)");
    expect(html).toMatch(/changes a real value on more than 10% of documents escapes the identity rule/);
    // Fix round 1: no "copies of a near-perfect miner escape both" (the noisy copy is linked, and at
    // 0.5% error the simulator links some copies); the typo copy fails on tau, not on the floor.
    const limit = html.slice(html.indexOf("The limit."), html.indexOf("Simulator results and replay"));
    expect(limit).not.toMatch(/escape both\./);
    expect(limit).toMatch(/vlm makes enough rare mistakes that the noisy copy, which blanks a field, is linked/);
    expect(limit).toMatch(/each of vlm&#x27;s rare mistakes that a copy no longer repeats counts against the link/);
    expect(limit).toMatch(/not linked \(LLR 0\.52 on 46 shared rare\s+mistakes, threshold 6\.91\)/);
    expect(limit).toMatch(/copies of a miner that is almost never wrong can escape both rules: in the simulator, an operator\s+wrong on 0\.2% of fields is never linked to its copies, and at 0\.5% only some of them are/);
    // Fix round 1: the home excerpt's gap markers are explained.
    expect(html).toContain(gapNote("this run"));
    expect(html).not.toContain("with small changes are often linked by neither rule");
    // F4: the documents are generated.
    expect(html).toMatch(/The documents are generated: each is rendered from known JSON, then kept clean or made to look scanned\s+or photographed/);
    expect(html).toContain("No real photo is scored yet.");
    expect(html).toContain("<summary>Terms in this section</summary>");
    // F1, F2: the lede says what it is; the hero explains the stamp and the table.
    expect(html).toContain("A Bittensor subnet for invoice and receipt extraction: miners compete on generated documents with known answers");
    expect(html).toContain("can recompute every score.");
    expect(html).toContain(receiptExplainer(specimen, { kind: "none", note: "" }).replaceAll("'", "&#x27;"));
    expect(html).not.toContain("miner uid");
    // F8: one verb for the visitor's action.
    expect(html).toContain(">Verify a round</a>");
    expect(html).not.toMatch(/Recompute (a )?round/);
    expect(html).toContain("The validator&#x27;s public files are not reachable");
    expect(html).toContain(`Round ${specimen.round}&#x27;s self-check is not shown`);
    // F4: the specimen round's command, beside the recorded run of exactly that command.
    expect(html).toContain(`Verify round ${specimen.round} on your machine`);
    expect(shown(html)).toContain(verifyCommand(specimen.round));
    expect(html).toContain("Recorded run of this command, 2026-12-13 03:40 UTC, Linux.");
    // F13: the proof lines of the run without --chain; its chain skips are counted, not shown.
    expect(html).toContain("  ok   rescore: 80 responses");
    expect(html).toContain("  ok   weights_status: recomputed vector");
    expect(html).not.toContain("chain_validator");
    expect(html).toMatch(/…\d+ more lines…/);
    expect(html).not.toContain("--round 135 --chain");
    expect(html).toContain(`The ${floorsInOneCluster(shareStory.after)} floor miners share one coldkey</a> and form`);
    // The evidence that shows uids 3-6 on one coldkey (I4), not the round-36 preview with links off.
    expect(html).toContain('docs/evidence/plan3/task15-step2.txt">The ');
    expect(html).not.toContain("task15-step1-preview");
    expect(html).not.toContain("Not triggered live");
    expect(html).toContain("Path to revenue: gateway (not open yet) → API keys (when the gateway opens)");
    // The seed wording follows README §Seed: s_0 on chain, the pulse is what miners cannot predict.
    expect(html).toContain("Anchor committed on chain; miners cannot predict the pulse.");
    expect(html).not.toContain("nobody picks it");
    expect(html).not.toContain("gateway (live)");
    // The receipt table shows the first 6 rows; the rest are behind the disclosure.
    expect(html).toContain(`<summary>All ${specimen.fields.length} fields</summary>`);
    expect(html.split("<summary>")[0]!.match(/role="rowheader"/g)).toHaveLength(6);
    // No stamp without a verdict, and no live chip.
    expect(html).not.toContain(`>Round ${specimen.round}</span>`);
    expect(html).not.toMatch(/>log sha256 [0-9a-f]{8}</);
    expect(html).not.toContain("Live on testnet");
    // F5: the GitHub and README links never depend on an env variable.
    expect(html).toContain('href="https://github.com/duongnq2798/ledgerline#readme">README</a>');
  });
});

describe("the home page with the VPS up", () => {
  it("stamps the receipt with its round's live verdict, linked to the round, and ticks the check lines", async () => {
    const { vi } = await import("vitest");
    vi.resetModules();
    const at = "2026-12-13T10:00:00Z";
    const sha = "a2a1691f".padEnd(64, "0");
    vi.doMock("@/lib/vps", () => ({
      getLeaderboard: async () => ({ ok: false, url: "http://vps.test/leaderboard.json", reason: "fetch failed" }),
      getRoundIndex: async () => ({
        ok: true, url: "http://vps.test/rounds/index.json", fetchedAt: at,
        data: { entries: [{ round: specimen.round, endBlock: 1, sha256: sha }, { round: specimen.round + 1, endBlock: 2, sha256: "b".repeat(64) }], dropped: 0 },
      }),
      getGateway: async () => ({ state: "not-open" }),
      getRecentStamps: async () => [stamp(specimen.round + 1, "NOT CHECKED", "none"), stamp(specimen.round, "MATCH")],
      getStamp: async () => {
        throw new Error("the recent stamps already hold the specimen's round");
      },
    }));
    const { renderToStaticMarkup } = await import("react-dom/server");
    const { default: Home } = await import("@/app/page");
    const html = renderToStaticMarkup(await Home());
    vi.doUnmock("@/lib/vps");

    // F1: the stamp says what it is about: ROUND 135 · RECOMPUTED · MATCH.
    const stampLink = new RegExp(
      `<a [^>]*href="/rounds/${specimen.round}"><p [^>]*><span [^>]*>Round ${specimen.round} · recomputed</span><span class="visually-hidden"> · </span><span [^>]*>MATCH</span><span [^>]*>log sha256 a2a1691f</span>`,
    );
    expect(html).toMatch(stampLink);
    expect(html.match(/aria-hidden="true">ok<\/span>/g)).toHaveLength(4);
    // F29: the four lines say where they come from.
    expect(html).toContain(`>From the validator&#x27;s self-check of round ${specimen.round}</p>`);
    expect(html).toContain(
      `The stamp means the validator replayed round ${specimen.round}&#x27;s published log and got the same scores and weights; the table is how one miner read this one document (document score 0.997, one field partly wrong).`,
    );
    // The status chip: the newest round with a verdict; a newer round is published, so "latest checked".
    expect(html).toMatch(new RegExp(`> · </span>latest checked round ${specimen.round} · MATCH</span>`));
    expect(html).toContain(`aria-label="Round ${specimen.round}: MATCH"`);
    expect(html).toContain(`aria-label="Round ${specimen.round + 1}: NOT CHECKED"`);
    expect(html).toContain("1 of the latest 2 rounds, recomputed by the validator itself");
    expect(html).toContain(`Rounds ${specimen.round}–${specimen.round + 1}, oldest first`);
    // F4: home shows the specimen round's command only; the latest round's is on /verify.
    expect(shown(html)).toContain(verifyCommand(specimen.round));
    expect(shown(html)).not.toContain(verifyCommand(specimen.round + 1));
    expect(html).toContain("the seed&#x27;s hash-chain commitment and the drand pulse the chain stores");
    expect(html).not.toContain("and the weights against the chain");
    expect(html).toContain(`Verify the latest round (${specimen.round + 1}) yourself`);
    expect(html).toContain("Recorded run of this command, 2026-12-13 03:40 UTC, Linux.");
    // F22: the LLR threshold never breaks across lines.
    expect(html).toMatch(/<code class="[^"]+">τ = ln 1000<\/code>/);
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
