/** Wording shared by pages, mirroring the validator's own leaderboard page
 * (ledgerline/validator/logs.py write_leaderboard). */

import { pct } from "./board";
import type { ShareSide, ShareStory, Specimen, SpecimenField } from "./content";
import type { Leaderboard, LeaderboardRow } from "./parse";
import type { StampWord } from "./verdict";
import type { GatewayState, RoundStamp } from "./vps";
import type { ReceiptVerdict } from "@/components/Receipt";

/** What weights_status means, in the validator's words. */
export function weightsMeaning(status: string, anyWeight: boolean): string {
  if (status === "set" || status === "fallback") return "submitted on chain";
  if (anyWeight) return "not due; the weight column shows the vector last set";
  if (status.endsWith(":unconfirmed"))
    return "the last vector was sent just before a restart and its outcome is unknown";
  return "not set, no weight vector reached the chain in this round";
}

/** The whole sentence, in words only: the raw status value is not printed beside its meaning. */
export function weightsLine(round: number, status: string, anyWeight: boolean): string {
  return `Weights in round ${round}: ${weightsMeaning(status, anyWeight)}.`;
}

/** The leaderboard's caption line about its weights column: which round's vector it shows and
 * which round's clusters group the rows (spec §4.2). Without `weights_round` (an older leaderboard
 * file) it is the status wording. */
export function weightsCaption(b: Leaderboard): string {
  if (b.weightsRound === null) return weightsLine(b.round, b.weightsStatus, b.rows.some((r) => r.weightU16 !== null));
  const base = `Weights set at round ${b.weightsRound}; clusters from round ${b.round}.`;
  return b.weightsRound === b.round ? base : `${base} Clusters may have changed since the vector was set.`;
}

/** "#2 (4 members, winner pool)", as the validator's page prints a cluster. */
export function clusterText(r: LeaderboardRow): string {
  if (r.cluster === null || r.clusterSize === null) return "none";
  const members = `${r.clusterSize} member${r.clusterSize === 1 ? "" : "s"}`;
  return `#${r.cluster} (${members}${r.winnerPool ? ", winner pool" : ""})`;
}

export function reasonsText(r: LeaderboardRow): string {
  return r.reasons.map(([k, v]) => `${k} ×${v}`).join(", ");
}

/** What the hash chain says where there is no earlier log to show. */
export function noEarlierRound(round: number): string {
  return round <= 1 ? `Round ${round} is the first round: there is no earlier log.` : `Round ${round - 1} is not in the published index.`;
}

/** The gateway's state in a word or two: the home figure's value. /try's notice says the same. */
export function gatewayWord(g: GatewayState): string {
  switch (g.state) {
    case "open":
      return "Open";
    case "not-open":
      return "Not open yet";
    case "failing":
      return "Health check failed";
    case "unreachable":
      return "Not answering";
  }
}

/** The home page's self-check figure: a MISMATCH leads whenever there is one, and a count that
 * could not be confirmed (a check or log that could not be read, or a log that does not match its
 * index entry) is never called a read failure. */
export function selfCheckFigure(c: { matches: number; mismatches: number; none: number; unconfirmed: number }): {
  value: string;
  note: string;
} {
  const rest = [`${c.none} not checked`, ...(c.unconfirmed > 0 ? [`${c.unconfirmed} could not be confirmed`] : [])];
  return c.mismatches > 0
    ? { value: `${c.mismatches} MISMATCH`, note: [`${c.matches} MATCH`, ...rest].join(", ") }
    : { value: `${c.matches} MATCH`, note: ["0 MISMATCH", ...rest].join(", ") };
}

/** 8, 9 and 10. */
export const listed = (n: readonly number[]) => (n.length < 2 ? n.join("") : `${n.slice(0, -1).join(", ")} and ${n.at(-1)}`);

/** The live status chip (spec §3.1): "Latest round 140 recomputed · MATCH", so the
 * word says what matched. `newest` false (a newer round is published but not
 * checked yet) reads "latest checked round". No current verdict (null, or the stamp's NOT CHECKED)
 * reads "not checked". */
export function statusText(round: number, word: string | null, newest = true): string {
  const verdict = word === null || word === "NOT CHECKED" ? "not checked" : word;
  return `${newest ? "Latest round" : "Latest checked round"} ${round}${verdict === "not checked" ? "" : " recomputed"} · ${verdict}`;
}

