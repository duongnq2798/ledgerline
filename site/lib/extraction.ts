/** One extraction as /try shows it: a sample's recorded answer or a live answer of the gateway.
 * Shared by the server page and the browser; every string in a result comes from a miner and is
 * only ever rendered as text. */

import facts from "@/content/gateway.json";

export type Check = {
  check: string;
  status: "pass" | "fail" | "not_checkable";
  detail: string;
  computed?: number;
  printed?: number;
  rows?: number[];
};
export type Json = Record<string, unknown>;
export type Answer = { schemaId: string; result: Json; checks: Check[]; servedBy: string };

const isObject = (x: unknown): x is Json => typeof x === "object" && x !== null && !Array.isArray(x);
const isCheck = (x: unknown): x is Check =>
  isObject(x) && typeof x.check === "string" && typeof x.detail === "string" &&
  (x.status === "pass" || x.status === "fail" || x.status === "not_checkable");

/** The gateway's 200 answer, or null when it is not one this page can show. */
export function parseAnswer(x: unknown): Answer | null {
  if (!isObject(x) || typeof x.schema_id !== "string" || !isObject(x.result)) return null;
  if (!Array.isArray(x.checks) || !x.checks.every(isCheck) || !isObject(x.served_by)) return null;
  const { uid, latency_s: s } = x.served_by;
  const who = typeof uid === "number" ? `Read by the miner at uid ${uid}` : "Read by a miner";
  // No model answers in a tenth of a second: the miner keeps its last answers for 30 minutes.
  const how = typeof s !== "number" ? "" : s < 0.1 ? ", from its memory of the same image" : ` in ${s.toFixed(1)} s`;
  return {
    schemaId: x.schema_id,
    result: x.result,
    checks: x.checks,
    servedBy: who + how,
  };
}

const EXP = facts.currencyExp as Record<string, number>;
const AMOUNTS = new Set(["subtotal", "service_charge", "tax_total", "total", "unit_price", "amount"]);

const grouped = (digits: string) => digits.replace(/\B(?=(\d{3})+(?!\d))/g, ",");

/** Whether amounts can be scaled: with no currency nobody can tell 1250 dong from 12.50 dollars. */
export const hasScale = (currency: unknown): currency is string => typeof currency === "string" && currency.trim() !== "";

/** An amount in minor units as a plain decimal ("1409287.24"); the raw integer when the document
 * names no currency, since its scale is then unknown. */
export function decimal(minor: number, currency: unknown): string {
  if (!hasScale(currency)) return String(minor);
  const exp = EXP[currency.trim().toUpperCase()] ?? 2;
  const digits = String(Math.abs(minor)).padStart(exp + 1, "0");
  const whole = digits.slice(0, digits.length - exp);
  return (minor < 0 ? "-" : "") + whole + (exp ? "." + digits.slice(-exp) : "");
}

/** The same with thousands separators, for reading: "1,409,287.24". */
export function money(minor: number, currency: unknown): string {
  const [whole = "", cents] = decimal(minor, currency).split(".");
  return grouped(whole) + (cents === undefined ? "" : "." + cents);
}

/** A field's value as text; null when the document prints none. */
export function shown(field: string, value: unknown, currency: unknown): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value === "number" && AMOUNTS.has(field)) return money(value, currency);
  if (typeof value === "boolean") return value ? "yes" : "no";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

const LABELS: Record<string, string> = {
  invoice_number: "Number",
  issue_date: "Date",
  currency: "Currency",
  ky_hieu: "Series (ký hiệu)",
  ma_cqt: "Tax authority code",
  "seller.name": "Seller",
  "seller.tax_id": "Seller tax ID",
  "seller.address": "Seller address",
  "buyer.name": "Buyer",
  "buyer.tax_id": "Buyer tax ID",
  "buyer.address": "Buyer address",
  payment_method: "Paid by",
  incoterms: "Incoterms",
  port_of_loading: "Port of loading",
  port_of_discharge: "Port of discharge",
  country_of_origin: "Country of origin",
  subtotal: "Subtotal",
  service_charge: "Service charge",
  tax_total: "Tax",
  total: "Total",
  description: "Description",
  hs_code: "HS code",
  unit: "Unit",
  quantity: "Quantity",
  unit_price: "Unit price",
  amount: "Amount",
  tax_rate: "Tax rate %",
};
const HEADER = Object.keys(LABELS).slice(0, Object.keys(LABELS).indexOf("description"));
const LINE = ["description", "hs_code", "unit", "quantity", "unit_price", "tax_rate", "amount"];
const NUMERIC = new Set(["quantity", "unit_price", "tax_rate", "amount"]);

export const labelOf = (field: string) => LABELS[field] ?? field;
export const isNumeric = (field: string) => NUMERIC.has(field);

function dig(result: Json, path: string): unknown {
  let node: unknown = result;
  for (const part of path.split(".")) node = isObject(node) ? node[part] : undefined;
  return node;
}

export type Field = { field: string; label: string; value: string | null };

/** The header fields the answer carries, in reading order. */
export function headerFields(result: Json): Field[] {
  return HEADER.map((field) => ({ field, raw: dig(result, field) }))
    .filter(({ raw }) => raw !== undefined)
    .map(({ field, raw }) => ({ field, label: labelOf(field), value: shown(field, raw, result.currency) }));
}

export function lineItems(result: Json): { columns: string[]; rows: Json[] } {
  const rows = Array.isArray(result.line_items) ? result.line_items.filter(isObject) : [];
  return { columns: LINE.filter((c) => rows.some((r) => r[c] !== undefined)), rows };
}

