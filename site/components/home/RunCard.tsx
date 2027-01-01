"use client";

import { useEffect, useRef, useState } from "react";
import type { RunLine } from "@/lib/runcard";
import s from "./RunCard.module.css";

export interface RunView {
  command: string;
  captured: string;
  round: number;
  formula: string;
  lines: RunLine[];
  count: string;
  verdict: string;
  exit: number;
}

// One line lands every 35 ms (RunCard.module.css); the stamp presses after the last.
const STAMP_DELAY = 3; // lines' worth of pause before the stamp

/** A real recorded run printed on the working paper, its checks landing in order onto the MATCH stamp.
 * The server sends the finished run, and only a card that is still below the screen is lifted to
 * land later: without JavaScript, under reduced motion or with a slow script nothing is missing. */
export function RunCard({ run, where, href }: { run: RunView; where: string; href: string }) {
  const [landed, setLanded] = useState(true);
  const ref = useRef<HTMLElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el || !("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    if (el.getBoundingClientRect().top < window.innerHeight) return;
    setLanded(false);
    const io = new IntersectionObserver(
      (es) => {
        if (es.some((e) => e.isIntersecting)) {
          setLanded(true);
          io.disconnect();
        }
      },
      { rootMargin: "0px 0px -25% 0px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  /** Print the run again: lift every line, then let them land on the next frame. */
  function reprint() {
    setLanded(false);
    requestAnimationFrame(() => requestAnimationFrame(() => setLanded(true)));
  }

  const n = run.lines.length;
  return (
    <figure ref={ref} className={s.card} data-landed={landed} aria-label={`A recorded run of ledgerline verify on round ${run.round}`}>
      <div className={s.head}>
        <div className={s.top}>
          <p className={s.kind}>
            <b>Round {run.round}</b> <span>{where}</span>
          </p>
          <button className={s.ctl} type="button" onClick={reprint}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
              <path d="M3 3v5h5" />
            </svg>
            Replay
          </button>
        </div>
        <code className={s.cmd}>
          <span className={s.ps} aria-hidden="true">
            ${" "}
          </span>
          {run.command}
        </code>
      </div>
      <div className={`${s.body} notebook`}>
        <ol className={s.out} aria-label="Recorded output, an excerpt">
          <li className={s.round} style={{ "--i": 0 } as React.CSSProperties}>
            round {run.round} formula {run.formula}
          </li>
          {run.lines.map((l, i) => (
            <li key={l.name} data-mark={l.mark} style={{ "--i": i + 1 } as React.CSSProperties}>
              <span className={s.mk}>{l.mark}</span>
              <span>
                <span className={s.nm}>{l.name}</span>
                {l.detail && <span className={s.dt}>: {l.detail}</span>}
              </span>
            </li>
          ))}
        </ol>
        <div className={s.verdict}>
          <span className={s.stamp} data-word={run.verdict} style={{ "--i": n + STAMP_DELAY } as React.CSSProperties}>
            {run.verdict}
          </span>
          <span className={s.exit}>
            exit <code>{run.exit}</code>
          </span>
        </div>
      </div>
      <figcaption className={s.foot}>
        <span>
          An excerpt in the tool&rsquo;s own words, recorded {run.captured}. <a href={href}>The whole run</a>
        </span>
        <output>{run.count}</output>
      </figcaption>
    </figure>
  );
}
