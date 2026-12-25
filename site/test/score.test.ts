/** The site's scoring (lib/score.ts) against the validator's: answers and scores written by
 * scripts/site_miner_desk.py with the Python code, which tests/test_site_score.py checks again. */
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import desk from "@/content/miner-desk.json";
import type { Json } from "@/lib/extraction";
import { canonId, canonText, scoreDocument } from "@/lib/score";

type Case = { header: Json; rows: [number, Json][]; doc_acc: number; h: number; f1_rows: number; values: Record<string, number> };
const cases = JSON.parse(readFileSync("test/fixtures/score-cases.json", "utf8")) as {
  texts: [string, string, string, string][];
  docs: { schema_id: string; truth: Json; cases: Case[] }[];
};

/** scripts/site_miner_desk.py build_answer. */
function build(truth: Json, c: Case): Json {
  const out = structuredClone(truth);
  for (const [path, value] of Object.entries(c.header)) {
    const parts = path.split(".");
    const leaf = parts.pop()!;
    let node = out;
    for (const p of parts) node = (node[p] ??= {}) as Json;
    node[leaf] = value;
  }
  out.line_items = c.rows.map(([i, cells]) => ({ ...(truth.line_items as Json[])[i], ...cells }));
  return out;
}

describe("the site scores an answer as the validator does", () => {
  it("normalizes text and ids to the same strings", () => {
    for (const [s, text, folded, id] of cases.texts)
      expect([canonText(s), canonText(s, true), canonId(s)], JSON.stringify(s)).toEqual([text, folded, id]);
  });

  it.each(cases.docs.map((d, i) => [i, d.schema_id, d] as const))("document %i, %s", (_, id, d) => {
    expect(d.cases.length).toBeGreaterThan(0);
    for (const c of d.cases) {
      const got = scoreDocument(id, d.truth, build(d.truth, c));
      const where = JSON.stringify({ header: c.header, rows: c.rows });
      expect(got.docAcc, where).toBeCloseTo(c.doc_acc, 9);
      expect(got.header, where).toBeCloseTo(c.h, 9);
      expect(got.f1Rows, where).toBeCloseTo(c.f1_rows, 9);
      for (const [f, v] of Object.entries(got.values)) expect(v, `${f} ${where}`).toBeCloseTo(c.values[f] ?? 1, 9);
    }
  });

  it("gives the published drafts the scores in the validator's log", () => {
    for (const d of desk.docs) {
      const logged = d.standings.find((s) => s.uid === d.draft_uid)!.score;
      expect(scoreDocument(d.schema_id, d.truth as Json, d.draft as Json).docAcc).toBeCloseTo(logged, 4);
      expect(scoreDocument(d.schema_id, d.truth as Json, d.truth as Json).docAcc).toBeCloseTo(1, 12);
    }
  });
});
