/** Wording shared by pages, mirroring the validator's own leaderboard page
 * (ledgerline/validator/logs.py write_leaderboard). */

import { NETUID } from "./config";
import type { LeaderboardRow } from "./parse";
import type { GatewayState } from "./vps";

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

/** The live status chip (spec §3.1): "Live on testnet · netuid 697 · round 135 · MATCH". No
 * current verdict (null, or the stamp's NOT CHECKED) reads "not checked". */
export function statusText(round: number, word: string | null): string {
  const verdict = word === null || word === "NOT CHECKED" ? "not checked" : word;
  return `Live on testnet · netuid ${NETUID} · round ${round} · ${verdict}`;
}
