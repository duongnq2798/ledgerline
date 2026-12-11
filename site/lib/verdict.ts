/** The stamp rule. The site never derives a verdict: it shows the one in the round's check.json
 * only when that result is for the current bytes of the round's log, exactly as
 * ledgerline.selfcheck.badge(current_check(...)) does on the VPS's own round pages. */

import type { Check, RoundIndex } from "./parse";

export const MAX_ATTEMPTS = 4; // ledgerline.selfcheck.MAX_ATTEMPTS

/** sha256 of the published round-NNNNNN.json.gz bytes (what check.json's log_sha256 is) and of
 * its gunzipped bytes (what rounds/index.json's sha256 is). */
export interface LogDigest {
  gzSha256: string;
  rawSha256: string;
}

export type StampWord = "MATCH" | "MISMATCH" | "NOT CHECKED";

export interface Stamp {
  word: StampWord;
  detail: string;
}

/** When not current: "none" = nothing usable exists for this log (no check yet, or one for other
 * log bytes); "unconfirmed" = something needed to decide could not be read or does not agree
 * (the log, or its index entry), so no claim is made either way. */
export type CurrentCheck =
  | { current: true; check: Check }
  | { current: false; kind: "none" | "unconfirmed"; detail: string };

/** Is `check` (already parsed, so well-formed) the result for the CURRENT bytes of round i's
 * log? Requires the round in the index, the log's gunzipped sha256 equal to the index entry's
 * (D4) and the check's log_sha256 equal to the log's gzip sha256. A check without a verdict
 * still counts as current. `detail` says what is missing when it is not. */
export function currentCheck(
  index: RoundIndex,
  i: number,
  check: Check | null,
  digest: LogDigest | null,
): CurrentCheck {
  const not = (kind: "none" | "unconfirmed", detail: string): CurrentCheck => ({ current: false, kind, detail });
  const entry = index.entries.find((e) => e.round === i);
  if (entry === undefined) return not("none", `round ${i} is not in the published index`);
  if (check === null) return not("none", "not checked yet: the validator's self-check has no result for this round");
  if (digest === null) return not("unconfirmed", "not confirmed: the round's log could not be read to compare its hash");
  if (digest.rawSha256 !== entry.sha256)
    return not("unconfirmed", "not confirmed: the published log does not match its index entry");
  if (check.logSha256 !== digest.gzSha256) return not("none", "not checked yet: the stored result is for other log bytes");
  return { current: true, check };
}

export function verdictFor(index: RoundIndex, i: number, check: Check | null, digest: LogDigest | null): Stamp {
  const cur = currentCheck(index, i, check, digest);
  if (!cur.current) return { word: "NOT CHECKED", detail: cur.detail };
  const c = cur.check;
  if (c.verdict === null)
    return {
      word: "NOT CHECKED",
      detail: `no verdict yet (attempt ${c.attempts} of ${MAX_ATTEMPTS}: ${c.error ?? "no error recorded"})`,
    };
  const n = c.counts;
  return { word: c.verdict, detail: `${n.ok} ${n.ok === 1 ? "check" : "checks"} ok, ${n.skip} skipped, ${n.fail} failed; checked ${c.checkedAt}` };
}
