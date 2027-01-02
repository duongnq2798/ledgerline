"use client";

import Link from "next/link";
import { type ReactNode, useMemo } from "react";
import { CopyButton } from "@/components/CopyButton";
import { full } from "@/components/live/codes";
import { Chart } from "@/components/live/LiveDesk";
import d from "@/components/live/LiveDesk.module.css";
import { useNow } from "@/components/live/useNow";
import { clockAt, type DeskRound, opensAt, roundTime, type Who } from "@/lib/desk";
import { MINERS } from "@/lib/hosts";
import { aboutMiner, failure, findMiner, firstPlace, FREE_S, gapsOf, groupsOf, LATE_S, meaning, meanOf, median, minerHref, ordinal, pctOf, type SheetRow, sheetOf, silent, type Speed, SPEED_ROUNDS, speedOf, tally, type Tally } from "@/lib/miners";
import { AnswerSheet } from "./AnswerSheet";
import s from "./App.module.css";
import { useLive } from "./DeskProvider";

const RECENT = 12; // rows of the last table
const PLURAL: Record<string, string> = { receipt: "receipts", export: "export invoices", "e-invoice": "e-invoices" };
const rounds = (n: number) => `${n} ${n === 1 ? "round" : "rounds"}`;
const two = (n: number) => String(n).padStart(2, "0");
const hhmm = (ms: number) => `${two(new Date(ms).getUTCHours())}:${two(new Date(ms).getUTCMinutes())}`;

function Head({ who, children }: { who: Who; children?: ReactNode }) {
  const { paint } = useLive();
  return (
    <div className={s.head}>
      <div>
        <h1>
          <i className={s.bigSwatch} style={{ background: paint.get(who.hotkey), opacity: who.kind === "copy" ? 0.45 : 1 }} aria-hidden="true" />
          uid {who.uid} <small>{who.name}</small>
        </h1>
        <p className={s.headText}>{aboutMiner(who)}</p>
        <p className={s.hotkey}>
          <code>{who.hotkey}</code>
          <CopyButton text={who.hotkey} label={`the hotkey of uid ${who.uid}`} floating icon />
        </p>
      </div>
      {children}
    </div>
  );
}

function Failures({ t }: { t: Tally }) {
  const bad = t.asked - t.valid;
  return (
    <section className={`${d.card} ${s.half}`} aria-labelledby="failures">
      <div className={d.cardHead}>
        <div>
          <h2 id="failures" className={s.cardTitle}>
            {bad} of {t.asked} answers failed
          </h2>
          <p>A failed answer scores 0, whatever the miner read.</p>
        </div>
      </div>
      <ul className={s.reasons}>
          {t.reasons.map((r) => (
            <li key={r.code}>
              <b>{r.n}</b>
              <span>
                <code>
                  {full(r.code)}
                  {r.docs && `, on ${r.docs.map((x) => PLURAL[x] ?? x).join(" and ")} only`}
                </code>
                {meaning(r.code, r.median)}.
              </span>
            </li>
          ))}
      </ul>
      <p className={`${d.foot} ${s.cardFoot}`}>
        <a href="/docs/troubleshooting">How to fix each of these</a>
      </p>
    </section>
  );
}

