"use client";

import { useEffect } from "react";

/** Writes the last beat whose top has passed the reading line onto the story (data-step); the CSS
 * moves the page. Position decides, not the order of events, so a jump, a reload and a scroll back
 * to the top all land on the right picture. It keeps no React state, so scrolling renders nothing.
 * On a phone the page covers the top of the screen, so the line sits lower. */
export function StoryBeats({ story }: { story: string }) {
  useEffect(() => {
    const root = document.getElementById(story);
    if (!root || !("IntersectionObserver" in window)) return;
    const narrow = matchMedia("(max-width: 60rem) and (min-height: 34.01rem)");
    let io: IntersectionObserver | undefined;
    const watch = () => {
      io?.disconnect();
      const line = narrow.matches ? 72 : 52;
      const passed = new Set<number>();
      io = new IntersectionObserver(
        (es) => {
          for (const e of es) {
            const beat = Number((e.target as HTMLElement).dataset.beat);
            if (e.isIntersecting) passed.add(beat);
            else passed.delete(beat);
          }
          root.dataset.step = String(Math.max(0, ...passed));
        },
        { rootMargin: `1000000px 0px -${100 - line}% 0px` },
      );
      for (const el of root.querySelectorAll("[data-beat]")) io.observe(el);
    };
    watch();
    narrow.addEventListener("change", watch);
    return () => {
      io?.disconnect();
      narrow.removeEventListener("change", watch);
    };
  }, [story]);
  return null;
}
