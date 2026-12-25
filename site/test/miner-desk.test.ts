import { readFileSync } from "node:fs";
import { createElement as h } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { MinerDesk, WORDS } from "@/components/MinerDesk";
import {
  COMPARED, DOCS, PAY, blankSheet, build, mark, ours, parseAmount, parseQuantity, placeWords, points, score3, sheetOf, specOf, standings,
} from "@/lib/miner-desk";
import { dig, fieldValue } from "@/lib/score";

const [receipt, invoice] = DOCS as [(typeof DOCS)[0], (typeof DOCS)[0]];
const marked = (doc: typeof receipt, change: (s: ReturnType<typeof sheetOf>) => void) => {
  const sheet = sheetOf(doc, doc.draft);
  change(sheet);
  return mark(doc, build(doc, sheet));
};

describe("amounts as printed", () => {
  it.each([
    ["219,840", 0, 219840], ["219.840", 0, 219840], ["219840", 0, 219840], ["1.234.567", 0, 1234567],
    ["219.840,00", 0, 219840], ["12.5", 0, 13], ["12.4", 0, 12], ["0", 0, 0], ["-500", 0, -500], ["-0", 0, 0],
    ["1335.64", 2, 133564], ["1,335.64", 2, 133564], ["1.335,64", 2, 133564], ["1335", 2, 133500], ["6.2", 2, 620],
    ["1,335", 2, 133500], ["0.005", 2, 500], ["1.2345", 2, 123], ["160 143.72", 2, 16014372],
  ])("%s with exponent %i is %i", (text, exp, want) => expect(parseAmount(text, exp)).toBe(want));
  it.each(["abc", "12a", "1,23,456", "--5", ".", "1234567890123456"])("%s is refused", (t) => expect(parseAmount(t, 0)).toBeNull());
});

describe("quantities", () => {
  it.each([["15160.07", 15160.07], ["15,160.07", 15160.07], ["1,5", 1.5], ["3,733", 3733], ["2", 2], ["0.125", 0.125], ["1,234,567", 1234567]])(
    "%s is %d", (text, want) => expect(parseQuantity(text)).toBe(want));
  it.each(["x", "1.2.3", "1,2,3", "2 pcs"])("%s is refused", (t) => expect(parseQuantity(t)).toBeNull());
});

describe("the sheet", () => {
  it.each(DOCS)("makes the answer the miner gave, unchanged ($schema_id)", (doc) => {
    const { answer, errors } = build(doc, sheetOf(doc, doc.draft));
    expect(errors).toEqual({});
    for (const f of specOf(doc).header) expect(dig(answer, f.path), f.path).toEqual(dig(doc.draft, f.path) ?? null);
    expect(answer.line_items).toEqual(doc.draft.line_items);
    expect(build(doc, sheetOf(doc, doc.truth)).answer).toEqual({ ...doc.truth });
  });

  it("sends no row that is blank everywhere, and says which field is not a number", () => {
    expect(build(receipt, blankSheet(receipt)).answer.line_items).toEqual([]);
    const s = sheetOf(receipt, receipt.draft);
    s.header.total = "lots";
    s.header.issue_date = "20255-08-08"; // the validator refuses the whole document for this
    s.rows[1]!.quantity = "?";
    expect(Object.keys(build(receipt, s).errors)).toEqual(["issue_date", "total", "1/quantity"]);
  });
});

