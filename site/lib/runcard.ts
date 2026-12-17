/** The home page's run card (design/v2/c, the signature): the two committed real runs of
 * `ledgerline verify --round 135`, with and without --chain, read line by line. Pure: the card
 * shows an excerpt of each run in its own words, and the counts of the whole run, so the excerpt
 * never hides a FAIL. */
import { transcriptSource, quickTranscriptSource } from "./transcript";

export type Mark = "ok" | "skip" | "FAIL";
export interface RunLine { mark: Mark; name: string; detail: string }
export interface Run {
  command: string;
  captured: string; // "2026-12-12 19:44 UTC, Linux"
  round: number;
  formula: string;
  lines: RunLine[]; // every check line, in order
  verdict: string; // the run's last word: MATCH or MISMATCH
  exit: number;
  counts: Record<Mark, number>;
}

const CHECK = /^\s+(ok|skip|FAIL)\s+([a-z0-9_]+)(?::\s*(.*))?$/;

export function parseRun(text: string): Run {
  const meta = (k: string) => text.match(new RegExp(`^# ${k}: (.*)$`, "m"))?.[1];
  const command = meta("command");
  const captured = meta("captured")?.match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}):\d{2}Z \(([^,)]+)/);
  const head = text.match(/^round (\d+) formula (\S+)$/m);
  const exit = Number(meta("exit"));
  const verdict = text.match(/^(MATCH|MISMATCH)$/m)?.[1];
  if (!command || !captured || !head || !verdict || !Number.isInteger(exit)) throw new Error("run card: not a recorded verify run");
  const lines: RunLine[] = [];
  for (const l of text.split("\n")) {
    const m = l.match(CHECK);
    if (m) lines.push({ mark: m[1] as Mark, name: m[2]!, detail: m[3] ?? "" });
  }
  const counts: Record<Mark, number> = { ok: 0, skip: 0, FAIL: 0 };
  for (const l of lines) counts[l.mark] += 1;
  return {
    command,
    captured: `${captured[1]} ${captured[2]} UTC, ${captured[3]!.trim()}`,
    round: Number(head[1]),
    formula: head[2]!,
    lines,
    verdict,
    exit,
    counts,
  };
}

/** The lines the card prints: the chain checks the switch changes, then one check per rule. */
export const EXCERPT = [
  "chain_link", "chain_log_hash", "chain_drand", "seed", "ground_truth", "images", "signatures", "rescore", "clusters", "payout", "u16",
] as const;

export function excerpt(run: Run): RunLine[] {
  return EXCERPT.map((n) => {
    const l = run.lines.find((x) => x.name === n);
    if (!l) throw new Error(`run card: no ${n} line`);
    return l;
  });
}

export function countLine(run: Run): string {
  const { ok, skip, FAIL } = run.counts;
  return `${run.lines.length} checks: ${ok} ok, ${skip} skip, ${FAIL} FAIL`;
}

export const chainRun: Run = parseRun(transcriptSource);
export const quickRun: Run = parseRun(quickTranscriptSource);
