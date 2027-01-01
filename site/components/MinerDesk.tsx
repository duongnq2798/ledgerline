"use client";

import { type CSSProperties, type FormEvent, useId, useRef, useState } from "react";
import { flushSync } from "react-dom";
import {
  type Built,
  type DeskDoc,
  type Errors,
  type Mark,
  type Marked,
  type Sheet,
  BAD_DATE,
  DOCS,
  blankSheet,
  build,
  fieldLabel,
  headerKey,
  mark,
  ours,
  placeWords,
  points,
  rowKey,
  score3,
  sheetOf,
  specOf,
  standings,
} from "@/lib/miner-desk";
import { type FieldSpec, RULES } from "@/lib/score";
import s from "./MinerDesk.module.css";
import t from "./TryDesk.module.css";

/** The documents in page order (test/miner-desk.test.ts pins what these words claim). */
export const WORDS: Record<string, { tab: string; alt: string; story: string }> = {
  "receipt.v1": {
    tab: "A shop receipt",
    alt: "A photographed Vietnamese shop receipt with three rows, a subtotal and a total",
    story: "One digit of it is wrong. Find it and score your answer.",
  },
  "commercial_invoice.v1": {
    tab: "An export invoice",
    alt: "A photographed commercial invoice in US dollars with three rows",
    story: "Four of its values are wrong. The invoice’s own total is wrong too, on purpose: copy what is printed.",
  },
};

type Work = {
  sheet: Sheet;
  errors: Errors;
  scored: { sheet: Sheet; built: Built; marked: Marked } | null;
  open: boolean; // the visitor asked for the answers, or has them all
  blank: boolean; // it began as a blank sheet, not as the miner's answer
};
const start = (sheet: Sheet, blank = false): Work => ({ sheet, errors: {}, scored: null, open: false, blank });
const draftOf = (doc: DeskDoc) => start(sheetOf(doc, doc.draft));

const HINTS: Record<string, string> = {
  country_of_origin: "two-letter code",
  currency: "three-letter code",
  tax_total: "blank if none is printed",
};

function FieldMark({ mark: m, open, row }: { mark: Mark; open: boolean; row: boolean }) {
  const right = m.value > 0.9999;
  return (
    <span className={right ? s.right : s.wrong}>
      <span aria-hidden="true">{right ? "✓" : "✗"}</span>{" "}
      <span className="visually-hidden">{right ? "Right," : "Not right,"} </span>
      {row ? score3(m.value).replace(/\.?0+$/, "") : points(m.value)}
      {m.weight > 1 && " × 2"}
      {!right && open && <span className={s.truth}>right answer: {m.truth ?? "blank"}</span>}
    </span>
  );
}

function Field({
  id,
  spec,
  text,
  error,
  mark: m,
  open,
  row = false,
  onChange,
}: {
  id: string;
  spec: FieldSpec;
  text: string;
  error: string | undefined;
  mark: Mark | undefined;
  open: boolean;
  row?: boolean;
  onChange: (text: string) => void;
}) {
  const hint = row ? undefined : HINTS[spec.path];
  const said = [error && `${id}-e`, hint && `${id}-h`, m && `${id}-m`].filter(Boolean).join(" ");
  const common = { id, name: spec.path, value: text, "aria-invalid": error ? true : undefined, "aria-describedby": said || undefined };
  const options = spec.type === "bool" ? ["true", "false"] : spec.type === "enum" ? spec.enum! : null;
  const missed = m !== undefined && m.value <= 0.9999;
  const long = spec.type === "text" && !/^port/.test(spec.path);
  return (
    <div
      className={`${s.field} ${long ? s.long : ""} ${missed ? s.missed : ""}`}
      data-missed={missed || undefined}
      tabIndex={missed ? -1 : undefined}
    >
      <label htmlFor={id}>
        {fieldLabel(spec.path)}
        {spec.critical && !row && <span className={s.critical}> critical</span>}
        {hint && (
          <span className={s.hint} id={`${id}-h`}>
            {" "}
            {hint}
          </span>
        )}
      </label>
      {options ? (
        <select {...common} onChange={(e) => onChange(e.target.value)}>
          <option value="">blank</option>
          {options.map((o) => (
            <option key={o} value={o}>
              {spec.type === "bool" ? (o === "true" ? "yes" : "no") : o.replace("_", " ")}
            </option>
          ))}
        </select>
      ) : (
        <input
          {...common}
          type={spec.type === "date" ? "date" : "text"}
          max={spec.type === "date" ? "9999-12-31" : undefined}
          inputMode={spec.type === "amount" || spec.type === "quantity" ? "decimal" : undefined}
          maxLength={spec.type === "date" ? undefined : 1024}
          autoComplete="off"
          autoCapitalize="off"
          spellCheck={false}
          onChange={(e) => onChange(e.target.value)}
        />
      )}
      {error && (
        <span className={s.error} id={`${id}-e`}>
          {error}
        </span>
      )}
      {m && (
        <span className={s.mark} id={`${id}-m`}>
          <FieldMark mark={m} open={open} row={row} />
        </span>
      )}
    </div>
  );
}

