/** Cached reads of the VPS (spec §6; plan D5). Server-only.
 *
 * Each read is an `unstable_cache` entry keyed by its URL (and, for derived values, by the
 * round's index sha256), so every page shares one VPS request per path per minute. A failed
 * refresh throws inside the cache, so nothing is stored and the last good value keeps being
 * served (stale-while-revalidate); the value carries its own `fetchedAt`. Only when there has
 * never been a good value does a loader return `{ ok: false }`, which pages render as the honest
 * "VPS not reachable" state. The gateway's /health is the exception: it is a liveness claim, so
 * its latest read counts, failed or not, and an old one is not shown as live (`getGateway`). */

import { createHash } from "node:crypto";
import { gunzipSync } from "node:zlib";
import { unstable_cache } from "next/cache";
import { gatewayUrl, vpsUrl } from "./config";
import { roles } from "./content";
import { buildDesk, type Desk, DESK_ROUNDS, type History, pastOf, type RoundFacts, roundFacts } from "./desk";
import { decodeJson, FetchError, fetchBytes, fetchJson } from "./fetch-json";
import { logName, stem } from "./judge";
import {
  type Check, type Health, type Leaderboard, parseCheck, parseHealth, parseLeaderboard,
  parseRoundIndex, type RoundIndex,
} from "./parse";
import { BACKLOG, currentCheck, type LogDigest, type Stamp, verdictFor } from "./verdict";

export type Live<T> =
  | { ok: true; data: T; fetchedAt: string; url: string }
  | { ok: false; reason: string; url: string };

export const RECENT = BACKLOG; // the self-check covers the newest 48 published rounds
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

const checkFile = unstable_cache(
  async (base: string, i: number): Promise<Fresh<Check | null>> => ({ data: await readCheck(base, i), fetchedAt: now() }),
  ["ll-check-2"],
  { revalidate: MINUTE },
);

const CHECKS_MS = 20_000;
const isFailed = (x: Check | null | { failed: string }): x is { failed: string } => x !== null && "failed" in x && typeof x.failed === "string";

/** The check files of the newest rounds as one cache entry, read PARALLEL at a time, shared by
 * the home page, /rounds and those rounds' own pages. One entry, so a refresh sends at most
 * PARALLEL requests at once, where one entry per round would refresh them all together, and
 * each file is read about once a minute however many pages show it. Older rounds' pages use
 * `checkFile`. A file that does not answer, twice, costs its own round's verdict and no other;
 * when none answers the read throws, and Next keeps the last good one. */
const checkFiles = unstable_cache(
  async (base: string, rounds: number[]): Promise<Fresh<(Check | null | { failed: string })[]>> => {
    // On a slow line the files not reached in CHECKS_MS stay unread until the next request.
    const until = Date.now() + CHECKS_MS;
    const read = async (i: number) =>
      Date.now() > until ? { failed: "not read yet" } : readCheck(base, i).catch((e: unknown) => ({ failed: failure(e) }));
    const out: (Check | null | { failed: string })[] = [];
    for (let k = 0; k < rounds.length; k += PARALLEL) {
      out.push(...(await Promise.all(rounds.slice(k, k + PARALLEL).map(read))));
      if (k === 0 && out.every(isFailed)) throw new FetchError(out[0]!.failed); // the newest files: the server is down
    }
    const again = rounds.flatMap((_, k) => (isFailed(out[k]!) ? [k] : []));
    for (let k = 0; k < Math.min(again.length, 4 * PARALLEL); k += PARALLEL) {
      const batch = again.slice(k, k + PARALLEL);
      (await Promise.all(batch.map((j) => read(rounds[j]!)))).forEach((r, j) => (out[batch[j]!] = r));
    }
    return { data: out, fetchedAt: now() };
  },
  ["ll-checks-3"],
  { revalidate: MINUTE },
);

// A cold cache needs a day of logs at once. From a slow server that could outlast the function, or
// the build's minute, that asks for them: so one run of downloads stops after BURST_MS and what is
// left is read by the next request. Each log is cached on its own, so no download is repeated.
const BURST_MS = 25_000;
const BURST_GAP_MS = 3_000;
const burst = { start: 0, last: 0 };

/** The two hashes of a round's published log and the facts the live desk draws from it, cached per
 * (round, index sha256): a log with the same index entry is the same file, so it is downloaded
 * about once a day, not every minute, and the desk costs no request the stamps did not make.
 * `facts` is null for a log of a shape this site does not know; its hashes still count. */
