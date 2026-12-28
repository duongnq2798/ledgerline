"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { byCondition, clockAt, countdown, type Desk, type History, everyone, opensAt, schemaName } from "@/lib/desk";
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

/** The newest answer of /api/live, asked again every 30 s while the page is visible. A read that
 * fails keeps what is shown; its age is in the header. */
function useDesk(initial: Desk): { desk: Desk; fresh: boolean } {
  const [desk, setDesk] = useState(initial);
  const [fresh, setFresh] = useState(false);
  const newest = useRef(initial.newest);
  useEffect(() => {
    let gone = false;
    let timer: number | undefined;
    let busy = false;
    async function read() {
      if (document.hidden || busy) return;
      busy = true;
      try {
        const res = await fetch("/api/live");
        if (!res.ok) return;
        const next = (await res.json()) as Desk;
        if (gone || next.newest < newest.current) return;
        if (next.newest > newest.current) {
          newest.current = next.newest;
          setFresh(true);
          window.clearTimeout(timer);
          timer = window.setTimeout(() => setFresh(false), 60_000);
          setDesk(next);
        } else setDesk((d) => (d.rounds.length === next.rounds.length ? { ...next, rounds: d.rounds, who: d.who } : next)); // same logs: keep the drawings still
      } catch {
        // The next read may work; what is shown stays, with its time.
      } finally {
        busy = false;
      }
    }
    void read();
    const id = window.setInterval(read, POLL_MS);
    document.addEventListener("visibilitychange", read);
    return () => {
      gone = true;
      window.clearInterval(id);
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", read);
    };
  }, []);
  return { desk, fresh };
}

function Tiles({ desk, history }: { desk: Desk; history: History }) {
  const now = useNow(Date.parse(desk.fetchedAt));
  const c = clockAt(desk.anchor, desk.newest, now);
  const left = c.nextAt - now;
  const period = desk.anchor.delta * 3000;
  // The history file counts every answer up to its last round; the live rounds after it add theirs.
  const joined = desk.rounds[0]!.r <= history.to + 1;
  const answers = history.answers + desk.rounds.filter((r) => r.r > history.to).reduce((a, r) => a + r.m.length * r.d.length, 0);
  const lead = desk.rounds.at(-1)!.m.reduce((a, b) => (b[1] > a[1] ? b : a));
  const who = desk.who[lead[0]]!;
  const read = desk.match.ok + desk.match.bad; // a verdict that could not be read counts as neither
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
        <dt>Answers scored</dt>
        <dd className={s.num}>{joined ? count(answers) : `${count(history.answers)}+`}</dd>
        <dd>On {count(desk.published * 8)} documents with exact truth</dd>
      </div>
      <div>
        <dt>Rounds published</dt>
        <dd className={s.num}>{count(desk.published)}</dd>
        <dd>
          {desk.first} to {desk.newest}
          {desk.newest - desk.first + 1 === desk.published && ", no gap"}
        </dd>
      </div>
      <div>
        <dt>Recomputed</dt>
        <dd className={s.num}>{read === 0 ? "·" : `${desk.match.ok}/${read}`}</dd>
        <dd>
          {read === 0 ? (
            "Reading the verdicts"
          ) : (
            <>
              <code>MATCH</code>, {desk.match.bad} <code>MISMATCH</code>, newest rounds
            </>
          )}
        </dd>
      </div>
      <div>
        <dt>Top skill</dt>
        <dd className={s.num}>{(lead[1] / 10_000).toFixed(4)}</dd>
        <dd>
          uid {who.uid} {who.name}
        </dd>
      </div>
    </dl>
  );
}

/** Rounds as links of one chain: public logs that name the log before them, rounds whose log is
 * still sealed, and the round that has not started. */
function Chain({ desk }: { desk: Desk }) {
  const now = useNow(Date.parse(desk.fetchedAt));
  const c = clockAt(desk.anchor, desk.newest, now);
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
        Each public log carries the hash of the log before it. A round stays sealed for two tempos, then its whole log opens.
        Times in UTC.
      </p>
    </div>
  );
}

function Status({ desk, fresh }: { desk: Desk; fresh: boolean }) {
  const now = useNow(Date.parse(desk.fetchedAt));
  const { late } = clockAt(desk.anchor, desk.newest, now);
  const age = Math.max(0, Math.round((now - Date.parse(desk.fetchedAt)) / 1000));
  const stale = age > 600;
  const ok = !late && !stale;
  return (
    <p className={s.status} data-ok={ok}>
      <i aria-hidden="true" />
      <b>{ok ? "Live" : "Behind"}</b>
      <span>
        {late ? `newest public round is ${late} behind the clock` : fresh ? `round ${desk.newest} just opened` : `read ${age < 60 ? `${age} s` : `${Math.floor(age / 60)} min`} ago`}
      </span>
    </p>
  );
}

function Conditions({ desk }: { desk: Desk }) {
  const { schemas, tiers, cell } = useMemo(() => byCondition(desk), [desk]);
  if (schemas.length === 0) return null;
  return (
    <section className={`${s.card} ${s.cond}`} aria-labelledby="desk-cond">
      <div className={s.cardHead}>
        <div>
          <h3 id="desk-cond">By document and condition</h3>
          <p>Mean score of the miners with skill over {desk.rounds.length} rounds. Hard documents leave the most room to win.</p>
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
                // The scale starts at 0.8 so the differences between conditions can be seen.
                const heat = v ? Math.max(0, Math.min(1, (v.mean - 0.8) / 0.2)) : 0;
                return (
                  <td key={t} style={v ? { background: `color-mix(in oklab, #FC6B33 ${Math.round(heat > 0.35 ? 70 + heat * 30 : 18 + heat * 60)}%, #1B1815)`, color: heat > 0.35 ? "#14110F" : "#F2EEE6" } : undefined}>
                    {v ? (
                      <>
                        <b>{v.mean.toFixed(3)}</b>
                        <span>{v.n} read</span>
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
        <Link className={s.ctl} href="/verify">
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
            <dt>Committed on chain</dt>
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
    </section>
  );
}

/** The home page's live desk: the subnet as its public logs show it, now. */
export function LiveDesk({ initial, history }: { initial: Desk; history: History }) {
  const { desk, fresh } = useDesk(initial);
  const paint = useMemo(() => colours(everyone(desk, history)), [desk, history]);
  return (
    <>
      <div className={s.head}>
        <div>
          <h2 id="h-live">The subnet, right now</h2>
          <p>
            Every 30 minutes the validator makes 8 new documents, asks every miner to read them, and scores the answers. Every number
            here comes from the public round logs.
          </p>
        </div>
        <Status desk={desk} fresh={fresh} />
      </div>
      <Tiles desk={desk} history={history} />
      <Chain desk={desk} />
      <div className={s.grid}>
        <LongChart desk={desk} history={history} paint={paint} />
        <Cloud desk={desk} paint={paint} />
      </div>
      <RoundSheet desk={desk} paint={paint} />
      <div className={s.grid2}>
        <Conditions desk={desk} />
        <Params desk={desk} />
      </div>
    </>
  );
}
