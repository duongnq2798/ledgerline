/** Hand-written parsers for the VPS's JSON (spec §6). Each returns {ok:true,data} or
 * {ok:false,reason}; unknown fields are ignored; a malformed row is dropped and counted. */

export type Parsed<T> = { ok: true; data: T } | { ok: false; reason: string };

export interface LeaderboardRow {
  uid: number;
  hotkey: string;
  coldkey: string;
  cluster: number | null;
  clusterSize: number | null;
  winnerPool: boolean;
  skill: number;
  emaSyn: number;
  rounds: number;
  medianLatencyS: number | null;
  weightU16: number | null;
  docs: number;
  validDocs: number;
  reasons: [string, number][];
}

export interface Leaderboard {
  round: number;
  weightsStatus: string;
  weightsRound: number | null; // the round whose vector the weights column shows; null when unknown
  rows: LeaderboardRow[];
  dropped: number;
}

export interface IndexEntry {
  round: number;
  endBlock: number;
  sha256: string;
}

export interface RoundIndex {
  entries: IndexEntry[]; // ascending by round
  dropped: number;
}

/** The fields of ledgerline.selfcheck's check.json that the site shows ("output" is checked for
 * shape, as selfcheck._well_formed does, and then dropped). */
export interface Check {
  logSha256: string;
  verdict: "MATCH" | "MISMATCH" | null;
  exitCode: number | null;
  checkedAt: string;
  durationS: number;
  attempts: number;
  error: string | null;
  counts: { ok: number; skip: number; fail: number };
  tool: { ledgerline: string; codeSha: string };
  command: string[];
  failed: string[];
  skipped: string[];
}

export interface Health {
  trustedMiners: number;
  publishedRound: number | null;
  budgetLeftToday: number;
}

export const CHECK_VERSION = "ll-selfcheck/1";
export const MAX_ROWS = 1024;
export const MAX_ROUNDS = 100_000;
export const SS58 = /^[1-9A-HJ-NP-Za-km-z]{47,48}$/;
const HEX64 = /^[0-9a-f]{64}$/;
const ROUND_KEY = /^(0|[1-9]\d{0,8})$/; // canonical decimal: "073" would name another file than 73

type Obj = Record<string, unknown>;
export const isObj = (x: unknown): x is Obj => typeof x === "object" && x !== null && !Array.isArray(x);
const isInt = (x: unknown): x is number => typeof x === "number" && Number.isSafeInteger(x);
export const isNum = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
const isStr = (x: unknown, max: number): x is string => typeof x === "string" && x.length <= max;
const inRange = (x: unknown, lo: number, hi: number): x is number => isNum(x) && x >= lo && x <= hi;
export const intIn = (x: unknown, lo: number, hi: number): x is number => isInt(x) && x >= lo && x <= hi;
const strList = (x: unknown): x is string[] => Array.isArray(x) && x.every((s) => typeof s === "string");

function row(r: unknown): LeaderboardRow | null {
  if (!isObj(r)) return null;
  const { uid, hotkey, coldkey, cluster, cluster_size, winner_pool, skill, ema_syn, rounds } = r;
  const { median_latency_s, weight_u16, docs, valid_docs, reasons } = r;
  if (!intIn(uid, 0, 65535) || !isStr(hotkey, 48) || !SS58.test(hotkey)) return null;
  if (!isStr(coldkey, 48) || (coldkey !== "" && !SS58.test(coldkey))) return null;
  if (!(cluster === null || intIn(cluster, 1, MAX_ROWS))) return null;
  if (!(cluster_size === null || intIn(cluster_size, 1, MAX_ROWS))) return null;
  if (typeof winner_pool !== "boolean" || !inRange(skill, 0, 1) || !inRange(ema_syn, 0, 1)) return null;
  if (!intIn(rounds, 0, 10_000_000) || !(median_latency_s === null || inRange(median_latency_s, 0, 3600)))
    return null;
  if (!(weight_u16 === null || intIn(weight_u16, 0, 65535))) return null;
  if (!intIn(docs, 0, 10_000) || !intIn(valid_docs, 0, docs) || !isObj(reasons)) return null;
  const why = Object.entries(reasons);
  if (why.length > 32 || !why.every(([k, v]) => k.length <= 64 && intIn(v, 0, 10_000))) return null;
  return {
    uid, hotkey, coldkey, cluster, clusterSize: cluster_size, winnerPool: winner_pool, skill,
    emaSyn: ema_syn, rounds, medianLatencyS: median_latency_s, weightU16: weight_u16, docs,
    validDocs: valid_docs, reasons: (why as [string, number][]).sort(([a], [b]) => (a < b ? -1 : 1)),
  };
}