const logRead = unstable_cache(
  async (base: string, i: number, _indexSha: string): Promise<LogDigest & { facts: RoundFacts | null }> => {
    // Only a log that is not cached yet gets here.
    const t = Date.now();
    if (t - burst.last > BURST_GAP_MS) burst.start = t;
    if (t - burst.start > BURST_MS) throw new FetchError("the older logs are still being read");
    burst.last = t;
    const gz = await fetchBytes(`${base}/rounds/${logName(i)}`, { timeoutMs: 10_000, maxBytes: 8_000_000 }).finally(() => (burst.last = Date.now()));
    if (gz === null) throw new FetchError(`${logName(i)} not found`);
    const raw = gunzipSync(gz, { maxOutputLength: 64_000_000 });
    const sha = (b: Uint8Array) => createHash("sha256").update(b).digest("hex");
    return { gzSha256: sha(gz), rawSha256: sha(raw), facts: factsOf(raw, i) };
  },
  ["ll-log-read-2"],
  { revalidate: DAY },
);

function factsOf(raw: Uint8Array, i: number): RoundFacts | null {
  try {
    const f = roundFacts(decodeJson(raw));
    return f?.round === i ? f : null;
  } catch {
    return null;
  }
}

/** What one /health read found. `answered`: the gateway answered, but not with a health report
 * (a status other than 200, or a body that is not one); `silent`: no answer. */
type HealthRead =
  | { kind: "ok"; health: Health; at: string }
  | { kind: "answered" | "silent"; reason: string; at: string };

async function readHealth(gw: string): Promise<HealthRead> {
  const at = now();
  let body: Uint8Array | null;
  try {
    body = await fetchBytes(`${gw}/health`, { timeoutMs: 3000, maxBytes: 64_000 });
  } catch (e) {
    if (e instanceof FetchError && e.status !== undefined)
      return { kind: "answered", reason: e.status === 200 ? `answered, but ${e.message}` : `answered HTTP ${e.status}`, at };
    return { kind: "silent", reason: failure(e), at };
  }
  if (body === null) return { kind: "answered", reason: "answered HTTP 404 (not found)", at };
  let p: ReturnType<typeof parseHealth>;
  try {
    p = parseHealth(decodeJson(body));
  } catch (e) {
    return { kind: "answered", reason: `answered, but ${failure(e)}`, at };
  }
  return p.ok ? { kind: "ok", health: p.data, at } : { kind: "answered", reason: `answered, but ${p.reason}`, at };
}

/** /health is a liveness claim, not published data: a failed read is stored like a good one and
 * never throws, so it replaces the last good answer instead of hiding behind it. */
const health = unstable_cache(readHealth, ["ll-health-2"], { revalidate: MINUTE });

/** A /health answer older than this is not shown as the gateway's state (2 x revalidate, plus a
 * margin): a page served from the cache must not keep saying "open" after the gateway stopped. */
export const HEALTH_MAX_AGE_MS = 3 * 60_000;

export function getLeaderboard(): Promise<Live<Leaderboard>> {
  const base = vpsUrl();
  return live(`${base}/leaderboard.json`, () => leaderboard(base));
}

export function getRoundIndex(): Promise<Live<RoundIndex>> {
  const base = vpsUrl();
  return live(`${base}/rounds/index.json`, () => roundIndex(base));
}

/** Why a stamp says what it says. Pages count and word by this, never by the detail text.
 * - "verdict": the round's check is for the log's current bytes and carries MATCH or MISMATCH.
 * - "none": the check files were read and there is no usable result for this round (no check
 *   file, one for other log bytes, or one without a verdict yet).
 * - "unconfirmed": something needed to decide could not be read (the check file, or the log to
 *   compare its hash): an outage, shown as such and never as "not checked". */
export type StampBasis = "verdict" | "none" | "unconfirmed";

export interface RoundStamp {
  round: number;
  stamp: Stamp;
  basis: StampBasis;
  /** The check result, only when it is for the log's current bytes. */
  check: Check | null;
  /** Whether a check file exists for the round (it may still be for other log bytes, or have no
   * verdict). The VPS has a round page for every published round, checked or not. */
  checked: boolean;
  /** When the check file(s) were read, null when they could not be. */
  fetchedAt: string | null;
}

