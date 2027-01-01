"use client";

import { useEffect } from "react";

/** Writes the beat in the middle of the reading area onto the story (data-step); the CSS moves the
 * page. It draws nothing and keeps no state, so scrolling never renders React. On a phone the page
 * covers the top of the screen, so the line that decides sits lower. */
export function StoryBeats({ story }: { story: string }) {
  useEffect(() => {
    const root = document.getElementById(story);
    if (!root || !("IntersectionObserver" in window)) return;
    const narrow = matchMedia("(max-width: 60rem)");
    let io: IntersectionObserver | undefined;
    const watch = () => {
      io?.disconnect();
      const line = narrow.matches ? 72 : 52;
      io = new IntersectionObserver(
        (es) => {
          for (const e of es) if (e.isIntersecting) root.dataset.step = (e.target as HTMLElement).dataset.beat;
        },
        { rootMargin: `-${line}% 0px -${100 - line}% 0px` },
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
