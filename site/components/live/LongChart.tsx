"use client";

import { type CSSProperties, type KeyboardEvent, type PointerEvent, useMemo, useRef, useState } from "react";
import { type Desk, type History, longChart, type Metric, roundTime, smooth, type Who } from "@/lib/desk";
import s from "./LiveDesk.module.css";

const METRICS: { id: Metric; label: string; says: string }[] = [
  { id: "share", label: "Share", says: "How the payout rule splits each round. A miner and its copies count as one" },
  { id: "skill", label: "Skill", says: "How much of the gap from plain OCR (0) to a perfect answer (1) a miner closes, averaged over rounds" },
  { id: "score", label: "Score", says: "Mean document score of each round" },
];
const SPANS: [string, number][] = [
  ["24 h", 48],
  ["7 days", 336],
  ["All", Infinity],
];
const MIN_SPAN = 24;
const HOUR = 3_600_000;
const STEP_H = [3, 6, 12, 24, 48, 96, 168];
const MONTH = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const two = (n: number) => String(n).padStart(2, "0");
const day = (ms: number) => `${MONTH[new Date(ms).getUTCMonth()]} ${new Date(ms).getUTCDate()}`;
const clock = (ms: number) => `${two(new Date(ms).getUTCHours())}:${two(new Date(ms).getUTCMinutes())}`;

/** An SVG path over `values`, one unit per round and y down from 1 to 0; it breaks at holes. */
function path(values: readonly (number | null)[]): string {
  let d = "";
  let pen = false;
  values.forEach((v, i) => {
    if (v === null) {
      pen = false;
      return;
    }
    d += `${pen ? "L" : "M"}${i} ${(1 - v).toFixed(4)}`;
    pen = true;
  });
  return d;
}

/** Every published round: the lines above, and below them the whole record with the window that is
 * being looked at. Drag the window, or its edges, to move through it. */
