/** The answer sheet of /be-the-miner: a document's fields as text in form controls, and the answer
 * they make. Amounts are typed as printed and sent in minor units, like a miner sends them. */

import desk from "@/content/miner-desk.json";
import facts from "@/content/gateway.json";
import { type Json, labelOf, money, shown } from "./extraction";
import { type DocScore, type FieldSpec, RULES, type SchemaSpec, dig, fieldValue, scoreDocument } from "./score";

export type Missed = { field: string; read: unknown; truth: unknown };
export type Standing = {
  uid: number;
  role: string | null;
  score: number;
  reason: string;
  f1_rows: number;
  missed_count: number;
  missed: Missed[];
};
export type DeskDoc = {
  round: number;
  formula: string;
  doc_index: number;
  doc_count: number;
  schema_id: string;
  image: string;
  image_width: number;
  image_height: number;
  truth: Json;
  draft_uid: number;
  draft: Json;
  standings: Standing[];
};
export const DOCS = desk.docs as unknown as DeskDoc[];
export const PAY = desk.pay;
/** Answers scored by both the site and the validator's code in the tests (test/score.test.ts). */
export const COMPARED = 320;

export type Sheet = { header: Record<string, string>; rows: Record<string, string>[] };
export type Errors = Record<string, string>;

const EXP = facts.currencyExp as Record<string, number>;
const MAX_DIGITS = 15; // beyond it a JavaScript number loses digits

export const specOf = (doc: DeskDoc): SchemaSpec => RULES.schemas[doc.schema_id]!;
export const headerKey = (path: string) => path;
export const rowKey = (row: number, path: string) => `${row}/${path}`;

const OWN_LABELS: Record<string, string> = {
  arithmetic_consistent: "Do its numbers add up?",
  invoice_number: "Document number",
  issue_date: "Issue date",
};
export function fieldLabel(path: string): string {
  return OWN_LABELS[path] ?? labelOf(path);
}

function toText(f: FieldSpec, value: unknown, currency: unknown): string {
  if (value === null || value === undefined) return "";
  return f.type === "amount" ? money(value as number, currency) : String(value);
}

export function sheetOf(doc: DeskDoc, answer: Json): Sheet {
  const spec = specOf(doc);
  const text = (fields: FieldSpec[], from: Json) =>
    Object.fromEntries(fields.map((f) => [f.path, toText(f, dig(from, f.path), doc.truth.currency)]));
  return { header: text(spec.header, answer), rows: ((answer.line_items ?? []) as Json[]).map((r) => text(spec.line, r)) };
}

export function blankSheet(doc: DeskDoc): Sheet {
  const s = sheetOf(doc, doc.draft);
  const blank = (x: Record<string, string>) => Object.fromEntries(Object.keys(x).map((k) => [k, ""]));
  return { header: blank(s.header), rows: s.rows.map(blank) };
}

/** An amount as printed, "219,840", "219.840" or "1.335,64", in minor units; null when it is not a
 * number. A separator before exactly three last digits groups thousands; before any other number of
 * digits it is the decimal point. */
export function parseAmount(text: string, exp: number): number | null {
  const s = text.replace(/\s/g, "");
  const m = s.match(/^(-?)(\d[\d.,]*?)(?:[.,](\d{1,2}|\d{4,}))?$/);
  if (!m) return null;
  const whole = m[2]!;
  if (!/^\d+$/.test(whole) && !/^\d{1,3}([.,]\d{3})+$/.test(whole)) return null;
  const decimals = (m[3] ?? "").padEnd(exp + 1, "0");
  const digits = whole.replace(/[.,]/g, "") + decimals.slice(0, exp);
  if (digits.length > MAX_DIGITS) return null;
  const n = Number(digits) + (decimals[exp]! >= "5" ? 1 : 0); // half up, as schemas/registry.py says
  return m[1] && n !== 0 ? -n : n;
}

/** A quantity, "15,160.07" or "1,5"; null when it is not a number. A comma groups thousands when a
 * point follows or three digits end the number, and is the decimal point otherwise. */
