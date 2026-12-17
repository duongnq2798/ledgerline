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

/** The signature (design/v2/c): a real recorded run printed on the working paper, its checks landing
 * in order onto the MATCH stamp. The --chain switch swaps between the two committed runs, so the
 * chain checks read "skip: no chain read" when it is off, in the tool's own words, never passed.
 * Without JavaScript, and under reduced motion, everything is shown at rest. */
export function RunCard({ chain, quick }: { chain: RunView; quick: RunView }) {
  const [on, setOn] = useState(true);
  const [landed, setLanded] = useState(false);
  const [copy, setCopy] = useState<"idle" | "copied" | "failed">("idle");
  const ref = useRef<HTMLElement>(null);
  const timer = useRef<number | undefined>(undefined);
  const run = on ? chain : quick;

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (!("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setLanded(true);
      return;
    }
    const io = new IntersectionObserver(
      (es) => {
        if (es.some((e) => e.isIntersecting)) {
          setLanded(true);
          io.disconnect();
        }
      },
      { rootMargin: "0px 0px -10% 0px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  /** Print the run again: lift every line, then let them land on the next frame. */
  function reprint() {
    setLanded(false);
    requestAnimationFrame(() => requestAnimationFrame(() => setLanded(true)));
  }

  async function copyCommand() {
    window.clearTimeout(timer.current);
    try {
      await navigator.clipboard.writeText(run.command);
      setCopy("copied");
    } catch {
      setCopy("failed");
    }
    timer.current = window.setTimeout(() => setCopy("idle"), 2000);
  }

  const n = run.lines.length;
  return (
    <figure ref={ref} className={s.card} data-landed={landed} aria-label={`A recorded run of ledgerline verify on round ${run.round}`}>
      <div className={s.head}>
        <div className={s.top}>
          <p className={s.kind}>
            <b>Recompute</b> <span>round {run.round}, netuid 697</span>
          </p>
          <button
            className={s.ctl}
            type="button"
            role="switch"
            aria-checked={on}
            onClick={() => {
              setOn(!on);
              reprint();
            }}
          >
            <span className={s.sw} aria-hidden="true" />
            <code>--chain</code>
          </button>
          <button className={s.ctl} type="button" onClick={reprint}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
              <path d="M3 3v5h5" />
            </svg>
            Replay
          </button>
          <button className={s.ctl} type="button" onClick={copyCommand} aria-label="Copy the command">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <rect width="14" height="14" x="8" y="8" rx="2" ry="2" />
              <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" />
            </svg>
            <span className={s.copyWord}>{copy === "copied" ? "Copied" : copy === "failed" ? "Select it" : "Copy"}</span>
          </button>
          <span role="status" className="visually-hidden">
            {copy === "copied" ? "Command copied" : copy === "failed" ? "Could not copy: select the command and copy it" : ""}
          </span>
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
            exit <code>{run.exit}</code>: the weights the validator set
          </span>
        </div>
      </div>
      <figcaption className={s.foot}>
        <span>An excerpt in the tool&apos;s own words. Recorded {run.captured}.</span>
        <output>{run.count}</output>
      </figcaption>
    </figure>
  );
}