/** What was read of round i's check file: null check = none, `failed` = the read itself failed. */
type CheckRead = { check: Check | null; fetchedAt: string } | { failed: string };

const failure = (e: unknown) => (e instanceof Error ? e.message : "failed");

/** The stamp for round i, given what was read of its check.json. The log's hashes are read only
 * when there is a check. A request that fails with nothing cached is shown as "not confirmed",
 * never as a verdict, and its basis is "unconfirmed". */
async function stampFor(index: RoundIndex, i: number, read: CheckRead): Promise<RoundStamp> {
  const entry = index.entries.find((e) => e.round === i);
  if (!entry) return { round: i, stamp: verdictFor(index, i, null, null), basis: "none", check: null, checked: false, fetchedAt: null };
  if ("failed" in read) {
    const detail = `The round's check file could not be read (${read.failed})`;
    return { round: i, stamp: { word: "NOT CHECKED", detail }, basis: "unconfirmed", check: null, checked: false, fetchedAt: null };
  }
  const { check, fetchedAt } = read;
  let digest: LogDigest | null = null;
  if (check) {
    try {
      digest = await logRead(vpsUrl(), i, entry.sha256);
    } catch {
      // verdictFor says "The round's log could not be read to compare its hash"
    }
  }
  const cur = currentCheck(index, i, check, digest);
  const stamp = verdictFor(index, i, check, digest);
  const basis: StampBasis = !cur.current ? cur.kind : stamp.word === "NOT CHECKED" ? "none" : "verdict";
  return { round: i, stamp, basis, check: cur.current ? cur.check : null, checked: check !== null, fetchedAt };
}

export async function getStamp(index: RoundIndex, i: number): Promise<RoundStamp> {
  const recent = newest(index);
  let read: CheckRead;
  try {
    if (!index.entries.some((e) => e.round === i)) read = { check: null, fetchedAt: now() };
    else if (recent.includes(i)) {
      const r = await checkFiles(vpsUrl(), recent);
      const x = r.data[recent.indexOf(i)] ?? null;
      read = isFailed(x) ? x : { check: x, fetchedAt: r.fetchedAt };
    } else {
      const r = await checkFile(vpsUrl(), i);
      read = { check: r.data, fetchedAt: r.fetchedAt };
    }
  } catch (e) {
    read = { failed: failure(e) };
  }
  return stampFor(index, i, read);
}

/** The newest RECENT published rounds, newest first: the key of the shared check-file entry. */
function newest(index: RoundIndex): number[] {
  return index.entries.slice(-RECENT).map((e) => e.round).reverse();
}

/** Stamps for the newest RECENT rounds, newest first. */
export async function getRecentStamps(index: RoundIndex): Promise<RoundStamp[]> {
  const rounds = newest(index);
  let reads: CheckRead[];
  try {
    const r = await checkFiles(vpsUrl(), rounds);
    reads = rounds.map((_, k) => {
      const x = r.data[k] ?? null;
      return isFailed(x) ? x : { check: x, fetchedAt: r.fetchedAt };
    });
  } catch (e) {
    reads = rounds.map(() => ({ failed: failure(e) }));
  }
  const out: RoundStamp[] = [];
  for (let k = 0; k < rounds.length; k += PARALLEL) {
    const batch = rounds.slice(k, k + PARALLEL);
    out.push(...(await Promise.all(batch.map((i, j) => stampFor(index, i, reads[k + j]!)))));
  }
  return out;
}

type Entry = RoundIndex["entries"][number];

/** The facts of these rounds, PARALLEL logs at a time and the newest first, so what a slow server
 * costs is the oldest rounds; in the order given, null for a log that cannot be read, is not
 * the one the index names, or has a shape this site does not know. */
async function factsFor(entries: readonly Entry[]): Promise<(RoundFacts | null)[]> {
  const out: (RoundFacts | null)[] = [];
  const order = [...entries].reverse();
  for (let k = 0; k < order.length; k += PARALLEL) {
    const batch = order.slice(k, k + PARALLEL).map(async (e) => {
      try {
        const read = await logRead(vpsUrl(), e.round, e.sha256);
        return read.rawSha256 === e.sha256 ? read.facts : null;
      } catch {
        return null;
      }
    });
    out.push(...(await Promise.all(batch)));
  }
  return out.reverse();
}

