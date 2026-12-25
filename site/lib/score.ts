/** The validator's document score (ledgerline/score/{normalize,fields,lineitems,document}.py) for
 * the /be-the-miner page, where a visitor's own answer is scored in the browser. The field types and
 * constants come from content/miner-desk.json, which scripts/site_miner_desk.py writes from the
 * Python. test/score.test.ts and tests/test_site_score.py score the same answers with both.
 *
 * Not repeated here: the check of an answer against its JSON schema, which gives a document 0. The
 * page's form (lib/miner-desk.ts) can only build answers that pass it. */

import desk from "@/content/miner-desk.json";
import type { Json } from "./extraction";

export type FieldSpec = {
  path: string;
  type: "amount" | "quantity" | "date" | "id" | "enum" | "text" | "bool";
  critical?: boolean;
  casefold?: boolean;
  enum?: string[];
};
export type SchemaSpec = { header: FieldSpec[]; line: FieldSpec[] };
export type RowMatch = { truth: number; answer: number; sim: number };
export type DocScore = { docAcc: number; header: number; f1Rows: number; values: Record<string, number>; matched: RowMatch[] };

export const RULES = desk.rules as unknown as { wHeader: number; wRows: number; minSim: number; schemas: Record<string, SchemaSpec> };

const isObject = (x: unknown): x is Json => typeof x === "object" && x !== null && !Array.isArray(x);

/** What Python's str.split() and str.strip() call whitespace; JavaScript's \s differs. */
const SPACE = "\\t-\\r\\x1c-\\x20\\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
const SPACES = new RegExp(`[${SPACE}]+`, "g");
const strip = (s: string) => s.replace(new RegExp(`^[${SPACE}]+|[${SPACE}]+$`, "g"), "");

const CONFUSABLE: Record<string, string> = { "\u00d0": "\u0110", "\u0189": "\u0110", "\u00f0": "\u0111", "\u0256": "\u0111" };
const unconfuse = (s: string) => s.replace(/[\u00d0\u0189\u00f0\u0256]/g, (c) => CONFUSABLE[c]!);

const TONE = "[\\u0323\\u0300\\u0301\\u0303\\u0309]";
const END = "(?![\\p{L}\\p{Nl}\\p{No}\\u0300-\\u036f])";
const OA_OE = new RegExp(`([oO])([aAeE])(${TONE})${END}`, "gu");
const UY = new RegExp(`([uU])([yY])(${TONE})${END}`, "gu");

/** Python's str.casefold(), one code point at a time: through upper case, so that ß is ss and a
 * final sigma is a sigma. The dotless i keeps its own form. */
const casefold = (s: string) =>
  Array.from(s, (c) => (c === "\u0131" ? c : c === "\u1e9e" ? "ss" : Array.from(c.toUpperCase(), (u) => u.toLowerCase()).join(""))).join("");

export function canonText(text: string, fold = false): string {
  let s = unconfuse(text).normalize("NFD");
  s = s.replace(OA_OE, "$1$3$2");
  // "qu" is one consonant. Checked by hand: older Safari has no lookbehind.
  s = s.replace(UY, (all, u: string, y: string, tone: string, at: number) => (/[qQ]/.test(s[at - 1] ?? "") ? all : u + tone + y));
  s = strip(s.normalize("NFC").replace(SPACES, " "));
  return fold ? casefold(s).normalize("NFC") : s;
}