function SpeedCard({ t, v, colour }: { t: Tally; v: Speed; colour: string }) {
  const top = Math.max(1, ...v.bins);
  const used = Math.min(SPEED_ROUNDS, t.rounds);
  return (
    <section className={`${d.card} ${s.half}`} aria-labelledby="speed">
      <div className={d.cardHead}>
        <div>
          <h2 id="speed" className={s.cardTitle}>
            {silent(t.reasons) && t.valid === 0 ? "No reply reached the validator" : t.valid === 0 ? "It replies in time, but no answer is valid" : v.factor === 1 ? "Speed costs it nothing" : `Speed costs it ${((1 - v.factor) * 100).toFixed(1)}% of its skill`}
          </h2>
          <p>
            The median of its last {rounds(used)} is {v.median === null ? "not known" : `${v.median.toFixed(2)} s`}. Up to {FREE_S} s is free; at {LATE_S} s skill drops by 5%.
          </p>
        </div>
      </div>
      <div className={s.speed} role="img" aria-label={`How long ${t.asked} requests took. ${v.bins.slice(0, FREE_S).reduce((a, b) => a + b, 0)} were done within ${FREE_S} seconds.`}>
        {v.bins.map((n, i) => (
          <i key={i} data-late={i >= FREE_S || undefined} title={`${i} to ${i + 1} s: ${n}`}>
            <b style={{ height: n === 0 ? 0 : `max(2px, ${(n / top) * 100}%)`, background: i < FREE_S ? colour : undefined }} />
          </i>
        ))}
        {v.median !== null && <span className={s.speedMark} data-flip={v.median > LATE_S * 0.75 || undefined} style={{ left: `${Math.min(100, (v.median / LATE_S) * 100)}%` }}>median</span>}
      </div>
      <div className={s.speedAxis} aria-hidden="true">
        {[0, 4, 8, 12, 16, 20].map((x) => (
          <span key={x} style={{ left: `${(x / LATE_S) * 100}%` }}>
            {x} s
          </span>
        ))}
      </div>
      <p className={`${d.foot} ${s.cardFoot}`}>
        All {t.asked} requests of {rounds(t.rounds)}, by how long each took. One without an answer in time counts as {LATE_S} s. The dashed line covers the last {rounds(used)}.
      </p>
    </section>
  );
}

