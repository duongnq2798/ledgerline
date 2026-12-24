import { getImageProps } from "next/image";
import type { CSSProperties } from "react";
import { preload } from "react-dom";
import type { Specimen, SpecimenField } from "@/lib/content";
import type { StampWord } from "@/lib/verdict";
import { diffParts, fieldMark, receiptRows } from "@/lib/words";
import { Stamp } from "./Stamp";
import s from "./Receipt.module.css";

/** What the receipt's corner says about its round: the round's live stamp, or why there is none. */
export type ReceiptVerdict =
  | { kind: "stamp"; word: StampWord; label?: string; sha: string }
  | { kind: "none"; note: string };

const SCHEMA_NAMES: Record<string, string> = {
  commercial_invoice: "Commercial invoice",
  receipt: "Receipt",
  vn_einvoice: "Vietnamese e-invoice",
};
const AMOUNTS = new Set(["subtotal", "service_charge", "tax_total", "total"]);

function schemaName(id: string): string {
  const base = id.split(".")[0] ?? id;
  return SCHEMA_NAMES[base] ?? base.replaceAll("_", " ");
}

/** A value as the miner returned it, or the truth, raw. When the two differ by a few letters,
 * those letters are marked in both cells. */
function Value({ value, other }: { value: string | null; other: string | null }) {
  if (value === null) return <span className={s.null}>null</span>;
  if (other === null || other === value) return <>{value}</>;
  const d = diffParts(value, other);
  const mid = d.a;
  // Mark only a small difference; a wholly different value is shown plainly.
  if (mid.length === 0 || mid.length > Math.max(3, value.length / 3)) return <>{value}</>;
  return (
    <>
      {d.pre}
      <mark className={s.diff}>{mid}</mark>
      {d.post}
    </>
  );
}

function Row({ f }: { f: SpecimenField }) {
  const m = fieldMark(f.score);
  return (
    <tr className={m.ok ? undefined : s.wrong} role="row">
      <th scope="row" role="rowheader" className={s.field}>
        {f.name}
      </th>
      <td role="cell" className={s.value} data-label="Miner">
        <Value value={f.miner} other={f.truth} />
      </td>
      <td role="cell" className={s.value} data-label="Truth">
        <Value value={f.truth} other={f.miner} />
      </td>
      <td role="cell" className={m.ok ? s.ok : s.bad}>
        <span aria-hidden="true">
          {m.glyph}
          {m.score && ` ${m.score}`}
        </span>
        <span className="visually-hidden">{m.label}</span>
      </td>
    </tr>
  );
}

function Head() {
  return (
    <thead className={s.thead}>
      <tr role="row">
        <th scope="col" role="columnheader">Field</th>
        <th scope="col" role="columnheader">Miner answer</th>
        <th scope="col" role="columnheader">Truth</th>
        <th scope="col" role="columnheader" className={s.markHead}>
          <span aria-hidden="true">✓/✗</span>
          <span className="visually-hidden">Result</span>
        </th>
      </tr>
    </thead>
  );
}

/** The home hero's specimen (spec §4.1, §6): a document from a published round, pinned like a
 * sheet; the recompute's check lines and the round's stamp; then every field the miner returned
 * beside the truth: the first `max` rows in reading order (the wrong ones come early), and the rest
 * behind "All n fields", so the hero stays about one screen tall. Server-rendered; the motion is CSS only. */
export function Receipt({ specimen, verdict, max = 6 }: { specimen: Specimen; verdict: ReceiptVerdict; max?: number }) {
  const { round, docIndex, docCount, miner, flow } = specimen;
  const { shown, rest, remainder } = receiptRows(specimen, max);
  const alt = `${schemaName(specimen.schemaId)}, document ${docIndex + 1} of ${docCount} in round ${round}`;
  const sizes = "(min-width: 60rem) 40rem, calc(100vw - 2rem)";
  const { props: img } = getImageProps({
    src: specimen.image,
    width: specimen.imageWidth,
    height: specimen.imageHeight,
    alt,
    sizes,
    preload: true,
  });
  preload(img.src, { as: "image", imageSrcSet: img.srcSet, imageSizes: sizes, fetchPriority: "high" });

  const matched = verdict.kind === "stamp" && verdict.word === "MATCH" && !verdict.label;
  const lines = [
    `drand round ${flow.drandRound}`,
    `seed ${flow.seedPrefix}…`,
    `${flow.miners} miners × ${docCount} documents rescored`,
    `log sha256 ${flow.logSha256Prefix}…`,
  ];
  const amounts = specimen.fields.some((f) => AMOUNTS.has(f.name));

  return (
    <figure className={s.receipt}>
      <div className={s.top}>
        <a className={s.photo} href={specimen.image}>
          {/* getImageProps (next/image): the optimised srcset and size, with no client component. */}
          <img {...img} className={s.img} />
        </a>
        {/* The stamp sits where the document's signature goes; it is pressed after the check lines. */}
        {verdict.kind === "stamp" && (
          <div className={s.press}>
            {/* F1: the stamp says what it is about (the round's replay); "recomputed" only for a
                real verdict, never beside NOT CONFIRMED. */}
            <Stamp
              round={round}
              word={verdict.word}
              label={verdict.label}
              sha={verdict.sha}
              href={`/rounds/${round}`}
              subject={verdict.label === undefined ? "recomputed" : undefined}
            />
          </div>
        )}
      </div>

      {/* F29: a visible caption, so the ticks read as the self-check's results, not as checks run now. */}
      <p className={s.linesCap} id={`lines-${round}`}>
        {matched ? `From the validator's self-check of round ${round}` : `What the validator's self-check of round ${round} replays`}
      </p>
      <ul className={s.lines} aria-labelledby={`lines-${round}`}>
        {lines.map((line, k) => (
          <li key={line} style={{ "--k": k } as CSSProperties}>
            <span className={matched ? s.okTag : s.dotTag} aria-hidden="true">
              {matched ? "ok" : "··"}
            </span>
            {line}
          </li>
        ))}
      </ul>
      {verdict.kind === "none" && <p className={s.note}>{verdict.note}</p>}

      <table className={s.table} role="table">
        <caption className="visually-hidden">
          The first {shown.length} of the {specimen.fields.length} fields miner {miner.uid} returned for this document, beside the truth
        </caption>
        <Head />
        <tbody>
          {shown.map((f) => (
            <Row key={f.name} f={f} />
          ))}
        </tbody>
      </table>
      {remainder > 0 && (
        <details className={s.more}>
          <summary>All {specimen.fields.length} fields</summary>
          <table className={s.table} role="table">
            <caption className="visually-hidden">The other {remainder} fields</caption>
            <Head />
            <tbody>
              {rest.map((f) => (
                <Row key={f.name} f={f} />
              ))}
            </tbody>
          </table>
        </details>
      )}

      <figcaption className={s.foot}>
        <span className={s.footLine}>
          Document score <span className={s.figure}>{specimen.docScore.toFixed(3)}</span> · round {round}, document{" "}
          {docIndex + 1} of {docCount} · miner {miner.uid} ({miner.role})
        </span>
        <span className={s.footLine}>
          {specimen.imageMatchesLog
            ? "The image is byte-identical to the image the miners received."
            : "The image is regenerated from the round's logged seed."}{" "}
          {amounts && "Amounts are integers in minor units (cents), as the schema stores them."}
        </span>
      </figcaption>
    </figure>
  );
}
