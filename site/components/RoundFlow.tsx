import type { Specimen } from "@/lib/content";
import s from "./RoundFlow.module.css";

interface Step {
  label: string;
  value: string;
  caption: string;
}

/** How a round works (spec §4.1), annotated with the specimen round's real values. An ordered
 * list: two rows of steps joined by arrows on wide screens, a vertical list on narrow ones. Every
 * value comes from the committed specimen, or the round's live verdict (`verdict`, null when
 * there is none to show). */
export function RoundFlow({ specimen, verdict }: { specimen: Specimen; verdict: string | null }) {
  const { flow, docCount, docScore, docIndex } = specimen;
  const steps: Step[] = [
    { label: "Hash chain + drand", value: `drand ${flow.drandRound}`, caption: "Anchor committed on chain; miners cannot predict the pulse." },
    { label: "Seed", value: `${flow.seedPrefix}…`, caption: "Mixed from the next hash-chain value and the pulse." },
    { label: `${docCount} documents`, value: `${docCount} generated`, caption: "Rendered from known JSON: the truth comes first." },
    { label: `${flow.miners} miners`, value: `${flow.miners} queried`, caption: "Same pages to all; each signs its JSON answer." },
    { label: "Scoring", value: `doc ${docIndex + 1}: ${docScore.toFixed(3)}`, caption: "Field by field: amounts exact, text by error rate." },
    { label: "Commit-reveal", value: "2 tempos", caption: "Weights go on chain hidden, revealed later." },
    { label: "Published log", value: `${flow.logSha256Prefix}…`, caption: "Every answer and score, after the reveal." },
    { label: "Recompute", value: "ledgerline verify", caption: "Anyone replays the round from the log." },
    { label: "Stamp", value: verdict ?? "self-check", caption: "The validator replays it too, and says MATCH or MISMATCH." },
  ];
  return (
    <ol className={s.flow} aria-label={`How round ${specimen.round} ran`}>
      {steps.map((x) => (
        <li key={x.label} className={s.step}>
          <span className={s.value}>{x.value}</span>
          <span className={s.label}>{x.label}</span>
          <span className={s.caption}>{x.caption}</span>
        </li>
      ))}
    </ol>
  );
}
