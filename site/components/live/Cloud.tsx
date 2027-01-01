"use client";

import { type PointerEvent, useEffect, useMemo, useRef, useState } from "react";
import { type Desk, schemaName } from "@/lib/desk";
import { full } from "./codes";
import { QUIET } from "./color";
import s from "./LiveDesk.module.css";

interface Dot {
  x: number; // seconds
  y: number; // score 0..1
  colour: string;
  quiet: boolean;
  fresh: boolean; // in the newest round
  round: number;
  who: number;
  doc: string;
  why: string;
}

const X_MAX = 20; // the validator's answer deadline, in seconds
const PAD = 7;

/** Every answer of the last day of rounds, one dot each: how long it took and what it scored. */
export function Cloud({ desk, paint }: { desk: Desk; paint: ReadonlyMap<string, string> }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const [hit, setHit] = useState<Dot | null>(null);
  const dots = useMemo(() => {
    const out: Dot[] = [];
    for (const r of desk.rounds)
      for (const m of r.m) {
        const who = desk.who[m[0]]!;
        m[4].forEach((score, d) => {
          out.push({
            x: Math.min(X_MAX, m[5][d]! / 100),
            y: score / 1000,
            colour: paint.get(who.hotkey)!,
            quiet: who.kind === "floor" || who.kind === "copy",
            fresh: r.r === desk.newest,
            round: r.r,
            who: m[0],
            doc: `${schemaName(r.d[d]![0])}, ${r.d[d]![1]}`,
            why: m[6] === 0 ? "" : m[6][d]!,
          });
        });
      }
    // Quiet dots first, the newest round last, so what matters is never covered.
    return out.sort((p, q) => Number(p.fresh) - Number(q.fresh) || Number(q.quiet) - Number(p.quiet));
  }, [desk, paint]);

  useEffect(() => setHit(null), [dots]); // a reading kept after a tap belongs to its logs

  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setSize({ w: e!.contentRect.width, h: e!.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const spot = (d: Dot, w: number, h: number) => [PAD + (d.x / X_MAX) * (w - 2 * PAD), PAD + (1 - d.y) * (h - 2 * PAD)] as const;

  useEffect(() => {
    const el = canvas.current;
    const g = el?.getContext("2d");
    if (!el || !g || !size) return;
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    el.width = Math.round(size.w * ratio);
    el.height = Math.round(size.h * ratio);
    g.scale(ratio, ratio);
    g.clearRect(0, 0, size.w, size.h);
    for (const d of dots) {
      const [x, y] = spot(d, size.w, size.h);
      g.globalAlpha = d.fresh ? 1 : d.quiet ? 0.22 : 0.5;
      g.fillStyle = d.colour;
      g.beginPath();
      g.arc(x, y, d.fresh && !d.quiet ? 3.5 : 2.2, 0, 7);
      g.fill();
      if (d.fresh && !d.quiet) {
        g.strokeStyle = "#F2EEE6";
        g.lineWidth = 1;
        g.stroke();
      }
    }
    if (hit) {
      const [x, y] = spot(hit, size.w, size.h);
      g.globalAlpha = 1;
      g.strokeStyle = "#F2EEE6";
      g.lineWidth = 1.5;
      g.beginPath();
      g.arc(x, y, 7, 0, 7);
      g.stroke();
    }
  }, [dots, size, hit]);

  function find(e: PointerEvent<HTMLCanvasElement>) {
    if (!size) return;
    const box = e.currentTarget.getBoundingClientRect();
    const [px, py] = [e.clientX - box.left, e.clientY - box.top];
    let best: Dot | null = null;
    let near = 14 * 14;
    for (const d of dots) {
      const [x, y] = spot(d, size.w, size.h);
      const q = (x - px) ** 2 + (y - py) ** 2 - (d.quiet ? 0 : 4);
      if (q < near) [near, best] = [q, d];
    }
    setHit(best);
  }

  const first = desk.rounds[0]!.r;
  const who = hit ? desk.who[hit.who]! : null;
  return (
    <figure className={`${s.card} ${s.cloud}`} aria-labelledby="desk-cloud">
      <div className={s.cardHead}>
        <div>
          <h3 id="desk-cloud">{dots.length.toLocaleString("en-US")} requests, one dot each</h3>
          <p>
            {desk.rounds.length < desk.newest - first + 1 && `${desk.rounds.length} of the `}
            {desk.rounds.length < desk.newest - first + 1 ? "rounds" : "Rounds"} {first} to {desk.newest}. White rings mark the newest round.
          </p>
        </div>
      </div>
      <p className={s.readout} aria-live="off">
        {hit && who ? (
          <>
            <b>
              uid {who.uid} {who.name}
            </b>
            <span>
              round {hit.round}, {hit.doc}
            </span>
            <b>{hit.why ? `no valid answer (${full(hit.why)})` : hit.y.toFixed(3)}</b>
            <span>{hit.x.toFixed(2)} s</span>
          </>
        ) : (
          <span className={s.when}>Point at a dot, or tap it, to read it</span>
        )}
      </p>
      <div className={s.plot}>
        <div className={s.yAxis} aria-hidden="true">
          {[1, 0.75, 0.5, 0.25, 0].map((y) => (
            <span key={y} style={{ top: `calc(${PAD}px + (100% - ${2 * PAD}px) * ${1 - y})` }}>
              {y.toFixed(2)}
            </span>
          ))}
        </div>
        <canvas
          ref={canvas}
          className={s.canvas}
          role="img"
          aria-label={`Score against response time for ${dots.length} requests in rounds ${first} to ${desk.newest}. The newest round’s scores are in the round sheet, the others in the public logs.`}
          onPointerMove={find}
          onPointerDown={find}
          onPointerLeave={(e) => e.pointerType === "mouse" && setHit(null)} // a finger lifts, its reading stays
        />
      </div>
      <div className={s.xAxis} aria-hidden="true">
        {[0, 5, 10, 15, 20].map((x) => (
          <span key={x} style={{ left: `calc(${PAD}px + (100% - ${2 * PAD}px) * ${x / X_MAX})` }}>
            {x} s
          </span>
        ))}
      </div>
      <figcaption className={s.foot}>
        Up: more accurate, 0 when there is no valid answer. Left: faster. Grey: floor miners{desk.who.some((w) => w.kind === "outside" && paint.get(w.hotkey) === QUIET) && " and the newest outside miners"}{desk.who.some((w) => w.kind === "copy") && "; faint blue: copies of VLM"}.
      </figcaption>
    </figure>
  );
}
