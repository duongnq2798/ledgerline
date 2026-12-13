/** The committed real runs of `ledgerline verify`, parsed at module load: a missing or malformed
 * file throws, so the build fails instead of printing an empty or unlabelled output. Static
 * imports, like the other committed content, so they are bundled and never read from disk at
 * runtime. `transcript` is the run with --chain; `quickTranscript` the run without it (F4: each
 * command on the site sits beside its own output). */
import raw from "@/content/verify-transcript.json";
import rawQuick from "@/content/verify-transcript-nochain.json";
import { transcriptView, type TranscriptView } from "./judge";

export const transcriptSource: string = raw.text;
export const transcript: TranscriptView = transcriptView(transcriptSource, "verify-transcript.json");

export const quickTranscriptSource: string = rawQuick.text;
export const quickTranscript: TranscriptView = transcriptView(quickTranscriptSource, "verify-transcript-nochain.json");

const where = (t: TranscriptView) => `${t.time} UTC${t.platform ? `, ${t.platform}` : ""}`;

/** The caption for a run shown under the very command it ran (home and /verify, the specimen round). */
export function ownRunCaption(t: TranscriptView): string {
  return `Recorded run of this command, ${where(t)}.`;
}

/** The text a CommandBlock shows for the run: the chosen lines, each left-out run as its count. */
export function transcriptText(t: TranscriptView = transcript): string {
  return t.excerpt.rows.map((r) => (typeof r === "string" ? r : `…${r.gap} more line${r.gap === 1 ? "" : "s"}…`)).join("\n");
}

/** What the "…N more lines…" markers stand for (fix round 1), naming the run whose chain skips
 * are left out ("this run", "the quick run"). transcriptExcerpt hides only these kinds; a test
 * checks the committed runs against it. */
export function gapNote(quickRun: string): string {
  return (
    "Only lines are left out, none is edited: each “…N more lines…” stands for checks that printed ok, " +
    `the chain checks ${quickRun} skips, or, at the end, the raw cluster and u16 values. Every other skip is shown.`
  );
}
