"use client";

import { type CSSProperties, type ReactNode, useEffect, useId, useRef, useState } from "react";
import { flushSync } from "react-dom";
import {
  type Answer,
  type Json,
  type Misread,
  checkWords,
  compare,
  errorWords,
  hasScale,
  headerFields,
  isNumeric,
  labelOf,
  lineItems,
  parseAnswer,
  shown,
  toCsv,
} from "@/lib/extraction";
import s from "./TryDesk.module.css";

export type Sample = Answer & {
  id: string;
  tab: string;
  story: string;
  image: string;
  width: number;
  height: number;
  alt: string;
  misread: Misread[];
};
type Phase =
  | { at: "idle" }
  | { at: "preparing" }
  | { at: "reading" }
  | { at: "done"; answer: Answer }
  | { at: "failed"; message: string };
type Picture = { src: string | null; ratio: number; name: string };

const MAX_SEND = 4 * 1024 * 1024; // the site's own limit (app/api/extract/route.ts)
const OWN = "own";

class Refused extends Error {}

/** A photo as the gateway wants it: upright, at most `maxSide` pixels, JPEG, no metadata. The
 * drawing on a canvas is what drops the metadata, before anything leaves the browser. */
async function toJpeg(source: Blob, maxSide: number): Promise<{ body: Blob; src: string; ratio: number }> {
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(source, { imageOrientation: "from-image" });
  } catch {
    throw new Refused("This browser cannot open that file. Send a JPEG, a PNG or a one-page PDF.");
  }
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(bitmap.width * scale));
  canvas.height = Math.max(1, Math.round(bitmap.height * scale));
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#fff"; // a transparent PNG gets paper, not black
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const src = canvas.toDataURL("image/jpeg", 0.9);
  const body = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.9));
  if (body === null) throw new Refused("This browser could not prepare the photo.");
  return { body, src, ratio: canvas.width / canvas.height };
}

async function send(body: Blob, schemaId: string): Promise<Answer> {
  if (body.size > MAX_SEND) throw new Refused(errorWords("too_large", ""));
  let res: Response;
  let json: unknown;
  try {
    res = await fetch(`/api/extract?schema_id=${encodeURIComponent(schemaId)}`, { method: "POST", body });
    json = await res.json();
  } catch {
    throw new Refused("The site did not answer. Check your connection and try again.");
  }
  const answer = res.ok ? parseAnswer(json) : null;
  if (answer) return answer;
  const e = (json ?? {}) as { error?: unknown; detail?: unknown };
  throw new Refused(errorWords(String(e.error ?? ""), typeof e.detail === "string" ? e.detail : ""));
}

