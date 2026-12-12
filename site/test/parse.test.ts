import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parseCheck, parseHealth, parseLeaderboard, parseRoundIndex } from "@/lib/parse";

const fixture = (name: string): unknown => JSON.parse(readFileSync(`test/fixtures/${name}`, "utf8"));
const clone = <T>(x: T): T => structuredClone(x);
type Obj = Record<string, unknown>;

describe("parseLeaderboard", () => {
  const real = fixture("leaderboard.json") as Obj; // the VPS's leaderboard.json, 2026-12-11

  it("reads the live file", () => {
    const p = parseLeaderboard(real);
    expect(p.ok).toBe(true);
    if (!p.ok) return;
    expect(p.data.round).toBe(72);
    expect(p.data.weightsStatus).toBe("set");
    expect(p.data.rows).toHaveLength(9);
    expect(p.data.dropped).toBe(0);
    expect(p.data.rows[0]).toMatchObject({ uid: 8, cluster: 2, clusterSize: 4, winnerPool: true, weightU16: 43388 });
    expect(p.data.rows.find((r) => r.uid === 6)?.reasons).toEqual([["body_too_large", 3], ["cap", 5]]);
  });

  it("drops a malformed row and counts it, and ignores unknown fields", () => {
    const x = clone(real);
    const rows = x.rows as Obj[];
    rows[0]!.skill = "0.97"; // a string
    rows[1]!.hotkey = "not-an-ss58-address-not-an-ss58-address-xxxxxxx";
    rows[2]!.median_latency_s = 1e309; // Infinity after JSON.parse
    delete rows[3]!.docs; // missing field
    rows[4]!.valid_docs = 99; // more valid than docs
    rows[5]!.ema_photo = 0.5; // a field this site does not know (Plan 5)
    const p = parseLeaderboard(x);
    expect(p.ok && p.data.dropped).toBe(5);
    expect(p.ok && p.data.rows.map((r) => r.uid)).toEqual([3, 4, 5, 6]);
  });

  it("refuses a file without a round, a non-object and an oversized row list", () => {
    const x = clone(real);
    delete x.round;
    expect(parseLeaderboard(x)).toEqual({ ok: false, reason: "leaderboard.json has no valid round" });
    expect(parseLeaderboard([real]).ok).toBe(false);
    const big = clone(real);
    big.rows = Array.from({ length: 1025 }, () => (real.rows as Obj[])[0]);
    expect(parseLeaderboard(big).ok).toBe(false);
  });
});

describe("parseRoundIndex", () => {
  it("reads the live file in round order and drops bad entries", () => {
    const x = fixture("rounds-index.json") as Obj;
    x["73"] = { end_block: 1, sha256: "XYZ" };
    x["../74"] = { end_block: 1, sha256: "0".repeat(64) };
    x["073"] = { end_block: 1, sha256: "0".repeat(64) }; // a leading zero is another file name
    const p = parseRoundIndex(x);
    expect(p.ok).toBe(true);
    if (!p.ok) return;
    expect(p.data.entries.map((e) => e.round)).toEqual([70, 71, 72]);
    expect(p.data.entries[2]).toEqual({
      round: 72, endBlock: 8635901, sha256: "944ad5b7e79834810280f6747744ecefc42f587770b9f5471038c787efa3ea04",
    });
    expect(p.data.dropped).toBe(3);
  });

  it("keeps round 0 and refuses 10-digit keys", () => {
    const sha = "0".repeat(64);
    const p = parseRoundIndex({ "0": { end_block: 1, sha256: sha }, "1234567890": { end_block: 1, sha256: sha } });
    expect(p.ok && p.data.entries.map((e) => e.round)).toEqual([0]);
  });
});

describe("parseCheck", () => {
  const names = ["match", "mismatch", "no-verdict"];

  it.each(names)("accepts what selfcheck.run_check wrote (%s)", (name) => {
    const p = parseCheck(fixture(`selfcheck/${name}.check.json`));
    expect(p.ok).toBe(true);
  });

  it("keeps the fields the stamp needs", () => {
    const p = parseCheck(fixture("selfcheck/match.check.json"));
    expect(p.ok && p.data).toMatchObject({
      verdict: "MATCH", attempts: 1, counts: { ok: 1, skip: 1, fail: 0 }, skipped: ["chain_log_hash"],
      logSha256: "d2a73db83f03573bb2263233c531e841c86ae8973fce5395ee6f9fa3c7c0ed73",
    });
  });

  const breakers: [string, (c: Obj) => void][] = [
    ["no counts", (c) => delete c.counts],
    ["another version", (c) => (c.version = "ll-selfcheck/2")],
    ["an unknown verdict", (c) => (c.verdict = "PASS")],
    ["a boolean exit code", (c) => (c.exit_code = true)],
    ["a string duration", (c) => (c.duration_s = "1.0")],
    ["output not a list", (c) => (c.output = "MATCH")],
    ["a number in skipped", (c) => (c.skipped = [1])],
    ["no tool commit", (c) => delete (c.tool as Obj).code_sha],
  ];
  it.each(breakers)("treats a file with %s as absent, as _well_formed does", (_, breakIt) => {
    const c = clone(fixture("selfcheck/match.check.json")) as Obj;
    breakIt(c);
    expect(parseCheck(c).ok).toBe(false);
  });
});

describe("parseHealth", () => {
  it("reads the gateway's /health dict (ledgerline/gateway/app.py)", () => {
    const p = parseHealth({ ok: true, trusted_miners: 2, published_round: 72, budget_left_today: 200 });
    expect(p).toEqual({ ok: true, data: { trustedMiners: 2, publishedRound: 72, budgetLeftToday: 200 } });
    expect(parseHealth({ ok: true, trusted_miners: 2, published_round: null, budget_left_today: 0 }).ok).toBe(true);
    expect(parseHealth({ ok: false }).ok).toBe(false);
    expect(parseHealth({ ok: true, trusted_miners: 2, published_round: 72, budget_left_today: -1 }).ok).toBe(false);
  });
});

describe("parseLeaderboard weights_round", () => {
  const real = fixture("leaderboard.json") as Obj;
  const withKey = (v: unknown) => ({ ...clone(real), weights_round: v });
  it("absent is null", () => {
    const x = clone(real);
    delete x.weights_round;
    const p = parseLeaderboard(x);
    expect(p.ok && p.data.weightsRound).toBeNull();
  });
  it("reads an int and a null", () => {
    const a = parseLeaderboard(withKey(132));
    expect(a.ok && a.data.weightsRound).toBe(132);
    const b = parseLeaderboard(withKey(null));
    expect(b.ok && b.data.weightsRound).toBeNull();
  });
  it("maps anything else to null and keeps the leaderboard (the field is informational)", () => {
    for (const bad of ["x", -1, 1.5, 2e9, {}, [132], true]) {
      const p = parseLeaderboard(withKey(bad));
      expect(p.ok).toBe(true);
      expect(p.ok && p.data.weightsRound).toBeNull();
      expect(p.ok && p.data.rows.length).toBeGreaterThan(0);
    }
  });
});