export function parseQuantity(text: string): number | null {
  const s = text.replace(/\s/g, "");
  if (/^-?\d+([.,]\d+)?$/.test(s) && !/^-?\d{1,3},\d{3}$/.test(s)) return finite(s.replace(",", "."));
  if (/^-?\d{1,3}(,\d{3})+(\.\d+)?$/.test(s)) return finite(s.replaceAll(",", ""));
  return null;
}
const finite = (s: string) => (s.replace(/\D/g, "").length > MAX_DIGITS ? null : Number(s));

export const BAD_DATE = "Type a full date with a four-digit year, or leave it blank.";

function parse(f: FieldSpec, text: string, exp: number): { value: unknown } | { error: string } {
  const s = text.trim();
  if (s === "") return { value: null };
  if (f.type === "amount" || f.type === "quantity") {
    const n = f.type === "amount" ? parseAmount(s, exp) : parseQuantity(s);
    return n === null ? { error: "Type a number, or leave it blank." } : { value: n };
  }
  if (f.type === "date" && !/^\d{4}-\d{2}-\d{2}$/.test(s)) return { error: BAD_DATE };
  if (f.type === "bool") return { value: s === "true" };
  return { value: text };
}

export type Built = { answer: Json; errors: Errors; /** the sheet's row behind each answer row */ rowAt: number[] };

/** The answer the sheet makes. A row left blank everywhere is not sent. */
export function build(doc: DeskDoc, sheet: Sheet): Built {
  const spec = specOf(doc);
  const exp = EXP[String(doc.truth.currency)] ?? 2;
  const errors: Errors = {};
  const answer: Json = {};
  const read = (f: FieldSpec, text: string, key: string) => {
    const p = parse(f, text, exp);
    if ("error" in p) errors[key] = p.error;
    return "value" in p ? p.value : null;
  };
  for (const f of spec.header) {
    const [head, leaf] = f.path.split(".") as [string, string?];
    const value = read(f, sheet.header[f.path] ?? "", headerKey(f.path));
    if (leaf) ((answer[head] ??= {}) as Json)[leaf] = value;
    else answer[head] = value;
  }
  const rowAt: number[] = [];
  answer.line_items = sheet.rows.flatMap((r, i) => {
    if (Object.values(r).every((t) => t.trim() === "")) return [];
    rowAt.push(i);
    return [Object.fromEntries(spec.line.map((f) => [f.path, read(f, r[f.path] ?? "", rowKey(i, f.path))]))];
  });
  return { answer, errors, rowAt };
}

export type Mark = { value: number; weight: number; truth: string | null };
export type Marked = {
  score: DocScore;
  /** Marks by headerKey and rowKey. */
  marks: Record<string, Mark>;
  /** Rows of the sheet that match no row of the document. */
  strays: number[];
  /** Rows of the document that no row of the sheet was paired with, as printed. */
  missed: string[];
  /** What the same answer scores with the header fields that lost points left blank, when that is more. */
  blank: number | null;
};

export function mark(doc: DeskDoc, built: Built): Marked {
  const spec = specOf(doc);
  const { truth } = doc;
  const { answer, rowAt } = built;
  const score = scoreDocument(doc.schema_id, truth, answer);
  const marks: Record<string, Mark> = {};
  for (const f of spec.header)
    marks[headerKey(f.path)] = {
      value: score.values[f.path]!,
      weight: f.critical ? 2 : 1,
      truth: shown(f.path, dig(truth, f.path), truth.currency),
    };
  const rows = truth.line_items as Json[];
  const given = answer.line_items as Json[];
  for (const m of score.matched)
    for (const f of spec.line)
      marks[rowKey(rowAt[m.answer]!, f.path)] = {
        value: Math.max(0, fieldValue(f, rows[m.truth]![f.path], given[m.answer]![f.path])),
        weight: 1,
        truth: shown(f.path, rows[m.truth]![f.path], truth.currency),
      };
  const paired = new Set(score.matched.map((m) => m.answer));
  const wrong = spec.header.filter((f) => score.values[f.path]! < 0);
  const cleared = structuredClone(answer);
  for (const f of wrong) {
    const [head, leaf] = f.path.split(".") as [string, string?];
    if (leaf) (cleared[head] as Json)[leaf] = null;
    else cleared[head] = null;
  }
  const blank = wrong.length ? scoreDocument(doc.schema_id, truth, cleared).docAcc : 0;
  const found = new Set(score.matched.map((m) => m.truth));
  const missed = rows
    .filter((_, i) => !found.has(i))
    .map((r) => spec.line.map((f) => shown(f.path, r[f.path], truth.currency)).filter((v) => v !== null).join(", "));
  return { score, marks, missed, strays: rowAt.filter((_, i) => !paired.has(i)), blank: blank > score.docAcc + 0.0005 ? blank : null };
}

