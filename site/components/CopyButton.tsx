"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import s from "./CopyButton.module.css";

const noop = () => () => {};

/** Copies `text`. Says "Copied" only after the clipboard accepted it (the phase follows the real
 * outcome). Hidden until hydrated: without JavaScript there is no dead button, and the text it
 * copies stays selectable beside it. */
export function CopyButton({ text, label }: { text: string; label: string }) {
  const hydrated = useSyncExternalStore(noop, () => true, () => false);
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");

  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState("copied");
    } catch {
      setState("failed");
    }
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setState("idle"), 2500);
  }

  return (
    <>
      <button type="button" className={s.button} onClick={copy} hidden={!hydrated} aria-label={`Copy ${label}`}>
        {state === "copied" ? "Copied" : "Copy"}
      </button>
      <span role="status" className={state === "failed" ? s.failed : "visually-hidden"}>
        {state === "copied" ? `${label} copied` : state === "failed" ? "Could not copy: select the text and copy it" : ""}
      </span>
    </>
  );
}