/** A self-check verdict as the home page's MATCH strip prints it: the stamp's word, or NOT
 * CONFIRMED when what was needed to decide could not be read (vps.StampBasis "unconfirmed"). */
export type CellWord = StampWord | "NOT CONFIRMED";
export interface MatchCell {
  round: number;
  word: CellWord;
  href: string;
}

/** One cell per stamp, oldest first (getRecentStamps gives them newest first). */
export function matchCells(stamps: readonly RoundStamp[]): MatchCell[] {
  return [...stamps]
    .sort((a, b) => a.round - b.round)
    .map((x) => ({
      round: x.round,
      word: x.basis === "unconfirmed" ? "NOT CONFIRMED" : x.stamp.word,
      href: `/rounds/${x.round}`,
    }));
}

/** Each verdict word has its own glyph, so a cell never says it with colour alone. */
export function glyphFor(word: CellWord): string {
  switch (word) {
    case "MATCH":
      return "✓";
    case "MISMATCH":
      return "✗";
    case "NOT CHECKED":
      return "·";
    case "NOT CONFIRMED":
      return "?";
  }
}

/** The MATCH strip's title (F3, F5): the latest rounds it shows, and how many of them carry a
 * verdict for their current log. "Each" only when all of them do. */
export function selfCheckTitle(verdicts: number, total: number): string {
  if (verdicts <= 0) return "The validator’s self-check";
  if (verdicts >= total)
    return total === 1 ? "The latest round, recomputed by the validator itself" : `The latest ${total} rounds, each recomputed by the validator itself`;
  return `${verdicts} of the latest ${total} round${total === 1 ? "" : "s"}, recomputed by the validator itself`;
}

/** The strip's caption: its first and last round, from the cells (oldest first). */
export function roundRange(cells: readonly MatchCell[]): string | null {
  const a = cells[0]?.round;
  const b = cells.at(-1)?.round;
  if (a === undefined || b === undefined) return null;
  return a === b ? `Round ${a}` : `Rounds ${a}–${b}`;
}

/** Field paths in the order a reader meets them on a commercial invoice or receipt (top of the
 * page down). Fields not listed keep the committed file's order, after the listed ones. Only the
 * display order changes: every field is shown. */
const READING_ORDER = [
  "seller.name", "seller.address", "seller.tax_id",
  "invoice_number", "issue_date", "incoterms", "currency",
  "port_of_loading", "port_of_discharge", "country_of_origin",
  "buyer.name", "buyer.address", "buyer.tax_id",
  "subtotal", "service_charge", "tax_total", "total", "arithmetic_consistent",
];

/** The receipt's rows: the first `max` in reading order (what a phone shows at once) and the rest
 * (behind "All n fields"). */
export function receiptRows(s: Specimen, max: number): { shown: SpecimenField[]; rest: SpecimenField[]; remainder: number } {
  const rank = (f: SpecimenField) => {
    const k = READING_ORDER.indexOf(f.name);
    return k === -1 ? READING_ORDER.length : k;
  };
  const ordered = s.fields.map((f, k) => ({ f, k })).sort((a, b) => rank(a.f) - rank(b.f) || a.k - b.k).map((x) => x.f);
  const shown = ordered.slice(0, Math.max(0, max));
  const rest = ordered.slice(shown.length);
  return { shown, rest, remainder: rest.length };
}

/** A field's mark (R6): a tick only at score 1.0, otherwise a cross with the logged score to 2
 * decimals (never "1.00" beside a cross), and the words for a screen reader. */
export function fieldMark(score: number): { ok: boolean; glyph: string; score: string | null; label: string } {
  if (score >= 1) return { ok: true, glyph: "✓", score: null, label: "correct" };
  let text = score.toFixed(2);
  if (text === "1.00") text = "0.99";
  return { ok: false, glyph: "✗", score: text, label: `${score <= 0 ? "wrong" : "partly wrong"}, score ${text}` };
}

