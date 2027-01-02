"use client";

import Link from "next/link";
import { useMemo } from "react";
import { Chain, Chart, Conditions, Dots, Sheet } from "@/components/live/LiveDesk";
import d from "@/components/live/LiveDesk.module.css";
import { useNow } from "@/components/live/useNow";
import { clockAt, countdown, totals } from "@/lib/desk";
import { MINERS } from "@/lib/hosts";
import { type Group, groupsOf, minerHref, pctOf } from "@/lib/miners";
import s from "./App.module.css";
import { useLive } from "./DeskProvider";

const count = (n: number) => n.toLocaleString("en-US");

/** The countdown to the next round, over the double rule an accountant draws under a total; the
 * upper rule fills as the round comes near. */
function NextRound() {
  const { desk } = useLive();
  const now = useNow(Date.parse(desk.fetchedAt));
  const c = clockAt(desk.anchor, desk.open, now);
  const left = c.nextAt - now;
  const done = Math.min(1, Math.max(0, 1 - left / (desk.anchor.delta * 3000)));
  return (
    <div className={s.total}>
      <p className={s.totalLabel}>Round {c.next} starts in</p>
      <p className={s.totalValue}>{countdown(left)}</p>
      <span className={s.doubleRule} aria-hidden="true">
        <i style={{ transform: `scaleX(${done})` }} />
      </span>
      <p className={s.totalNote}>Its documents come from a public random number that does not exist yet: drand pulse {count(c.nextPulse)}</p>
    </div>
  );
}

const others = (g: Group): string => {
  const n = g.members.length - 1;
  const copies = g.members.slice(1).every((m) => m.who.kind === "copy");
  return n === 0 ? "" : `and ${n} ${copies ? (n === 1 ? "copy" : "copies") : "more"}`;
};

/** Who earns what in the newest public round: a line per group the payout rule pays as one miner. */
function Standings() {
  const { desk, paint } = useLive();
  const round = desk.rounds.at(-1)!;
  const groups = useMemo(() => groupsOf(desk, round), [desk, round]);
  return (
    <section className={`${d.card} ${s.standings}`} aria-labelledby="standings">
      <div className={d.cardHead}>
        <div>
          <h3 id="standings">The split after round {round.r}</h3>
          <p>Each miner’s share of the miners’ emission. Linked miners are paid as one. Weights go on chain every third round.</p>
        </div>
      </div>
      <ol>
        {groups.map((g) => (
          <li key={g.key} data-quiet={g.share === 0 || undefined}>
            <Link href={minerHref(g.lead.uid)}>
              <i className={s.swatch} style={{ background: paint.get(g.lead.hotkey) }} aria-hidden="true" />
              <span className={s.who}>
                <b>uid {g.lead.uid}</b> {g.lead.name} <small>{others(g)}</small>
              </span>
              <span className={s.standShare}>{pctOf(g.share)}</span>
              <span className={s.standBar} aria-hidden="true">
                <i style={{ width: `${g.share * 100}%`, background: paint.get(g.lead.hotkey) }} />
              </span>
              <span className={s.standSkill}>skill {g.skill.toFixed(3)}</span>
            </Link>
          </li>
        ))}
      </ol>
      <p className={d.foot}>
        <Link href={MINERS}>See all {round.m.length} miners</Link>
      </p>
    </section>
  );
}

function Facts() {
  const { desk, history } = useLive();
  const sum = useMemo(() => totals(desk, history), [desk, history]);
  const plus = sum.whole ? "" : "+";
  const top = desk.rounds.at(-1)!.m.reduce((a, b) => (b[1] > a[1] ? b : a));
  const who = desk.who[top[0]]!;
  const { ok, bad, of } = desk.match;
  return (
    <dl className={`${s.facts} ${s.joined}`}>
      <div>
        <dt>Top skill</dt>
        <dd>{(top[1] / 10_000).toFixed(4)}</dd>
        <dd>
          <Link href={minerHref(who.uid)}>uid {who.uid}</Link>. 0 is plain OCR, 1 is perfect
        </dd>
      </div>
      <div>
        <dt>Valid answers scored</dt>
        <dd>
          {count(sum.answers)}
          {plus}
        </dd>
        <dd>
          of {count(sum.asked)}
          {plus} requests, since round {desk.first}
        </dd>
      </div>
      <div>
        <dt>Rounds published</dt>
        <dd>{count(desk.published)}</dd>
        <dd>each log can be recomputed by anyone</dd>
      </div>
      <div>
        <dt>Validator’s self-check</dt>
        <dd>{ok + bad === 0 ? "·" : `${ok}/${of}`}</dd>
        <dd>{ok + bad === 0 ? "reading the verdicts" : `rounds recomputed to the same scores${bad > 0 ? `, ${bad} did not match` : ""}${ok + bad < of ? `, ${of - ok - bad} not read yet` : ""}`}</dd>
      </div>
    </dl>
  );
}

export function Overview() {
  const { desk, history, paint } = useLive();
  return (
    <>
      <div className={s.head}>
        <div>
          <h1>The subnet, right now</h1>
          <p className={s.headText}>
            Every 30 minutes the validator makes 8 new documents, sends them to every miner and scores each field. All of it is read from the public logs.
          </p>
        </div>
        <NextRound />
      </div>
      <Facts />
      <div className={s.strip}>
        <Chain desk={desk} />
      </div>
      <h2 className="visually-hidden">Rounds and miners</h2>
      <div className={`${d.grid} ${s.stack} ${s.lead}`}>
        <Chart desk={desk} history={history} paint={paint} />
        <Standings />
      </div>
      <div className={`${d.grid} ${s.stack}`}>
        <Sheet desk={desk} paint={paint} />
      </div>
      <div className={`${d.grid} ${s.stack} ${s.halves}`}>
        <Dots desk={desk} paint={paint} />
        <Conditions desk={desk} />
      </div>
    </>
  );
}
