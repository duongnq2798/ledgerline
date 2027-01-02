"use client";

import Link from "next/link";
import { type PointerEvent, useMemo, useState } from "react";
import { full } from "@/components/live/codes";
import d from "@/components/live/LiveDesk.module.css";
import type { Desk } from "@/lib/desk";
import { failure, meanOf, minerHref, type SheetRow, type Tally } from "@/lib/miners";
import s from "./App.module.css";

/** Six steps, so that a full score stands apart from a nearly full one. */
export const step = (score: number): number => (score < 200 ? 0 : score < 500 ? 1 : score < 800 ? 2 : score < 950 ? 3 : score < 1000 ? 4 : 5);
const KEY: [step: string, label: string][] = [
  ["5", "1.000"],
  ["4", "from .950"],
  ["3", "from .800"],
  ["2", "from .500"],
  ["1", "from .200"],
  ["0", "below"],
  ["none", "no valid answer"],
];

/** Every answer of one miner in the desk's rounds: a row per document type and condition, a column
 * per round. Pointing reads a square and a press keeps it, so that its round's link can be reached.
 * The slider under it reads the same squares one by one, for a finger or a keyboard. */
export function AnswerSheet({ desk, at, tally, rows }: { desk: Desk; at: number; tally: Tally; rows: SheetRow[] }) {
  const me = desk.who[at]!;
  // [round, document] of every answer, in the order the rounds ran and the rows stand.
  const all = useMemo(() => desk.rounds.flatMap((_, c) => rows.flatMap((r) => r.cells[c]!.map((x): [number, number] => [c, x]))), [desk.rounds, rows]);
  const [pick, setPick] = useState<[round: number, doc: number] | null>(null); // null: the newest
  const [kept, setKept] = useState(false);
  const held = pick === null ? -1 : all.findIndex(([c, x]) => desk.rounds[c]!.r === pick[0] && x === pick[1]);
  const i = held < 0 ? all.length - 1 : held;
  const [c, x] = all[i]!;
  const choose = (k: number) => setPick([desk.rounds[all[k]![0]]!.r, all[k]![1]]);
  const under = (e: PointerEvent) => (e.target instanceof HTMLElement && e.target.dataset.k !== undefined ? Number(e.target.dataset.k) : null);
  const over = (e: PointerEvent) => {
    const k = under(e);
    if (k !== null && !kept && e.pointerType === "mouse") choose(k);
  };
  const press = (e: PointerEvent) => {
    const k = under(e);
    if (k === null) return;
    choose(k);
    setKept(!(kept && k === i)); // a second press lets go
  };
  const index = useMemo(() => new Map(all.map(([a, b], k) => [`${a},${b}`, k])), [all]);

  const round = desk.rounds[c]!;
  const m = tally.turns[c]!.m!;
  const why = failure(m, x);
  const row = rows.find((r) => r.cells[c]!.includes(x))!;
  const value = why ? `no valid answer: ${full(why)}` : (m[4][x]! / 1000).toFixed(3);
  const time = `${(m[5][x]! / 100).toFixed(2)} s`;
  return (
    <section className={`${d.card} ${s.answers}`} aria-labelledby="answers">
      <div className={d.cardHead}>
        <div>
          <h2 id="answers" className={s.cardTitle}>
            Every answer, rounds {desk.rounds[0]!.r} to {desk.rounds.at(-1)!.r}
          </h2>
          <p>
            Each round sends {round.d.length} documents: export invoices, receipts and Vietnamese e-invoices, clean, scanned, as if photographed, or hard to read. A
            square is one answer. Point at it to read it, press to keep it.
          </p>
        </div>
        <ul className={s.keyList} aria-label="Score of a square">
          {KEY.map(([k, label]) => (
            <li key={k}>
              <i data-step={k} aria-hidden="true" />
              {label}
            </li>
          ))}
        </ul>
      </div>
      <p className={s.answerRead}>
        <b data-bad={why !== "" || undefined}>{value}</b>
        <span>
          {row.doc}, {row.tier}
        </span>
        <span>{time}</span>
        <a href={`/rounds/${round.r}`}>Round {round.r}</a>
      </p>
      <div className={s.lanes} role="table" aria-labelledby="answers" onPointerOver={over} onPointerDown={press}>
        <div className={s.laneHead} role="row">
          <span role="columnheader">Document</span>
          <span role="columnheader">
            <i>{desk.rounds[0]!.r}</i>
            <span className="visually-hidden"> to </span>
            <i>{desk.rounds.at(-1)!.r}</i>
          </span>
          <span role="columnheader">Mean</span>
          <span role="columnheader">Best miner</span>
        </div>
        {rows.map((r) => (
          <div key={r.key} className={s.lane} role="row">
            <span className={s.laneName} role="rowheader">
              {r.doc} <small>{r.tier}</small>
            </span>
            <span role="cell">
              <span className={s.squares} aria-hidden="true">
                {r.cells.map((docs, col) => (
                  <span key={desk.rounds[col]!.r}>
                    {docs.length === 0 && <i />}
                    {docs.map((doc) => {
                      const k = index.get(`${col},${doc}`)!;
                      const turn = tally.turns[col]!.m!;
                      return <i key={doc} data-k={k} data-on={k === i || undefined} data-step={failure(turn, doc) ? "none" : step(turn[4][doc]!)} />;
                    })}
                  </span>
                ))}
              </span>
              <span className="visually-hidden">{r.cells.flat().length === 1 ? "1 answer" : `${r.cells.flat().length} answers`}</span>
            </span>
            <span className={s.laneMean} role="cell">
              {meanOf(r.mean)}
            </span>
            <span className={s.laneBest} role="cell">
              {r.best === null ? (
                "·"
              ) : r.best.who === me ? (
                "this one"
              ) : (
                <>
                  {meanOf(r.best.mean)} {r.best.who.uid === me.uid ? `earlier uid ${me.uid}` : <Link href={minerHref(r.best.who.uid)}>uid {r.best.who.uid}</Link>}
                </>
              )}
            </span>
          </div>
        ))}
      </div>
      <div className={s.stepRow}>
        <label htmlFor="step">Step through</label>
        <input
          id="step"
          className={s.stepper}
          type="range"
        min={0}
        max={all.length - 1}
        value={i}
        onChange={(e) => {
            choose(Number(e.target.value));
            setKept(true);
          }}
        aria-valuetext={`Round ${round.r}, ${row.doc}, ${row.tier}: ${value}, ${time}`}
        />
      </div>
    </section>
  );
}
