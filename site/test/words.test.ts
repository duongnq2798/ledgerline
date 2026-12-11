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
