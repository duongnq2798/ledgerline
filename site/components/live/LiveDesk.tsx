"use client";

import Link from "next/link";
import { memo, useEffect, useMemo, useRef, useState } from "react";
import { byCondition, clockAt, countdown, type Desk, DESK_ROUNDS, type History, everyone, opensAt, schemaName, totals } from "@/lib/desk";
import { APP } from "@/lib/hosts";
import { Cloud } from "./Cloud";
import { colours } from "./color";
import { LongChart } from "./LongChart";
import s from "./LiveDesk.module.css";
import { RoundSheet } from "./RoundSheet";
import { useNow } from "./useNow";

const POLL_MS = 30_000;
const count = (n: number) => n.toLocaleString("en-US");
const two = (n: number) => String(n).padStart(2, "0");
const hhmm = (ms: number) => `${two(new Date(ms).getUTCHours())}:${two(new Date(ms).getUTCMinutes())}`;

const FRESH_MS = 3 * 60_000; // the server reads the index about once a minute
const HURRY_MS = 3000;

/** The answer to show: the new one, but a verdict this page has already read for the same log stays
 * when the new answer could not read it, and drawings stay still while their logs are the same. */
export function merge(old: Desk, next: Desk): Desk {
  if (next.open < old.open) return old;
  const had = new Map(old.chain.map(([r, sha, word]) => [`${r}:${sha}`, word]));
  const said = (w: string | undefined) => w === "MATCH" || w === "MISMATCH";
  const chain = next.chain.map(([r, sha, word]): Desk["chain"][number] => {
    const before = had.get(`${r}:${sha}`);
    return [r, sha, before && said(before) && !said(word) ? before : word];
  });
  const read = (m: Desk["match"]) => m.ok + m.bad;
  const match = next.open === old.open && read(next.match) < read(old.match) ? old.match : next.match;
  const more = next.newest > old.newest || (next.newest === old.newest && (next.rounds.length > old.rounds.length || next.past.length > old.past.length));
  return more ? { ...next, chain, match } : { ...old, fetchedAt: next.fetchedAt, open: next.open, published: next.published, chain, match };
}

/** The newest answer of /api/live, asked again every 30 s while the page is visible. A read that
 * fails keeps what is shown; its age is in the header. The page and the first answer can both come
 * from a cache that nobody has woken for hours, so an old answer is asked for again in seconds, and
 * `settled` is false until an answer is recent or a few tries have shown that none is. */
export function useDesk(initial: Desk): { desk: Desk; fresh: boolean; settled: boolean } {
  const [desk, setDesk] = useState(initial);
  const [fresh, setFresh] = useState(false);
  const [settled, setSettled] = useState(false);
  const shown = useRef(initial);
  useEffect(() => {
    let gone = false;
    let news: number | undefined;
    let hurry: number | undefined;
    let busy = false;
    let caughtUp = false;
    let tries = 0;
    async function read() {
      if (document.hidden || busy) return;
      busy = true;
      let age = Infinity;
      try {
        const res = await fetch("/api/live");
        if (!res.ok) return;
        const next = (await res.json()) as Desk;
        if (gone) return;
        age = Date.now() - Date.parse(next.fetchedAt);
        if (next.open > shown.current.open && caughtUp) {
          // The page was up to date before this answer, so the round opened while it was open.
          setFresh(true);
          window.clearTimeout(news);
          news = window.setTimeout(() => setFresh(false), 60_000);
        }
        shown.current = merge(shown.current, next);
        setDesk(shown.current);
      } catch {
        // The next read may work; what is shown stays, with its time.
      } finally {
        busy = false;
        if (!gone) {
          tries += 1;
          if (age < FRESH_MS) caughtUp = true;
          if (caughtUp || tries >= 4) setSettled(true);
          // A server that has just started reads the day's logs over a few requests.
          const partial = shown.current.rounds.length < Math.min(DESK_ROUNDS, shown.current.published);
          window.clearTimeout(hurry);
          if (tries < (partial ? 10 : caughtUp ? 0 : 4)) hurry = window.setTimeout(read, HURRY_MS);
        }
      }
    }
    function wake() {
      if (document.hidden) return;
      if (Date.now() - Date.parse(shown.current.fetchedAt) > FRESH_MS) {
        // Back after a while: the first answer may be as old as the page, so start over.
        caughtUp = false;
        tries = 0;
        setSettled(false);
      }
      void read();
    }
    void read();
    const id = window.setInterval(read, POLL_MS);
    document.addEventListener("visibilitychange", wake);
    return () => {
      gone = true;
      window.clearInterval(id);
      window.clearTimeout(news);
      window.clearTimeout(hurry);
      document.removeEventListener("visibilitychange", wake);
    };
  }, []);
  return { desk, fresh, settled };
}

