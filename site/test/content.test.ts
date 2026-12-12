import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parseRoles, parseShareStory, parseSpecimen, roles, shareStory, specimen } from "@/lib/content";

const file = (n: string): any => JSON.parse(readFileSync(`content/${n}`, "utf8"));
const clone = <T>(x: T): T => structuredClone(x);

describe("parseSpecimen", () => {
  const real = file("specimen.json");
  it("accepts the committed file and maps to camelCase", () => {
    const p = parseSpecimen(real);
    expect(p.ok).toBe(true);
    if (!p.ok) return;
    expect(p.data.round).toBe(135);
    expect(p.data.fields).toHaveLength(17);
    expect(p.data.imageMatchesLog).toBe(false);
    expect(p.data.miner.uid).toBe(11);
    expect(p.data.flow.drandRound).toBe(34761108);
    expect(p.data.fields.some((f) => f.score > 0 && f.score < 1)).toBe(true);
    expect(p.data.fields.some((f) => f.miner === null)).toBe(true);
  });
  it("rejects a missing fields list", () => {
    const x = clone(real);
    delete x.fields;
    expect(parseSpecimen(x).ok).toBe(false);
  });
  it("rejects a field score outside 0..1", () => {
    for (const bad of [1.01, -0.1]) {
      const x = clone(real);
      x.fields[0].score = bad;
      expect(parseSpecimen(x).ok).toBe(false);
    }
  });
  it("rejects an image outside /specimen/", () => {
    for (const bad of ["https://evil.example/a.webp", "/other/a.webp", "/specimen/../a.webp"]) {
      const x = clone(real);
      x.image = bad;
      expect(parseSpecimen(x).ok).toBe(false);
    }
  });
  it("rejects a negative round and a non-object", () => {
    const x = clone(real);
    x.round = -1;
    expect(parseSpecimen(x).ok).toBe(false);
    expect(parseSpecimen(null).ok).toBe(false);
  });
});

describe("parseShareStory", () => {
  const real = file("share-story.json");
  it("accepts the committed file", () => {
    const p = parseShareStory(real);
    expect(p.ok).toBe(true);
    if (!p.ok) return;
    expect(p.data.before.round).toBe(132);
    expect(p.data.after.rows.length).toBeGreaterThan(0);
  });
  it("rejects shares outside 0..1", () => {
    const a = clone(real);
    a.before.rows[0].share = 1.5;
    expect(parseShareStory(a).ok).toBe(false);
    const b = clone(real);
    b.after.operator_share = -0.2;
    expect(parseShareStory(b).ok).toBe(false);
  });
  it("rejects an empty side, shares not summing to 1, and operator+vlm_b over 1", () => {
    const a = clone(real);
    a.after.rows = [];
    expect(parseShareStory(a).ok).toBe(false);
    const b = clone(real);
    for (const r of b.before.rows) r.share *= 0.9;
    expect(parseShareStory(b).ok).toBe(false);
    const c = clone(real);
    c.after.operator_share = 0.7;
    c.after.vlm_b_share = 0.7;
    expect(parseShareStory(c).ok).toBe(false);
  });
});

describe("parseRoles", () => {
  const hk = "5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau";
  it("accepts the committed file", () => {
    expect(parseRoles(file("roles.json")).ok).toBe(true);
  });
  it("rejects non-string values and non-ss58 keys", () => {
    expect(parseRoles({ [hk]: 3 }).ok).toBe(false);
    expect(parseRoles({ "not-a-hotkey": "x" }).ok).toBe(false);
    expect(parseRoles([]).ok).toBe(false);
  });
});

describe("module-level content", () => {
  it("loads", () => {
    expect(specimen.round).toBe(135);
    expect(shareStory.after.round).toBe(135);
    expect(Object.keys(roles).length).toBeGreaterThan(5);
  });
});
