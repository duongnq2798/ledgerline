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

export interface TranscriptExcerpt { meta: string[]; lines: string[]; elided: number; }

/** The committed run (content/verify-transcript.json): `# ` lines at the top and the bottom are its
 * meta (command, capture time, round, exit); the rest is verbatim output. Keeps the first `head` and
 * last `tail` output lines and counts the lines between. Four head lines reach the first chain
 * check, the one line where the quick run (skip) and the chain run (ok) visibly differ (F4). */
export const EXCERPT_HEAD = 4;

export function transcriptExcerpt(text: string, head = EXCERPT_HEAD, tail = 4): TranscriptExcerpt {
  const all = text.split("\n");
  while (all.length > 0 && all.at(-1) === "") all.pop();
  const meta: string[] = [];
  const body: string[] = [];
  for (const line of all) {
    if (line.startsWith("# ")) meta.push(line.slice(2));
    else body.push(line);
  }
  if (body.length <= head + tail) return { meta, lines: body, elided: 0 };
  return { meta, lines: [...body.slice(0, head), ...body.slice(body.length - tail)], elided: body.length - head - tail };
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
