"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import s from "./CopyButton.module.css";

const noop = () => () => {};

/** Copies `text`. Says "Copied" only after the clipboard accepted it (the phase follows the real
 * outcome). Before hydration the button is invisible but already takes its space, so showing it
 * moves nothing; without JavaScript it stays invisible, and the text it copies stays selectable
 * beside it. A failure message says what to do instead (`advice`, true for the place it is used):
 * it stays until the next click.
 * `floating` puts that message in a small popover that takes no room, for use inside a table row:
 * it sits beside the row's key and button (below them, above them on a table's last row), lets
 * every click through, and goes away on the next click anywhere, on Escape, or when the button
 * loses focus. Otherwise it is a sibling the parent lays out. */
export function CopyButton({
  text,
  label,
  floating = false,
  advice = "Could not copy: select the text and copy it",
}: {
  text: string;
  label: string;
  floating?: boolean;
  advice?: string;
}) {
  const hydrated = useSyncExternalStore(noop, () => true, () => false);
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");

  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  // A floating failure message never stays in the way: any click or Escape dismisses it.
  const dismissable = floating && state === "failed";
  useEffect(() => {
    if (!dismissable) return;
    const close = () => setState("idle");
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", onKey);
    };
  }, [dismissable]);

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

  const message = state === "copied" ? `Copied ${label}` : state === "failed" ? advice : "";
  const shown = state === "failed" ? (floating ? s.floating : s.failed) : "visually-hidden";
  return (
    <>
      <button
        type="button"
        className={hydrated ? s.button : `${s.button} ${s.pending}`}
        onClick={copy}
        onBlur={dismissable ? () => setState("idle") : undefined}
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