function save(name: string, type: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** The width that keeps an image inside its height limit, known before the file has loaded. */
const ratioOf = (ratio: number) => ({ "--ratio": ratio }) as CSSProperties;

const MARK = {
  pass: { glyph: "✓", word: "Agrees" },
  fail: { glyph: "✗", word: "Does not agree" },
  not_checkable: { glyph: "–", word: "Cannot be checked" },
} as const;

function Checks({ answer, known }: { answer: Answer; known: boolean }) {
  return (
    <ul className={s.checks}>
      {answer.checks.map((c) => {
        const { title, note } = checkWords(c, answer.result, known);
        const mark = MARK[c.status];
        return (
          <li key={c.check} className={s[c.status]}>
            <span className={s.glyph} aria-hidden="true">
              {mark.glyph}
            </span>
            <span>
              <span className="visually-hidden">{mark.word}: </span>
              {title}
              {note && <span className={s.why}>{note}</span>}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** A value, and what the document really says when the truth is known and differs. An empty value of
 * a visitor's own document is only "not found": the miner may have missed it. */
function Value({ text, truth, known }: { text: string | null; truth?: string | null; known: boolean }) {
  if (truth === undefined) return text === null ? <span className={s.none}>{known ? "not printed" : "not found"}</span> : <>{text}</>;
  return (
    <>
      <span className={s.misread}>{text ?? "not read"}</span>
      <span className={s.truth}>
        <span className="visually-hidden">misread; </span>printed: {truth ?? "nothing"}
      </span>
    </>
  );
}

function Reading({ answer, misread, known }: { answer: Answer; misread: Misread[]; known: boolean }) {
  const { result } = answer;
  const { columns, rows } = lineItems(result);
  const wrong = (row: number | null, field: string) => {
    const m = misread.find((x) => x.row === row && x.field === field);
    return m && shown(field, m.truth, result.currency);
  };
  return (
    <>
      <dl className={s.fields}>
        {headerFields(result).map((f) => (
          <div key={f.field}>
            <dt>{f.label}</dt>
            <dd>
              <Value text={f.value} truth={wrong(null, f.field)} known={known} />
            </dd>
          </div>
        ))}
      </dl>
      {!hasScale(result.currency) && (
        <p className={s.source}>
          No currency was found, so amounts are shown in the smallest unit: 1,250 can mean 12.50.
        </p>
      )}
      {rows.length > 0 && (
        <div className={s.rows} role="region" aria-label="Rows of the document" tabIndex={0}>
          <table>
            <caption className="visually-hidden">Rows of the document</caption>
            <thead>
              <tr>
                <th scope="col" className={s.n}>#</th>
                {columns.map((c) => (
                  <th key={c} scope="col" className={isNumeric(c) ? s.n : undefined}>
                    {labelOf(c)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>
                  <td className={s.n}>{i + 1}</td>
                  {columns.map((c) => (
                    <td key={c} className={isNumeric(c) ? s.n : s.text}>
                      <Value text={shown(c, r[c], result.currency)} truth={wrong(i + 1, c)} known={known} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function Downloads({ result, name }: { result: Json; name: string }) {
  return (
    <div className={s.actions}>
      <button type="button" className={s.button} onClick={() => save(`${name}.csv`, "text/csv;charset=utf-8", toCsv(result))}>
        Download CSV
      </button>
      <button type="button" className={s.button} onClick={() => save(`${name}.json`, "application/json", JSON.stringify(result, null, 2) + "\n")}>
        Download JSON
      </button>
      <span className={s.source}>In Excel, import tax IDs and HS codes as text, or it drops their zeros.</span>
    </div>
  );
}

/** Whole seconds since it appeared: the wait is 3 to 20 s, so it has to show that it moves. */
function Waiting({ what }: { what: string }) {
  const [sec, setSec] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setSec((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, []);
  return (
    <p className={s.waiting}>
      {what} <span aria-hidden="true">{sec} s</span>
    </p>
  );
}

/** The /try desk: a document beside what a miner read from it. Three samples show recorded
 * answers at once; with `live`, a sample or the visitor's own file is read by a miner now. */
export function TryDesk({
  samples,
  live,
  maxSide,
  schemas,
  closed,
  notice,
}: {
  samples: Sample[];
  live: boolean;
  maxSide: number;
  schemas: { id: string; label: string }[];
  closed: ReactNode;
  notice: string;
}) {
  const [tab, setTab] = useState(samples[0]!.id);
  const [phases, setPhases] = useState<Record<string, Phase>>({});
  const [picture, setPicture] = useState<Picture | null>(null);
  const [news, setNews] = useState("");
  const [schema, setSchema] = useState(schemas[0]!.id);
  const file = useRef<File | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  const uid = useId();
  const now = useRef(tab); // the tab on screen, for a reading that ends after the visitor moved on

  const sample = samples.find((x) => x.id === tab);
  const phase = phases[tab] ?? { at: "idle" };
  const busy = Object.values(phases).some((p) => p.at === "preparing" || p.at === "reading");
  const answer = phase.at === "done" ? phase.answer : sample;
  const ids = [...samples.map((x) => x.id), OWN];

  function choose(id: string) {
    now.current = id;
    setNews("");
    setTab(id);
  }

  async function read(id: string, schemaId: string, prepare: () => Promise<Blob>) {
    if (busy) return;
    const set = (p: Phase) => setPhases((all) => ({ ...all, [id]: p }));
    const name = samples.find((x) => x.id === id)?.tab ?? "Your document";
    set({ at: "preparing" });
    try {
      const body = await prepare();
      set({ at: "reading" });
      const answer = await send(body, schemaId);
      flushSync(() => set({ at: "done", answer })); // the heading says so before it takes the focus
      if (now.current === id) heading.current?.focus();
      else setNews(`${name}: the reading is ready.`);
    } catch (e) {
      if (now.current !== id) setNews(`${name}: the reading failed.`);
      set({ at: "failed", message: e instanceof Refused ? e.message : "Something went wrong in this browser. Try again." });
    }
  }

  const readSample = (x: Sample) =>
    read(x.id, x.schemaId, async () => (await toJpeg(await (await fetch(x.image)).blob(), maxSide)).body);

  function readOwn() {
    const f = file.current;
    if (!f || busy) return;
    setPicture({ src: null, ratio: 1, name: f.name }); // never the last document beside this one
    void read(OWN, schema, async () => {
      if (f.type === "application/pdf") return f;
      const { body, src, ratio } = await toJpeg(f, maxSide);
      setPicture({ src, ratio, name: f.name });
      return body;
    });
  }

  function onKey(e: React.KeyboardEvent, i: number) {
    const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: ids.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    const k = (to + ids.length) % ids.length;
    choose(ids[k]!);
    tabs.current[k]?.focus();
  }

  const recorded = sample !== undefined && phase.at !== "done";
  const again = sample && phase.at === "done" ? compare(sample.result, sample.misread, phase.answer.result) : null;
  const known = sample !== undefined;
  const answerable = sample !== undefined || live; // otherwise the answer opens on the gateway's page
  return (
    <div className={s.desk}>
      <div className={s.tabs} role="tablist" aria-label="Documents">
        {ids.map((id, i) => (
          <button
            key={id}
            ref={(el) => void (tabs.current[i] = el)}
            type="button"
            role="tab"
            id={`${uid}-${id}`}
            aria-selected={tab === id}
            aria-controls={`${uid}-panel`}
            tabIndex={tab === id ? 0 : -1}
            onClick={() => choose(id)}
            onKeyDown={(e) => onKey(e, i)}
          >
            {samples.find((x) => x.id === id)?.tab ?? "Your document"}
          </button>
        ))}
      </div>

      <p role="status" className="visually-hidden">
        {news}
      </p>
      <div className={answerable ? s.panel : `${s.panel} ${s.single}`} role="tabpanel" id={`${uid}-panel`} aria-labelledby={`${uid}-${tab}`}>
        <div className={s.left}>
          {sample ? (
            <a className={s.photo} href={sample.image} aria-label={`Open the full-size image: ${sample.alt}`}>
              {/* The file is already a sized webp; next/image would only add a second request. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img key={sample.id} src={sample.image} width={sample.width} height={sample.height} style={ratioOf(sample.width / sample.height)} alt={sample.alt} />
            </a>
          ) : live ? (
            <form
              className={s.form}
              onSubmit={(e) => {
                e.preventDefault();
                readOwn();
              }}
            >
              <label htmlFor={`${uid}-file`}>A photo or a one-page PDF</label>
              <input
                id={`${uid}-file`}
                type="file"
                required
                accept="image/jpeg,image/png,application/pdf"
                onChange={(e) => (file.current = e.target.files?.[0] ?? null)}
              />
              <label htmlFor={`${uid}-schema`}>What is it?</label>
              <select id={`${uid}-schema`} value={schema} onChange={(e) => setSchema(e.target.value)}>
                {schemas.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.label}
                  </option>
                ))}
              </select>
              <p className={s.notice}>{notice}</p>
              <button type="submit" className={`${s.button} ${s.primary}`} aria-disabled={busy}>
                {busy ? "A document is being read" : "Read this document"}
              </button>
            </form>
          ) : (
            <div className={s.form}>{closed}</div>
          )}
          {!sample && picture && (
            <figure className={s.own}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              {picture.src && <img src={picture.src} style={ratioOf(picture.ratio)} alt="The photo as it was sent" />}
              <figcaption>{picture.name}</figcaption>
            </figure>
          )}
        </div>

        {answerable && (
        <div className={s.right}>
          <h2 ref={heading} tabIndex={-1} className={s.title}>
            {recorded ? sample.tab : phase.at === "done" ? "What the miner read" : "The answer appears here"}
          </h2>
          {recorded && <p className={s.story}>{sample.story}</p>}
          {again && <p className={s.story}>{again.note}</p>}
          {answer && <p className={s.source}>{answer.servedBy}</p>}
          <div role="status">
            {phase.at === "preparing" && <Waiting what="Preparing the image in your browser" />}
            {phase.at === "reading" && <Waiting what="A miner is reading it" />}
            {phase.at === "failed" && <p className={s.failed}>{phase.message}</p>}
          </div>
          {answer ? (
            <>
              <Checks answer={answer} known={known} />
              <Reading answer={answer} misread={recorded ? sample.misread : (again?.misread ?? [])} known={known} />
              <div className={s.foot}>
                <Downloads result={answer.result} name={`ledgerline-${tab}`} />
                {sample && live && (
                  <button type="button" className={`${s.button} ${s.primary}`} aria-disabled={busy} onClick={() => void readSample(sample)}>
                    {phase.at === "done" ? "Read it again" : "Have a miner read it now"}
                  </button>
                )}
              </div>
            </>
          ) : (
            phase.at === "idle" && (
              <p className={s.story}>
                The fields, the rows and four arithmetic checks, usually within ten seconds. Then
                download them as CSV or JSON.
              </p>
            )
          )}
        </div>
        )}
      </div>
    </div>
  );
}
