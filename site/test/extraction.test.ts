import { describe, expect, it } from "vitest";
import samples from "@/content/try-samples.json";
import { type Check, type Json, checkWords, decimal, headerFields, lineItems, money, parseAnswer, toCsv } from "@/lib/extraction";

const by = (schema: string) => samples.find((s) => s.schema_id === schema)!;
const receipt = by("receipt.v1");

describe("amounts", () => {
  it("are scaled by the document's currency, and left raw when it names none", () => {
    expect(money(1409287_24, "EUR")).toBe("1,409,287.24");
    expect(money(1778000, "VND")).toBe("1,778,000");
    expect(decimal(5, "USD")).toBe("0.05");
    expect(decimal(-1234, "USD")).toBe("-12.34");
    expect(decimal(1234, null)).toBe("1234");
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
    expect(checkWords(fail, receipt.result as Json).note).toBe("Adds up to 1,794,000, the document says 1,778,000: off by 16,000");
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
  });

  it("keeps the header fields of a document without rows", () => {
    expect(toCsv({ invoice_number: "A1", line_items: null })).toBe("\uFEFFinvoice_number,row\r\nA1,\r\n");
  });
});

describe("parseAnswer", () => {
  const ok = { schema_id: "receipt.v1", result: { total: 1 }, checks: receipt.checks, served_by: { uid: 12, latency_s: 3.21 } };
  it("reads the gateway's answer and refuses anything else", () => {
    expect(parseAnswer(ok)?.servedBy).toBe("Read by the miner at uid 12 in 3.2 s");
    for (const bad of [null, [], { ...ok, result: [] }, { ...ok, checks: undefined }, { ...ok, checks: [{ status: "great" }] }, { error: "busy" }])
      expect(parseAnswer(bad)).toBeNull();
  });
});
