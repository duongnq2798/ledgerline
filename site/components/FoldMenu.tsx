"use client";

import { useEffect, useRef, type ReactNode } from "react";

/** The folded menu: a native <details>, so it opens and closes with no script. Once hydrated it also
 * closes on Escape (focus returns to its button), on a press outside, when focus leaves it, and when
 * one of its links is followed. */
export function FoldMenu({ className, children }: { className?: string; children: ReactNode }) {
  const box = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const outside = (t: EventTarget | null) => !(t instanceof Node && el.contains(t));
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || !el.open) return;
      const inside = el.contains(document.activeElement);
      el.open = false;
      if (inside) el.querySelector("summary")?.focus();
    };
    const onPress = (e: PointerEvent) => {
      if (el.open && outside(e.target)) el.open = false;
    };
    const onLeave = (e: FocusEvent) => {
      if (el.open && e.relatedTarget && outside(e.relatedTarget)) el.open = false;
    };
    const onLink = (e: MouseEvent) => {
      if (e.target instanceof Element && e.target.closest("a")) el.open = false;
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPress);
    el.addEventListener("focusout", onLeave);
    el.addEventListener("click", onLink);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPress);
      el.removeEventListener("focusout", onLeave);
      el.removeEventListener("click", onLink);
    };
  }, []);
  return (
    <details ref={box} className={className}>
      {children}
    </details>
  );
}
