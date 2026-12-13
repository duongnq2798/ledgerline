/** The committed real run of `ledgerline verify`, parsed at module load: a missing or malformed
 * file throws, so the build fails instead of printing an empty or unlabelled output. A static
 * import, like the other committed content, so it is bundled and never read from disk at runtime. */
import raw from "@/content/verify-transcript.json";
import { EXCERPT_HEAD, transcriptView, type TranscriptView } from "./judge";

export const transcriptSource: string = raw.text;
export const transcript: TranscriptView = transcriptView(transcriptSource);

/** The caption for the recorded run where it sits under a command for another round (the home
 * page): which run it is, from its own meta lines, and what a reader's run should end with. */
export function transcriptCaption(t: TranscriptView = transcript): string {
  const chain = /\s--chain(\s|$)/.test(t.command) ? " with --chain" : "";
  return `A recorded run of round ${t.round}${chain}, ${t.time} UTC. Yours prints its own numbers and should end the same way: MATCH.`;
}

/** The text a CommandBlock shows for the run: the excerpt with its elided count. */
export function transcriptText(t: TranscriptView = transcript): string {
  const { lines, elided } = t.excerpt;
  if (elided === 0) return lines.join("\n");
  const head = lines.slice(0, EXCERPT_HEAD);
  const tail = lines.slice(EXCERPT_HEAD);
  return [...head, `…${elided} more check lines…`, ...tail].join("\n");
}