export function LongChart({ desk, history, paint }: { desk: Desk; history: History; paint: ReadonlyMap<string, string> }) {
  const [metric, setMetric] = useState<Metric>("share");
  const [span, setSpan] = useState(Infinity);
  const [end, setEnd] = useState<number | null>(null); // null follows the newest round
  const [hover, setHover] = useState<number | null>(null);
  const track = useRef<HTMLDivElement>(null);
  const drag = useRef<{ part: "move" | "from" | "to"; x: number; from: number; to: number } | null>(null);

  const all = useMemo(() => longChart(desk, history, metric), [desk, history, metric]);
  const size = all.to - all.from + 1;
  const b = Math.min(all.to, end ?? all.to);
  const a = Math.max(all.from, b - Math.min(span, size) + 1);
  const n = b - a + 1;
  const every = n <= 60 ? 1 : 2 * Math.round(n / 120) + 1;
  const cut = (v: readonly (number | null)[]) => smooth(v, every).slice(a - all.from, b - all.from + 1);
  const lines = all.series.map((x) => ({ who: x.who, colour: paint.get(x.who.hotkey)!, values: cut(x.values), raw: x.values }));
  const base = metric === "score" ? cut(all.base) : null;
  // A miner that leads a cluster is drawn with its copies' share added to its own.
  const copies = metric === "share" && desk.who.some((w) => w.kind === "copy");
  const label = (w: Who) => `uid ${w.uid} ${w.kind === "outside" ? "outside" : w.name}${copies && w.name === "VLM" ? " + copies" : ""}`;
  const inside = all.formulas.filter(([r]) => r > a && r <= b);
  // Two changes a few rounds apart keep both lines, and only the later one its label.
  const marks = inside.map(([r, f], k) => ({ r, f, named: k === inside.length - 1 || inside[k + 1]![0] - r > n * 0.1 }));
  // Ticks sit on whole hours and days (UTC), not on whatever moment a fifth of the width is.
  const [t0, t1] = [roundTime(desk.anchor, a), roundTime(desk.anchor, b)];
  const wide = Math.max(1, t1 - t0);
  const step = (STEP_H.find((h) => wide / HOUR / h <= 6) ?? 336) * HOUR;
  const ticks = Array.from({ length: 8 }, (_, k) => Math.ceil(t0 / step) * step + k * step).filter((x) => x - t0 > wide * 0.03 && t1 - x > wide * 0.03);
  // Rounds at the start of the record that have no line: our first two miners ran them.
  const silent = all.base.findIndex((_, i) => all.series.some((x) => x.values[i] !== null));
  const at = (r: number) => `${((r - a) / Math.max(1, n - 1)) * 100}%`;
  const place = (r: number) => `${((r - all.from) / Math.max(1, size - 1)) * 100}%`;
  const show = (v: number) => (metric === "share" ? `${(v * 100).toFixed(1)}%` : v.toFixed(3));

  function look(from: number, to: number) {
    const f = Math.max(all.from, Math.min(from, all.to - MIN_SPAN + 1));
    const t = Math.min(all.to, Math.max(to, f + MIN_SPAN - 1));
    setHover(null); // a reading kept after a tap belongs to the window it was made in
    setSpan(t - f + 1);
    setEnd(t === all.to ? null : t);
  }
  const roundOf = (e: PointerEvent, el: HTMLElement) => {
    const box = el.getBoundingClientRect();
    return ((e.clientX - box.left) / box.width) * (size - 1);
  };
  function grab(e: PointerEvent<HTMLDivElement>) {
    const el = track.current!;
    const x = roundOf(e, el);
    const near = (12 / el.getBoundingClientRect().width) * size;
    const [f, t] = [a - all.from, b - all.from];
    const part = Math.abs(x - f) <= near ? "from" : Math.abs(x - t) <= near ? "to" : "move";
    let from = a;
    let to = b;
    if (part === "move" && (x < f || x > t)) {
      from = Math.round(all.from + x - n / 2);
      from = Math.max(all.from, Math.min(from, all.to - n + 1));
      to = from + n - 1;
      look(from, to);
    }
    drag.current = { part, x, from, to };
    el.setPointerCapture(e.pointerId);
  }
  function pull(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current;
    if (!d) return;
    const by = Math.round(roundOf(e, track.current!) - d.x);
    if (d.part === "from") look(Math.min(d.from + by, d.to - MIN_SPAN + 1), d.to);
    else if (d.part === "to") look(d.from, Math.max(d.to + by, d.from + MIN_SPAN - 1));
    else {
      const from = Math.max(all.from, Math.min(d.from + by, all.to - (d.to - d.from)));
      look(from, from + d.to - d.from);
    }
  }
  function nudge(e: KeyboardEvent<HTMLElement>, edge: "from" | "to") {
    const by = { ArrowLeft: -12, ArrowDown: -12, ArrowRight: 12, ArrowUp: 12, PageDown: -48, PageUp: 48, Home: -size, End: size }[e.key] ?? 0;
    if (!by) return;
    e.preventDefault();
    if (edge === "from") look(Math.max(all.from, Math.min(a + by, b - MIN_SPAN + 1)), b);
    else look(a, Math.min(all.to, Math.max(b + by, a + MIN_SPAN - 1)));
  }

  function point(e: PointerEvent<HTMLDivElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    setHover(Math.round(((e.clientX - box.left) / box.width) * (n - 1)));
  }

  const i = hover === null ? null : Math.max(0, Math.min(n - 1, hover));
  const r = i === null ? b : a + i;
  const read = i ?? n - 1;
  return (
    <figure className={`${s.card} ${s.long}`} aria-labelledby="desk-long">
      <div className={s.cardHead}>
        <div>
          <h3 id="desk-long">Every round since round {all.from}</h3>
          <p>{METRICS.find((m) => m.id === metric)!.says}</p>
        </div>
        <div className={s.switches}>
          <div className={s.seg} role="group" aria-label="What the chart shows">
            {METRICS.map((m) => (
              <button key={m.id} type="button" aria-pressed={metric === m.id} onClick={() => setMetric(m.id)}>
                {m.label}
              </button>
            ))}
          </div>
          <div className={s.seg} role="group" aria-label="How far back">
            {SPANS.map(([label, rounds]) => {
              const on = end === null && n === Math.min(rounds, size);
              return (
                <button
                  key={label}
                  type="button"
                  aria-pressed={on}
                  onClick={() => {
                    setHover(null);
                    setEnd(null);
                    setSpan(rounds); // "All" keeps growing as rounds open
                  }}
                >
                  {label}
                </button>
              );
            })}
          </div>
        </div>
      </div>
      <p className={s.readout} style={{ "--lines": lines.length + 1 } as CSSProperties}>
        <b>Round {r}</b>
        <span className={s.when}>
          {day(roundTime(desk.anchor, r))} {clock(roundTime(desk.anchor, r))} UTC
        </span>
        {lines.map((l) => {
          const v = l.raw[r - all.from]; // the round's own value, not the smoothed line
          return (
            <span key={l.who.hotkey} className={s.key}>
              <i style={{ background: l.colour }} aria-hidden="true" />
              {label(l.who)} <b>{v === null || v === undefined ? "·" : show(v)}</b>
            </span>
          );
        })}
        {base && (
          <span className={s.key}>
            <i className={s.dash} aria-hidden="true" />
            OCR baseline <b>{all.base[r - all.from] == null ? "·" : show(all.base[r - all.from]!)}</b>
          </span>
        )}
      </p>
      <div className={s.plot}>
        <div className={s.yAxis} aria-hidden="true">
          {[1, 0.75, 0.5, 0.25, 0].map((y) => (
            <span key={y} style={{ top: `${(1 - y) * 100}%` }}>
              {metric === "share" ? `${y * 100}%` : y.toFixed(2)}
            </span>
          ))}
        </div>
        <div
          className={s.area}
          onPointerMove={point}
          onPointerDown={point}
          onPointerLeave={(e) => e.pointerType === "mouse" && setHover(null)} // a finger lifts, its reading stays
        >
          <svg viewBox={`0 0 ${Math.max(1, n - 1)} 1`} preserveAspectRatio="none" role="img" aria-label={`${METRICS.find((m) => m.id === metric)!.label} of each miner, rounds ${a} to ${b}. Newest: ${lines.map((l) => `${label(l.who)} ${l.raw[b - all.from] == null ? "no value" : show(l.raw[b - all.from]!)}`).join(", ")}.`}>
            {[0, 0.25, 0.5, 0.75, 1].map((y) => (
              <line key={y} x1={0} x2={n - 1} y1={y} y2={y} className={s.gridline} />
            ))}
            {base && <path d={path(base)} className={s.baseline} />}
            {lines.map((l) => (
              <path key={l.who.hotkey} d={path(l.values)} className={s.line} style={{ stroke: l.colour }} />
            ))}
          </svg>
          {marks.map((m) => (
            <span key={m.r} className={s.formula} data-flip={m.r - a > n * 0.88 || undefined} style={{ left: at(m.r) }}>
              {m.named && (
                <span>
                  {m.f.split("-")[0]}
                  <span className={s.rules}> rules</span>
                </span>
              )}
            </span>
          ))}
          {i !== null && <span className={s.cross} style={{ left: at(r) }} />}
          {lines.map((l) => {
            const v = l.values[read];
            if (v === null || v === undefined) return null;
            return <span key={l.who.hotkey} className={i === null ? `${s.dot} ${s.dotLive}` : s.dot} style={{ left: at(r), top: `${(1 - v) * 100}%`, background: l.colour, color: l.colour }} />;
          })}
        </div>
      </div>
      <div className={s.xAxis} aria-hidden="true">
        {ticks.map((x) => (
          <span key={x} style={{ left: `${((x - t0) / wide) * 100}%` }}>
            {step < 24 * HOUR && x % (24 * HOUR) !== 0 ? clock(x) : day(x)}
          </span>
        ))}
      </div>
      <div ref={track} className={s.brush} onPointerDown={grab} onPointerMove={pull} onPointerUp={() => (drag.current = null)} onPointerCancel={() => (drag.current = null)}>
        <svg viewBox={`0 0 ${Math.max(1, size - 1)} 1`} preserveAspectRatio="none" aria-hidden="true">
          {all.series.map((x) => (
            <path key={x.who.hotkey} d={path(smooth(x.values, 9))} className={s.mini} style={{ stroke: paint.get(x.who.hotkey) }} />
          ))}
        </svg>
        <div className={s.pane} data-full={n === size || undefined} style={{ left: place(a), right: `calc(100% - ${place(b)})` }}>
          {(["from", "to"] as const).map((edge) => (
            <span
              key={edge}
              className={s.edge}
              data-edge={edge}
              role="slider"
              tabIndex={0}
              aria-label={edge === "from" ? "First round shown" : "Last round shown"}
              aria-valuemin={all.from}
              aria-valuemax={all.to}
              aria-valuenow={edge === "from" ? a : b}
              aria-valuetext={`Round ${edge === "from" ? a : b}, ${day(edge === "from" ? t0 : t1)}`}
              onKeyDown={(e) => nudge(e, edge)}
            />
          ))}
        </div>
      </div>
      <figcaption className={s.foot}>
        Rounds {a} to {b}
        {every > 1 && `. Lines are ${every}-round means, the figures above are the round’s own`}.
        {silent > 0 && a < all.from + silent && ` Rounds ${all.from} to ${all.from + silent - 1} ran the team’s first two miners, since retired.`}
        {metric === "share" && " Weights go on chain every third round."} {n === size ? "Drag an edge to look closer." : "Drag the window to move through the record."}
      </figcaption>
    </figure>
  );
}