/** "+1", "0", "−3", "+0.96". */
export function points(value: number): string {
  const n = Math.abs(value) > 0.995 || value === 0 ? String(Math.round(Math.abs(value))) : (Math.floor(Math.abs(value) * 100) / 100).toFixed(2);
  return (value > 0 ? "+" : value < 0 && Number(n) !== 0 ? "−" : "") + n;
}

/** A score with three decimals, never rounded up to a perfect 1.000. */
export const score3 = (x: number) => (x < 1 - 1e-9 && x > 0.9995 ? "0.999" : x.toFixed(3));

export type Line = { uids: number[]; name: string; score: number; note: string };

const NAMES: Record<string, string> = {
  "honest VLM": "vlm",
  "honest VLM-b": "vlm-b",
  "exact copy": "copy of vlm",
  "perturbed copy": "copy of vlm",
  "noisy copy": "noisy copy of vlm",
  "floor: baseline": "OCR baseline",
  "floor: random": "random answers",
  "floor: prior": "guesses, never looks",
  "floor: oversize": "oversized answers",
};

function note(doc: DeskDoc, s: Standing, open: boolean): string {
  if (s.reason) return `No valid answer (${s.reason})`;
  const row = s.f1_rows < 1 ? "rows wrong or missing" : "";
  if (s.missed_count === 0) return row ? `Header right, ${row}` : "Every field right";
  if (s.missed.length === 0) return `${s.missed_count} header fields wrong or blank`;
  const each = s.missed.map((m) => {
    const read = shown(m.field, m.read, doc.truth.currency);
    const name = fieldLabel(m.field);
    return read === null ? `${name} left blank` : open ? `${name} read as ${read}` : `${name} wrong`;
  });
  return [...each, ...(row ? ["a row partly wrong"] : [])].join("; ");
}

/** The round's miners on this document, best first; miners that answered alike share a line.
 * `open`: the visitor has seen the truth, so what others read can be shown. */
export function standings(doc: DeskDoc, open: boolean): Line[] {
  const groups = new Map<string, { line: Line; names: Set<string> }>();
  for (const s of doc.standings) {
    const key = JSON.stringify([s.score, s.reason, s.missed_count, s.missed, s.f1_rows]);
    const name = s.role === null ? "outside miner" : (NAMES[s.role] ?? s.role);
    const g = groups.get(key);
    if (g) {
      g.line.uids.push(s.uid);
      g.names.add(name);
    } else groups.set(key, { line: { uids: [s.uid], name, score: s.score, note: note(doc, s, open) }, names: new Set([name]) });
  }
  return [...groups.values()].map(({ line, names }) => ({
    ...line,
    name: names.has("vlm") && names.has("copy of vlm") ? "vlm and its copies" : [...names].join(", "),
  }));
}

/** How many of the round's miners the subnet's own team runs. */
export const ours = (doc: DeskDoc) => doc.standings.filter((s) => s.role !== null).length;

const list = (uids: number[]) =>
  uids.length === 1 ? `uid ${uids[0]}` : `uids ${uids.slice(0, -1).join(", ")} and ${uids.at(-1)}`;

/** Where a score stands among the round's miners, in one sentence. */
export function placeWords(doc: DeskDoc, score: number): string {
  const s = Number(score.toFixed(4));
  const above = doc.standings.filter((x) => x.score > s).length;
  const level = doc.standings.filter((x) => x.score === s).map((x) => x.uid);
  const n = doc.standings.length;
  if (s === 0) return "Zero: nothing right is left after the mistakes and blanks.";
  if (level.length) return `Level with ${list(level)}${above ? `, behind ${above} of the round's ${n} miners` : ": nobody did better"}.`;
  return `Behind ${above} of the round's ${n} miners, ahead of ${n - above}.`;
}
