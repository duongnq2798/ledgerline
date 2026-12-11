/** Cached reads of the VPS (spec §6; plan D5). Server-only.
 *
 * Each read is an `unstable_cache` entry keyed by its URL (and, for derived values, by the
 * round's index sha256), so every page shares one VPS request per path per minute. A failed
 * refresh throws inside the cache, so nothing is stored and the last good value keeps being
 * served (stale-while-revalidate); the value carries its own `fetchedAt`. Only when there has
 * never been a good value does a loader return `{ ok: false }`, which pages render as the honest
 * "VPS not reachable" state. */

import { createHash } from "node:crypto";
import { gunzipSync } from "node:zlib";
import { unstable_cache } from "next/cache";
import { gatewayUrl, vpsUrl } from "./config";
import { decodeJson, FetchError, fetchBytes, fetchJson } from "./fetch-json";
import { logName, stem } from "./judge";
import {
  type Check, type Health, type Leaderboard, parseCheck, parseHealth, parseLeaderboard,
  parseRoundIndex, type RoundIndex,
} from "./parse";
import { currentCheck, type LogDigest, type Stamp, verdictFor } from "./verdict";

export type Live<T> =
  | { ok: true; data: T; fetchedAt: string; url: string }
  | { ok: false; reason: string; url: string };

export const RECENT = 48; // the self-check covers the newest 48 published rounds (selfcheck.BACKLOG)
const MINUTE = 60;
const DAY = 86_400;
// VPS requests in flight from one render. serve-public (cli.PublicServer) is a ThreadingHTTPServer:
// a listen backlog of 5, at most 64 connections served at once.
const PARALLEL = 4;

type Fresh<T> = { data: T; fetchedAt: string };
const now = () => new Date().toISOString();

async function live<T>(url: string, read: () => Promise<Fresh<T>>): Promise<Live<T>> {
  try {
    return { ok: true, url, ...(await read()) };
  } catch (e) {
    return { ok: false, url, reason: e instanceof Error ? e.message : "failed" };
  }
}

function must<T>(p: { ok: true; data: T } | { ok: false; reason: string }): T {
  if (!p.ok) throw new FetchError(p.reason);
  return p.data;
}

async function required(url: string): Promise<unknown> {
  const body = await fetchJson(url);
  if (body === null) throw new FetchError("not found (404)");
  return body;
}

const leaderboard = unstable_cache(
  async (base: string): Promise<Fresh<Leaderboard>> => ({
    data: must(parseLeaderboard(await required(`${base}/leaderboard.json`))),
    fetchedAt: now(),
  }),
  ["ll-leaderboard-1"],
  { revalidate: MINUTE },
);

const roundIndex = unstable_cache(
  async (base: string): Promise<Fresh<RoundIndex>> => ({
    data: must(parseRoundIndex(await required(`${base}/rounds/index.json`))),
    fetchedAt: now(),
  }),
  ["ll-round-index-1"],
  { revalidate: MINUTE },
);

/** A missing or malformed check.json is null ("not checked yet"), as selfcheck.read_check does;
 * only a failed request throws. */
async function readCheck(base: string, i: number): Promise<Check | null> {
  const body = await fetchBytes(`${base}/rounds/${stem(i)}.check.json`);
  if (body === null) return null;
  try {
    const p = parseCheck(decodeJson(body));
    return p.ok ? p.data : null;
  } catch {
    return null;
  }
}

const checkFile = unstable_cache(readCheck, ["ll-check-1"], { revalidate: MINUTE });

/** The check files of the newest rounds as one cache entry, read PARALLEL at a time, shared by
 * the home page, /rounds and those rounds' own pages. One entry, so a refresh sends at most
 * PARALLEL requests at once, where one entry per round would refresh them all together, and
 * each file is read about once a minute however many pages show it. Older rounds' pages use
 * `checkFile`. */
const checkFiles = unstable_cache(
  async (base: string, rounds: number[]): Promise<(Check | null)[]> => {
    const out: (Check | null)[] = [];
    for (let k = 0; k < rounds.length; k += PARALLEL) {
      out.push(...(await Promise.all(rounds.slice(k, k + PARALLEL).map((i) => readCheck(base, i)))));
    }
    return out;
  },
  ["ll-checks-1"],
  { revalidate: MINUTE },
);

/** The two hashes of a round's published log, cached per (round, index sha256): a log with the
 * same index entry is the same file, so it is downloaded about once a day, not every minute. */