function Tiles({ desk, history }: { desk: Desk; history: History }) {
  const now = useNow(Date.parse(desk.fetchedAt));
  const c = clockAt(desk.anchor, desk.open, now);
  const left = c.nextAt - now;
  const period = desk.anchor.delta * 3000;
  const sum = useMemo(() => totals(desk, history), [desk, history]);
  const plus = sum.whole ? "" : "+";
  const lead = desk.rounds.at(-1)!.m.reduce((a, b) => (b[1] > a[1] ? b : a));
  const who = desk.who[lead[0]]!;
  const unread = desk.match.of - desk.match.ok - desk.match.bad;
  return (
    <dl className={s.tiles}>
      <div className={s.tileMain}>
        <dt>Round {c.next} starts in</dt>
        <dd className={s.big}>{countdown(left)}</dd>
        <dd className={s.bar} aria-hidden="true">
          <i style={{ transform: `scaleX(${Math.min(1, Math.max(0, 1 - left / period))})` }} />
        </dd>
        <dd>Its seed needs drand pulse {count(c.nextPulse)}, which does not exist yet</dd>
      </div>
      <div>
        <dt>drand pulse now</dt>
        <dd className={s.num}>{count(c.pulse)}</dd>
        <dd>A new one every 3 s, {count(c.nextPulse - c.pulse)} to go</dd>
      </div>
      <div>
        <dt>Valid answers scored</dt>
        <dd className={s.num}>
          {count(sum.answers)}
          {plus}
        </dd>
        <dd>
          Of {count(sum.asked)}
          {plus} requests, each with exact truth
        </dd>
      </div>
      <div>
        <dt>Rounds published</dt>
        <dd className={s.num}>{count(desk.published)}</dd>
        <dd>
          {desk.first} to {desk.open}
          {desk.open - desk.first + 1 === desk.published && ", no gap"}
        </dd>
      </div>
      <div>
        <dt>Validator&rsquo;s self-check</dt>
        <dd className={s.num}>{unread === desk.match.of ? "·" : `${desk.match.ok}/${desk.match.of}`}</dd>
        <dd>
          {unread === desk.match.of ? (
            "Reading the verdicts"
          ) : (
            <>
              <code>MATCH</code>, {desk.match.bad} <code>MISMATCH</code>
              {unread > 0 && `, ${unread} not read yet`}
            </>
          )}
        </dd>
      </div>
      <div>
        <dt>Top skill</dt>
        <dd className={s.num}>{(lead[1] / 10_000).toFixed(4)}</dd>
        <dd>
          uid {who.uid} {who.name}. 0 is plain OCR, 1 is perfect
        </dd>
      </div>
    </dl>
  );
}

/** Rounds as links of one chain: public logs that name the log before them, rounds whose log is
 * still sealed, and the round that has not started. */
export function Chain({ desk }: { desk: Desk }) {
  const now = useNow(Date.parse(desk.fetchedAt));
  const c = clockAt(desk.anchor, desk.open, now);
  const strip = useRef<HTMLOListElement>(null);
  useEffect(() => {
    // On a narrow screen the strip scrolls: start where public meets sealed.
    const el = strip.current;
    const seam = el?.querySelector<HTMLElement>("[data-seam]");
    if (el && seam) el.scrollLeft = seam.offsetLeft - el.clientWidth / 2;
  }, []);
  return (
    <div className={s.chainWrap}>
      <ol ref={strip} className={s.chain} aria-label="Rounds: public, sealed and next" tabIndex={0}>
        {desk.chain.map(([round, sha, word], i) => (
          <li key={round} className={s.open} data-seam={i === desk.chain.length - 1 || undefined}>
            <a href={`/rounds/${round}`}>
              <b>{round}</b>
              <span className={s.word} data-word={word}>
                {word === "MATCH" ? "✓ MATCH" : word === "MISMATCH" ? word : word === "NOT CHECKED" ? "checking" : "reading"}
              </span>
              <code>{sha.slice(0, 10)}</code>
            </a>
          </li>
        ))}
        {c.sealed.map((round) => {
          const at = opensAt(desk.anchor, round);
          return (
            <li key={round} className={s.sealed}>
              <b>{round}</b>
              <span>sealed</span>
              <span>{at > now ? `until ~${hhmm(at)}` : "opening"}</span>
            </li>
          );
        })}
        <li className={s.next}>
          <b>{c.next}</b>
          <span>next</span>
          <span>{countdown(c.nextAt - now)}</span>
        </li>
      </ol>
      <p className={s.foot}>
        Each public log carries the hash of the log before it. A round stays sealed for about 2.5 hours, then its whole log opens.
        Times in UTC.
      </p>
    </div>
  );
}

export function Status({ desk, fresh, settled }: { desk: Desk; fresh: boolean; settled: boolean }) {
  const now = useNow(Date.parse(desk.fetchedAt));
  const { late } = clockAt(desk.anchor, desk.open, now);
  const age = Math.max(0, Math.round((now - Date.parse(desk.fetchedAt)) / 1000));
  const stale = age > 600;
  const ok = !late && !stale;
  if (!ok && !settled)
    return (
      <p className={s.status} data-ok="wait">
        <i aria-hidden="true" />
        <b>Updating</b>
        <span>asking for the newest round</span>
      </p>
    );
  return (
    <p className={s.status} data-ok={ok}>
      <i aria-hidden="true" />
      <b>{ok ? "Live" : "Behind"}</b>
      <span>
        {late ? `newest public round is ${late} behind the clock` : fresh ? `round ${desk.open} just opened` : `read ${age < 60 ? `${age} s` : `${Math.floor(age / 60)} min`} ago`}
      </span>
    </p>
  );
}

