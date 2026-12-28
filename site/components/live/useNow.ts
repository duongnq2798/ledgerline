"use client";

import { useEffect, useState } from "react";

/** The time, ticking every `every` ms while the page is visible. The first render uses `initial`
 * (when the server read the data), so the server's HTML and the browser's agree. */
export function useNow(initial: number, every = 1000): number {
  const [now, setNow] = useState(initial);
  useEffect(() => {
    const tick = () => {
      if (!document.hidden) setNow(Date.now());
    };
    tick();
    const id = window.setInterval(tick, every);
    document.addEventListener("visibilitychange", tick);
    return () => {
      window.clearInterval(id);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [every]);
  return now;
}

/** Whether motion is welcome: false on the server and under prefers-reduced-motion. */
export function useMotion(): boolean {
  const [ok, setOk] = useState(false);
  useEffect(() => {
    const q = matchMedia("(prefers-reduced-motion: reduce)");
    const read = () => setOk(!q.matches);
    read();
    q.addEventListener("change", read);
    return () => q.removeEventListener("change", read);
  }, []);
  return ok;
}
