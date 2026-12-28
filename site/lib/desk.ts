/** The home page's live desk: what it keeps of each public round log, the validator's schedule and
 * the replay of a round. Pure, so every figure is tested against a real log. Nothing here is
 * simulated: a value a log does not hold is left out. */

import { HEX64, intIn, isNum, isObj, isStr, type RoundIndex, SS58 } from "./parse";
import type { StampWord } from "./verdict";

export const DESK_ROUNDS = 48; // a day of rounds, the same 48 the self-check covers
const MAX_MINERS = 256;
const MAX_DOCS = 64;

/** One miner in one round. Scores are x1000, latencies in hundredths of a second, skill and share
 * x10000, all as integers so 48 rounds stay small. */
export interface MinerFacts {
  uid: number;
  hotkey: string;
  skill: number;
  share: number;
  cluster: number;
  scores: number[];
  lat: number[];
  /** A short code per document that was not a valid answer, "" when it was. */
  why: string[];
}

export interface RoundParams {
  drandRound: number;
  randomness: string;
  seed: string;
  chainValue: string;
  prevLogHash: string;
  commitBlock: number | null;
  commitId: string;
  list: [label: string, value: string][];
}

export interface RoundFacts {
  round: number;
  endBlock: number;
  formula: string;
  base: number;
  docs: [schema: string, tier: string][];
  miners: MinerFacts[];
  anchor: Anchor;
  params: RoundParams;
}

/** The committed schedule: round i is seeded by drand pulse `start + i * delta`. */
export interface Anchor {
  start: number;
  delta: number;
}

const mean = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0);
const int = (x: number, k: number) => Math.round(x * k);

/** "http_504" -> "504", "schema: line_items/23 ..." -> "schema". A reason can quote what a miner
 * sent, so only its leading code is ever kept. */
export function shortReason(reason: string): string {
  const code = /^[a-z0-9_]{1,24}/i.exec(reason)?.[0] ?? "error";
  return code.replace(/^http_(?=\d)/, "");
}

/** The parts of a public round log the desk draws, or null when the log is not the shape we know. */
export function roundFacts(log: unknown): RoundFacts | null {
  if (!isObj(log)) return null;
  const { round, end_block, formula, docs, miners, baseline, skills, payout, clusters, anchor } = log;
  if (!intIn(round, 0, 1e9) || !intIn(end_block, 0, 1e12) || !isStr(formula, 64)) return null;
  if (!Array.isArray(docs) || docs.length === 0 || docs.length > MAX_DOCS) return null;
  if (!Array.isArray(miners) || miners.length > MAX_MINERS || !Array.isArray(baseline)) return null;
  if (!isObj(anchor) || !intIn(anchor.r_start, 0, 1e12) || !intIn(anchor.delta, 1, 1e9)) return null;
  const kinds: [string, string][] = [];
  const ids: string[] = [];
  for (const d of docs) {
    if (!isObj(d) || !isStr(d.doc_id, 128) || !isStr(d.schema_id, 64) || !isStr(d.tier, 32)) return null;
    ids.push(d.doc_id);
    kinds.push([d.schema_id, d.tier]);
  }
  const shareOf = isObj(payout) && isObj(payout.weights) ? payout.weights : {};
  const skillOf = isObj(skills) ? skills : {};
  const groups = isObj(clusters) && Array.isArray(clusters.clusters) ? clusters.clusters : [];
  const out: MinerFacts[] = [];
  for (const m of miners) {
    if (!isObj(m) || !intIn(m.uid, 0, 65535) || !isStr(m.hotkey, 48) || !SS58.test(m.hotkey) || !Array.isArray(m.results)) return null;
    const by = new Map<string, Record<string, unknown>>();
    for (const r of m.results) if (isObj(r) && isStr(r.doc_id, 128)) by.set(r.doc_id, r);
    const scores: number[] = [];
    const lat: number[] = [];
    const why: string[] = [];
    for (const id of ids) {
      const r = by.get(id);
      if (!r || !isNum(r.score) || !isNum(r.latency_s) || !isStr(r.reason, 100_000)) return null;
      scores.push(int(r.score, 1000));
      lat.push(int(r.latency_s, 100));
      why.push(r.reason === "" ? "" : shortReason(r.reason));
    }
    const hk = m.hotkey;
    const sk = skillOf[hk];
    const sh = shareOf[hk];
    out.push({
      uid: m.uid,
      hotkey: hk,
      skill: isNum(sk) ? int(sk, 10_000) : 0,
      share: isNum(sh) ? int(sh, 10_000) : 0,
      cluster: groups.findIndex((g) => Array.isArray(g) && g.includes(hk)),
      scores,
      lat,
      why,
    });
  }
  const base = mean(baseline.map((b) => (isObj(b) && isNum(b.score) ? b.score : 0)));
  return {
    round,
    endBlock: end_block,
    formula,
    base: int(base, 1000),
    docs: kinds,
    miners: out,
    anchor: { start: anchor.r_start, delta: anchor.delta },
    params: params(log),
  };
}

