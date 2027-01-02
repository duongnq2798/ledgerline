/** Why a miner has no valid answer: a word that fits a grid cell, and the whole reason. */
const SHORT: Record<string, string> = {
  timeout: "late",
  body_too_large: "size",
  cap: "size",
  schema: "form",
  bad_json: "form",
  no_axon: "down",
  bad_axon: "down",
  address_refused: "down",
  connect: "down",
  bad_signature: "sig",
};
const FULL: Record<string, string> = { cap: "over a limit, or not valid JSON", no_axon: "no address on chain", schema: "not the schema asked for" };

// An HTTP status in a grid of three-digit scores would read as a score, so the cell says "err".
export const code = (why: string): string => SHORT[why] ?? "err";
export const full = (why: string): string => (/^\d+$/.test(why) ? `HTTP ${why}` : (FULL[why] ?? why.replaceAll("_", " ")));
