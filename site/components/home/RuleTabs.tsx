"use client";

import { type KeyboardEvent, type ReactNode, useRef, useState, useSyncExternalStore } from "react";
import s from "./RuleTabs.module.css";

export interface Rule {
  id: string;
  tab: string;
  panel: ReactNode;
}

const noop = () => () => {};

/** Five rules, each with its check (design/v2/c): vertical tabs, arrow keys move between them.
 * Before hydration (and without JavaScript) every panel is shown in order, so nothing is hidden
 * behind a control that cannot work yet. */
export function RuleTabs({ rules, label }: { rules: Rule[]; label: string }) {
  const hydrated = useSyncExternalStore(noop, () => true, () => false);
  const [current, setCurrent] = useState(0);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);

  function onKey(e: KeyboardEvent, i: number) {
    const last = rules.length - 1;
    const j =
      e.key === "ArrowDown" || e.key === "ArrowRight" ? (i === last ? 0 : i + 1)
      : e.key === "ArrowUp" || e.key === "ArrowLeft" ? (i === 0 ? last : i - 1)
      : e.key === "Home" ? 0
      : e.key === "End" ? last
      : null;
    if (j === null) return;
    e.preventDefault();
    setCurrent(j);
    tabs.current[j]?.focus();
  }

  return (
    <div className={s.wrap} data-hydrated={hydrated}>
      <div className={s.tabs} role="tablist" aria-label={label} aria-orientation="vertical">
        {rules.map((r, i) => (
          <button
            key={r.id}
            ref={(el) => {
              tabs.current[i] = el;
            }}
            className={s.tab}
            type="button"
            role="tab"
            id={`t-${r.id}`}
            aria-controls={`p-${r.id}`}
            aria-selected={i === current}
            tabIndex={i === current ? 0 : -1}
            onClick={() => setCurrent(i)}
            onKeyDown={(e) => onKey(e, i)}
          >
            <span className={s.n} aria-hidden="true">
              {i + 1}
            </span>
            {r.tab}
          </button>
        ))}
      </div>
      <div className={s.panels}>
        {rules.map((r, i) => (
          <div
            key={r.id}
            className={s.panel}
            role="tabpanel"
            id={`p-${r.id}`}
            aria-labelledby={`t-${r.id}`}
            tabIndex={0}
            hidden={hydrated && i !== current}
          >
            {r.panel}
          </div>
        ))}
      </div>
    </div>
  );
}