function Standings({ doc, score, open }: { doc: DeskDoc; score: number; open: boolean }) {
  const lines = standings(doc, open);
  const mine = Number(score.toFixed(4));
  const at = lines.findIndex((l) => l.score <= mine);
  const you = { uids: [] as number[], name: "You", score: mine, note: "" };
  const all = at < 0 ? [...lines, you] : [...lines.slice(0, at), you, ...lines.slice(at)];
  return (
    <table className={s.standings}>
      <caption>
        The round&rsquo;s {doc.standings.length} miners on this document, from the public log. We run {ours(doc)} of them.
      </caption>
      <thead>
        <tr>
          <th scope="col">Miner</th>
          <th scope="col">What it got wrong</th>
          <th scope="col">Score</th>
        </tr>
      </thead>
      <tbody>
        {all.map((l) => (
          <tr key={l.uids.join() || "you"} className={l.uids.length ? undefined : s.you}>
            <th scope="row">
              {l.name}
              {l.uids.length > 0 && <span className={s.uid}> uid {l.uids.join(", ")}</span>}
            </th>
            <td>{l.note}</td>
            <td>{score3(l.score)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** The /be-the-miner desk: a published document beside the answer a miner gave for it. The visitor
 * mends the answer and scores it here, in the browser; nothing is sent anywhere. */
export function MinerDesk() {
  const [at, setAt] = useState(0);
  const [works, setWorks] = useState<Work[]>(() => DOCS.map(draftOf));
  const [large, setLarge] = useState(false);
  const uid = useId();
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  const heading = useRef<HTMLHeadingElement>(null);
  const form = useRef<HTMLFormElement>(null);

  const doc = DOCS[at]!;
  const work = works[at]!;
  const spec = specOf(doc);
  const words = WORDS[doc.schema_id]!;
  const draftScore = doc.standings.find((x) => x.uid === doc.draft_uid)!.score;
  const set = (change: Partial<Work>) => setWorks((all) => all.map((w, i) => (i === at ? { ...w, ...change } : w)));
  const idOf = (key: string) => `${uid}-${at}-${key}`;

  function edit(key: string, sheet: Sheet) {
    const { [key]: _, ...errors } = work.errors;
    set({ sheet, errors });
  }
  const editHeader = (path: string, text: string) =>
    edit(headerKey(path), { ...work.sheet, header: { ...work.sheet.header, [path]: text } });
  const editRow = (i: number, path: string, text: string) =>
    edit(rowKey(i, path), { ...work.sheet, rows: work.sheet.rows.map((r, k) => (k === i ? { ...r, [path]: text } : r)) });

  function submit(e: FormEvent) {
    e.preventDefault();
    const built = build(doc, work.sheet);
    // A half-typed date reaches React as an empty one; only the control knows.
    for (const el of form.current!.querySelectorAll<HTMLInputElement>('input[type="date"]'))
      if (el.validity.badInput) built.errors[el.name] = BAD_DATE;
    const [first] = Object.keys(built.errors);
    if (first) {
      flushSync(() => set({ errors: built.errors }));
      document.getElementById(idOf(first))?.focus();
      return;
    }
    const marked = mark(doc, built);
    flushSync(() => set({ errors: {}, scored: { sheet: work.sheet, built, marked }, open: work.open || marked.score.docAcc > 0.9999 }));
    heading.current?.focus();
  }

  function restart(next: Work) {
    form.current?.reset(); // clears a half-typed date
    set(next);
  }

  /** The answers open further down, so go to the first one. */
  function reveal() {
    flushSync(() => set({ open: true }));
    const first = form.current?.querySelector<HTMLElement>("[data-missed]");
    first?.scrollIntoView({ block: "center" });
    first?.focus({ preventScroll: true });
  }

  function onKey(e: React.KeyboardEvent, i: number) {
    const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: DOCS.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    const k = (to + DOCS.length) % DOCS.length;
    setAt(k);
    tabs.current[k]?.focus();
  }

  const { scored, open, sheet, errors } = work;
  const result = scored?.marked;
  const edited = scored !== null && scored.sheet !== sheet;
  /** A mark stays only while its field still holds the text that was scored. */
  const markOf = (key: string, text: string, was: string | undefined) => (text === was ? result?.marks[key] : undefined);
  const wide = doc.image_width > doc.image_height;

  return (
    <div className={t.desk}>
      <div className={t.tabs} role="tablist" aria-label="Documents">
        {DOCS.map((d, i) => (
          <button
            key={d.schema_id}
            ref={(el) => void (tabs.current[i] = el)}
            type="button"
            role="tab"
            id={`${uid}-tab-${i}`}
            aria-selected={at === i}
            aria-controls={`${uid}-panel`}
            tabIndex={at === i ? 0 : -1}
            onClick={() => setAt(i)}
            onKeyDown={(e) => onKey(e, i)}
          >
            {WORDS[d.schema_id]!.tab}
          </button>
        ))}
      </div>

      <div className={`${s.panel} ${wide ? s.wide : ""}`} role="tabpanel" id={`${uid}-panel`} aria-labelledby={`${uid}-tab-${at}`}>
        <div className={s.paper}>
          <div className={s.view} role="region" aria-label="The document" tabIndex={0}>
            {/* The file is already a sized webp; next/image would only add a second request. */}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              key={doc.image}
              className={large ? s.large : undefined}
              src={doc.image}
              width={doc.image_width}
              height={doc.image_height}
              style={{ "--ratio": doc.image_width / doc.image_height } as CSSProperties}
              alt={words.alt}
            />
          </div>
          <button type="button" className={`${t.button} ${s.zoom}`} aria-label={large ? "Fit the document" : "Enlarge the document"} onClick={() => setLarge(!large)}>
            <span aria-hidden="true">{large ? "−" : "+"}</span>
          </button>
        </div>

        <form ref={form} className={s.sheet} onSubmit={submit} noValidate>
          <div className={s.result}>
            <h2 ref={heading} tabIndex={-1} className={s.score}>
              <span className={s.who}>{result ? "Your answer scores" : `uid ${doc.draft_uid}’s answer scored`}</span>{" "}
              <span className={s.total}>{score3(result ? result.score.docAcc : draftScore)}</span>
            </h2>
            {result ? (
              <>
                <p className={s.sum}>
                  {RULES.wHeader} × {result.score.header.toFixed(3)} header fields + {RULES.wRows} × {result.score.f1Rows.toFixed(3)} rows
                </p>
                <p>
                  {placeWords(doc, result.score.docAcc)}
                  {result.blank !== null && (
                    <>
                      {" "}
                      With the header fields that lost points left blank, it would have scored <b>{score3(result.blank)}</b>. Not sure? Blank beats a guess.
                    </>
                  )}
                </p>
                {edited && <p className={s.stale}>You have changed the answer since. Score it again.</p>}
              </>
            ) : (
              <p>
                {work.blank
                  ? "The sheet is blank. Fill in what the document says, then score it."
                  : `The sheet below is what the miner at uid ${doc.draft_uid}, one of ours, really answered in round ${doc.round}. ${words.story}`}
              </p>
            )}
          </div>
          {result && (
            <>
              <Standings doc={doc} score={result.score.docAcc} open={open} />
              {!open && (
                <button type="button" className={`${t.button} ${s.reveal}`} onClick={reveal}>
                  Show the right answers
                </button>
              )}
            </>
          )}

          <p className={s.key}>
            Header fields: right <b>+1</b>, blank <b>0</b>, wrong <b>−1</b>. A <span className={s.critical}>critical</span> field counts
            twice, and wrong there is <b>−3</b>. Row cells: right <b>1</b>, wrong or blank <b>0</b>. Text that is nearly right earns
            part of the point. Blank is right when nothing is printed.
          </p>

          <fieldset className={s.group}>
            <legend>Header fields</legend>
            {spec.header.map((f) => {
              const key = headerKey(f.path);
              const text = sheet.header[f.path]!;
              return (
                <Field
                  key={key}
                  id={idOf(key)}
                  spec={f}
                  text={text}
                  error={errors[key]}
                  mark={markOf(key, text, scored?.sheet.header[f.path])}
                  open={open}
                  onChange={(v) => editHeader(f.path, v)}
                />
              );
            })}
          </fieldset>

          {sheet.rows.map((r, i) => (
            <fieldset key={i} className={`${s.group} ${s.row}`}>
              <legend>
                Row {i + 1}
                {!edited && result?.strays.includes(i) && <span className={s.wrong}> matches no row of the document</span>}
              </legend>
              {spec.line.map((f) => {
                const key = rowKey(i, f.path);
                const text = r[f.path]!;
                return (
                  <Field
                    key={key}
                    id={idOf(key)}
                    spec={f}
                    text={text}
                    error={errors[key]}
                    mark={markOf(key, text, scored?.sheet.rows[i]?.[f.path])}
                    open={open}
                    row
                    onChange={(v) => editRow(i, f.path, v)}
                  />
                );
              })}
            </fieldset>
          ))}

          {result && !edited && result.missed.length > 0 && (
            <p className={s.lost} data-missed tabIndex={-1}>
              {result.missed.length === 1 ? "One row" : `${result.missed.length} rows`} of the document {result.missed.length === 1 ? "is" : "are"} missing from your answer
              {open ? <span className={s.truth}>{result.missed.join("; ")}</span> : "."}
            </p>
          )}

          <details className={s.json}>
            <summary>The JSON a miner sends for this sheet</summary>
            <pre tabIndex={0} aria-label="The answer as JSON">
              {JSON.stringify(build(doc, sheet).answer, null, 2)}
            </pre>
          </details>

          <div className={s.bar}>
            <button type="submit" className={`${t.button} ${t.primary}`}>
              {result ? "Score it again" : "Score my answer"}
            </button>
            <button type="button" className={t.button} onClick={() => restart(draftOf(doc))}>
              Reset
            </button>
            <button type="button" className={t.button} onClick={() => restart(start(blankSheet(doc), true))}>
              Blank sheet
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
