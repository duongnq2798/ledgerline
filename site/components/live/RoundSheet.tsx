"use client";

import Link from "next/link";
import { memo, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { type Answer, type Desk, type DeskMiner, type DeskRound, replay, schemaName, schemaShort, type Who } from "@/lib/desk";
import { code, full } from "./codes";
import s from "./LiveDesk.module.css";
import { useMotion } from "./useNow";

const LANES = 2; // the validator's `query.per_miner`
const PLAY_S = 13; // the replay takes about this long on screen until only floor miners are left
const RUSH = 6; // and then runs this much faster
const TICK_MS = 160;
const QUIET_MS = 150; // the replay waits until the page has stood still this long
const TAPE = 19; // answers on the tape, and how many are in when a replay starts

const level = (score: number) => (score < 200 ? 0 : score < 500 ? 1 : score < 800 ? 2 : score < 950 ? 3 : 4);
const avg = (xs: readonly number[]) => xs.reduce((a, b) => a + b, 0) / Math.max(1, xs.length);

type State = "in" | "asking" | "waiting";
/** What one miner's answers are doing `t` seconds into the round; null is the finished round. One
 * string, so that a row with no news gets equal props and is not drawn again. */
export const states = (xs: readonly Answer[], t: number | null): string =>
  xs.map((x): State => (t === null || x.end <= t ? "in" : x.start <= t ? "asking" : "waiting")).join(" ");

const Spark = memo(function Spark({ values, colour }: { values: (number | null)[]; colour: string }) {
  const pts = values.flatMap((v, i) => (v === null ? [] : [`${i},${(1 - v).toFixed(3)}`]));
  return (
    <svg className={s.spark} viewBox={`0 -0.06 ${Math.max(1, values.length - 1)} 1.12`} preserveAspectRatio="none" aria-hidden="true">
      <polyline points={pts.join(" ")} style={{ stroke: colour }} />
    </svg>
  );
});

interface RowProps {
  m: DeskMiner;
  row: number; // place in the round's miners
  who: Who;
  colour: string;
  skills: (number | null)[];
  now: string; // states()
  onPoint: (at: [number, number]) => void;
}

const Row = memo(function Row({ m, row, who, colour, skills, now, onPoint }: RowProps) {
  const state = now.split(" ");
  const got = m[4].filter((_, d) => state[d] === "in");
  const pending = got.length < m[4].length || undefined;
  return (
    <tr data-quiet={who.kind === "floor" || undefined}>
      <th scope="row">
        <i style={{ background: colour, opacity: who.kind === "copy" ? 0.45 : 1 }} aria-hidden="true" />
        <b>{who.uid}</b> {who.name}
      </th>
      {m[4].map((score, d) => {
        const why = m[6] === 0 ? "" : m[6][d]!;
        return (
          <td key={d} className={s.cell} data-state={state[d]} data-level={why ? "none" : level(score)} title={why ? full(why) : undefined} onPointerEnter={() => onPoint([row, d])} onPointerDown={() => onPoint([row, d])}>
            <span>{why ? code(why) : score === 1000 ? "1.00" : `.${String(Math.max(0, score)).padStart(3, "0")}`}</span>
          </td>
        );
      })}
      <td className={s.right}>{got.length ? (avg(got) / 1000).toFixed(3) : "·"}</td>
      <td className={s.right} data-pending={pending}>
        <b>{(m[1] / 10_000).toFixed(3)}</b>
      </td>
      <td>
        <Spark values={skills} colour={colour} />
      </td>
      <td className={`${s.right} ${s.share}`} data-pending={pending}>
        <i style={{ width: `${m[2] / 10_000}%`, background: colour }} aria-hidden="true" />
        <span>{(m[2] / 10_000).toFixed(1)}%</span>
      </td>
    </tr>
  );
});

interface TapeProps {
  round: DeskRound;
  who: readonly Who[];
  paint: ReadonlyMap<string, string>;
  answers: readonly Answer[];
  came: number;
  moving: boolean;
}

/** The newest answers, newest first. The rows are fixed places whose words change: a list that grew
 * at the top would push every row down, and a browser counts each push as a layout shift. */
const Tape = memo(function Tape({ round, who, paint, answers, came, moving }: TapeProps) {
  const list = useRef<HTMLOListElement>(null);
  const before = useRef(came);
  useLayoutEffect(() => {
    const news = came - before.current;
    before.current = came;
    if (!moving || news <= 0) return;
    for (const li of [...list.current!.children].slice(0, news))
      li.animate([{ opacity: 0, transform: "translateY(-10px)" }, {}], { duration: 220, easing: "cubic-bezier(0.16, 1, 0.3, 1)" }); // --dur-short, --ease-out
  }, [came, moving]);
  return (
    <ol ref={list}>
      {answers.slice(Math.max(0, came - TAPE), came).reverse().map((x, k) => {
        const m = round.m[x.row]!;
        const w = who[m[0]]!;
        const why = m[6] === 0 ? "" : m[6][x.doc]!;
        return (
          <li key={k}>
            <span>{x.end.toFixed(2)}</span>
            <span>
              <i style={{ background: paint.get(w.hotkey), opacity: w.kind === "copy" ? 0.45 : 1 }} aria-hidden="true" />
              uid {w.uid}
            </span>
            <span>
              {schemaShort(round.d[x.doc]![0])}, {round.d[x.doc]![1]}
            </span>
            <b data-bad={why !== "" || undefined}>{why ? code(why) : (m[4][x.doc]! / 1000).toFixed(3)}</b>
          </li>
        );
      })}
    </ol>
  );
});

/** The newest public round as the validator scored it, played back at the pace the log recorded:
 * a row per miner, a column per document, and the answers in the order they came in. */
export function RoundSheet({ desk, paint }: { desk: Desk; paint: ReadonlyMap<string, string> }) {
  const round = desk.rounds.at(-1)!;
  const motion = useMotion();
  const { answers, length } = useMemo(() => replay(round, LANES), [round]);
  // When the last miner that is not a floor miner is done.
  const lead = useMemo(() => Math.max(0, ...answers.filter((x) => desk.who[round.m[x.row]![0]]!.kind !== "floor").map((x) => x.end)), [answers, desk, round]);
  const speed = Math.max(1, Math.round((lead || length) / PLAY_S));
  const [t, setT] = useState<number | null>(null); // seconds into the round; null = finished
  const [running, setRunning] = useState(false);
  const [seen, setSeen] = useState(false);
  const played = useRef(0); // the round that has played by itself: once, when it first comes into view
  const [point, setPoint] = useState<[number, number] | null>(null);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => setPoint(null), [round]); // a reading kept after a tap belongs to its round
  const clock = useRef(0);

  useEffect(() => {
    const io = new IntersectionObserver((es) => setSeen(es.some((e) => e.isIntersecting)), { threshold: 0.35 });
    io.observe(box.current!);
    return () => io.disconnect();
  }, []);

  // The tape is full from the first moment, so neither the tape nor the table starts empty.
  const start = answers[Math.min(TAPE, answers.length) - 1]?.end ?? 0;
  useEffect(() => {
    if (!motion) {
      setT(null);
      setRunning(false);
    } else if (seen && length > 0 && played.current !== round.r) {
      const begin = () => {
        window.removeEventListener("scroll", wait);
        played.current = round.r;
        clock.current = start;
        setRunning(true);
      };
      let id = window.setTimeout(begin, QUIET_MS);
      const wait = () => {
        window.clearTimeout(id);
        id = window.setTimeout(begin, QUIET_MS);
      };
      window.addEventListener("scroll", wait, { passive: true });
      return () => {
        window.clearTimeout(id);
        window.removeEventListener("scroll", wait);
      };
    }
  }, [motion, seen, length, round, start]);

  const playing = running && seen;
  useEffect(() => {
    if (!playing) return;
    let last = performance.now();
    const id = window.setInterval(() => {
      const now = performance.now();
      clock.current += ((now - last) / 1000) * speed * (lead && clock.current > lead && clock.current < length ? RUSH : 1); // hidden tabs throttle the timer, not the clock
      last = now;
      if (clock.current >= length) {
        setT(null);
        setRunning(false);
      } else setT(clock.current);
    }, TICK_MS);
    return () => window.clearInterval(id);
  }, [playing, length, speed, lead]);

  const order = useMemo(() => {
    const pay = new Map<string, number>();
    const key = (m: DeskMiner) => (m[3] < 0 ? `u${m[0]}` : `c${m[3]}`);
    for (const m of round.m) pay.set(key(m), (pay.get(key(m)) ?? 0) + m[2]);
    return round.m
      .map((m, row) => ({ m, row }))
      .sort((a, b) => pay.get(key(b.m))! - pay.get(key(a.m))! || key(a.m).localeCompare(key(b.m)) || b.m[1] - a.m[1] || desk.who[a.m[0]]!.uid - desk.who[b.m[0]]!.uid);
  }, [round, desk]);
  const skills = useMemo(() => {
    const out = new Map<number, (number | null)[]>();
    desk.rounds.forEach((r, i) => {
      for (const m of r.m) {
        if (!out.has(m[0])) out.set(m[0], desk.rounds.map(() => null));
        out.get(m[0])![i] = m[1] / 10_000;
      }
    });
    return out;
  }, [desk]);
  const byRow = useMemo(() => round.m.map((_, row) => answers.filter((x) => x.row === row).sort((a, b) => a.doc - b.doc)), [answers, round]);
  const came = t === null ? answers.length : answers.filter((x) => x.end <= t).length;

  const team = round.m.filter((m) => desk.who[m[0]]!.kind !== "outside").length;

  const at = point && round.m[point[0]];
  const doc = point && round.d[point[1]];
  const whyAt = at && at[6] !== 0 ? at[6][point![1]]! : "";

  return (
    <div ref={box} className={s.pair}>
      <section className={`${s.card} ${s.sheet}`} aria-labelledby="desk-sheet">
        <div className={s.cardHead}>
          <div>
            <h3 id="desk-sheet">Round {round.r}, every answer</h3>
            <p>
              {round.d.length} documents, {round.m.length} miners: {team} run by the team as references and tests, {round.m.length - team} outside.
              Replayed from the log{speed > 1 && ` at ×${speed} speed`}
              {lead > 0 && lead < length && ", faster once only the floor miners are left"}.
            </p>
          </div>
          <div className={s.switches}>
            <span className={s.timer} aria-hidden="true">
              {came}/{answers.length} in · {(t ?? length).toFixed(1)} s
            </span>
            {motion && (
              <button
                type="button"
                className={s.ctl}
                onClick={() => {
                  if (t === null) clock.current = start;
                  setRunning(!running);
                }}
              >
                {running ? "Pause" : t === null ? "Replay" : "Play"}
              </button>
            )}
          </div>
        </div>
        <p className={`${s.readout} ${s.reading}`}>
          {at && doc ? (
            <>
              <b>
                uid {desk.who[at[0]]!.uid} {desk.who[at[0]]!.name}
              </b>
              <span>
                doc {point![1] + 1}, {schemaName(doc[0])}, {doc[1]}
              </span>
              <b>{whyAt ? `no valid answer (${full(whyAt)})` : (at[4][point![1]]! / 1000).toFixed(3)}</b>
              <span>{(at[5][point![1]]! / 100).toFixed(2)} s</span>
            </>
          ) : (
            <span>Point at a score, or tap it, to read it</span>
          )}
        </p>
        <div className={s.scroll} tabIndex={0} role="region" aria-label={`Scores of round ${round.r}`}>
          <table className={s.table}>
            <caption className="visually-hidden">
              Round {round.r}: the score of each miner on each document, then its mean, skill and share of the weight in this round
            </caption>
            <thead>
              <tr>
                <th scope="col">Miner</th>
                {round.d.map(([schema, tier], d) => (
                  <th key={d} scope="col" className={s.docHead}>
                    <span>{schemaShort(schema)}</span>
                    <span>{tier}</span>
                  </th>
                ))}
                <th scope="col" className={s.right}>
                  Score
                </th>
                <th scope="col" className={s.right}>
                  Skill
                </th>
                <th scope="col">Skill, 24 h</th>
                <th scope="col" className={s.right}>
                  Share
                </th>
              </tr>
            </thead>
            <tbody onPointerLeave={(e) => e.pointerType === "mouse" && setPoint(null)}>
              {order.map(({ m, row }) => {
                const who = desk.who[m[0]]!;
                return <Row key={m[0]} m={m} row={row} who={who} colour={paint.get(who.hotkey)!} skills={skills.get(m[0])!} now={states(byRow[row]!, t)} onPoint={setPoint} />;
              })}
            </tbody>
          </table>
        </div>
        <p className={s.foot}>
          <span className={s.scale} aria-hidden="true">
            {[0, 1, 2, 3, 4].map((l) => (
              <i key={l} data-level={l} />
            ))}
          </span>{" "}
          0 to 1, brighter is more accurate. Hatched: no valid answer (error, late or over the size limits). Grey names: floor miners,
          built to earn 0. <Link href={`/rounds/${round.r}`}>Open round {round.r}</Link>
        </p>
      </section>
      <section className={`${s.card} ${s.tape}`} aria-labelledby="desk-tape">
        <div className={s.cardHead}>
          <div>
            <h3 id="desk-tape">Answers as they came in</h3>
            <p>Order and seconds rebuilt from the logged response times</p>
          </div>
        </div>
        <Tape round={round} who={desk.who} paint={paint} answers={answers} came={came} moving={t !== null} />
      </section>
    </div>
  );
}