const logDigest = unstable_cache(
  async (base: string, i: number, _indexSha: string): Promise<LogDigest> => {
    const gz = await fetchBytes(`${base}/rounds/${logName(i)}`, { timeoutMs: 10_000, maxBytes: 8_000_000 });
    if (gz === null) throw new FetchError(`${logName(i)} not found`);
    const raw = gunzipSync(gz, { maxOutputLength: 64_000_000 });
    const sha = (b: Uint8Array) => createHash("sha256").update(b).digest("hex");
    return { gzSha256: sha(gz), rawSha256: sha(raw) };
  },
  ["ll-log-digest-1"],
  { revalidate: DAY },
);

const health = unstable_cache(
  async (gw: string): Promise<Fresh<Health>> => {
    const body = await fetchJson(`${gw}/health`, { timeoutMs: 3000, maxBytes: 64_000 });
    if (body === null) throw new FetchError("/health not found (404)");
    return { data: must(parseHealth(body)), fetchedAt: now() };
  },
  ["ll-health-1"],
  { revalidate: MINUTE },
);

export function getLeaderboard(): Promise<Live<Leaderboard>> {
  const base = vpsUrl();
  return live(`${base}/leaderboard.json`, () => leaderboard(base));
}

export function getRoundIndex(): Promise<Live<RoundIndex>> {
  const base = vpsUrl();
  return live(`${base}/rounds/index.json`, () => roundIndex(base));
}

export interface RoundStamp {
  round: number;
  stamp: Stamp;
  /** The check result, only when it is for the log's current bytes. */
  check: Check | null;
  /** Whether a check file exists for the round (it may still be for other log bytes, or have no
   * verdict). The VPS has a round page for every published round, checked or not. */
  checked: boolean;
}

/** The stamp for round i, given its check.json (null: none, undefined: could not be read). The
 * log's hashes are read only when there is a check. A request that fails with nothing cached is
 * shown as "not confirmed", never as a verdict. */
async function stampFor(index: RoundIndex, i: number, check: Check | null | undefined): Promise<RoundStamp> {
  const entry = index.entries.find((e) => e.round === i);
  if (!entry) return { round: i, stamp: verdictFor(index, i, null, null), check: null, checked: false };
  if (check === undefined) {
    const detail = "not confirmed: the round's check file could not be read";
    return { round: i, stamp: { word: "NOT CHECKED", detail }, check: null, checked: false };
  }
  let digest: LogDigest | null = null;
  if (check) {
    try {
      digest = await logDigest(vpsUrl(), i, entry.sha256);
    } catch {
      // verdictFor says "not confirmed: the round's log could not be read"
    }
  }
  const cur = currentCheck(index, i, check, digest);
  return { round: i, stamp: verdictFor(index, i, check, digest), check: cur.current ? cur.check : null, checked: check !== null };
}

export async function getStamp(index: RoundIndex, i: number): Promise<RoundStamp> {
  const recent = newest(index);
  let check: Check | null | undefined;
  try {
    if (!index.entries.some((e) => e.round === i)) check = null;
    else if (recent.includes(i)) check = (await checkFiles(vpsUrl(), recent))[recent.indexOf(i)] ?? null;
    else check = await checkFile(vpsUrl(), i);
  } catch {
    check = undefined;
  }
  return stampFor(index, i, check);
}

/** The newest RECENT published rounds, newest first: the key of the shared check-file entry. */
function newest(index: RoundIndex): number[] {
  return index.entries.slice(-RECENT).map((e) => e.round).reverse();
}

/** Stamps for the newest RECENT rounds, newest first. */
export async function getRecentStamps(index: RoundIndex): Promise<RoundStamp[]> {
  const rounds = newest(index);
  let checks: (Check | null | undefined)[];
  try {
    checks = await checkFiles(vpsUrl(), rounds);
  } catch {
    checks = rounds.map(() => undefined);
  }
  const out: RoundStamp[] = [];
  for (let k = 0; k < rounds.length; k += PARALLEL) {
    const batch = rounds.slice(k, k + PARALLEL);
    out.push(...(await Promise.all(batch.map((i, j) => stampFor(index, i, checks[k + j])))));
  }
  return out;
}

export type GatewayState =
  | { state: "not-open" }
  | { state: "open"; health: Health; fetchedAt: string; url: string }
  | { state: "unreachable"; reason: string; url: string };

export async function getGateway(): Promise<GatewayState> {
  const gw = gatewayUrl();
  if (gw === "") return { state: "not-open" };
  const r = await live(`${gw}/health`, () => health(gw));
  return r.ok
    ? { state: "open", health: r.data, fetchedAt: r.fetchedAt, url: gw }
    : { state: "unreachable", reason: r.reason, url: gw };
}
