import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { commandFor, downloadRecipe, logName, stem } from "@/lib/judge";

// The same file is read by tests/test_site_contract.py against ledgerline.selfcheck.
interface Case {
  round: number; rounds: number[]; publicUrl: string; command: string; recipe: string;
}
const golden = JSON.parse(readFileSync("test/fixtures/judge-golden.json", "utf8")) as { cases: Case[] };

it("has the cases the contract needs: a newest round and one with a later round published", () => {
  expect(golden.cases.map((c) => c.round)).toEqual([72, 71]);
});

describe.each(golden.cases)("golden round $round", (g) => {
  it("prints the judge's command byte for byte as selfcheck.display_command", () => {
    expect(commandFor(g.round)).toBe(g.command);
  });

  it("prints the download recipe byte for byte as selfcheck._download", () => {
    expect(downloadRecipe(g.round, g.rounds, g.publicUrl)).toBe(g.recipe);
  });
});

it("fetches round i + 1 once it is published, and not i + 2 or the round before the window", () => {
  const recipe = downloadRecipe(71, [20, 21, 22, 71, 72, 73], "");
  expect(recipe).toContain("for n in 22 71 72; do\n");
  expect(recipe).toContain("U=http://HOST:8100\n");
});

it("names round files as validator.logs.log_name", () => {
  expect(logName(72)).toBe("round-000072.json.gz");
  expect(stem(72)).toBe("round-000072");
});