/** One published round's facts for its own page, or null (see factsFor). The log is the one its stamp
 * reads, from the same cache entry, so the page costs one log. */
export async function getRoundFacts(entry: Entry): Promise<RoundFacts | null> {
  return (await factsFor([entry]))[0] ?? null;
}

/** One block of older rounds, kept for good once built. A cached function cannot read other cached
 * entries, so the logs are read outside it and handed over: a miss without them throws, and a
 * throw is not cached. */
const block = (entries: readonly Entry[], built: History | null) =>
  unstable_cache(
    async () => {
      if (!built) throw new Error("not built yet");
      return built;
    },
    ["ll-past-1", vpsUrl(), String(entries[0]!.round), entries.at(-1)!.sha256],
    { revalidate: false },
  )();

/** The rounds after the committed record (`since`) that have left the live window, in blocks of
 * DESK_ROUNDS. A block is built when its first round leaves the window, while its logs are still
 * cached for the live rounds, so it costs the VPS nothing. At most one is built per request. */
async function pastBlocks(entries: readonly Entry[], since: number): Promise<History[]> {
  const live = entries.at(-DESK_ROUNDS)?.round ?? 0;
  const out: History[] = [];
  let build = 1;
  for (let from = since + 1; from < live; from += DESK_ROUNDS) {
    const part = entries.filter((e) => e.round >= from && e.round < from + DESK_ROUNDS);
    if (part.length !== DESK_ROUNDS) continue; // a round is missing from the index
    try {
      out.push(await block(part, null));
    } catch {
      if (build-- <= 0) continue;
      const facts = await factsFor(part);
      const built = facts.every((f) => f !== null) ? pastOf(facts, roles) : null;
      if (built) out.push(await block(part, built));
    }
  }
  return out;
}

/** The live desk (lib/desk.ts): the newest DESK_ROUNDS published logs with their stamps, and the
 * rounds between them and `since`, the last round of the committed record. A log that cannot be
 * read is left out; the desk is null when there is nothing to draw. */
export async function getDesk(index: Live<RoundIndex>, stamps: readonly RoundStamp[], since: number): Promise<Desk | null> {
  if (!index.ok) return null;
  const { entries } = index.data;
  const facts = (await factsFor(entries.slice(-DESK_ROUNDS))).filter((f) => f !== null);
  if (facts.length === 0) return null;
  const past = await pastBlocks(entries, since);
  const words = new Map(stamps.map((x) => [x.round, x.basis === "unconfirmed" ? ("NOT CONFIRMED" as const) : x.stamp.word]));
  return buildDesk({ index: index.data, fetchedAt: index.fetchedAt, facts, words, roles, past });
}

/** The gateway's state (spec §6), from its /health:
 * - "not-open": no gateway URL is set (D15), and nothing is requested;
 * - "open": a health report read within HEALTH_MAX_AGE_MS;
 * - "failing": the gateway answered, but not with a health report (e.g. HTTP 404);
 * - "unreachable": no answer, or no answer read within HEALTH_MAX_AGE_MS (`stale`).
 * Only "open" links the upload page. `fetchedAt` is when the reported read was made. */
export type GatewayState =
  | { state: "not-open" }
  | { state: "open"; health: Health; fetchedAt: string; url: string }
  | { state: "failing"; reason: string; fetchedAt: string; url: string }
  | { state: "unreachable"; reason: string; fetchedAt: string; stale: boolean; url: string };

export async function getGateway(): Promise<GatewayState> {
  const gw = gatewayUrl();
  if (gw === "") return { state: "not-open" };
  let r: HealthRead;
  try {
    r = await health(gw);
  } catch (e) {
    r = { kind: "silent", reason: failure(e), at: now() }; // readHealth never throws; the cache might
  }
  const age = Date.now() - new Date(r.at).getTime();
  if (!(age <= HEALTH_MAX_AGE_MS))
    return { state: "unreachable", reason: `no answer read in the last ${HEALTH_MAX_AGE_MS / 60_000} minutes`, fetchedAt: r.at, stale: true, url: gw };
  if (r.kind === "ok") return { state: "open", health: r.health, fetchedAt: r.at, url: gw };
  if (r.kind === "answered") return { state: "failing", reason: r.reason, fetchedAt: r.at, url: gw };
  return { state: "unreachable", reason: r.reason, fetchedAt: r.at, stale: false, url: gw };
}
