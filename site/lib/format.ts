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

/** Generated text with the apostrophe the pages print. */
export const curly = (text: string) => text.replace(/([A-Za-z])'(?=(?:s|t|re|ll|ve|d)\b)/g, "$1\u2019");

/** Is a fetch older than `maxMs` at `now`? An unreadable time counts as stale. */
export function isStale(fetchedAt: string, now: Date, maxMs: number): boolean {
  const ms = now.getTime() - new Date(fetchedAt).getTime();
  return !Number.isFinite(ms) || ms > maxMs;
}

/** "16:39 UTC": enough while the data is fresh, since it is then minutes old. */
function formatUtcTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())} UTC`;
}

/** The one provenance line of a live block (spec §3.2): "Live · fetched 16:39 UTC · 4 sources".
 * Once the data is stale it gives the full date and the age instead of claiming "Live". */
export function provenanceLine(fetchedAt: string, n: number, now: Date): string {
  const sources = `${n} source${n === 1 ? "" : "s"}`;
  if (!isStale(fetchedAt, now, STALE_MS)) return `Live · fetched ${formatUtcTime(fetchedAt)} · ${sources}`;
  return `Stale · fetched ${formatUtc(fetchedAt)} (${ageOf(fetchedAt, now.getTime()).text}) · ${sources}`;
}

/** The inline note for one stale source: "Self-check is stale: fetched 2026-12-13 16:00 UTC (39 min ago)". */
export function staleNote(label: string, fetchedAt: string, now: Date): string {
  return `${label} is stale: fetched ${formatUtc(fetchedAt)} (${ageOf(fetchedAt, now.getTime()).text})`;
}

/** The two pieces of an "as of" note, printed with one ordinary space between them, so that when
 * the age wraps to the next line it starts at the margin (F19). Before the browser knows the age
 * the closing punctuation sits on the time, and the tail is empty. */
export function asOfParts(
  verb: string,
  at: string,
  age: { text: string; stale: boolean } | null,
  end: string,
): { head: string; tail: string } {
  const head = `${verb} ${formatUtc(at)}`;
  if (age === null) return { head: `${head}${end}`, tail: "" };
  return { head, tail: `(${age.stale ? "stale: " : ""}${age.text})${end}` };
}

/** A one-line shell command split into the groups it may wrap between on a narrow screen (F14):
 * each flag with its value (`--round 135`; a flag followed by another flag stands alone), and the
 * runs of plain words between (`ledgerline verify`). Spaces inside double quotes do not split.
 * Joined with single spaces the groups are the command byte for byte; text that would not be
 * (several lines, doubled spaces, an open quote, empty) gives null and is shown as it is. */
export function commandSegments(text: string): string[] | null {
  if (text === "" || text.includes("\n")) return null;
  const tokens: string[] = [];
  let cur = "";
  let quoted = false;
  for (const ch of text) {
    if (ch === '"') quoted = !quoted;
    if (ch === " " && !quoted) {
      if (cur === "") return null;
      tokens.push(cur);
      cur = "";
    } else cur += ch;
  }
  if (quoted || cur === "") return null;
  tokens.push(cur);
  const groups: string[][] = [];
  let flagOpen = false; // the last group is a flag still waiting for its value
  for (const t of tokens) {
    const last = groups.at(-1);
    if (t.startsWith("-")) {
      groups.push([t]);
      flagOpen = true;
    } else if (last && flagOpen) {
      last.push(t);
      flagOpen = false;
    } else if (last && !last[0]!.startsWith("-")) last.push(t);
    else {
      groups.push([t]);
      flagOpen = false;
    }
  }
  const out = groups.map((g) => g.join(" "));
  return out.join(" ") === text ? out : null;
}
