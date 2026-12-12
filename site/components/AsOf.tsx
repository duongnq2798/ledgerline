"use client";

import { useSyncExternalStore } from "react";
import { ageOf, asOfParts, isStale, provenanceLine, STALE_MS, staleNote } from "@/lib/format";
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
 * "checked" for a read that failed), then `end` (the punctuation that closes the sentence); in
 * the browser it adds the age, and says "stale" in the pending colour once the data is older than
 * 10 minutes (spec §6). A cached page cannot know its own age, so only the browser can say this.
 * The age box holds no padding and follows an ordinary space, so a wrapped age starts at the
 * margin (F19). The age is not announced as it ticks: there is no live region. */
export function AsOf({ at, end = ".", verb = "fetched" }: { at: string; end?: string; verb?: string }) {
  const now = useSyncExternalStore(subscribe, clientNow, serverNow);
  const age = now === null ? null : ageOf(at, now);
  const { head, tail } = asOfParts(verb, at, age, end);
  return (
    <span className={age?.stale ? s.stale : undefined}>
      <span className={s.nowrap}>{head}</span>{" "}
      <span className={s.age}>
        <span className={s.sizer} aria-hidden="true">
          {WIDEST}
          {end}
        </span>
        <span className={s.real}>{tail}</span>
      </span>
    </span>
  );
}

/** The provenance line of a live block (spec §3.2), and an inline note for each stale source.
 * `renderedAt` is the server's render time: the first paint and hydration use it, then the
 * browser's own clock takes over, so a cached page still turns "Stale" when it is. */
export function LiveLine({
  at,
  sources,
  renderedAt,
}: {
  at: string;
  sources: { label: string; fetchedAt: string }[];
  renderedAt: number;
}) {
  const now = new Date(useSyncExternalStore(subscribe, clientNow, () => renderedAt));
  // A source fetched at the line's own time is already covered by the line.
  const stale = sources.filter((x) => x.fetchedAt !== at && isStale(x.fetchedAt, now, STALE_MS));
  return (
    <>
      <span className={isStale(at, now, STALE_MS) ? s.stale : undefined}>{provenanceLine(at, sources.length, now)}</span>
      {stale.map((x) => (
        <span key={x.label} className={`${s.stale} ${s.note}`}>
          {staleNote(x.label, x.fetchedAt, now)}
        </span>
      ))}
    </>
  );
}
