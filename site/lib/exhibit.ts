/** The home page's exhibit: one page of one published round, written by scripts/site_exhibit.py from
 * the public logs. Parsed at module load, so a bad file fails the build instead of a visitor. */
import raw from "@/content/exhibit.json";
import type { Box } from "./pencil";

export type Value = string | number | null;

export interface Mark {
  field: string;
  truth: Value;
  box: Box;
}

export interface Reader {
  uid: number;
  role: string | null;
  score: number;
  latencyS: number;
  /** How many printed values it gave exactly. */
  right: number;
  read: Record<string, Value>;
  fields: Record<string, number>;
}

export interface Pay {
  round: number;
  best: number;
  copies: number;
  vlmB: number;
}

export interface Exhibit {
  round: number;
  page: number; // from 1, as people count
  pages: number;
  image: string;
  width: number;
  height: number;
  rows: number;
  tier: string;
  values: number;
  timeoutS: number;
  miners: number;
  /** The end of the validator's hash chain, committed on chain before the first round. */
  chainAnchor: string;
  /** What this round revealed: hashed `round` times it is chainAnchor. */
  chainValue: string;
  drandRound: number;
  drandRandomness: string;
  seed: string;
  marks: Mark[];
  best: Reader;
  vlm: Reader;
  vlmB: Reader;
  copies: number[];
  /** The values every hotkey of the copies' cluster got wrong on this page. */
  sharedMistakes: number;
  check: { ok: number; skip: number; fail: number };
  links: { identity: { uids: number[]; docs: number; same: number }; llr: { uids: number[]; llr: number; mistakes: number } };
  pay: Pay[];
}

function fail(what: string): never {
  throw new Error(`exhibit.json: ${what}`);
}

const HEX = /^[0-9a-f]{64}$/;

export function parseExhibit(x: typeof raw): Exhibit {
  for (const k of ["chain_anchor", "chain_value", "drand_randomness", "seed", "truth_sha256"] as const) if (!HEX.test(x[k])) fail(`${k} is not a sha256`);
  if (!/^\/specimen\/[a-z0-9-]+\.webp$/.test(x.image)) fail("image is not under /specimen/");
  const at = (uid: number | undefined): Reader => {
    const r = x.readers.find((m) => m.uid === uid);
    if (!r || !r.read || !r.wrong) return fail(`uid ${uid} has no answer`);
    if (!(r.score >= 0 && r.score <= 1)) fail(`uid ${uid} has a score outside 0..1`);
    return {
      uid: r.uid, role: r.role, score: r.score, latencyS: r.latency_s, right: x.values - r.wrong.length,
      read: r.read as Record<string, Value>, fields: r.fields as Record<string, number>,
    };
  };
  const best = at(x.groups.best[0]);
  if (best.role !== null) fail("the best reader is ours, and the page calls it an outside miner");
  const vlm = at(x.readers.find((m) => m.role === "honest VLM")?.uid);
  // The copy that only changes letter case is scored the same, and its extra differences are not mistakes.
  const exact = x.readers.filter((m) => x.groups.copies.includes(m.uid) && m.role !== "perturbed copy");
  const shared = exact.map((m) => new Set<string>(m.wrong ?? [])).reduce((a, b) => new Set([...a].filter((f) => b.has(f))));
  if (x.check.verdict !== "MATCH" || x.check.fail !== 0) fail("the published check is not a MATCH");
  if (x.pay.some((p) => Math.abs(p.best + p.copies + p.vlm_b - 1) > 1e-9)) fail("the pay leaves someone out");
  return {
    round: x.round, page: x.doc_index + 1, pages: x.doc_count, image: x.image, width: x.image_width, height: x.image_height,
    rows: x.rows, tier: x.tier, values: x.values, timeoutS: x.timeout_s, miners: x.readers.length, chainAnchor: x.chain_anchor, chainValue: x.chain_value,
    drandRound: x.drand_round, drandRandomness: x.drand_randomness, seed: x.seed,
    marks: x.marks.map((m) => ({ field: m.field, truth: m.truth, box: m.box as unknown as Box })),
    best, vlm, vlmB: at(x.groups.vlm_b[0]), copies: x.groups.copies, sharedMistakes: shared.size,
    check: { ok: x.check.ok, skip: x.check.skip, fail: x.check.fail },
    links: x.links,
    pay: x.pay.map((p) => ({ round: p.round, best: p.best, copies: p.copies, vlmB: p.vlm_b })),
  };
}

export const exhibit: Exhibit = parseExhibit(raw);

export const FIELD_LABEL: Record<string, string> = {
  invoice_number: "Invoice no.",
  "seller.tax_id": "Seller’s tax ID",
  "buyer.tax_id": "Buyer’s tax ID",
  issue_date: "Date",
};
