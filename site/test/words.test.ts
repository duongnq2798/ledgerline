import { describe, expect, it } from "vitest";
import { weightsLine } from "@/lib/words";

describe("weightsLine", () => {
  it("says it in words, with no raw status value in the sentence", () => {
    expect(weightsLine(89, "set", true)).toBe("Weights in round 89: submitted on chain.");
    expect(weightsLine(89, "not_due", true)).toBe("Weights in round 89: not due; the weight column shows the vector last set.");
    expect(weightsLine(89, "not_due", false)).toBe("Weights in round 89: not set, no weight vector reached the chain in this round.");
    expect(weightsLine(89, "x:unconfirmed", false)).toMatch(/outcome is unknown\.$/);
    for (const s of ["set", "fallback", "not_due", "x:unconfirmed"]) expect(weightsLine(1, s, false)).not.toMatch(/not_due|:unconfirmed/);
  });
});

import { noEarlierRound } from "@/lib/words";

describe("noEarlierRound", () => {
  it("never speaks of a round 0", () => {
    expect(noEarlierRound(1)).toBe("Round 1 is the first round: there is no earlier log.");
    expect(noEarlierRound(5)).toBe("Round 4 is not in the published index.");
  });
});

import { selfCheckFigure } from "@/lib/words";

describe("selfCheckFigure", () => {
  it("leads with MATCH only when there is no MISMATCH", () => {
    expect(selfCheckFigure({ matches: 48, mismatches: 0, none: 0, unconfirmed: 0 })).toEqual({
      value: "48 MATCH",
      note: "0 MISMATCH, 0 not checked",
    });
  });

  it("leads with MISMATCH whenever there is one (M4)", () => {
    expect(selfCheckFigure({ matches: 47, mismatches: 1, none: 0, unconfirmed: 0 })).toEqual({
      value: "1 MISMATCH",
      note: "47 MATCH, 0 not checked",
    });
  });

  it("calls an unconfirmed count unconfirmed, not a read failure (a log/index mismatch is one)", () => {
    const f = selfCheckFigure({ matches: 45, mismatches: 0, none: 1, unconfirmed: 2 });
    expect(f.note).toBe("0 MISMATCH, 1 not checked, 2 could not be confirmed");
    expect(f.note).not.toMatch(/could not be read/);
  });
});

import { roles, shareStory, type ShareStory } from "@/lib/content";
import { fleetSentence, shareLegend, shareMoral } from "@/lib/words";

describe("fleetSentence (F2: home says the miners are the team's own demo fleet)", () => {
  const fleet = Object.keys(roles);

  it("counts the committed roles, and names the noisy miner among the copies", () => {
    expect(fleet).toHaveLength(10);
    expect(fleetSentence(roles, fleet)).toBe(
      "All 10 miners are our own demo fleet: two honest VLMs, vlm and vlm-b; four copies of vlm (two exact, one perturbed, one noisy); " +
        "and four floor miners. " +
        "We attacked our own subnet to show the defences on chain.",
    );
  });

  it("does not say all when the latest round has a hotkey outside the fleet, or is unknown", () => {
    expect(fleetSentence(roles, [...fleet, "5StrangerHotkey"])).toMatch(/^Our own demo fleet is 10 miners: two honest VLMs/);
    expect(fleetSentence(roles, null)).toMatch(/^Our own demo fleet is 10 miners: /);
  });

  it("follows the data: other counts, other words", () => {
    const r = { a: "honest VLM", b: "exact copy", c: "floor: random" };
    expect(fleetSentence(r, ["a", "b", "c"])).toBe(
      "All 3 miners are our own demo fleet: one honest VLM, vlm; one copy of vlm (one exact); " +
        "and one floor miner. " +
        "We attacked our own subnet to show the defences on chain.",
    );
  });
});

describe("shareLegend and shareMoral (F3: the share bars' words and their meaning)", () => {
  it("introduces operator, vlm-b, noisy and floor, with the copy count from the story", () => {
    const copies = shareStory.before.rows.filter((r) => r.role.endsWith("copy")).length;
    expect(copies).toBe(4);
    expect(shareLegend(shareStory)).toEqual([
      ["operator", "vlm, the honest VLM, and its four copies, all run by one operator, whether linked to vlm or not"],
      ["vlm-b", "our second honest VLM, a different model"],
      ["noisy", "the copy that changes some of its answers, so only the LLR link on shared rare mistakes can catch it"],
      ["floor", "the four floor miners, whose answers are no better than the validator’s OCR baseline"],
    ]);
  });

  it("states how many points linking noisy moved, computed from the committed story", () => {
    const pts = ((shareStory.before.operatorShare - shareStory.after.operatorShare) * 100).toFixed(1);
    expect(pts).toBe("9.7");
    expect(shareMoral(shareStory)).toBe(
      `Linking the noisy copy moved ${pts} points of the miners’ emission from the operator to vlm\u2011b, our second honest miner.`,
    );
  });

  it("follows the data, and says nothing it cannot back", () => {
    const s = structuredClone(shareStory) as ShareStory;
    s.after = { ...s.after, operatorShare: 0.6, vlmBShare: 0.4 };
    s.before = { ...s.before, operatorShare: 0.8, vlmBShare: 0.2 };
    expect(shareMoral(s)).toMatch(/^Linking the noisy copy moved 20\.0 points /);
    // The points did not all go to vlm-b: no claim that they did.
    s.after = { ...s.after, operatorShare: 0.6, vlmBShare: 0.3 };
    expect(shareMoral(s)).toBe("Linking the noisy copy cut the operator’s share by 20.0 points.");
    // Not a before/after of the link, or the operator did not lose share: no moral.
    expect(shareMoral({ ...s, before: { ...s.before, noisyLinked: true } })).toBeNull();
    expect(shareMoral({ ...s, after: { ...s.after, operatorShare: 0.9, vlmBShare: 0.1 } })).toBeNull();
  });
});
