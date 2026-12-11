/** Wording shared by pages, mirroring the validator's own leaderboard page
 * (ledgerline/validator/logs.py write_leaderboard). */

import type { LeaderboardRow } from "./parse";

/** What weights_status means, in the validator's words. */
export function weightsMeaning(status: string, anyWeight: boolean): string {
  if (status === "set" || status === "fallback") return "submitted on chain";
  if (anyWeight) return "not due; the weight column shows the vector last set";
  if (status.endsWith(":unconfirmed"))
    return "the last vector was sent just before a restart and its outcome is unknown";
  return "not set: no weight vector reached the chain in this round";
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
