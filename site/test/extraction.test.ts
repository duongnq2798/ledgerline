import { describe, expect, it } from "vitest";
import samples from "@/content/try-samples.json";
import { type Check, type Json, type Misread, checkWords, compare, decimal, headerFields, lineItems, money, parseAnswer, toCsv } from "@/lib/extraction";

const by = (schema: string) => samples.find((s) => s.schema_id === schema)!;
const receipt = by("receipt.v1");

describe("amounts", () => {
  it("are scaled by the document's currency, and left raw when it names none", () => {
    expect(money(1409287_24, "EUR")).toBe("1,409,287.24");
    expect(money(1778000, "VND")).toBe("1,778,000");
    expect(decimal(5, "USD")).toBe("0.05");
    expect(decimal(-1234, "USD")).toBe("-12.34");
    expect(decimal(1234, null)).toBe("1234");
    expect(decimal(150000, " vnd ")).toBe("150000");
  });
});

describe("the samples", () => {
  it("come from one published round and tell three different stories", () => {
    expect(new Set(samples.map((s) => s.round)).size).toBe(1);
    const failed = samples.map((s) => s.checks.filter((c) => c.status === "fail").map((c) => c.check));
    expect(failed).toEqual([[], ["rows_to_subtotal"], ["subtotal_to_total"]]);
    expect(samples.map((s) => [s.misread.length > 0, s.defective])).toEqual([[false, false], [true, false], [false, true]]);
  });

  it("explain a failed check in the document's own money", () => {
    const fail = receipt.checks.find((c) => c.status === "fail") as Check;
    expect(checkWords(fail, receipt.result as Json, true).note).toBe("Adds up to 1,794,000, the document says 1,778,000: off by 16,000");
    expect(checkWords(fail, receipt.result as Json, false).note).toContain("the miner read 1,778,000");
  });

  it("show every header field the answer has, and every row", () => {
    for (const s of samples) {
      const r = s.result as Json;
      const nested = (o: unknown) => Object.keys((o ?? {}) as object).length;
      const plain = Object.keys(r).filter((k) => !["seller", "buyer", "line_items", "arithmetic_consistent"].includes(k));
      expect(headerFields(r)).toHaveLength(plain.length + nested(r.seller) + nested(r.buyer));
      expect(lineItems(r).rows).toHaveLength((r.line_items as unknown[]).length);
    }
  });
});

describe("checkWords", () => {
  it("never says every row when only some could be checked", () => {
    const row = (n: number): Check => ({ check: "row_amounts", status: "pass", detail: `quantity x unit_price = amount in ${n} of 10 rows` });
    expect(checkWords(row(10), {}, false)).toEqual({ title: "Quantity × unit price = amount, in every row", note: null });
    expect(checkWords(row(1), {}, false).note).toContain("1 of 10 rows");
  });
});

describe("compare", () => {
  const known = receipt.misread as Misread[];
  const recorded = receipt.result as Json;
  it("finds the recorded misreads again when a new reading repeats them", () => {
    const again = compare(recorded, known, recorded);
    expect(again.misread.map((m) => [m.row, m.field, m.truth])).toEqual(expect.arrayContaining(known.map((m) => [m.row, m.field, m.truth])));
    expect(again.misread).toHaveLength(known.length);
  });
  it("does not compare rows when their number is wrong", () => {
    const short = { ...recorded, line_items: (recorded.line_items as unknown[]).slice(1) };
    const { misread, note } = compare(recorded, known, short);
    expect(misread.every((m) => m.row === null)).toBe(true);
    expect(note).toContain("18 rows and the document has 19");
  });
  it("is quiet about a perfect reading", () => {
    const e = by("vn_einvoice.v1");
    expect(compare(e.result as Json, [], e.result as Json)).toEqual({ misread: [], note: "Compared with the truth: every value is right." });
  });
});

describe("toCsv", () => {
  it("writes one line per row with a BOM and decimal amounts", () => {
    const csv = toCsv(by("commercial_invoice.v1").result as Json);
    expect(csv.startsWith("\uFEFFinvoice_number,issue_date,currency,")).toBe(true);
    const lines = csv.trimEnd().split("\r\n");
    expect(lines).toHaveLength(1 + 5);
    expect(lines[1]).toContain('"398 Steinstrasse, Hamburg 20457, Germany"');
    expect(lines[1]!.endsWith("17820.422,1.53,27265.25")).toBe(true);
  });

  it("never lets a document's text run as a formula", () => {
    const csv = toCsv({ currency: "USD", seller: { name: '=HYPERLINK("http://x")' }, total: -500, line_items: [{ description: "@SUM(A1)", amount: -500 }] });
    expect(csv).toContain(`"'=HYPERLINK(""http://x"")"`);
    expect(csv).toContain("'@SUM(A1),-5.00");
    // A semicolon starts a new cell where the list separator is not a comma.
    expect(toCsv({ currency: "USD", seller: { name: "x;=1+1" } })).toContain(`"x;'=1+1"`);
  });

  it("keeps the header fields of a document without rows", () => {
    expect(toCsv({ invoice_number: "A1", currency: "USD", line_items: null })).toBe("\uFEFFinvoice_number,currency,row\r\nA1,USD,\r\n");
  });

  it("says so when amounts have no known scale", () => {
    expect(toCsv({ currency: null, total: 1250 })).toBe('\uFEFFcurrency,total,amount_scale,row\r\n,1250,"smallest unit; no currency found",\r\n');
  });
});

describe("parseAnswer", () => {
  const ok = { schema_id: "receipt.v1", result: { total: 1 }, checks: receipt.checks, served_by: { uid: 12, latency_s: 3.21 } };
  it("reads the gateway's answer and refuses anything else", () => {
    expect(parseAnswer(ok)?.servedBy).toBe("Read by the miner at uid 12 in 3.2 s");
    expect(parseAnswer({ ...ok, served_by: { uid: 11, latency_s: 0.011 } })?.servedBy).toBe("Read by the miner at uid 11, from its memory of the same image");
    for (const bad of [null, [], { ...ok, result: [] }, { ...ok, checks: undefined }, { ...ok, checks: [{ status: "great" }] }, { error: "busy" }])
      expect(parseAnswer(bad)).toBeNull();
  });
});
