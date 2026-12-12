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

/** The longest age text there can be (a stale one is at least 10 minutes old, so shorter). It
 * is printed invisibly so the line is as wide before the browser knows the age as after. */
const WIDEST = "(less than a minute ago)";

/** "fetched 2026-12-11 10:04 UTC" on the server (`verb` names what happened at that time, e.g.
 * "checked" for a read that failed), then `end` (the punctuation that closes the
 * sentence, kept inside the reserved box so no gap opens before it); in the browser it adds the age, and says
 * "stale" in the pending colour once the data is older than 10 minutes (spec §6). A cached page
 * cannot know its own age, so only the browser can say this. */
export function AsOf({ at, end = ".", verb = "fetched" }: { at: string; end?: string; verb?: string }) {
  const now = useSyncExternalStore(subscribe, clientNow, serverNow);
  const age = now === null ? null : ageOf(at, now);
  return (
    <span className={age?.stale ? s.stale : undefined}>
      <span className={s.nowrap}>
        {verb} {formatUtc(at)}
      </span>
      <span className={s.age}>
        <span className={s.sizer} aria-hidden="true">
          {WIDEST}
          {end}
        </span>
        <span className={age ? `${s.real} ${s.spaced}` : s.real}>
          {age && (age.stale ? `(stale: ${age.text})` : `(${age.text})`)}
          {end}
        </span>
      </span>
    </span>
  );
}