/** The part two strings share at each end, and what differs between: "9 H" + o/a + "eun-daero…". */
export function diffParts(a: string, b: string): { pre: string; a: string; b: string; post: string } {
  const x = [...a];
  const y = [...b];
  let p = 0;
  while (p < x.length && p < y.length && x[p] === y[p]) p++;
  let q = 0;
  while (q < x.length - p && q < y.length - p && x[x.length - 1 - q] === y[y.length - 1 - q]) q++;
  return {
    pre: x.slice(0, p).join(""),
    a: x.slice(p, x.length - q).join(""),
    b: y.slice(p, y.length - q).join(""),
    post: x.slice(x.length - q).join(""),
  };
}

const move = (from: number, to: number) =>
  pct(from) === pct(to) ? `stayed at ${pct(to)}` : `${to > from ? "rose" : "fell"} from ${pct(from)} to ${pct(to)}`;

/** The share story in one sentence, from the committed JSON (spec §6.2). */
export function shareSentence(story: ShareStory): string {
  const { before: b, after: a } = story;
  const lead = !b.noisyLinked && a.noisyLinked ? "When noisy was linked" : `From round ${b.round} to round ${a.round}`;
  return `${lead}, the operator’s total share ${move(b.operatorShare, a.operatorShare)}, and vlm-b’s ${move(b.vlmBShare, a.vlmBShare)}.`;
}

/** The exact-copy row's evidence (F19): who sits in the honest VLM's cluster, by role, so the
 * perturbed copy is named and not counted as exact. Null without an honest VLM in a cluster. */
export function exactCopyEvidence(side: ShareSide): string | null {
  const vlm = side.rows.find((r) => r.role === "honest VLM");
  if (!vlm || vlm.cluster === null) return null;
  const mates = side.rows.filter((r) => r !== vlm && r.cluster === vlm.cluster && r.role.endsWith("copy"));
  const exact = mates.filter((r) => r.role === "exact copy").length;
  const others = [...new Set(mates.filter((r) => r.role !== "exact copy").map((r) => r.role))].map((role) => {
    const n = mates.filter((r) => r.role === role).length;
    return n === 1 ? `the ${role}` : `${countWord(n)} ${role.replace(/copy$/, "copies")}`;
  });
  const parts = [...(exact > 0 ? [`its ${plural(exact, "exact copy", "exact copies")}`] : []), ...others];
  if (parts.length === 0) return null;
  const who = parts.length === 1 ? `vlm and ${parts[0]}` : `vlm, ${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}`;
  return `${who} form one cluster (round ${side.round}), though each copier has its own coldkey.`;
}

/** The rounds the gaming section's committed evidence comes from: "published rounds 132–135". */
export function evidenceRounds(story: ShareStory, more: readonly number[] = []): string {
  const all = [story.before.round, story.after.round, ...more];
  const a = Math.min(...all);
  const b = Math.max(...all);
  return a === b ? `published round ${a}` : `published rounds ${a}–${b}`;
}

/** Floor miners (baseline, random, prior, oversize answers) that get no share. */
export function floorsAtZero(side: ShareSide): number {
  return side.rows.filter((r) => r.role.startsWith("floor") && r.share === 0).length;
}

/** How many floor miners share one cluster in a side of the share story (the live floors run on
 * one coldkey, so the hard link joins them); null when they are split, unclustered or fewer than
 * two. */
export function floorsInOneCluster(side: ShareSide): number | null {
  const floors = side.rows.filter((r) => r.role.startsWith("floor:"));
  if (floors.length < 2) return null;
  const c = floors[0]!.cluster;
  return c !== null && floors.every((r) => r.cluster === c) ? floors.length : null;
}

/** What the miner got wrong, as a phrase inside a sentence: "one field partly wrong". */
export function fieldsPhrase(fields: readonly SpecimenField[]): string {
  const wrong = fields.filter((f) => f.score < 1);
  if (wrong.length === 0) return "every field right";
  if (wrong.length === 1) return wrong[0]!.score > 0 ? "one field partly wrong" : "one field wrong";
  return `${wrong.length} fields wrong or partly wrong`;
}

/** The hero's explainer (F1, F2): the receipt is from the specimen round; the stamp is about the
 * round's replay, not the miner's answer; the table is one miner's reading of one document. The
 * stamp sentence follows the verdict, and is left out when no stamp is pressed. */