function params(log: Record<string, unknown>): RoundParams {
  const hex = (x: unknown) => (isStr(x, 64) && HEX64.test(x) ? x : "");
  const commit = isObj(log.commit) ? log.commit : {};
  const mech = isObj(log.mechanism) ? log.mechanism : {};
  const hyper = isObj(log.hyper) ? log.hyper : {};
  const query = isObj(log.query) ? log.query : {};
  const gen = isObj(log.generator) ? log.generator : {};
  const list: [string, string][] = [];
  const add = (label: string, x: unknown, show: (n: number) => string) => {
    if (isNum(x)) list.push([label, show(x)]);
  };
  add("Winner pool", mech.winner_share, (n) => `${Math.round(n * 100)}%`);
  add("Skill power", mech.power, (n) => `skill^${n}`);
  add("Cluster window", mech.window, (n) => `${n} rounds`);
  add("Copy threshold", mech.llr_tau, (n) => `LLR ≥ ${n.toFixed(2)}`);
  add("Identity rule", mech.identity_share, (n) => `≥ ${Math.round(n * 100)}% same`);
  add("Answer deadline", query.timeout_s, (n) => `${n} s`);
  add("Calls in parallel", query.per_miner, (n) => `${n} per miner`);
  add("Tempo", hyper.tempo, (n) => `${n} blocks`);
  if (isStr(gen.chromium, 40) && /^[\d.]+$/.test(gen.chromium)) list.push(["Renderer", `Chromium ${gen.chromium.split(".")[0]}`]);
  if (isStr(gen.code_sha, 40) && /^[0-9a-f]{40}$/.test(gen.code_sha)) list.push(["Validator code", gen.code_sha.slice(0, 7)]);
  return {
    drandRound: intIn(log.drand_round, 0, 1e12) ? log.drand_round : 0,
    randomness: hex(log.drand_randomness),
    seed: hex(log.seed),
    chainValue: hex(log.chain_value),
    prevLogHash: hex(log.prev_log_hash),
    commitBlock: intIn(commit.block, 0, 1e12) ? commit.block : null,
    commitId: isStr(commit.extrinsic_id, 32) && /^\d+-\d+$/.test(commit.extrinsic_id) ? commit.extrinsic_id : "",
    list,
  };
}

/* ---------- who a row is ---------- */

export type Kind = "honest" | "copy" | "floor" | "outside";

export interface Who {
  uid: number;
  hotkey: string;
  name: string;
  kind: Kind;
}

/** A committed role, said plainly. A hotkey that is not in roles.json is not ours. */
export function whoIs(uid: number, hotkey: string, roles: Readonly<Record<string, string>>): Who {
  const role = Object.hasOwn(roles, hotkey) ? roles[hotkey]! : null;
  if (role === null) return { uid, hotkey, name: "outside miner", kind: "outside" };
  if (role.startsWith("floor: ")) return { uid, hotkey, name: role.slice(7), kind: "floor" };
  if (role.endsWith("copy")) return { uid, hotkey, name: role, kind: "copy" };
  return { uid, hotkey, name: role.replace(/^honest /, ""), kind: "honest" };
}

/* ---------- the payload ---------- */