function Recent({ t }: { t: Tally }) {
  const { desk } = useLive();
  const turns = t.turns.slice(-RECENT).reverse();
  return (
    <section className={`${d.card} ${s.boardCard}`} aria-labelledby="recent">
      <div className={d.cardHead}>
        <div>
          <h2 id="recent" className={s.cardTitle}>
            The last {turns.length} rounds
          </h2>
          <p>Each links to its full log, where anyone can recompute the score.</p>
        </div>
      </div>
      <table className={`${s.board} ${s.ledger}`}>
        <caption className="visually-hidden">Newest round first</caption>
        <thead>
          <tr>
            <th scope="col">Round</th>
            <th scope="col">Started, UTC</th>
            <th scope="col">Mean score</th>
            <th scope="col">Valid answers</th>
            <th scope="col">Median time</th>
            <th scope="col">Skill</th>
            <th scope="col">Share</th>
          </tr>
        </thead>
        <tbody>
          {turns.map(({ round, m }) => {
            const n = m?.[4].length ?? 0;
            const valid = m ? m[4].filter((_, i) => failure(m, i) === "").length : 0;
            return (
              <tr key={round.r} data-first>
                <th scope="row">
                  <a href={`/rounds/${round.r}`}>
                    <b>{round.r}</b>
                  </a>
                  <small className={s.phoneOnly}>{hhmm(roundTime(desk.anchor, round.r))} UTC</small>
                </th>
                <td data-label="Started, UTC">
                  {hhmm(roundTime(desk.anchor, round.r))}
                </td>
                {m ? (
                  <>
                    <td data-label="Mean score">{meanOf(m[4].reduce((a, b) => a + b, 0) / n / 1000)}</td>
                    <td data-label="Valid answers">
                      {valid}/{n}
                    </td>
                    <td data-label="Median time">{(median(m[5])! / 100).toFixed(1)} s</td>
                    <td data-label="Skill">{(m[1] / 10_000).toFixed(4)}</td>
                    <td data-label="Share">{pctOf(m[2] / 1_000_000)}</td>
                  </>
                ) : (
                  <td colSpan={5} data-label="Asked">
                    not in this round
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

/** Where the points go, largest first, and when a change would show: the two questions an operator
 * comes with. Every figure is from the sheet below it. */
function Next({ t, rows, me, last }: { t: Tally; rows: SheetRow[]; me: Who; last: DeskRound }) {
  const { desk } = useLive();
  const c = clockAt(desk.anchor, desk.open, useNow(Date.parse(desk.fetchedAt), 10_000));
  const gaps = t.valid === 0 ? [] : gapsOf(rows);
  const bad = t.asked - t.valid;
  return (
    <section className={`${d.card} ${s.next}`} aria-labelledby="next">
      <h2 id="next" className={s.cardTitle}>
        {t.valid === 0 ? "Nothing counts right now" : bad === 0 && gaps.length === 0 ? "Level with the best on every document" : "Where it loses points"}
      </h2>
      <ul>
        {t.valid === 0 ? (
          <li>
            <b>Fix the failures first.</b> All {t.asked} requests failed, so each scored 0. <a href="#failures">See the reasons</a>
          </li>
        ) : (
          bad > 0 && (
            <li>
              <b>
                {bad} failed {bad === 1 ? "answer" : "answers"}.
              </b>{" "}
              Each scores 0. The valid ones alone average {meanOf(t.read)}, not {meanOf(t.score)}. <a href="#failures">See the reasons</a>
            </li>
          )
        )}
        {gaps.length > 0 && (
          <li>
            <b>Reading.</b> Furthest behind the best miner on{" "}
            {gaps.map((r, i) => (
              <span key={r.key}>
                {i > 0 && "; "}
                {r.doc} {r.tier}, {meanOf(r.mean)} against {meanOf(r.best!.mean)}
                {r.best!.who.uid !== me.uid && ` for uid ${r.best!.who.uid}`}
              </span>
            ))}
            .
          </li>
        )}
        <li>
          <b>When a change shows.</b> Round {last.r} ran at {hhmm(roundTime(desk.anchor, last.r))} UTC, and logs open about 2.5 hours after a round. A change made now shows from
          round {c.next}, at about {hhmm(opensAt(desk.anchor, c.next))} UTC.
        </li>
      </ul>
    </section>
  );
}

function LiveMiner({ who, at, last }: { who: Who; at: number; last: DeskRound }) {
  const { desk, history, paint } = useLive();
  const t = useMemo(() => tally(desk, at), [desk.rounds, desk.who, at]);
  const groups = useMemo(() => groupsOf(desk, last), [desk.rounds, desk.who, last]);
  const group = groups.find((g) => g.members.some((m) => m.at === at))!;
  const me = group.members.find((m) => m.at === at)!;
  const others = group.members.filter((m) => m.at !== at);
  const paid = groups.filter((g) => g.share > 0).length;
  const first = useMemo(() => firstPlace(groups), [groups]);
  const rows = useMemo(() => sheetOf(desk, at), [desk.rounds, desk.who, at]);
  const speed = useMemo(() => speedOf(t.turns), [t]);
  return (
    <>
      <Head who={who}>
        <div className={s.total}>
          <p className={s.totalLabel}>Its share after round {last.r}</p>
          <p className={s.totalValue}>{pctOf(me.share)}</p>
          <span className={s.doubleRule} aria-hidden="true">
            <i style={{ transform: `scaleX(${me.share})` }} />
          </span>
          <p className={s.totalNote}>
            {group.place !== null
              ? `${others.length > 0 ? `Linked with ${others.length} more; together they earn ${pctOf(group.share)}, the` : "The"} ${group.place === 1 ? "largest" : `${ordinal(group.place)} largest`} of ${paid} shares. `
              : group.skill === 0
                ? "A skill of 0.02 or less counts as 0 and earns no share. "
                : "No share in this round. "}
            {first && group.place !== null && `${first === group ? "It holds" : `uid ${first.lead.uid} holds`} first place, worth 40%. The other 60% is split by skill cubed. `}
            <a href="/docs/scoring#4-from-skill-to-weight">How shares work</a>
          </p>
        </div>
      </Head>
      {last.r !== desk.newest && (
        <p className={s.note} role="status">
          Not in round {desk.newest}, the newest with a public log. Its last one is round {last.r}.
        </p>
      )}
      <dl className={s.facts}>
        <div>
          <dt>Skill</dt>
          <dd>{me.skill.toFixed(4)}</dd>
          <dd>moving average, about 10 rounds; 0 is plain OCR, 1 is perfect</dd>
        </div>
        <div>
          <dt>Mean score</dt>
          <dd>{meanOf(t.score)}</dd>
          <dd>
            over {rounds(t.rounds)}; plain OCR gets {meanOf(t.base)}
          </dd>
        </div>
        <div>
          <dt>Valid answers</dt>
          <dd>
            {t.valid}/{t.asked}
          </dd>
          <dd>{t.perfect} with a full score</dd>
        </div>
        <div>
          <dt>Median time</dt>
          <dd>{speed.median!.toFixed(2)} s</dd>
          <dd>
            over its last {rounds(Math.min(SPEED_ROUNDS, t.rounds))}; up to {FREE_S} s is free
          </dd>
        </div>
        <div>
          <dt>Payment group</dt>
          <dd>{others.length === 0 ? "Alone" : `${group.members.length} as one`}</dd>
          <dd>
            {others.length === 0 ? (
              "not linked to another miner"
            ) : (
              <>
                linked with uid{" "}
                {others.map((m, i) => (
                  <span key={m.at}>
                    {i > 0 && ", "}
                    <Link href={minerHref(m.who.uid)}>{m.who.uid}</Link>
                  </span>
                ))}
                : same coldkey, matching answers or the same rare mistakes
              </>
            )}
          </dd>
        </div>
      </dl>
      {who.kind !== "floor" && <Next t={t} rows={rows} me={who} last={last} />}
      <AnswerSheet desk={desk} at={at} tally={t} rows={rows} />
      <div className={`${d.grid} ${s.stack} ${t.reasons.length > 0 ? s.halves : s.whole}`}>
        {t.reasons.length > 0 && <Failures t={t} />}
        <SpeedCard t={t} v={speed} colour={paint.get(who.hotkey)!} />
      </div>
      <div className={`${d.grid} ${s.stack} ${s.whole}`}>
        <Chart desk={desk} history={history} paint={paint} focus={who} />
      </div>
      <Recent t={t} />
    </>
  );
}

/** One miner: what it earns, every answer behind that, and what would raise it. */
export function MinerSheet({ uid }: { uid: number }) {
  const { desk, history, paint } = useLive();
  const found = useMemo(() => findMiner(desk, history, uid), [desk.rounds, desk.who, desk.past, history, uid]);
  if (found.kind === "live") return <LiveMiner who={found.who} at={found.at} last={found.last} />;
  if (found.kind === "past")
    return (
      <>
        <Head who={found.who} />
        <p className={s.note}>
          Last asked in round {found.last}. The detailed pages cover the last {desk.rounds.length} rounds, so only its record is left.
        </p>
        <div className={`${d.grid} ${s.stack} ${s.whole}`}>
          <Chart desk={desk} history={history} paint={paint} focus={found.who} />
        </div>
      </>
    );
  return (
    <>
      <div className={s.head}>
        <div>
          <h1>uid {uid}</h1>
          <p className={s.headText}>
            {uid === 0 ? "The subnet owner’s uid, which runs the validator. It is never asked and never paid." : `This uid is in none of the last ${desk.rounds.length} public rounds.`}
          </p>
        </div>
      </div>
      <div className={`${d.card} ${s.empty}`}>
        {uid !== 0 && (
          <>
            <h2>Just registered?</h2>
            <p>The validator asks every miner in each round, every 30 minutes. A round’s log opens about 2.5 hours later, and your answers appear here with it.</p>
          </>
        )}
        <p>
          {uid !== 0 && <a href="/docs/troubleshooting">What to check while you wait</a>}
          <Link href={MINERS}>See all miners</Link>
        </p>
      </div>
    </>
  );
}