export function receiptExplainer(s: Specimen, verdict: ReceiptVerdict): string {
  const intro =
    `The receipt is from the specimen round (${s.round}): one document, what miner ${s.miner.uid} (one of the competing models) ` +
    "read from it, and the truth the validator generated it from.";
  const table = `how one miner read this one document (document score ${s.docScore.toFixed(3)}, ${fieldsPhrase(s.fields)})`;
  if (verdict.kind === "none") return `${intro} The table is ${table}.`;
  const stamp =
    verdict.label !== undefined
      ? `this site could not confirm round ${s.round}’s self-check`
      : verdict.word === "MATCH"
        ? `the validator replayed round ${s.round}’s published log and got the same scores and weights`
        : verdict.word === "MISMATCH"
          ? `the validator replayed round ${s.round}’s published log and at least one check failed`
          : `round ${s.round}’s self-check has no verdict yet`;
  return `${intro} The stamp means ${stamp}; the table is ${table}.`;
}

/** The path to revenue (docs/pitch.md), with the gateway's state read live: "live" only when its
 * health check is open. */
export function revenuePath(g: GatewayState): string {
  const open = g.state === "open";
  const gateway = open ? "live" : gatewayWord(g).toLowerCase();
  return `gateway (${gateway}) → API keys (${open ? "live, issued by hand" : "when the gateway opens"}) → self-serve keys and mainnet (planned)`;
}

const NUMBER_WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
/** A count in words up to ten, digits above. */
export const countWord = (n: number): string => NUMBER_WORDS[n] ?? String(n);
const plural = (n: number, one: string, many: string) => `${countWord(n)} ${n === 1 ? one : many}`;

/** A miner's short name from its committed role: "honest VLM-b" -> "vlm-b", "noisy copy" -> "noisy". */
const shortName = (role: string) => role.replace(/^honest /, "").replace(/ copy$/, "").toLowerCase();

/** True when the latest round's hotkeys are exactly the committed demo fleet: every hotkey has a
 * role and every role is there. Null (the round unknown) is never the whole fleet. */
export function isWholeFleet(roles: Readonly<Record<string, string>>, latest: readonly string[] | null): boolean {
  if (latest === null) return false;
  const set = new Set(latest);
  return set.size === Object.keys(roles).length && latest.every((h) => Object.hasOwn(roles, h));
}

/** The home page's opening of "What stops gaming" (F2): the miners are the team's own demo fleet,
 * counted from the committed roles (content/roles.json). "All" only when the latest round's hotkeys
 * are exactly the fleet; with the round unknown, or a hotkey outside the fleet, it says the fleet's
 * size instead. */
export function fleetSentence(roles: Readonly<Record<string, string>>, latest: readonly string[] | null): string {
  const all = Object.entries(roles);
  const honest = all.filter(([, r]) => r.startsWith("honest ")).map(([, r]) => shortName(r));
  const copies = all.filter(([, r]) => r.endsWith(" copy")).map(([, r]) => shortName(r));
  const floors = all.filter(([, r]) => r.startsWith("floor")).length;
  const kinds = new Map<string, number>();
  for (const c of copies) kinds.set(c, (kinds.get(c) ?? 0) + 1);
  const original = honest.includes("vlm") ? "vlm" : "an honest VLM";
  const exact = isWholeFleet(roles, latest);
  const lead = exact ? `All ${all.length} miners are our own demo fleet` : `Our own demo fleet is ${all.length} miners`;
  const parts = [
    `${plural(honest.length, "honest VLM", "honest VLMs")}, ${honest.join(" and ")}`,
    `${plural(copies.length, "copy", "copies")} of ${original} (${[...kinds].map(([k, n]) => `${countWord(n)} ${k}`).join(", ")})`,
    `and ${plural(floors, "floor miner", "floor miners")}`,
  ];
  return `${lead}: ${parts.join("; ")}. We attacked our own subnet to show the defences on chain.`;
}

/** The share bars' legend (F3), the same on every page that shows them: what "operator", "vlm-b"
 * and "noisy" are, with the copy count from the committed story. */
export function shareLegend(story: ShareStory): [string, string][] {
  const rows = story.before.rows;
  const copies = rows.filter((r) => r.role.endsWith("copy")).length;
  const out: [string, string][] = [
    ["operator", `vlm, the honest VLM, and its ${plural(copies, "copy", "copies")}, all run by one operator, whether linked to vlm or not`],
  ];
  if (rows.some((r) => r.role === "honest VLM-b")) out.push(["vlm-b", "our second honest VLM, a different model"]);
  if (rows.some((r) => r.role === "noisy copy"))
    out.push(["noisy", "the copy that changes some of its answers, so only the LLR link on shared rare mistakes can catch it"]);
  const floors = rows.filter((r) => r.role.startsWith("floor")).length;
  if (floors > 0)
    out.push(["floor", `${floors === 1 ? "the floor miner, whose answers are" : `the ${countWord(floors)} floor miners, whose answers are`} no better than the validator’s OCR baseline`]);
  return out;
}