/** [index into `who`, skill x10000, share x10000, cluster, scores x1000, latency x100, codes or 0] */
export type DeskMiner = [number, number, number, number, number[], number[], string[] | 0];

export interface DeskRound {
  r: number;
  f: string;
  b: number;
  d: [string, string][];
  m: DeskMiner[];
}

export interface Desk {
  fetchedAt: string;
  first: number;
  newest: number;
  published: number;
  anchor: Anchor;
  who: Who[];
  /** Oldest first. */
  rounds: DeskRound[];
  /** The newest rounds' links: [round, index sha256, verdict], oldest first. */
  chain: [number, string, StampWord | "NOT CONFIRMED"][];
  match: { ok: number; bad: number; of: number };
  params: RoundParams;
}

export function buildDesk(input: {
  index: RoundIndex;
  fetchedAt: string;
  facts: readonly RoundFacts[]; // oldest first
  words: ReadonlyMap<number, StampWord | "NOT CONFIRMED">;
  roles: Readonly<Record<string, string>>;
}): Desk | null {
  const { index, facts, words, roles } = input;
  const last = facts.at(-1);
  if (!last || index.entries.length === 0) return null;
  const who: Who[] = [];
  const at = new Map<string, number>();
  const rounds = facts.map((f): DeskRound => ({
    r: f.round,
    f: f.formula,
    b: f.base,
    d: f.docs,
    m: f.miners.map((m): DeskMiner => {
      const id = `${m.uid}:${m.hotkey}`;
      if (!at.has(id)) at.set(id, who.push(whoIs(m.uid, m.hotkey, roles)) - 1);
      return [at.get(id)!, m.skill, m.share, m.cluster, m.scores, m.lat, m.why.some((w) => w !== "") ? m.why : 0];
    }),
  }));
  const said = [...words.values()];
  return {
    fetchedAt: input.fetchedAt,
    first: index.entries[0]!.round,
    newest: last.round,
    published: index.entries.length,
    anchor: last.anchor,
    who,
    rounds,
    chain: index.entries
      .filter((e) => e.round <= last.round)
      .slice(-5)
      .map((e) => [e.round, e.sha256, words.get(e.round) ?? "NOT CHECKED"]),
    match: { ok: said.filter((w) => w === "MATCH").length, bad: said.filter((w) => w === "MISMATCH").length, of: said.length },
    params: last.params,
  };
}

/* ---------- the clock ---------- */

// drand's quicknet beacon: its first pulse and its period, both fixed for good. Checked against
// the logs: round 898's pulse gives 2026-12-28 12:14:48 UTC, the validator's own start time.
const DRAND_GENESIS_S = 1_692_803_367;
const DRAND_PERIOD_S = 3;
/** Rounds after which a log is public: two tempos (720 blocks, 144 min) of 30-minute rounds. */
const OPENS_AFTER = 5;
/** More rounds than this between the clock and the newest public log means the feed is late. */
const LATE_AFTER = OPENS_AFTER + 2;

export const pulseAt = (ms: number) => Math.floor((ms / 1000 - DRAND_GENESIS_S) / DRAND_PERIOD_S) + 1;
export const pulseTime = (n: number) => (DRAND_GENESIS_S + (n - 1) * DRAND_PERIOD_S) * 1000;
export const roundTime = (a: Anchor, r: number) => pulseTime(a.start + r * a.delta);
/** The round the committed schedule is in at `ms`. */
export const roundAt = (a: Anchor, ms: number) => Math.floor((pulseAt(ms) - a.start) / a.delta);
/** About when round r's log opens: once two tempos have passed and the next round has run. */
export const opensAt = (a: Anchor, r: number) => roundTime(a, r + OPENS_AFTER) + 2 * 60_000;

export interface Clock {
  current: number;
  next: number;
  nextPulse: number;
  nextAt: number;
  pulse: number;
  /** Scheduled rounds whose log is not public yet, oldest first. */
  sealed: number[];
  late: number;
}

