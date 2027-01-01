import { existsSync, readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import raw from "@/content/exhibit.json";
import history from "@/content/history.json";
import roles from "@/content/roles.json";
import { exhibit, FIELD_LABEL, parseExhibit } from "@/lib/exhibit";
import { loop, underline } from "@/lib/pencil";

type Raw = typeof raw;
const bad = (change: (x: Raw) => void): (() => unknown) => {
  const x = structuredClone(raw);
  change(x);
  return () => parseExhibit(x);
};

describe("the exhibit the home page follows", () => {
  it("is the public round: the same seed inputs, 13 miners, one of them outside and first", () => {
    expect(exhibit).toMatchObject({ round: 1043, page: 4, pages: 8, miners: 13, values: 166, timeoutS: 20, rows: 30 });
    expect([exhibit.best.uid, exhibit.vlm.uid, exhibit.vlmB.uid]).toEqual([16, 11, 12]);
    expect(exhibit.best).toMatchObject({ role: null, right: 166, score: 1 });
    expect(exhibit.copies).toEqual([8, 9, 10, 11, 13]);
    expect(exhibit.sharedMistakes).toBe(11);
  });
  it("calls a miner outside only when it is in none of our lists", () => {
    const ours = new Set(Object.keys(roles));
    const hk = history.miners.find((m) => m.uid === exhibit.best.uid)!;
    expect(hk.role).toBeNull();
    expect(ours.has(hk.hotkey)).toBe(false);
  });
  it("has its picture on the site, and every mark inside it, with a label for each header field", () => {
    expect(existsSync(`public${exhibit.image}`)).toBe(true);
    expect(readFileSync(`public${exhibit.image}`).length).toBeLessThan(110_000);
    for (const { field, box: [x, y, w, h] } of exhibit.marks) {
      expect(x + w, field).toBeLessThanOrEqual(exhibit.width);
      expect(y + h, field).toBeLessThanOrEqual(exhibit.height);
      if (!field.startsWith("line_items")) expect(FIELD_LABEL[field], field).toBeTruthy();
    }
  });
  it("pays everyone: the three groups make the whole weight of each round", () => {
    for (const p of exhibit.pay) expect(p.best + p.copies + p.vlmB).toBeCloseTo(1, 9);
    expect(exhibit.pay.map((p) => p.round)).toEqual([1041, 1044, 1047]);
  });
  it("fails the build on a file that would make the page say something untrue", () => {
    expect(bad((x) => void (x.seed = "abc"))).toThrow(/not a sha256/);
    expect(bad((x) => void (x.image = "https://elsewhere/x.webp"))).toThrow(/image/);
    expect(bad((x) => void (x.check.verdict = "MISMATCH"))).toThrow(/not a MATCH/);
    expect(bad((x) => void (x.pay[0]!.best = 0.5))).toThrow(/leaves someone out/);
    expect(bad((x) => void (x.groups.best = [11]))).toThrow(/is ours/);
    expect(bad((x) => void (x.readers.find((r) => r.uid === 16)!.score = 2))).toThrow(/outside 0\.\.1/);
  });
});

describe("the pencil", () => {
  it("draws the same loop every time, so the server and the browser agree, and a different second pass", () => {
    const box = [186, 92, 70, 18] as const;
    expect(loop(box)).toBe(loop(box));
    expect(loop(box, 1)).not.toBe(loop(box));
    expect(loop(box)).toMatch(/^M[\d. -]+(C[\d. -]+)+$/);
  });
  it("underlines a value below its print, in two strokes", () => {
    for (const { box } of exhibit.marks) {
      for (const pass of [0, 1]) {
        const ys = underline(box, pass).match(/-?\d+(\.\d+)?/g)!.map(Number).filter((_, i) => i % 2 === 1);
        expect(Math.min(...ys)).toBeGreaterThanOrEqual(box[1] + box[3] - 1);
      }
      expect(underline(box, 1)).not.toBe(underline(box));
    }
  });
  it("goes round the value, not through it", () => {
    for (const { box } of exhibit.marks) {
      const n = loop(box).match(/-?\d+(\.\d+)?/g)!.map(Number);
      const xs = n.filter((_, i) => i % 2 === 0);
      const ys = n.filter((_, i) => i % 2 === 1);
      expect(Math.min(...xs)).toBeLessThan(box[0]);
      expect(Math.max(...xs)).toBeGreaterThan(box[0] + box[2]);
      expect(Math.min(...ys)).toBeLessThan(box[1]);
      expect(Math.max(...ys)).toBeGreaterThan(box[1] + box[3]);
    }
  });
});
