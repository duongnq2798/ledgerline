"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import s from "./CopyButton.module.css";

const noop = () => () => {};

/** Copies `text`. Says "Copied" only after the clipboard accepted it (the phase follows the real
 * outcome). Before hydration the button is invisible but already takes its space, so showing it
 * moves nothing; without JavaScript it stays invisible, and the text it copies stays selectable
 * beside it. A failure message stays until the next click (it tells the reader what to do instead).
 * `floating` puts that message in a small popover that takes no room, for use inside a table row;
 * otherwise it is a sibling the parent lays out. */
export function CopyButton({ text, label, floating = false }: { text: string; label: string; floating?: boolean }) {
  const hydrated = useSyncExternalStore(noop, () => true, () => false);
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");

  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  async function copy() {
    window.clearTimeout(timer.current);
    try {
      await navigator.clipboard.writeText(text);
      setState("copied");
      timer.current = window.setTimeout(() => setState("idle"), 2500);
    } catch {
      setState("failed");
    }
  }

  const message =
    state === "copied" ? `Copied ${label}` : state === "failed" ? "Could not copy: select the text and copy it" : "";
  const shown = state === "failed" ? (floating ? s.floating : s.failed) : "visually-hidden";
  return (
    <>
      <button
        type="button"
        className={hydrated ? s.button : `${s.button} ${s.pending}`}
        onClick={copy}
        aria-label={`Copy ${label}`}
      >
        {state === "copied" ? "Copied" : "Copy"}
      </button>
      <span role="status" className={shown}>
        {message}
      </span>
    </>
  );
}