export function parseLeaderboard(x: unknown): Parsed<Leaderboard> {
  if (!isObj(x)) return { ok: false, reason: "leaderboard.json is not an object" };
  const { round, weights_status, rows } = x;
  const weights_round = x.weights_round ?? null; // old files lack the key
  if (!intIn(round, 0, 1e9)) return { ok: false, reason: "leaderboard.json has no valid round" };
  if (!isStr(weights_status, 64)) return { ok: false, reason: "leaderboard.json has no weights_status" };
  if (!(weights_round === null || intIn(weights_round, 0, 1e9)))
    return { ok: false, reason: "leaderboard.json weights_round is not a round" };
  if (!Array.isArray(rows) || rows.length > MAX_ROWS)
    return { ok: false, reason: "leaderboard.json rows are missing or too many" };
  const good = rows.map(row).filter((r): r is LeaderboardRow => r !== null);
  good.sort((a, b) => b.skill - a.skill || a.uid - b.uid); // as validator.logs.leaderboard_rows
  return { ok: true, data: { round, weightsStatus: weights_status, weightsRound: weights_round, rows: good, dropped: rows.length - good.length } };
}

export function parseRoundIndex(x: unknown): Parsed<RoundIndex> {
  if (!isObj(x)) return { ok: false, reason: "rounds/index.json is not an object" };
  const keys = Object.keys(x);
  if (keys.length > MAX_ROUNDS) return { ok: false, reason: "rounds/index.json is too large" };
  const entries: IndexEntry[] = [];
  for (const k of keys) {
    const v = x[k];
    if (!ROUND_KEY.test(k) || !isObj(v)) continue;
    if (!intIn(v.end_block, 0, 1e12) || !isStr(v.sha256, 64) || !HEX64.test(v.sha256)) continue;
    entries.push({ round: Number(k), endBlock: v.end_block, sha256: v.sha256 });
  }
  entries.sort((a, b) => a.round - b.round);
  return { ok: true, data: { entries, dropped: keys.length - entries.length } };
}

/** Accepts exactly what ledgerline.selfcheck._well_formed accepts (one difference JSON forces:
 * Python tells 1.0 from 1, JavaScript cannot, so an integer field written as 1.0 passes here). */
export function parseCheck(x: unknown): Parsed<Check> {
  const bad = (what: string): Parsed<Check> => ({ ok: false, reason: `check.json: ${what}` });
  if (!isObj(x) || x.version !== CHECK_VERSION) return bad("not an ll-selfcheck/1 result");
  const verdict = x.verdict ?? null;
  const exitCode = x.exit_code ?? null;
  const error = x.error ?? null;
  const { log_sha256, checked_at, duration_s, attempts, counts, tool } = x;
  if (typeof log_sha256 !== "string") return bad("log_sha256");
  if (verdict !== null && verdict !== "MATCH" && verdict !== "MISMATCH") return bad("verdict");
  if (exitCode !== null && !isInt(exitCode)) return bad("exit_code");
  if (typeof checked_at !== "string" || !isNum(duration_s) || !isInt(attempts)) return bad("times");
  if (error !== null && typeof error !== "string") return bad("error");
  if (!isObj(counts) || !isInt(counts.ok) || !isInt(counts.skip) || !isInt(counts.fail))
    return bad("counts");
  if (!isObj(tool) || typeof tool.ledgerline !== "string" || typeof tool.code_sha !== "string")
    return bad("tool");
  const { command, failed, skipped, output } = x;
  if (!strList(command) || !strList(failed) || !strList(skipped) || !strList(output)) return bad("lists");
  return {
    ok: true,
    data: {
      logSha256: log_sha256, verdict, exitCode, checkedAt: checked_at, durationS: duration_s,
      attempts, error, counts: { ok: counts.ok, skip: counts.skip, fail: counts.fail },
      tool: { ledgerline: tool.ledgerline, codeSha: tool.code_sha }, command, failed, skipped,
    },
  };
}

export function parseHealth(x: unknown): Parsed<Health> {
  if (!isObj(x) || x.ok !== true) return { ok: false, reason: "/health did not say ok" };
  const { trusted_miners, published_round, budget_left_today } = x;
  if (!intIn(trusted_miners, 0, 1000) || !intIn(budget_left_today, 0, 1_000_000))
    return { ok: false, reason: "/health fields are malformed" };
  if (!(published_round === null || intIn(published_round, 0, 1e9)))
    return { ok: false, reason: "/health published_round is malformed" };
  return {
    ok: true,
    data: { trustedMiners: trusted_miners, publishedRound: published_round, budgetLeftToday: budget_left_today },
  };
}
