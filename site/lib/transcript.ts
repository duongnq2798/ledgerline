/** The committed real run of `ledgerline verify`, parsed at module load: a missing or malformed
 * file throws, so the build fails instead of printing an empty or unlabelled output. */
import { readFileSync } from "node:fs";
import path from "node:path";
import { EXCERPT_HEAD, transcriptView, type TranscriptView } from "./judge";

export const transcript: TranscriptView = transcriptView(
  readFileSync(path.join(process.cwd(), "content", "verify-transcript.txt"), "utf8"),
);

/** The text a CommandBlock shows for the run: the excerpt with its elided count. */
export function transcriptText(t: TranscriptView = transcript): string {
  const { lines, elided } = t.excerpt;
  if (elided === 0) return lines.join("\n");
  const head = lines.slice(0, EXCERPT_HEAD);
  const tail = lines.slice(EXCERPT_HEAD);
  return [...head, `…${elided} more check lines…`, ...tail].join("\n");
}