export function clockAt(a: Anchor, newest: number, ms: number): Clock {
  const current = roundAt(a, ms);
  const behind = Math.max(0, current - newest);
  return {
    current,
    next: current + 1,
    nextPulse: a.start + (current + 1) * a.delta,
    nextAt: roundTime(a, current + 1),
    pulse: pulseAt(ms),
    sealed: Array.from({ length: Math.min(behind, LATE_AFTER) }, (_, k) => current - Math.min(behind, LATE_AFTER) + 1 + k),
    late: behind > LATE_AFTER ? behind : 0,
  };
}

/** "04:09", or "1:12:30" past an hour. */
export function countdown(ms: number): string {
  const s = Math.max(0, Math.ceil(ms / 1000));
  const two = (n: number) => String(n).padStart(2, "0");
  const h = Math.floor(s / 3600);
  return `${h ? `${h}:` : ""}${two(Math.floor(s / 60) % 60)}:${two(s % 60)}`;
}

/* ---------- the replay ---------- */

export interface Answer {
  row: number; // place in the round's miners
  doc: number;
  start: number; // seconds after the round's first request
  end: number;
}

/** When each answer came back, rebuilt from the log's latencies: the validator starts every miner
 * at once and keeps `lanes` requests open to each, in document order (validator/query.py). */
export function replay(round: DeskRound, lanes: number): { answers: Answer[]; length: number } {
  const answers: Answer[] = [];
  round.m.forEach((m, row) => {
    const free = Array.from({ length: Math.max(1, lanes) }, () => 0);
    m[5].forEach((hundredths, doc) => {
      const lane = free.indexOf(Math.min(...free));
      const start = free[lane]!;
      const end = start + hundredths / 100;
      free[lane] = end;
      answers.push({ row, doc, start, end });
    });
  });
  answers.sort((a, b) => a.end - b.end || a.row - b.row || a.doc - b.doc);
  return { answers, length: answers.at(-1)?.end ?? 0 };
}

/* ---------- the long chart ---------- */

export type Metric = "score" | "skill" | "share";

/** content/history.json (scripts/site_history.py): every published round up to `to`. */
export interface History {
  from: number;
  to: number;
  answers: number;
  formulas: [number, string][];
  base: (number | null)[];
  miners: { uid: number; hotkey: string; role: string | null; score: (number | null)[]; skill: (number | null)[]; share: (number | null)[] }[];
}

export interface Series {
  who: Who;
  values: (number | null)[]; // one per round from `from`, in [0, 1]
}

export interface LongChart {
  from: number;
  to: number;
  formulas: [number, string][];
  base: (number | null)[];
  series: Series[];
}

/** Everyone the desk draws, once each: the miners in the record first, then the live rounds'. */
export function everyone(desk: Desk, history: History): Who[] {
  const known = new Map(desk.who.map((w) => [w.hotkey, w]));
  const all = history.miners.map((m) => known.get(m.hotkey) ?? whoIs(m.uid, m.hotkey, m.role === null ? {} : { [m.hotkey]: m.role }));
  const seen = new Set(all.map((w) => w.hotkey));
  return [...all, ...[...known.values()].filter((w) => !seen.has(w.hotkey))];
}

/** The member that stands for its cluster: an honest one if there is one, else the lowest uid. */
export function standsFor(members: readonly Who[]): Who {
  const rank = (w: Who) => (w.kind === "honest" ? 0 : w.kind === "outside" ? 1 : 2);
  return [...members].sort((a, b) => rank(a) - rank(b) || a.uid - b.uid)[0]!;
}

/** Every round the desk can draw: the committed history, then the live rounds after it. Rounds that
 * are in neither stay null, so a gap is drawn as a gap. */
