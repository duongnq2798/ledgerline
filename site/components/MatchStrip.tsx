"use client";

import { type KeyboardEvent, useRef, useState, useSyncExternalStore } from "react";
import { type CellWord, glyphFor, type MatchCell } from "@/lib/words";
import s from "./MatchStrip.module.css";

const TONE: Record<CellWord, string | undefined> = {
  MATCH: s.match,
  MISMATCH: s.mismatch,
  "NOT CHECKED": s.none,
  "NOT CONFIRMED": s.unconfirmed,
};
const ORDER: CellWord[] = ["MATCH", "MISMATCH", "NOT CHECKED", "NOT CONFIRMED"];

const still = () => () => {};

/** One cell per round, oldest first: the verdict's glyph over the round number, each a link to
 * its round. The glyph and the link's name carry the verdict; colour only repeats it. Plain
 * links, not next/link, so 48 cells do not prefetch 48 pages. The strip is one tab stop, at the newest
 * round, and the arrow keys move along it; without JavaScript every cell is a stop. */
export function MatchStrip({ cells }: { cells: MatchCell[] }) {
  const hydrated = useSyncExternalStore(still, () => true, () => false);
  const [at, setAt] = useState<number | null>(null); // null is the newest
  const links = useRef<(HTMLAnchorElement | null)[]>([]);
  const last = cells.length - 1;
  const stop = Math.min(at ?? last, last);

  function onKey(e: KeyboardEvent, i: number) {
    const to = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: last }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    links.current[Math.max(0, Math.min(last, to))]?.focus();
  }

  const counts = ORDER.map((w) => [w, cells.filter((c) => c.word === w).length] as const).filter(([, n]) => n > 0);
  return (
    <div className={s.wrap}>
      <ol className={s.strip} aria-label={`Self-check verdicts, rounds ${cells[0]?.round} to ${cells.at(-1)?.round}`}>
        {cells.map((c, i) => (
          <li key={c.round}>
            <a
              ref={(el) => {
                links.current[i] = el;
              }}
              className={`${s.cell} ${TONE[c.word] ?? ""}`}
              href={c.href}
              aria-label={`Round ${c.round}: ${c.word}`}
              tabIndex={hydrated && i !== stop ? -1 : undefined}
              onFocus={() => setAt(i)}
              onKeyDown={(e) => onKey(e, i)}
            >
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