describe("the page's claims", () => {
  const mistakes = (doc: typeof receipt) => {
    const m = marked(doc, () => {});
    return Object.entries(m.marks).filter(([, x]) => x.value < 1).map(([k]) => k);
  };
  it("one digit is wrong in the receipt, four values in the invoice", () => {
    expect(mistakes(receipt)).toEqual(["total"]);
    expect([dig(receipt.draft, "total"), dig(receipt.truth, "total")]).toEqual([219040, 219840]);
    expect(WORDS["receipt.v1"]!.story).toContain("One digit");
    expect(mistakes(invoice).sort()).toEqual(["0/description", "0/quantity", "invoice_number", "seller.address"]);
    expect(WORDS["commercial_invoice.v1"]!.story).toContain("Four of its values");
    expect(invoice.truth.arithmetic_consistent).toBe(false);
  });

  it("a wrong total costs 0.325, a blank one 0.081: the three results the round's miners had", () => {
    const wrong = marked(receipt, () => {});
    expect(score3(wrong.score.docAcc)).toBe("0.675");
    expect(score3(wrong.blank!)).toBe("0.919");
    const blank = marked(receipt, (s) => (s.header.total = ""));
    expect([score3(blank.score.docAcc), blank.blank]).toEqual(["0.919", null]);
    expect(marked(receipt, (s) => (s.header.total = "219.840")).score.docAcc).toBeCloseTo(1, 12);
    const logged = Object.fromEntries(receipt.standings.map((s) => [s.uid, score3(s.score)]));
    expect([logged[12], logged[13], logged[11]]).toEqual(["0.675", "0.919", "1.000"]);
  });

  it("the wrong digit is the third score of the round, and the pay figures follow from the log's", () => {
    expect(PAY).toMatchObject({ round: receipt.round, uid: receipt.draft_uid });
    expect(DOCS.map((d) => d.formula)).toEqual(["v5-hard-docs", "v5-hard-docs"]); // the source note names it once
    expect(DOCS.map((d) => [ours(d), d.standings.length])).toEqual([[10, 11], [10, 11]]);
    expect(receipt.standings.find((s) => s.uid === PAY.uid)!.role).toBe("honest VLM-b");
    expect(PAY.scores[2]).toBe(0.675);
    expect(receipt.doc_index).toBe(2);
    expect((PAY.average - PAY.baseline) / (1 - PAY.baseline)).toBeCloseTo(PAY.skill, 3);
  });

  it("counts the answers both languages score", () => {
    const f = JSON.parse(readFileSync("test/fixtures/score-cases.json", "utf8")) as { docs: { cases: unknown[] }[] };
    expect(f.docs.reduce((n, d) => n + d.cases.length, 0)).toBe(COMPARED);
  });
});

describe("standings", () => {
  it("puts miners that answered alike on one line, and hides the truth until it is asked for", () => {
    const lines = standings(receipt, false);
    expect(lines[0]).toEqual({ uids: [8, 9, 10, 11], name: "vlm and its copies", score: 1, note: "Every field right" });
    expect(lines[1]!.note).toBe("Total left blank");
    expect(lines[2]!.note).toBe("Total wrong");
    expect(standings(receipt, true)[2]!.note).toBe("Total read as 219,040");
    expect(lines.flatMap((l) => l.uids).sort((a, b) => a - b)).toEqual(receipt.standings.map((s) => s.uid).sort((a, b) => a - b));
    expect(lines.at(-1)!.note).toMatch(/^No valid answer/);
  });
  it("says where a score stands", () => {
    expect(placeWords(receipt, 1)).toBe("Level with uids 8, 9, 10 and 11: nobody did better.");
    expect(placeWords(receipt, 0.675)).toBe("Level with uid 12, behind 5 of the round's 11 miners.");
    expect(placeWords(receipt, 0.8)).toBe("Behind 5 of the round's 11 miners, ahead of 6.");
    expect(placeWords(receipt, 0)).toContain("Zero");
  });
});

describe("rows and figures", () => {
  it("marks the row a cell was paired with, whatever the order, and names a row that matches none", () => {
    const m = marked(receipt, (s) => s.rows.reverse());
    expect(m.score.f1Rows).toBeCloseTo(1, 12);
    expect(m.strays).toEqual([]);
    const spoiled = marked(receipt, (s) => (s.rows[0] = { ...s.rows[0]!, description: "zzz", unit_price: "1", amount: "1" }));
    expect(spoiled.strays).toEqual([0]);
    expect(spoiled.missed).toEqual(["Bánh mì thịt nướng, 1, 25,000, 25,000"]);
    const gone = marked(receipt, (s) => (s.rows[0] = blankSheet(receipt).rows[0]!));
    expect([gone.strays, gone.missed.length]).toEqual([[], 1]);
  });
  it("prints a mark's points without rounding a near miss up", () => {
    expect([1, 0, -1, -3, 0.9636, -0.25].map(points)).toEqual(["+1", "0", "−1", "−3", "+0.96", "−0.25"]);
    expect([1, 0.99996, 0.675].map(score3)).toEqual(["1.000", "0.999", "0.675"]);
  });
  it("values a blank row cell as nothing", () => expect(fieldValue({ path: "quantity", type: "quantity" }, 2, null)).toBe(0));
});

describe("the desk as first served", () => {
  const html = renderToStaticMarkup(h(MinerDesk));
  it("shows the miner's answer and its score, no marks and no truth", () => {
    expect(html).toContain("uid 12&#x27;s answer scored");
    expect(html).toContain(">0.675<");
    expect(html).toContain('value="219,040"');
    expect(html).not.toContain("219,840");
    expect(html).not.toContain("right answer:");
  });
  it("labels every control", () => {
    const ids = [...html.matchAll(/<(?:input|select) id="([^"]+)"/g)].map((m) => m[1]);
    expect(ids.length).toBe(specOf(receipt).header.length + 3 * specOf(receipt).line.length);
    for (const id of ids) expect(html).toContain(`<label for="${id}"`);
  });
});

