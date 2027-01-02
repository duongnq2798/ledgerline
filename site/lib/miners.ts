/** The dashboard's view of one miner (app/(dash)): what the newest public logs and the committed record
 * say about a uid. Pure, and only counts and means of logged values: nothing here is estimated. */

import { type Desk, type DeskMiner, type DeskRound, everyone, type History, schemaShort, standsFor, type Who } from "./desk";
import { MINERS } from "./hosts";

export const minerHref = (uid: number) => `${MINERS}/${uid}`;

/** A uid as the dashboard writes it: 0 to 65535, no sign, no leading zero. */
export function uidOf(raw: string): number | null {
  return /^(0|[1-9]\d{0,4})$/.test(raw) && Number(raw) <= 65_535 ? Number(raw) : null;
}

const mean = (xs: readonly number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
export function median(xs: readonly number[]): number | null {
  if (xs.length === 0) return null;
  const s = [...xs].sort((a, b) => a - b);
  const k = s.length >> 1;
  return s.length % 2 ? s[k]! : (s[k - 1]! + s[k]!) / 2;
}
/** Why document `d` has no valid answer, "" when it has one. */
export const failure = (m: DeskMiner, d: number): string => (m[6] === 0 ? "" : m[6][d]!);

/* ---------- groups: what the payout rule pays as one miner ---------- */

export interface Member {
  who: Who;
  at: number; // index into desk.who
  skill: number; // 0..1
  share: number; // of the miners' emission, 0..1
}
export interface Group {
  key: string;
  /** Place by share among the groups that earn, 1 = the largest; null for a group without a share. */
  place: number | null;
  lead: Who;
  members: Member[]; // the lead first
  share: number;
  skill: number; // its best member's
}

export function groupsOf(desk: Desk, round: DeskRound): Group[] {
  const by = new Map<string, Member[]>();
  for (const m of round.m) {
    const key = m[3] < 0 ? `u${m[0]}` : `c${m[3]}`;
    const list = by.get(key) ?? [];
    list.push({ who: desk.who[m[0]]!, at: m[0], skill: m[1] / 10_000, share: m[2] / 1_000_000 });
    by.set(key, list);
  }
  const groups = [...by].map(([key, members]): Group => {
    const lead = standsFor(members.map((x) => x.who));
    members.sort((a, b) => Number(b.who === lead) - Number(a.who === lead) || a.who.uid - b.who.uid);
    return { key, place: null, lead, members, share: members.reduce((a, x) => a + x.share, 0), skill: Math.max(...members.map((x) => x.skill)) };
  });
  groups.sort((a, b) => b.share - a.share || b.skill - a.skill || a.lead.uid - b.lead.uid);
  groups.forEach((g, i) => (g.place = g.share > 0 ? i + 1 : null));
  return groups;
}

/** What the group that holds first place gets before the rest is split, and how steeply skill pays
 * (ledgerline/score/weights.py winner_pool_weights). */
const FIRST = 0.4;
const POWER = 3;

/** The group that holds first place, when "40% to first place, 60% by skill cubed" gives
 * exactly this round's shares; null when it does not, so that the page never explains a payout with
 * a rule that did not make it. */
export function firstPlace(groups: readonly Group[]): Group | null {
  const sum = groups.reduce((a, g) => a + g.skill ** POWER, 0);
  if (sum === 0) return null;
  const rest = (g: Group) => ((1 - FIRST) * g.skill ** POWER) / sum;
  const near = (a: number, b: number) => Math.abs(a - b) < 0.002;
  const holder = groups.find((g) => near(g.share, FIRST + rest(g)));
  return holder && groups.every((g) => g === holder || near(g.share, rest(g))) ? holder : null;
}

/* ---------- one miner over the desk's rounds ---------- */

export interface Turn {
  round: DeskRound;
  m: DeskMiner | null; // null: not asked in this round
}
export interface Tally {
  turns: Turn[]; // one per round of the desk, oldest first
  rounds: number; // rounds in which it was asked
  asked: number;
  valid: number;
  perfect: number;
  score: number | null; // mean document score, 0..1
  base: number | null; // the OCR baseline's mean over the same rounds
  median: number | null; // seconds, over every answer
  /** Mean score of the valid answers alone. */
  read: number | null;
  skills: (number | null)[];
  reasons: Reason[]; // most frequent first
}
export interface Reason {
  code: string;
  n: number;
  /** The document types it happened on, or null for every type the miner was asked. */
  docs: string[] | null;
  median: number; // seconds until it failed
}

export function tally(desk: Desk, at: number): Tally {
  const turns = desk.rounds.map((round): Turn => ({ round, m: round.m.find((x) => x[0] === at) ?? null }));
  const there = turns.filter((t): t is { round: DeskRound; m: DeskMiner } => t.m !== null);
  const scores = there.flatMap((t) => t.m[4]);
  const types = new Set<string>();
  const why = new Map<string, { docs: Set<string>; times: number[] }>();
  for (const { round, m } of there)
    round.d.forEach(([schema], d) => {
      const doc = schemaShort(schema);
      types.add(doc);
      const w = failure(m, d);
      if (w === "") return;
      const x = why.get(w) ?? { docs: new Set<string>(), times: [] };
      why.set(w, x);
      x.docs.add(doc);
      x.times.push(m[5][d]!);
    });
  const bad = [...why.values()].reduce((a, x) => a + x.times.length, 0);
  const score = mean(scores);
  const base = mean(there.map((t) => t.round.b));
  const mid = median(there.flatMap((t) => t.m[5]));
  return {
    turns,
    rounds: there.length,
    asked: scores.length,
    valid: scores.length - bad,
    perfect: scores.filter((x) => x === 1000).length,
    score: score === null ? null : score / 1000,
    base: base === null ? null : base / 1000,
    median: mid === null ? null : mid / 100,
    read: scores.length > bad ? scores.reduce((a, b) => a + b, 0) / (scores.length - bad) / 1000 : null,
    skills: turns.map((t) => (t.m ? t.m[1] / 10_000 : null)),
    reasons: [...why]
      .map(([code, x]): Reason => ({ code, n: x.times.length, docs: x.docs.size === types.size ? null : [...x.docs].sort(), median: median(x.times)! / 100 }))
      .sort((a, b) => b.n - a.n || a.code.localeCompare(b.code)),
  };
}

/* ---------- finding a uid ---------- */

export type Found =
  /** In the desk's rounds: `at` indexes desk.who, `last` is the newest of them it was asked in. */
  | { kind: "live"; who: Who; at: number; last: DeskRound }
  /** Only in older rounds. */
  | { kind: "past"; who: Who; last: number }
  | { kind: "none" };

/** The miner that holds `uid` now, or held it last: a uid can pass from one hotkey to another. */
export function findMiner(desk: Desk, history: History, uid: number): Found {
  for (const last of [...desk.rounds].reverse()) {
    const m = last.m.find((x) => desk.who[x[0]]!.uid === uid);
    if (m) return { kind: "live", who: desk.who[m[0]]!, at: m[0], last };
  }
  const known = everyone(desk, history);
  let best: { who: Who; last: number } | null = null;
  for (const h of [history, ...desk.past])
    for (const row of h.miners) {
      if (row.uid !== uid) continue;
      const i = row.score.findLastIndex((x) => x !== null);
      const who = known.find((w) => w.hotkey === row.hotkey);
      if (i >= 0 && who && (!best || h.from + i > best.last)) best = { who, last: h.from + i };
    }
  return best ? { kind: "past", ...best } : { kind: "none" };
}

/* ---------- the sheet: every answer, by document and condition ---------- */

const TIERS = ["clean", "scan", "camera", "hard"];
const rank = (t: string) => (TIERS.includes(t) ? TIERS.indexOf(t) : TIERS.length);
const keyOf = (schema: string, tier: string) => `${tier}|${schemaShort(schema)}`; // receipt.v1 and .v2 share a row

export interface SheetRow {
  key: string;
  tier: string;
  doc: string;
  /** Per round of the desk: the documents of this kind it was asked to read, as indexes into the round. */
  cells: number[][];
  mean: number | null; // 0..1
  /** The best mean any miner that is not a copy has on this row. */
  best: { mean: number; who: Who } | null;
}

/** One row per document type and condition, one column per round. */
export function sheetOf(desk: Desk, at: number): SheetRow[] {
  const keys = new Map<string, [string, string]>();
  const sums = new Map<string, Map<number, [number, number]>>(); // key -> miner -> [sum, n]
  for (const r of desk.rounds)
    r.d.forEach(([schema, tier], d) => {
      const key = keyOf(schema, tier);
      keys.set(key, [schemaShort(schema), tier]);
      const row = sums.get(key) ?? new Map<number, [number, number]>();
      sums.set(key, row);
      for (const m of r.m) {
        const s = row.get(m[0]) ?? [0, 0];
        row.set(m[0], [s[0] + m[4][d]!, s[1] + 1]);
      }
    });
  return [...keys]
    .sort(([, [a, x]], [, [b, y]]) => rank(x) - rank(y) || x.localeCompare(y) || a.localeCompare(b))
    .map(([key, [doc, tier]]): SheetRow => {
      const row = sums.get(key)!;
      const own = row.get(at);
      let best: SheetRow["best"] = null;
      for (const [i, [sum, n]] of row) {
        const who = desk.who[i]!;
        if (who.kind === "copy") continue;
        const v = sum / n / 1000;
        // A tie goes to the miner whose sheet this is, then to the lower uid.
        if (!best || v > best.mean || (v === best.mean && best.who !== desk.who[at] && (i === at || who.uid < best.who.uid))) best = { mean: v, who };
      }
      return {
        key,
        tier,
        doc,
        cells: desk.rounds.map((r) => (r.m.some((m) => m[0] === at) ? r.d.flatMap(([s, t], d) => (keyOf(s, t) === key ? [d] : [])) : [])),
        mean: own ? own[0] / own[1] / 1000 : null,
        best,
      };
    });
}

/** The rows where the best miner is furthest ahead, widest first; a gap under 0.01 is not one. */
export const gapsOf = (rows: readonly SheetRow[], most = 3): SheetRow[] => {
  const gap = (r: SheetRow) => (r.mean === null || r.best === null ? 0 : r.best.mean - r.mean);
  return rows.filter((r) => gap(r) >= 0.01).sort((a, b) => gap(b) - gap(a)).slice(0, most);
};

/* ---------- speed (ledgerline/score/aggregate.py latency_multiplier) ---------- */

export const SPEED_ROUNDS = 20; // LAT_WINDOW
export const FREE_S = 8; // LAT_FREE_S: no penalty up to here
export const LATE_S = 20; // LAT_MAX_S, and the validator's answer deadline
const SLOWEST = 0.95; // LAT_MIN_MULT

export const speedFactor = (mid: number): number =>
  mid <= FREE_S ? 1 : mid >= LATE_S ? SLOWEST : 1 - ((1 - SLOWEST) * (mid - FREE_S)) / (LATE_S - FREE_S);

export interface Speed {
  bins: number[]; // answers per second of the deadline: [0,1), [1,2), ... [19,...]
  /** Over the newest SPEED_ROUNDS rounds it was asked in, as the skill formula takes it. */
  median: number | null;
  factor: number;
}
export function speedOf(turns: readonly Turn[]): Speed {
  const times = turns.flatMap((t) => (t.m ? [t.m[5]] : []));
  const bins = Array.from({ length: LATE_S }, () => 0);
  for (const x of times.flat()) bins[Math.min(LATE_S - 1, Math.floor(x / 100))]!++;
  const mid = median(times.slice(-SPEED_ROUNDS).flat());
  return { bins, median: mid === null ? null : mid / 100, factor: mid === null ? 1 : speedFactor(mid / 100) };
}

/* ---------- words ---------- */

/** Failures without any reply: the validator logs 20 s for most of them. */
const SILENT = new Set(["timeout", "connect", "no_axon", "bad_axon", "address_refused"]);
export const silent = (reasons: readonly Reason[]): boolean => reasons.length > 0 && reasons.every((r) => SILENT.has(r.code));

/** What a failure code means, from /docs/troubleshooting. */
const MEANS: Record<string, string> = {
  "401": "The miner refused the request’s signature",
  "403": "The validator’s hotkey is not on the miner’s allowlist",
  "422": "The miner refused the request, most often because its code does not know this document type",
  "500": "The miner’s model call failed: too slow, a bad key, no credit, a rate limit or a setting the provider rejects",
  "503": "The miner was overloaded",
  "504": "The miner ran out of time waiting for its model",
  timeout: "No answer in 20 seconds",
  connect: "Nothing answered at the miner’s address",
  no_axon: "The hotkey has no address on chain",
  bad_axon: "The address on chain is not a valid IP and port",
  address_refused: "The address on chain is private or reserved, so nothing was sent",
  redirect: "The miner’s address redirects, which the validator does not follow",
  encoding: "The miner sent a compressed answer, which the validator does not accept",
  http_error: "The HTTP answer broke off or could not be read",
  judge_error: "The validator failed while scoring this answer, which is ours to fix",
  bad_signature: "The answer was not signed by the hotkey that was asked",
  body_too_large: "The answer was larger than 262,144 bytes",
  cap: "The answer was too large or too deep, had too many rows, or was not valid JSON",
  schema: "The answer did not fit the document’s schema",
  wrong_request_id: "The answer named another request",
};
export const meaning = (code: string, seconds = Infinity): string =>
  code === "500" && seconds < 1 ? "The miner’s model call failed at once: a bad key, no credit or a setting the provider rejects" : MEANS[code] ?? (/^\d+$/.test(code) ? "The miner’s server answered with an error" : "The answer was refused before scoring");

/** Who runs a miner and what it is for, in one sentence. */
export function aboutMiner(who: Who): string {
  if (who.kind === "outside") return "Run by someone outside the Ledgerline team.";
  const ours = "Run by the Ledgerline team";
  switch (who.name) {
    case "VLM":
      return `${ours}: a vision model reads each page.`;
    case "VLM-b":
      return `${ours}: a second, different vision model reads each page.`;
    case "exact copy":
      return `${ours} to test the copy rule: it repeats another miner’s answers.`;
    case "perturbed copy":
      return `${ours} to test the copy rule: it repeats another miner’s answers, written differently.`;
    case "noisy copy":
      return `${ours} to test the copy rule: it repeats another miner’s answers, with one field left blank on about one document in five.`;
    case "OCR only":
      return `${ours} as a floor: plain OCR, built to earn nothing.`;
    case "random":
      return `${ours} as a floor: its answers are random.`;
    case "guesser":
      return `${ours} as a floor: it guesses common values without reading the page.`;
    case "oversize":
      return `${ours} as a floor: its answers are too large on purpose.`;
    default:
      return `${ours}.`;
  }
}

/** A mean score with three decimals. Only a mean of full scores reads 1.000: 0.9996 is 0.999. */
export const meanOf = (x: number | null): string => (x === null ? "·" : (x < 1 ? Math.min(x, 0.999) : x).toFixed(3));

/** 1 -> "1st". */
export function ordinal(n: number): string {
  const two = n % 100;
  return `${n}${two >= 11 && two <= 13 ? "th" : (["th", "st", "nd", "rd"][n % 10] ?? "th")}`;
}
/** 0.548 -> "54.8%"; a share too small to show is not shown as none. */
export const pctOf = (x: number): string => (x > 0 && x < 0.0005 ? "<0.1%" : `${(x * 100).toFixed(1)}%`);
