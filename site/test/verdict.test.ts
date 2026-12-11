import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { describe, expect, it } from "vitest";
import { type Check, parseCheck, parseRoundIndex, type RoundIndex } from "@/lib/parse";
import { BACKLOG, currentCheck, type LogDigest, verdictFor } from "@/lib/verdict";

// A round published by validator.logs.publish_due and checked by selfcheck.run_check
// (tests/test_site_contract.py regenerates these files and compares).
const dir = "test/fixtures/selfcheck";
const gz = readFileSync(`${dir}/round-000001.json.gz`);
const sha = (b: Uint8Array) => createHash("sha256").update(b).digest("hex");
const digest: LogDigest = { gzSha256: sha(gz), rawSha256: sha(gunzipSync(gz)) };
const index = ((): RoundIndex => {
  const p = parseRoundIndex(JSON.parse(readFileSync(`${dir}/index.json`, "utf8")));
  if (!p.ok) throw new Error(p.reason);
  return p.data;
})();
const check = (name: string): Check => {
  const p = parseCheck(JSON.parse(readFileSync(`${dir}/${name}.check.json`, "utf8")));
  if (!p.ok) throw new Error(p.reason);
  return p.data;
};

describe("verdictFor", () => {
  it("binds the two hashes the way the VPS does", () => {
    expect(index.entries[0]?.sha256).toBe(digest.rawSha256); // index.json: the gunzipped bytes
    expect(check("match").logSha256).toBe(digest.gzSha256); // check.json: the .json.gz bytes
  });

  it("shows MATCH and MISMATCH only for a result on the current log bytes", () => {
    expect(verdictFor(index, 1, check("match"), digest)).toEqual({
      word: "MATCH", detail: "1 check ok, 1 skipped, 0 failed; checked 2026-12-12 12:00 UTC",
    });
    expect(verdictFor(index, 1, check("mismatch"), digest).word).toBe("MISMATCH");
  });

  it("is NOT CHECKED for no result, no verdict, other bytes, an unreadable log or an unknown round", () => {
    expect(verdictFor(index, 1, null, digest)).toEqual({
      word: "NOT CHECKED", detail: "The validator's self-check has no result for this round yet",
    });
    expect(verdictFor(index, 1, check("no-verdict"), digest)).toEqual({
      word: "NOT CHECKED", detail: "No verdict yet (attempt 1 of 4: exit 3: error: inconclusive: not on chain yet)",
    });
    const stale = { ...check("match"), logSha256: "0".repeat(64) };
    expect(verdictFor(index, 1, stale, digest).detail).toMatch(/other log bytes/);
    expect(verdictFor(index, 1, check("match"), null).word).toBe("NOT CHECKED");
    const swapped = { gzSha256: digest.gzSha256, rawSha256: "f".repeat(64) };
    expect(verdictFor(index, 1, check("match"), swapped).detail).toMatch(/does not match its index/);
    expect(verdictFor(index, 1, check("match"), swapped).word).toBe("NOT CHECKED");
    expect(verdictFor(index, 2, check("match"), digest).detail).toBe("Round 2 is not in the published index");
  });
});

describe("a round older than the self-check's backlog (M3)", () => {
  it("is not promised a result 'yet', and says the self-check covers only the newest BACKLOG rounds", () => {
    const e1 = index.entries[0]!;
    const long: RoundIndex = {
      entries: Array.from({ length: BACKLOG + 1 }, (_, k) => ({ ...e1, round: k + 1 })),
      dropped: 0,
    };
    expect(BACKLOG).toBe(48); // ledgerline.selfcheck.BACKLOG, pinned in tests/test_site_contract.py
    const old = verdictFor(long, 1, null, digest);
    expect(old).toEqual({
      word: "NOT CHECKED",
      detail: "The round is older than the newest 48 published rounds, the only ones the validator's self-check covers, so it has no result",
    });
    expect(old.detail).not.toMatch(/\byet\b/);
    expect(verdictFor(long, 2, null, digest).detail).toBe("The validator's self-check has no result for this round yet");
    // a check file kept from when the round was in range still counts
    expect(verdictFor(long, 1, check("match"), digest).word).toBe("MATCH");
  });
});

describe("currentCheck", () => {
  it("returns the check only when it is for the current log bytes (also one without a verdict)", () => {
    const m = check("match");
    expect(currentCheck(index, 1, m, digest)).toEqual({ current: true, check: m });
    const nv = check("no-verdict");
    expect(currentCheck(index, 1, nv, digest)).toEqual({ current: true, check: nv });
  });

  it("starts every reason with a capital and no repeated stamp word, so a page can print it as a sentence", () => {
    const m = check("match");
    const reasons = [
      verdictFor(index, 1, null, digest).detail,
      verdictFor(index, 1, m, null).detail,
      verdictFor(index, 1, { ...m, logSha256: "0".repeat(64) }, digest).detail,
      verdictFor(index, 1, m, { ...digest, rawSha256: "f".repeat(64) }).detail,
    ];
    for (const r of reasons) {
      expect(r).toMatch(/^[A-Z]/);
      expect(r).not.toMatch(/not checked yet|not confirmed/i);
      expect(r).not.toMatch(/[.:]$/);
    }
  });

  it("says why not otherwise", () => {
    const m = check("match");
    expect(currentCheck(index, 1, null, digest)).toMatchObject({ current: false, kind: "none" });
    expect(currentCheck(index, 1, m, null)).toMatchObject({ current: false, kind: "unconfirmed" });
    expect(currentCheck(index, 2, m, digest).current).toBe(false);
    expect(currentCheck(index, 1, { ...m, logSha256: "0".repeat(64) }, digest)).toMatchObject({ current: false, kind: "none" });
    expect(currentCheck(index, 1, m, { ...digest, rawSha256: "f".repeat(64) })).toMatchObject({ current: false, kind: "unconfirmed" });
  });
});