export function longChart(desk: Desk, history: History | null, metric: Metric): LongChart {
  const from = Math.min(history?.from ?? Infinity, desk.rounds[0]!.r);
  const to = desk.newest;
  const size = to - from + 1;
  const blank = () => Array.from({ length: size }, (): number | null => null);
  const base = blank();
  const rows = new Map<string, Series>();
  const row = (who: Who) => {
    let s = rows.get(who.hotkey);
    if (!s) rows.set(who.hotkey, (s = { who, values: blank() }));
    return s.values;
  };
  const known = new Map(desk.who.map((w) => [w.hotkey, w]));
  if (history) {
    const k = metric === "score" ? 1000 : 10_000;
    for (const m of history.miners) {
      const who = known.get(m.hotkey) ?? whoIs(m.uid, m.hotkey, m.role === null ? {} : { [m.hotkey]: m.role });
      const v = row(who);
      m[metric].forEach((x, i) => {
        if (x !== null && history.from + i <= to) v[history.from + i - from] = x / k;
      });
    }
    history.base.forEach((x, i) => {
      if (x !== null && history.from + i <= to) base[history.from + i - from] = x / 1000;
    });
  }
  const formulas = [...(history?.formulas ?? [])];
  for (const r of desk.rounds) {
    const i = r.r - from;
    base[i] = r.b / 1000;
    if (formulas.at(-1)?.[1] !== r.f && r.r > (formulas.at(-1)?.[0] ?? -1)) formulas.push([r.r, r.f]);
    const groups = new Map<number, DeskMiner[]>();
    for (const m of r.m) {
      const g = m[3] < 0 ? -1 - m[0] : m[3];
      groups.set(g, [...(groups.get(g) ?? []), m]);
    }
    for (const members of groups.values()) {
      const lead = standsFor(members.map((m) => desk.who[m[0]]!));
      if (metric === "share") {
        if (lead.kind !== "floor") row(lead)[i] = members.reduce((a, m) => a + m[2], 0) / 10_000;
        continue;
      }
      for (const m of members) {
        const who = desk.who[m[0]]!;
        if (who.kind !== "honest" && who.kind !== "outside") continue;
        row(who)[i] = metric === "skill" ? m[1] / 10_000 : mean(m[4]) / 1000;
      }
    }
  }
  return { from, to, formulas, base, series: [...rows.values()].sort((a, b) => a.who.uid - b.who.uid) };
}

/** A centred mean over `k` rounds, skipping rounds without a value; a hole stays a hole. */
export function smooth(values: readonly (number | null)[], k: number): (number | null)[] {
  if (k <= 1) return [...values];
  const half = Math.floor(k / 2);
  return values.map((v, i) => {
    if (v === null) return null;
    const near = values.slice(Math.max(0, i - half), i + half + 1).filter((x): x is number => x !== null);
    return mean(near);
  });
}

/** Mean score by document type and condition over the desk's rounds, for miners with skill. */
export function byCondition(desk: Desk): { schemas: string[]; tiers: string[]; cell: (s: string, t: string) => { mean: number; n: number } | null } {
  const sums = new Map<string, [number, number]>();
  for (const r of desk.rounds) {
    for (const m of r.m) {
      const kind = desk.who[m[0]]!.kind;
      if (m[1] === 0 || kind === "copy" || kind === "floor") continue;
      m[4].forEach((x, d) => {
        const key = r.d[d]!.join("|");
        const s = sums.get(key) ?? [0, 0];
        sums.set(key, [s[0] + x / 1000, s[1] + 1]);
      });
    }
  }
  const keys = [...sums.keys()].map((k) => k.split("|") as [string, string]);
  const order = ["clean", "scan", "camera", "hard"];
  const rank = (t: string) => (order.includes(t) ? order.indexOf(t) : order.length);
  return {
    schemas: [...new Set(keys.map((k) => k[0]))].sort(),
    tiers: [...new Set(keys.map((k) => k[1]))].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b)),
    cell: (s, t) => {
      const v = sums.get(`${s}|${t}`);
      return v ? { mean: v[0] / v[1], n: v[1] } : null;
    },
  };
}

const SCHEMA_NAME: Record<string, string> = { receipt: "Receipt", vn_einvoice: "VN e-invoice", commercial_invoice: "Export invoice" };
const SCHEMA_SHORT: Record<string, string> = { receipt: "receipt", vn_einvoice: "e-invoice", commercial_invoice: "export" };
const family = (schema: string) => schema.replace(/\.v\d+$/, "");
/** "receipt.v2" -> "Receipt"; an unknown schema keeps its own id. */
export const schemaName = (schema: string) => SCHEMA_NAME[family(schema)] ?? schema;
export const schemaShort = (schema: string) => SCHEMA_SHORT[family(schema)] ?? family(schema);
