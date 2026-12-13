/** The clarity wave (critique 2026-12-13): the stamp's subject, the two named rounds, the order of
 * "What stops gaming", one verb, and each command beside its own output. */
import { describe, expect, it } from "vitest";
import { roles, shareStory, specimen, type ShareStory } from "@/lib/content";
import { homeLive } from "@/lib/home";
import { verifyCommand } from "@/lib/judge";
import type { Leaderboard, LeaderboardRow } from "@/lib/parse";
import {
  evidenceRounds, exactCopyEvidence, fieldsPhrase, isWholeFleet, receiptExplainer, roundRange, selfCheckTitle, shareLegend,
} from "@/lib/words";

describe("selfCheckTitle (F3, F5: the latest rounds, not a lifetime count)", () => {
  it("says each when every shown round carries a verdict", () => {
    expect(selfCheckTitle(48, 48)).toBe("The latest 48 rounds, each recomputed by the validator itself");
    expect(selfCheckTitle(1, 1)).toBe("The latest round, recomputed by the validator itself");
  });
  it("counts the ones with a verdict when some have none", () => {
    expect(selfCheckTitle(47, 48)).toBe("47 of the latest 48 rounds, recomputed by the validator itself");
    expect(selfCheckTitle(1, 2)).toBe("1 of the latest 2 rounds, recomputed by the validator itself");
  });
  it("falls back to a plain title with no verdict", () => {
    expect(selfCheckTitle(0, 5)).toBe("The validator's self-check");
  });
});

describe("roundRange", () => {
  it("names the first and last round of the strip, from the cells", () => {
    const cells = [108, 109, 155].map((round) => ({ round, word: "MATCH" as const, href: "" }));
    expect(roundRange(cells)).toBe("Rounds 108–155");
    expect(roundRange(cells.slice(0, 1))).toBe("Round 108");
    expect(roundRange([])).toBeNull();
  });
});

describe("receiptExplainer (F1, F2: what the stamp is about, and what the table is)", () => {
  const sha = "a".repeat(64);
  it("says the stamp is the round's replay and the table is one miner on one document, from the data", () => {
    expect(receiptExplainer(specimen, { kind: "stamp", word: "MATCH", sha })).toBe(
      `The receipt is from the specimen round (${specimen.round}): one document, what miner ${specimen.miner.uid} (one of the ` +
        "competing models) read from it, and the truth the validator generated it from. " +
        `The stamp means the validator replayed round ${specimen.round}'s published log and got the same scores and weights; ` +
        `the table is how one miner read this one document (document score ${specimen.docScore.toFixed(3)}, one field partly wrong).`,
    );
    expect(specimen.docScore.toFixed(3)).toBe("0.997");
  });
  it("never says MATCH's words for another verdict", () => {
    expect(receiptExplainer(specimen, { kind: "stamp", word: "MISMATCH", sha })).toContain(
      `The stamp means the validator replayed round ${specimen.round}'s published log and at least one check failed; the table`,
    );
    expect(receiptExplainer(specimen, { kind: "stamp", word: "NOT CHECKED", label: "NOT CONFIRMED", sha })).toContain(
      `The stamp means this site could not confirm round ${specimen.round}'s self-check; the table`,
    );
    const none = receiptExplainer(specimen, { kind: "none", note: "n" });
    expect(none).not.toContain("The stamp");
    expect(none).toMatch(/ The table is how one miner read this one document \(document score 0\.997, one field partly wrong\)\.$/);
  });
  it("counts the wrong fields in words", () => {
    const f = (score: number) => ({ name: `f${score}`, miner: "a", truth: "b", score });
    expect(fieldsPhrase([f(1)])).toBe("every field right");
    expect(fieldsPhrase([f(1), f(0.5)])).toBe("one field partly wrong");
    expect(fieldsPhrase([f(0)])).toBe("one field wrong");
    expect(fieldsPhrase([f(0), f(0.5)])).toBe("2 fields wrong or partly wrong");
  });
});

