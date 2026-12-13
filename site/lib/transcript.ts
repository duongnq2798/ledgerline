/** The committed real runs of `ledgerline verify`, parsed at module load: a missing or malformed
 * file throws, so the build fails instead of printing an empty or unlabelled output. Static
 * imports, like the other committed content, so they are bundled and never read from disk at
 * runtime. `transcript` is the run with --chain; `quickTranscript` the run without it (F4: each
 * command on the site sits beside its own output). */
import raw from "@/content/verify-transcript.json";
import rawQuick from "@/content/verify-transcript-nochain.json";
import { EXCERPT_HEAD, transcriptView, type TranscriptView } from "./judge";

export const transcriptSource: string = raw.text;
export const transcript: TranscriptView = transcriptView(transcriptSource, "verify-transcript.json");

export const quickTranscriptSource: string = rawQuick.text;
export const quickTranscript: TranscriptView = transcriptView(quickTranscriptSource, "verify-transcript-nochain.json");

const where = (t: TranscriptView) => `${t.time} UTC${t.platform ? `, ${t.platform}` : ""}`;

/** The caption for a run shown under the very command it ran (home, the specimen round). */
export function ownRunCaption(t: TranscriptView): string {
  return `Recorded run of this command, ${where(t)}.`;
}

/** The caption for a run shown under a command for another round (/verify, the latest round), so
 * the recorded round visibly differs from the reader's. */
export function otherRoundCaption(t: TranscriptView): string {
  return `Recorded run of round ${t.round}, ${where(t)}; yours prints its own numbers and should end the same way: MATCH.`;
}

/** The text a CommandBlock shows for the run: the excerpt with its elided count. */
export function transcriptText(t: TranscriptView = transcript): string {
  const { lines, elided } = t.excerpt;
  if (elided === 0) return lines.join("\n");
  const head = lines.slice(0, EXCERPT_HEAD);
  const tail = lines.slice(EXCERPT_HEAD);
  return [...head, `…${elided} more check lines…`, ...tail].join("\n");
}
