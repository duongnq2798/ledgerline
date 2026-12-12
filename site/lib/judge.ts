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

/** The one-line judge command (spec §5): `ledgerline verify` straight from the public repository,
 * for round i; with no round, verify takes the newest round in the index. */
export function verifyCommand(i: number | null): string {
  const base = `uvx --from git+${REPO_URL} ledgerline verify`;
  return i === null ? base : `${base} --round ${i}`;
}
