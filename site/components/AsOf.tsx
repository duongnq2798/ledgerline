"use client";

import { useSyncExternalStore } from "react";
import { ageOf, formatUtc } from "@/lib/format";
import s from "./AsOf.module.css";

const TICK_MS = 30_000;
const subscribe = (tick: () => void) => {
  const t = window.setInterval(tick, TICK_MS);
  return () => window.clearInterval(t);
};
const clientNow = () => Math.floor(Date.now() / TICK_MS) * TICK_MS;
const serverNow = () => null;

/** "fetched 2026-12-11 10:04 UTC" on the server; in the browser it adds the age, and says
 * "stale" in the pending colour once the data is older than 10 minutes (spec §6). A cached page
 * cannot know its own age, so only the browser can say this. */
export function AsOf({ at }: { at: string }) {
  const now = useSyncExternalStore(subscribe, clientNow, serverNow);
  const age = now === null ? null : ageOf(at, now);
  return (
    <span className={age?.stale ? s.stale : undefined}>
      fetched {formatUtc(at)}
      {age && (age.stale ? `, stale: ${age.text}` : `, ${age.text}`)}
    </span>
  );
}