export function Conditions({ desk }: { desk: Desk }) {
  const { schemas, tiers, cell } = useMemo(() => byCondition(desk), [desk]);
  if (schemas.length === 0) return null;
  return (
    <section className={`${s.card} ${s.cond}`} aria-labelledby="desk-cond">
      <div className={s.cardHead}>
        <div>
          <h3 id="desk-cond">By document and condition</h3>
          <p>Mean score of the miners with skill, our copies left out, over {desk.rounds.length} rounds. Hard documents leave the most room to win.</p>
        </div>
      </div>
      <table className={s.heat}>
        <thead>
          <tr>
            <td />
            {tiers.map((t) => (
              <th key={t} scope="col">
                {t}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {schemas.map((x) => (
            <tr key={x}>
              <th scope="row">{schemaName(x)}</th>
              {tiers.map((t) => {
                const v = cell(x, t);
                // The scale starts at 0.5, where a reader with skill rarely falls, so the hard column spreads.
                const heat = v ? Math.max(0, Math.min(1, (v.mean - 0.5) / 0.5)) : 0;
                return (
                  <td key={t} style={v ? { background: `color-mix(in oklab, #FC6B33 ${Math.round(12 + heat * 88)}%, #1B1815)`, color: heat > 0.72 ? "#000" : "#fff" } : undefined}>
                    {v ? (
                      <>
                        <b>{v.mean.toFixed(3)}</b>
                        <span>{v.n} asked</span>
                      </>
                    ) : (
                      "·"
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Params({ desk }: { desk: Desk }) {
  const p = desk.params;
  const formula = desk.rounds.at(-1)!.f;
  const hashes: [string, string][] = [
    ["Seed", p.seed],
    ["drand randomness", p.randomness],
    ["Chain value", p.chainValue],
    ["Previous log", p.prevLogHash],
  ];
  return (
    <section className={`${s.card} ${s.params}`} aria-labelledby="desk-params">
      <div className={s.cardHead}>
        <div>
          <h3 id="desk-params">Round {desk.newest} as logged</h3>
          <p>
            Formula <code>{formula}</code>
          </p>
        </div>
        <Link className={s.ctl} href={`/rounds/${desk.newest}#yourself`}>
          Recompute it
        </Link>
      </div>
      <dl className={s.hashes}>
        {hashes
          .filter(([, v]) => v !== "")
          .map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>
                <code>{v}</code>
              </dd>
            </div>
          ))}
      </dl>
      <dl className={s.facts}>
        {p.commitBlock !== null && (
          <div>
            <dt>Previous log committed</dt>
            <dd>block {count(p.commitBlock)}</dd>
          </div>
        )}
        {p.list.map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      <p className={s.foot}>
        <Link href="/docs/scoring">How the scoring rules work</Link>
      </p>
    </section>
  );
}

interface Drawn {
  desk: Desk;
  paint: ReadonlyMap<string, string>;
}
/** merge() hands on the same `rounds` while the logs are the same, so the large panels are drawn
 * again only for a new log, not for every answer of /api/live. */
const sameLogs = (a: Drawn, b: Drawn) => a.desk.rounds === b.desk.rounds && a.paint === b.paint;
export const Chart = memo(LongChart, sameLogs);
export const Dots = memo(Cloud, sameLogs);
export const Sheet = memo(RoundSheet, sameLogs);

/** The home page's live desk: the subnet as its public logs show it, now. */
export function LiveDesk({ initial, history }: { initial: Desk; history: History }) {
  const { desk, fresh, settled } = useDesk(initial);
  const paint = useMemo(() => colours(everyone(desk, history)), [desk.rounds, history]);
  const [all, setAll] = useState(false); // on a phone three panels wait behind a button
  return (
    <>
      <div className={s.head}>
        <div>
          <h2 id="h-live">The subnet, right now</h2>
          <p>
            Every 30 minutes the validator makes 8 new documents, asks every miner to read them, and scores the answers. Scores and
            shares come from the public round logs, the clock from the schedule committed on chain.{" "}
            <a href={APP}>Open the dashboard</a>
          </p>
        </div>
        <Status desk={desk} fresh={fresh} settled={settled} />
      </div>
      <Tiles desk={desk} history={history} />
      <Chain desk={desk} />
      <div className={s.grid} data-all={all}>
        <Chart desk={desk} history={history} paint={paint} />
        <Sheet desk={desk} paint={paint} />
        <button className={`${s.ctl} ${s.more}`} type="button" aria-expanded={all} aria-controls="desk-more" onClick={() => setAll(!all)}>
          {all ? "Show fewer panels" : "Show three more panels"}
        </button>
        <div id="desk-more" className={s.rest}>
          <Dots desk={desk} paint={paint} />
          <Conditions desk={desk} />
          <Params desk={desk} />
        </div>
      </div>
    </>
  );
}