describe("the gaming section's words (F18, F19, F3)", () => {
  it("adds floor to the legend, counted from the story", () => {
    const legend = shareLegend(shareStory);
    expect(legend.map(([t]) => t)).toEqual(["operator", "vlm-b", "noisy", "floor"]);
    expect(legend.at(-1)![1]).toBe("the four floor miners, whose answers are no better than the validator's OCR baseline");
  });
  it("names the perturbed copy instead of counting it as exact", () => {
    expect(exactCopyEvidence(shareStory.before)).toBe(
      `vlm, its two exact copies and the perturbed copy form one cluster (round ${shareStory.before.round}), though each copier has its own coldkey.`,
    );
    const s = structuredClone(shareStory) as ShareStory;
    s.before.rows = s.before.rows.filter((r) => r.role !== "perturbed copy");
    expect(exactCopyEvidence(s.before)).toBe(`vlm and its two exact copies form one cluster (round ${s.before.round}), though each copier has its own coldkey.`);
    s.before.rows = s.before.rows.filter((r) => r.role !== "honest VLM");
    expect(exactCopyEvidence(s.before)).toBeNull();
  });
  it("captions the committed evidence with its rounds", () => {
    expect(evidenceRounds(shareStory, [133])).toBe(`published rounds ${shareStory.before.round}–${shareStory.after.round}`);
    expect(evidenceRounds(shareStory, [140])).toBe(`published rounds ${shareStory.before.round}–140`);
  });
});

describe("Miners scored (F21: the demo fleet, said only when it is exactly the fleet)", () => {
  const fleet = Object.keys(roles);
  const row = (hotkey: string, uid: number): LeaderboardRow => ({
    uid, hotkey, coldkey: "", cluster: null, clusterSize: null, winnerPool: false, skill: 0.5, emaSyn: 0.5, rounds: 1,
    medianLatencyS: 1, weightU16: 1, docs: 8, validDocs: 8, reasons: [],
  });
  const board = (hotkeys: string[]) => ({
    ok: true as const, url: "b", fetchedAt: "2026-12-13T10:00:00Z",
    data: { round: 155, weightsStatus: "set", weightsRound: 155, dropped: 0, rows: hotkeys.map(row) } satisfies Leaderboard,
  });
  const note = (hotkeys: string[]) =>
    homeLive({ base: "x", roles, board: board(hotkeys), index: { ok: false, url: "i", reason: "r" }, gateway: { state: "not-open" }, stamps: [] })
      .figures.find((f) => f.label === "Miners scored")!.note;

  it("is exact: every hotkey is in the fleet and the whole fleet is there", () => {
    expect(isWholeFleet(roles, fleet)).toBe(true);
    expect(isWholeFleet(roles, fleet.slice(1))).toBe(false);
    expect(isWholeFleet(roles, [...fleet.slice(1), "5Stranger"])).toBe(false);
    expect(isWholeFleet(roles, null)).toBe(false);
  });
  it("adds the words to the figure only then", () => {
    expect(note(fleet)).toBe("in round 155 · all our demo fleet");
    expect(note(fleet.slice(1))).toBe("in round 155");
  });
});

describe("the recorded runs (F4: each command beside its own output)", () => {
  it("parses the quick run (no --chain) at load: its command is the site's command for its round", async () => {
    const { quickTranscript, transcript } = await import("@/lib/transcript");
    expect(quickTranscript.round).toBe(135);
    expect(quickTranscript.time).toBe("2026-12-13 03:40");
    expect(quickTranscript.platform).toBe("Linux");
    expect(quickTranscript.exit).toBe(0);
    expect(quickTranscript.command).toBe(verifyCommand(quickTranscript.round));
    expect(transcript.command).toBe(`${verifyCommand(transcript.round)} --chain`);
    expect(transcript.platform).toBe("Linux");
  });
  it("captions a run under its own command, and under a command for another round", async () => {
    const { quickTranscript, ownRunCaption, otherRoundCaption } = await import("@/lib/transcript");
    expect(ownRunCaption(quickTranscript)).toBe("Recorded run of this command, 2026-12-13 03:40 UTC, Linux.");
    expect(otherRoundCaption(quickTranscript)).toBe(
      "Recorded run of round 135, 2026-12-13 03:40 UTC, Linux; yours prints its own numbers and should end the same way: MATCH.",
    );
  });
});