/** The top cluster's pool under v4-syn-llr: ledgerline/score/mechanism.py `winner_share` 0.4; the
 * rest goes by cluster skill^3 (`power` 3), a cluster's skill is its best member's and its members
 * split its weight equally (ledgerline/score/weights.py winner_pool_weights). */
export const WINNER_SHARE = 0.4;
/** The roles one operator runs (scripts/site_specimen.py OPERATOR_ROLES). */
const OPERATOR_ROLES: ReadonlySet<string> = new Set(["honest VLM", "exact copy", "perturbed copy", "noisy copy"]);

/** Why the operator keeps its share after the defence (F1), from the committed story's after side.
 * Every clause is derived, or the sentence is null: the operator's hotkeys must be exactly one
 * cluster; with nothing outside the operator and vlm-b paid, the operator holding WINNER_SHARE or
 * more while vlm-b holds less makes the operator's cluster the top one (the top cluster gets at
 * least the pool); and its share above the pool beating vlm-b's means a higher skill^3 part, so a
 * higher cluster skill. "Is the top one", not "so it is": the top cluster is chosen with
 * incumbency hysteresis (ledgerline/score/payout.py choose_top). The copies add nothing at the
 * precision shown: in round 135 the cluster's best member is an exact copy whose skill is 0.00002
 * above vlm's (0.971932 vs 0.971910; same answers, see aggregate.py latency and EMA), so vlm
 * alone would get 70.870% against the cluster's 70.871% (published round-135 log, replayed with
 * weights.py winner_pool_weights). Exactly, a cluster is paid at its best member's
 * skill: that member alone would form a group with the same skill^3 and the same top. */
export function payoutSentence(story: ShareStory): string | null {
  const a = story.after;
  const op = a.rows.filter((r) => OPERATOR_ROLES.has(r.role));
  const c = op[0]?.cluster;
  if (op.length < 2 || c === null || c === undefined || !op.every((r) => r.cluster === c)) return null;
  if (a.rows.some((r) => r.cluster === c && !OPERATOR_ROLES.has(r.role))) return null;
  const rest = 1 - a.operatorShare - a.vlmBShare;
  if (rest >= 0.0005 || a.operatorShare < WINNER_SHARE || a.vlmBShare >= WINNER_SHARE) return null;
  if (a.operatorShare - WINNER_SHARE <= a.vlmBShare) return null;
  const pool = Math.round(WINNER_SHARE * 100);
  return (
    `Why the operator kept ${pct(a.operatorShare)} in round ${a.round}: a cluster is paid once, at its best member’s skill. ` +
    `The top cluster gets ${pool}% of the miners’ emission, and the other ${100 - pool}% is split across clusters in proportion to skill cubed. ` +
    `vlm’s cluster had the highest skill then and was the top one; its ${countWord(op.length)} hotkeys split what one of them would have earned alone, ` +
    `so, at the precision shown, the ${plural(op.length - 1, "copy", "copies")} added nothing.`
  );
}

/** What the share bars mean, in one sentence computed from the committed story (F3): the points
 * the operator lost when noisy was linked, and that they went to vlm-b only when vlm-b gained the
 * same. Null when the story is not a before/after of the link or the operator did not lose share. */
export function shareMoral(story: ShareStory): string | null {
  const { before: b, after: a } = story;
  if (b.noisyLinked || !a.noisyLinked) return null;
  const fall = b.operatorShare - a.operatorShare;
  if (fall < 0.0005) return null;
  const pts = (fall * 100).toFixed(1);
  if (Math.abs(a.vlmBShare - b.vlmBShare - fall) < 0.0015)
    return `Linking the noisy copy moved ${pts} points of the miners’ emission from the operator to vlm\u2011b, our second honest miner.`;
  return `Linking the noisy copy cut the operator’s share by ${pts} points.`;
}
