/** Formatting shared by server and client components. No locale APIs: the same text on every
 * machine. */

const pad = (n: number) => String(n).padStart(2, "0");

/** "2026-12-11 10:04 UTC" */
export function formatUtc(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())} UTC`;
}

export const STALE_MS = 10 * 60 * 1000;

/** Relative age of a fetch, and whether it is stale (spec §6: older than 10 minutes). */
export function ageOf(iso: string, nowMs: number): { text: string; stale: boolean } {
  const ms = nowMs - new Date(iso).getTime();
  if (!Number.isFinite(ms)) return { text: "age unknown", stale: true };
  const min = Math.max(0, Math.floor(ms / 60_000));
  const text = min < 1 ? "less than a minute ago" : min < 120 ? `${min} min ago` : `${Math.floor(min / 60)} h ago`;
  return { text, stale: ms > STALE_MS };
}

/** First 6 and last 6 characters of a key: "5H3sCU…X18zFD". The full value is always beside it. */
export function shortKey(key: string): string {
  return key.length <= 14 ? key : `${key.slice(0, 6)}…${key.slice(-6)}`;
}

export function shortSha(sha: string): string {
  return sha.slice(0, 8);
}

/** 4 decimals, as the validator's own leaderboard page prints skill and EMA. */
export function fixed4(x: number): string {
  return x.toFixed(4);
}
