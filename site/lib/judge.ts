/** The judge's commands, byte-identical to ledgerline.selfcheck (pinned in both languages by
 * test/fixtures/judge-golden.json). */

import { NETUID, NETWORK, REPO_URL } from "./config";

/** ledgerline.selfcheck.WINDOW: recompute reads the rounds in (i - 50, i], and round i + 1 once
 * it is published (selfcheck.needed). */
export const WINDOW = 50;

/** The first round recompute reads for round i: the window is (i - WINDOW, i], and there is no round 0. */
export function windowFrom(i: number): number {
  return Math.max(1, i - WINDOW + 1);
}

export function logName(i: number): string {
  return `round-${String(i).padStart(6, "0")}.json.gz`;
}

export function stem(i: number): string {
  return logName(i).slice(0, -".json.gz".length);
}

/** " ".join(display_command(judge_argv(Path("public"), i, "test", 697))) */
export function commandFor(i: number): string {
  return `ledgerline recompute --chain --network ${NETWORK} --netuid ${NETUID} --public public --round ${i}`;
}

/** selfcheck._download(public_url, i, rounds, "test", 697); `rounds` ascending. */
export function downloadRecipe(i: number, rounds: readonly number[], publicUrl: string): string {
  const need = rounds.filter((j) => i - WINDOW < j && j <= i + 1).join(" ");
  return [
    `U=${publicUrl || "http://HOST:8100"}`,
    "mkdir -p public/rounds",
    'curl -fsS -o public/rounds/index.json "$U/rounds/index.json"',
    `for n in ${need}; do`,
    '  f=$(printf "round-%06d.json.gz" "$n")',
    '  curl -fsS -o "public/rounds/$f" "$U/rounds/$f"',
    "done",
    commandFor(i),
  ].join("\n");
}

/** The one-line judge command (spec §5, ruling R15): `ledgerline verify` straight from the public
 * repository with the `chain` extra, for round i; with no round, verify takes the newest round in
 * the index. `--python 3.12` makes uv fetch the one Python the package supports. The extra's
 * `sys_platform != 'win32'` marker installs bittensor on Linux/macOS only, so on Windows verify
 * falls back to --skip-signatures itself. */
export function verifyCommand(i: number | null): string {
  const base = `uvx --python 3.12 --from "ledgerline[chain] @ git+${REPO_URL}" ledgerline verify`;
  return i === null ? base : `${base} --round ${i}`;
}

/** A shown output line, verbatim, or a run of `gap` lines left out. */
export type ExcerptRow = string | { gap: number };
export interface TranscriptExcerpt {
  meta: string[]; lines: string[]; elided: number; rows: ExcerptRow[];
  /** The left-out lines, in order, so a note about the gaps can be checked against them. */
  hidden: string[];
}

/** The checks whose `ok` line carries the proof (F13): the log is the one the hash chain names,
 * the answers are signed and rescore the same, the skills, the 50-round window, the clusters and
 * the payout replay, the state hash and the weight vector match. Every `chain_*` ok line is kept
 * too (the full chain run), any FAIL, and every skip but the chain skips of a run made without
 * --chain (fix round 1: the reader sees each check that did not run). */
export const PROOF_CHECKS: ReadonlySet<string> = new Set([
  "hash_chain", "signatures", "rescore", "skills", "window", "clusters", "payout", "state_hash", "weights_status",
]);

const CHECK_LINE = /^\s+(ok|FAIL|skip)\s+([A-Za-z0-9_]+)/;

/** The committed run (content/verify-transcript.json): `# ` lines at the top and the bottom are its
 * meta (command, capture time, round, exit); the rest is verbatim output. Keeps the lines before
 * the first check (what was downloaded, the round and formula), the proof lines and skips above
 * and the final verdict, and counts the rest: the other ok checks, the chain skips of a run
 * without --chain (one that printed no `ok chain_*` line) and the cluster and u16 dumps. Only lines are chosen; none is edited. A gap of a single line shows
 * that line, since a marker would take the same room. */
export function transcriptExcerpt(text: string): TranscriptExcerpt {
  const all = text.split("\n");
  while (all.length > 0 && all.at(-1) === "") all.pop();
  const meta: string[] = [];
  const body: string[] = [];
  for (const line of all) {
    if (line.startsWith("# ")) meta.push(line.slice(2));
    else body.push(line);
  }
  const first = body.findIndex((l) => CHECK_LINE.test(l));
  const chainRun = body.some((l) => /^\s+ok\s+chain_/.test(l));
  const keep = body.map((line, i) => {
    if (first === -1 || i < first || i === body.length - 1) return true;
    const m = CHECK_LINE.exec(line);
    if (!m) return false;
    const [, word, name] = m as unknown as [string, string, string];
    if (word === "skip") return chainRun || !name.startsWith("chain_");
    return word === "FAIL" || PROOF_CHECKS.has(name) || name.startsWith("chain_");
  });
  // A lone left-out line between two kept ones is shown.
  for (let i = 1; i < body.length - 1; i++) if (!keep[i] && keep[i - 1] && keep[i + 1]) keep[i] = true;
  const rows: ExcerptRow[] = [];
  const hidden: string[] = [];
  let elided = 0;
  body.forEach((line, i) => {
    if (keep[i]) return void rows.push(line);
    elided++;
    hidden.push(line);
    const last = rows.at(-1);
    if (typeof last === "object") last.gap++;
    else rows.push({ gap: 1 });
  });
  return { meta, lines: rows.filter((r): r is string => typeof r === "string"), elided, rows, hidden };
}

export interface TranscriptView {
  round: number; time: string; exit: number; command: string;
  /** The first item in the captured line's brackets ("Linux"), or null when there is none. */
  platform: string | null;
  excerpt: TranscriptExcerpt;
}

/** The transcript with its meta read out. Throws on a transcript that does not name its round, time
 * and exit, or does not end in MATCH: the page must never print an unlabelled or unfinished run.
 * `file` names the committed file in the error. */
export function transcriptView(text: string, file = "verify-transcript.json"): TranscriptView {
  const excerpt = transcriptExcerpt(text);
  const field = (name: string): string | undefined =>
    excerpt.meta.find((m) => m.startsWith(`${name}: `))?.slice(name.length + 2);
  const round = Number(field("round"));
  if (!Number.isInteger(round) || round < 1) throw new Error(`${file}: no round line`);
  const capturedLine = field("captured");
  const captured = capturedLine?.match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}):\d{2}Z/);
  if (!captured) throw new Error(`${file}: no captured time`);
  const exit = Number(field("exit"));
  if (!Number.isInteger(exit)) throw new Error(`${file}: no exit line`);
  if (excerpt.lines.at(-1) !== "MATCH") throw new Error(`${file}: does not end in MATCH`);
  const platform = capturedLine?.match(/\(([^,)]+)/)?.[1]?.trim() || null;
  return { round, time: `${captured[1]} ${captured[2]}`, exit, command: field("command") ?? "", platform, excerpt };
}