export const canonId = (id: string): string =>
  unconfuse(id.normalize("NFKC")).replace(SPACES, "").toUpperCase().replace(/^#+/, "");

function levenshtein(a: string[], b: string[]): number {
  let row = b.map((_, j) => j + 1);
  a.forEach((x, i) => {
    let diagonal = i;
    let left = i + 1;
    row = row.map((up, j) => {
      const cost = Math.min(up + 1, left + 1, diagonal + (x === b[j] ? 0 : 1));
      diagonal = up;
      return (left = cost);
    });
  });
  return b.length === 0 ? a.length : row[b.length - 1]!;
}

function cer(truth: string, answer: string): number {
  const t = Array.from(truth);
  if (t.length === 0) return answer === "" ? 0 : 1;
  return levenshtein(t, Array.from(answer)) / t.length;
}

/** Python's round(): halves go to the even neighbour. */
function roundEven(x: number): number {
  const floor = Math.floor(x);
  const rest = x - floor;
  return rest > 0.5 || (rest === 0.5 && floor % 2 !== 0) ? floor + 1 : floor;
}

function equal(f: FieldSpec, truth: unknown, answer: unknown): boolean {
  switch (f.type) {
    case "amount":
      return Number.isInteger(answer) && answer === truth;
    case "quantity":
      return typeof answer === "number" && Number.isFinite(answer) && roundEven(answer * 1000) === roundEven((truth as number) * 1000);
    case "id":
      return typeof answer === "string" && canonId(answer) === canonId(truth as string);
    case "bool":
      return answer === truth;
    default:
      return typeof answer === "string" && strip(answer) === truth;
  }
}

/** One field's value, from −3 to +1. */
export function fieldValue(f: FieldSpec, truth: unknown, given: unknown): number {
  const answer = given === undefined || (typeof given === "string" && strip(given) === "") ? null : given;
  if (truth === null || truth === undefined) return answer === null ? 1 : -1;
  if (answer === null) return 0;
  if (f.type === "text") {
    if (typeof answer !== "string") return -1;
    const rate = cer(canonText(truth as string, f.casefold), canonText(answer, f.casefold));
    return 2 * Math.max(0, 1 - 2 * rate) - 1;
  }
  if (equal(f, truth, answer)) return 1;
  return f.critical ? -3 : -1;
}

/** The pairing of rows with the largest total (the Hungarian algorithm, on costs of −value).
 * Returns the column of each row, or −1. */
function assign(value: number[][]): number[] {
  const n = value.length;
  const m = value[0]!.length;
  if (n > m) {
    const back = assign(value[0]!.map((_, j) => value.map((r) => r[j]!)));
    const out = new Array<number>(n).fill(-1);
    back.forEach((i, j) => (out[i] = j));
    return out;
  }
  const u = new Array<number>(n + 1).fill(0);
  const v = new Array<number>(m + 1).fill(0);
  const rowOf = new Array<number>(m + 1).fill(0); // the row on each column, 1-based; 0 is free
  for (let i = 1; i <= n; i++) {
    const way = new Array<number>(m + 1).fill(0);
    const min = new Array<number>(m + 1).fill(Infinity);
    const used = new Array<boolean>(m + 1).fill(false);
    let col = 0;
    rowOf[0] = i;
    do {
      used[col] = true;
      const r = rowOf[col]!;
      let delta = Infinity;
      let next = 0;
      for (let j = 1; j <= m; j++) {
        if (used[j]) continue;
        const cost = -value[r - 1]![j - 1]! - u[r]! - v[j]!;
        if (cost < min[j]!) [min[j], way[j]] = [cost, col];
        if (min[j]! < delta) [delta, next] = [min[j]!, j];
      }
      for (let j = 0; j <= m; j++) {
        if (used[j]) {
          u[rowOf[j]!]! += delta;
          v[j]! -= delta;
        } else min[j]! -= delta;
      }
      col = next;
    } while (rowOf[col] !== 0);
    while (col !== 0) {
      rowOf[col] = rowOf[way[col]!]!;
      col = way[col]!;
    }
  }
  const out = new Array<number>(n).fill(-1);
  for (let j = 1; j <= m; j++) if (rowOf[j]) out[rowOf[j]! - 1] = j - 1;
  return out;
}

const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);

function scoreRows(fields: FieldSpec[], truth: Json[], answer: unknown[]): { f1: number; matched: RowMatch[] } {
  if (truth.length === 0 && answer.length === 0) return { f1: 1, matched: [] };
  if (truth.length === 0 || answer.length === 0) return { f1: 0, matched: [] };
  const sim = truth.map((t) =>
    answer.map((a) => {
      if (!isObject(a)) return 0;
      const s = sum(fields.map((f) => Math.max(0, fieldValue(f, t[f.path], a[f.path])))) / fields.length;
      return s >= RULES.minSim ? s : 0;
    }),
  );
  const matched = assign(sim)
    .map((j, i) => ({ truth: i, answer: j, sim: j < 0 ? 0 : sim[i]![j]! }))
    .filter((m) => m.sim > 0);
  return { f1: (2 * sum(matched.map((m) => m.sim))) / (truth.length + answer.length), matched };
}

/** A value inside an answer by its dotted path; undefined when a part is missing. */
export function dig(answer: Json, path: string): unknown {
  let node: unknown = answer;
  for (const part of path.split(".")) node = isObject(node) ? node[part] : undefined;
  return node;
}

const rowsOf = (x: Json): Json[] => (Array.isArray(x.line_items) ? x.line_items : []);

/** An answer that passes the schema, scored against the truth. */
export function scoreDocument(schemaId: string, truth: Json, answer: Json): DocScore {
  const spec = RULES.schemas[schemaId]!;
  const values: Record<string, number> = {};
  let num = 0;
  let den = 0;
  for (const f of spec.header) {
    const v = fieldValue(f, dig(truth, f.path), dig(answer, f.path));
    const w = f.critical ? 2 : 1;
    values[f.path] = v;
    num += w * v;
    den += w;
  }
  const header = Math.max(0, num / den);
  const rows = scoreRows(spec.line, rowsOf(truth), rowsOf(answer));
  return { docAcc: RULES.wHeader * header + RULES.wRows * rows.f1, header, f1Rows: rows.f1, values, matched: rows.matched };
}
