/** Wording shared by pages, mirroring the validator's own leaderboard page
 * (ledgerline/validator/logs.py write_leaderboard). */

import { pct } from "./board";
import { NETUID } from "./config";
import type { ShareSide, ShareStory, Specimen, SpecimenField } from "./content";
import type { Leaderboard, LeaderboardRow } from "./parse";
import type { StampWord } from "./verdict";
import type { GatewayState, RoundStamp } from "./vps";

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

/** The live status chip (spec §3.1): "Live on testnet · netuid 697 · latest round 140 · MATCH",
 * so it never reads as the receipt's own round. `newest` false (a newer round is published but not
 * checked yet) reads "latest checked round". No current verdict (null, or the stamp's NOT CHECKED)
 * reads "not checked". */
export function statusText(round: number, word: string | null, newest = true): string {
  const verdict = word === null || word === "NOT CHECKED" ? "not checked" : word;
  return `Live on testnet · netuid ${NETUID} · ${newest ? "latest round" : "latest checked round"} ${round} · ${verdict}`;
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

/** The MATCH strip's title: how many rounds carry a verdict for their current log. */
export function selfCheckTitle(verdicts: number): string {
  if (verdicts <= 0) return "The validator's self-check";
  return `${verdicts} round${verdicts === 1 ? "" : "s"}, recomputed by the validator itself`;
}

/** Field paths in the order a reader meets them on a commercial invoice or receipt (top of the
 * page down). Fields not listed keep the committed file's order, after the listed ones. Only the
 * display order changes: every field is shown. */
const READING_ORDER = [
  "seller.name", "seller.address", "seller.tax_id",
  "invoice_number", "issue_date", "incoterms", "currency",
  "port_of_loading", "port_of_discharge", "country_of_origin",
  "buyer.name", "buyer.address", "buyer.tax_id",
  "subtotal", "tax_total", "total", "arithmetic_consistent",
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
  return `${lead}, the operator's total share ${move(b.operatorShare, a.operatorShare)}, and vlm-b's ${move(b.vlmBShare, a.vlmBShare)}.`;
}

/** How many copies share the honest VLM miner's cluster in one side of the share story; null when
 * the side has no honest VLM row. */
export function copiesInCluster(side: ShareSide): number | null {
  const vlm = side.rows.find((r) => r.role === "honest VLM");
  if (!vlm || vlm.cluster === null) return null;
  return side.rows.filter((r) => r !== vlm && r.cluster === vlm.cluster && r.role.endsWith("copy")).length;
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

/** The receipt's one-line summary of what the miner got wrong, counted from the fields. */
export function wrongFieldsText(fields: readonly SpecimenField[]): string {
  const wrong = fields.filter((f) => f.score < 1);
  if (wrong.length === 0) return "Every field matches the truth.";
  if (wrong.length === 1) return wrong[0]!.score > 0 ? "One field is partly wrong." : "One field is wrong.";
  return `${wrong.length} fields are wrong or partly wrong.`;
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
  const exact = latest !== null && latest.length === all.length && latest.every((h) => h in roles);
  const lead = exact ? `All ${all.length} miners are our own demo fleet` : `Our own demo fleet is ${all.length} miners`;
  const parts = [
    `${plural(honest.length, "honest VLM", "honest VLMs")}, ${honest.join(" and ")}`,
    `${plural(copies.length, "copy", "copies")} of ${original} (${[...kinds].map(([k, n]) => `${countWord(n)} ${k}`).join(", ")})`,
    `and ${plural(floors, "floor miner", "floor miners")}, whose answers are no better than the validator's OCR baseline`,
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
  if (rows.some((r) => r.role === "honest VLM-b")) out.push(["vlm-b", "an independent honest VLM"]);
  if (rows.some((r) => r.role === "noisy copy"))
    out.push(["noisy", "the copy that changes some of its answers, so only the LLR link on shared rare mistakes can catch it"]);
  return out;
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
    return `Linking noisy moved ${pts} points of the miners' emission from the operator to vlm-b, the independent honest miner.`;
  return `Linking noisy cut the operator's share by ${pts} points.`;
}
