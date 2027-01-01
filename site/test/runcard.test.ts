import { describe, expect, it } from "vitest";
import { chainRun, countLine, EXCERPT, excerpt, GITHUB_EXCERPT, githubRun, githubRunUrl, parseRun, quickRun } from "@/lib/runcard";

describe("the run card's recorded runs (the home page's signature)", () => {
  it("reads both committed runs of round 135, each ending in MATCH with exit 0", () => {
    for (const r of [chainRun, quickRun]) {
      expect(r.round).toBe(135);
      expect(r.formula).toBe("v4-syn-llr");
      expect(r.verdict).toBe("MATCH");
      expect(r.exit).toBe(0);
      expect(r.counts.FAIL).toBe(0);
    }
    expect(chainRun.command.endsWith("--round 135 --chain")).toBe(true);
    expect(quickRun.command.endsWith("--round 135")).toBe(true);
  });

  it("counts the whole run, not the excerpt, so the excerpt never hides a FAIL", () => {
    expect(countLine(chainRun)).toBe("31 checks: 29 ok, 2 skip, 0 FAIL");
    expect(countLine(quickRun)).toBe(`31 checks: ${quickRun.counts.ok} ok, ${quickRun.counts.skip} skip, 0 FAIL`);
    expect(quickRun.counts.skip).toBeGreaterThan(chainRun.counts.skip);
  });

  it("shows the chain checks as skipped, in the tool's own words, when --chain is off", () => {
    const off = excerpt(quickRun);
    expect(off.map((l) => l.name)).toEqual([...EXCERPT]);
    expect(off.find((l) => l.name === "chain_link")).toEqual({ mark: "skip", name: "chain_link", detail: "no chain read (ledgerline recompute --chain)" });
    expect(excerpt(chainRun).find((l) => l.name === "chain_link")?.mark).toBe("ok");
  });

  it("refuses text that is not a recorded run", () => {
    expect(() => parseRun("round 1 formula x\nMATCH")).toThrow(/not a recorded verify run/);
    const noLine = chainRun.lines.filter((l) => l.name !== "payout");
    expect(() => excerpt({ ...chainRun, lines: noLine })).toThrow(/no payout line/);
  });

  it("has GitHub's own run, chain checks included, with a link to it", () => {
    expect(githubRun).toMatchObject({ verdict: "MATCH", exit: 0, counts: { FAIL: 0 } });
    expect(githubRun.command).toBe("uv run ledgerline verify --chain");
    expect(githubRunUrl).toMatch(/^https:\/\/github\.com\/duongnq2798\/ledgerline\/actions\/runs\/\d+$/);
    const shown = excerpt(githubRun, GITHUB_EXCERPT);
    for (const n of ["chain_anchor", "chain_link", "chain_drand"]) expect(shown.find((l) => l.name === n)?.mark).toBe("ok");
    expect(shown.find((l) => l.name === "images")?.mark).toBe("skip"); // what did not run is on the card too
  });
});
