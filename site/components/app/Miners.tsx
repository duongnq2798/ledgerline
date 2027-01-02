"use client";

import Link from "next/link";
import { useMemo, useRef, useState } from "react";
import d from "@/components/live/LiveDesk.module.css";
import { groupsOf, meanOf, type Member, minerHref, pctOf, tally, type Tally, uidOf } from "@/lib/miners";
import s from "./App.module.css";
import { useLive } from "./DeskProvider";
import { Spark } from "./Spark";

interface Line extends Member {
  t: Tally;
  first: boolean; // opens its group
  of: number; // members of its group
  /** The last round it was in, when that is not the newest. */
  gone: number | null;
}
type Side = "all" | "outside" | "team";
const SIDES: [Side, string][] = [
  ["all", "All"],
  ["outside", "Outside"],
  ["team", "Our team’s"],
];

/** Does a line answer what was typed? A uid must match whole, a name or a hotkey in part. */
export function matches(line: { who: { uid: number; name: string; hotkey: string } }, typed: string): boolean {
  const q = typed.trim().replace(/^uid\s*/i, "");
  if (q === "") return true;
  if (/^\d+$/.test(q)) return line.who.uid === Number(q);
  return line.who.hotkey.includes(q) || line.who.name.toLowerCase().includes(q.toLowerCase());
}

export function Miners() {
  const { desk, paint } = useLive();
  const round = desk.rounds.at(-1)!;
  const [typed, setTyped] = useState("");
  const [side, setSide] = useState<Side>("all");
  const find = useRef<HTMLInputElement>(null);
  const lines = useMemo(() => {
    const now = groupsOf(desk, round).flatMap((g) => g.members.map((m, i): Line => ({ ...m, t: tally(desk, m.at), first: i === 0, of: g.members.length, gone: null })));
    // A miner that missed the newest round is still looked for here; a uid that passed on is the new holder's.
    const away = desk.who.flatMap((who, at): Line[] => {
      if (now.some((x) => x.at === at || x.who.uid === who.uid)) return [];
      const last = desk.rounds.findLast((r) => r.m.some((m) => m[0] === at));
      if (!last) return [];
      const m = last.m.find((x) => x[0] === at)!;
      return [{ who, at, skill: m[1] / 10_000, share: 0, t: tally(desk, at), first: true, of: 1, gone: last.r }];
    });
    return [...now, ...away];
  }, [desk.rounds, desk.who, round]);
  const found = lines.filter((x) => matches(x, typed));
  const shown = found.filter((x) => side === "all" || (x.who.kind === "outside") === (side === "outside"));
  const uid = uidOf(typed.trim().replace(/^uid\s*/i, ""));
  const outside = lines.filter((x) => x.who.kind === "outside").length;
  const grouped = shown.length === lines.length;
  return (
    <>
      <div className={s.head}>
        <div>
          <h1>{lines.length} miners</h1>
          <p className={s.headText}>
            {outside} run by other people, {lines.length - outside} by the Ledgerline team as references and tests. Shares and skill are from round {round.r}, the
            newest with a public log; the rest covers the last {desk.rounds.length} rounds.
          </p>
        </div>
        <div className={s.find}>
          <label htmlFor="find">Find your miner</label>
          <input ref={find} id="find" type="search" value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="uid or hotkey" autoComplete="off" spellCheck={false} />
          <div className={d.seg} role="group" aria-label="Whose miners">
            {SIDES.map(([id, label]) => (
              <button key={id} type="button" aria-pressed={side === id} onClick={() => setSide(id)}>
                {label}
              </button>
            ))}
          </div>
        </div>
      </div>
      <p className="visually-hidden" role="status">
        {shown.length} of {lines.length} miners shown
      </p>
      {shown.length > 0 ? (
        <div className={`${d.card} ${s.boardCard}`}>
          <table className={s.board}>
            <caption className="visually-hidden">Miners in round {round.r}, highest share first, linked miners together</caption>
            <thead>
              <tr>
                <th scope="col">Miner</th>
                <th scope="col">Share</th>
                <th scope="col">Skill</th>
                <th scope="col">Skill, {desk.rounds.length} rounds</th>
                <th scope="col">Mean score</th>
                <th scope="col">Valid answers</th>
                <th scope="col">Median time</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((x) => (
                <tr key={x.at} data-first={!grouped || x.first || undefined} data-quiet={x.who.kind === "floor" || undefined}>
                  <th scope="row">
                    <Link href={minerHref(x.who.uid)}>
                      <i className={s.swatch} style={{ background: paint.get(x.who.hotkey), opacity: x.who.kind === "copy" ? 0.45 : 1 }} aria-hidden="true" />
                      <b>uid {x.who.uid}</b> {x.who.name}
                    </Link>
                    {x.gone !== null && <small>last in round {x.gone}</small>}
                    {x.of > 1 && (
                      <small>
                        {grouped ? (x.first ? `linked with the ${x.of - 1} below` : "") : `linked with ${x.of - 1} more`}
                      </small>
                    )}
                  </th>
                  <td data-label="Share">
                    <span className={s.shareCell}>
                      <span>{x.gone === null ? pctOf(x.share) : "·"}</span>
                      <i aria-hidden="true">
                        <i style={{ width: `${x.share * 100}%`, background: paint.get(x.who.hotkey) }} />
                      </i>
                    </span>
                  </td>
                  <td data-label="Skill">{x.skill.toFixed(4)}</td>
                  <td data-label="Skill over time">
                    <Spark values={x.t.skills} colour={paint.get(x.who.hotkey)!} />
                  </td>
                  <td data-label="Mean score">{meanOf(x.t.score)}</td>
                  <td data-label="Valid answers">
                    {x.t.valid}/{x.t.asked}
                  </td>
                  <td data-label="Median time">{x.t.median === null ? "·" : `${x.t.median.toFixed(1)} s`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className={`${d.card} ${s.empty}`}>
          {found.length > 0 ? (
            <>
              <h2>{found.length === 1 ? `uid ${found[0]!.who.uid} is ${side === "outside" ? "one of our team’s" : "an outside miner"}` : "These are in the other group"}</h2>
              <p>The filter above hides {found.length === 1 ? "it" : "them"}.</p>
            </>
          ) : (
            <>
              <h2>No miner matches</h2>
              <p>
                A new miner appears here about 2.5 hours after its first round, when that round’s log opens.{" "}
                <a href="/docs/troubleshooting">What to check while you wait</a>
              </p>
              {uid !== null && (
                <p>
                  <Link href={minerHref(uid)}>Look up uid {uid}</Link>
                </p>
              )}
            </>
          )}
          <button
            type="button"
            className={d.ctl}
            onClick={() => {
              if (found.length === 0) setTyped("");
              setSide("all");
              find.current?.focus(); // this button is about to go
            }}
          >
            {found.length > 0 ? `Show ${found.length === 1 ? "it" : "them"}` : "Show all miners"}
          </button>
        </div>
      )}
    </>
  );
}
