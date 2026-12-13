import { type CellWord, glyphFor, type MatchCell } from "@/lib/words";
import s from "./MatchStrip.module.css";

const TONE: Record<CellWord, string | undefined> = {
  MATCH: s.match,
  MISMATCH: s.mismatch,
  "NOT CHECKED": s.none,
  "NOT CONFIRMED": s.unconfirmed,
};
const ORDER: CellWord[] = ["MATCH", "MISMATCH", "NOT CHECKED", "NOT CONFIRMED"];

/** One cell per round, oldest first: the verdict's glyph over the round number, each a link to
 * its round. The glyph and the link's name carry the verdict; colour only repeats it. Plain
 * links, not next/link, so 48 cells do not prefetch 48 pages. */
export function MatchStrip({ cells }: { cells: MatchCell[] }) {
  const counts = ORDER.map((w) => [w, cells.filter((c) => c.word === w).length] as const).filter(([, n]) => n > 0);
  return (
    <div className={s.wrap}>
      <ol className={s.strip} aria-label={`Self-check verdicts, rounds ${cells[0]?.round} to ${cells.at(-1)?.round}`}>
        {cells.map((c) => (
          <li key={c.round}>
            <a className={`${s.cell} ${TONE[c.word] ?? ""}`} href={c.href} aria-label={`Round ${c.round}: ${c.word}`}>
              <span className={s.glyph} aria-hidden="true">
                {glyphFor(c.word)}
              </span>
              <span className={s.round} aria-hidden="true">
                {c.round}
              </span>
            </a>
          </li>
        ))}
      </ol>
      <p className={s.legend}>
        {counts.map(([w, n]) => (
          <span key={w} className={s.key}>
            <span className={TONE[w]} aria-hidden="true">
              {glyphFor(w)}
            </span>{" "}
            {n} {w}
          </span>
        ))}
      </p>
    </div>
  );
}