/** A check in plain words: its title, and the amounts it compared when they differ. `known`: the
 * document's true values are known (a sample). Otherwise the figure is only what the miner read. */
export function checkWords(c: Check, result: Json, known: boolean): { title: string; note: string | null } {
  const some = c.check === "row_amounts" && c.status === "pass" ? c.detail.match(/ in (\d+) of (\d+) rows$/) : null;
  if (some && some[1] !== some[2])
    return { title: "Quantity × unit price = amount", note: `Checked in ${some[1]} of ${some[2]} rows: the others lack one of the three` };
  const service = typeof result.service_charge === "number";
  const title =
    {
      row_amounts: "Quantity × unit price = amount, in every row",
      rows_to_subtotal: "The rows add up to the subtotal",
      subtotal_to_total: `Subtotal + tax${service ? " + service charge" : ""} = total`,
      issue_date: "The date is a real one",
    }[c.check] ?? c.check;
  if (c.status === "pass") return { title, note: null };
  if (c.computed === undefined || c.printed === undefined) return { title, note: c.detail };
  const m = (v: number) => money(v, result.currency);
  const gap = Math.abs(c.computed - c.printed);
  return { title, note: `Adds up to ${m(c.computed)}, ${known ? "the document says" : "the miner read"} ${m(c.printed)}: off by ${m(gap)}` };
}

/** A CSV cell. The text comes from a document somebody else wrote, so one that a spreadsheet would
 * run as a formula gets an apostrophe: at the start, and after a semicolon or a tab, which start a
 * new cell where the list separator is not a comma. */
function cell(value: unknown): string {
  if (value === null || value === undefined) return "";
  let s = String(value);
  if (typeof value === "string") s = s.replace(/(^|[;\t\r\n])(\s*)(?=[=+\-@])/g, "$1$2'");
  return /[",;\t\r\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
}

/** One line per row of the document, the header fields repeated on each, as accounting imports
 * expect. Amounts are plain decimals; with no currency they stay in the smallest unit, and a column
 * says so. Starts with a BOM, so Excel reads the Vietnamese as UTF-8. */
export function toCsv(result: Json): string {
  const { rows } = lineItems(result);
  const header = HEADER.filter((f) => dig(result, f) !== undefined);
  const line = LINE.filter((c) => rows.some((r) => r[c] !== undefined));
  // An amount is written as a number, a negative one included; everything else goes through cell().
  const out = (field: string, raw: unknown) =>
    typeof raw === "number" && AMOUNTS.has(field) ? decimal(raw, result.currency) : cell(raw);
  const raw = hasScale(result.currency) ? [] : ["smallest unit; no currency found"];
  const head = [...header, ...raw.map(() => "amount_scale"), "row", ...line.map((c) => `row_${c}`)];
  const top = [...header.map((f) => out(f, dig(result, f))), ...raw.map(cell)];
  const body = (rows.length ? rows : [{} as Json]).map((r, i) =>
    [...top, rows.length ? String(i + 1) : "", ...line.map((c) => out(c, r[c]))].join(","));
  return "\uFEFF" + [head.join(","), ...body].join("\r\n") + "\r\n";
}

export type Misread = { row: number | null; field: string; read: unknown; truth: unknown };

/** A new reading of a sample against its truth: the recorded answer with its misreads put right.
 * Rows are compared only when their number is right, since one missed row shifts all the others. */
export function compare(recorded: Json, known: Misread[], reading: Json): { misread: Misread[]; note: string } {
  const truthOf = (row: number | null, field: string, value: unknown) => {
    const m = known.find((x) => x.row === row && x.field === field);
    return m ? m.truth : value;
  };
  const misread: Misread[] = [];
  const check = (row: number | null, field: string, truth: unknown, read: unknown) => {
    if ((truth ?? null) !== (read ?? null)) misread.push({ row, field, read, truth });
  };
  for (const f of HEADER) check(null, f, truthOf(null, f, dig(recorded, f)), dig(reading, f));
  const want = lineItems(recorded).rows;
  const got = lineItems(reading).rows;
  if (want.length === got.length)
    want.forEach((r, i) => LINE.forEach((f) => check(i + 1, f, truthOf(i + 1, f, r[f]), got[i]![f])));
  const n = misread.length;
  const note = n === 0 ? "Compared with the truth: every value is right." : `Compared with the truth: ${n} value${n === 1 ? " is" : "s are"} wrong.`;
  return want.length === got.length
    ? { misread, note }
    : { misread, note: `It read ${got.length} rows and the document has ${want.length}, so the rows are not compared. In the header, ${n} value${n === 1 ? " is" : "s are"} wrong.` };
}

/** What to tell a visitor for an error code; the gateway's own detail is the fallback. */
export function errorWords(code: string, detail: string): string {
  const words: Record<string, string> = {
    ip_rate: `You have used this hour's ${facts.defaults.ipPerHour} tries. The samples still work.`,
    daily_cap: "Today's shared budget is used up. It resets at 00:00 UTC. The samples still work.",
    busy: "Other documents are being read right now. Try again in a minute.",
    no_answer: "No miner gave a usable answer for this file. Try a sharper photo, or another document type.",
    timeout: "The miners took too long. Try again in a minute.",
    heic: "This is a HEIC photo. Save it as JPEG first.",
    unsupported_type: "Only PNG, JPEG and one-page PDF files can be read.",
    pdf_pages: "This PDF has more than one page. Send one page.",
    too_large: "This file is too large: this page sends up to 4 MiB.",
  };
  return words[code] ?? (detail || "Something went wrong. Try again in a minute.");
}
