import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { code, full } from "@/components/live/codes";
import { colours } from "@/components/live/color";
import { LiveDesk, merge } from "@/components/live/LiveDesk";
import { states } from "@/components/live/RoundSheet";
import history from "@/content/history.json";
import roles from "@/content/roles.json";
import {
  buildDesk, byCondition, clockAt, countdown, type Desk, everyone, type History, longChart, opensAt, pastOf, pulseAt, pulseTime, replay,
  type RoundFacts, roundFacts, roundTime, shortReason, smooth, totals, whoIs,
} from "@/lib/desk";
import type { RoundIndex } from "@/lib/parse";

const past = history as History;
const there = (round: number) => past.miners.filter((m) => m.skill[round - past.from] !== null); // who had a line in that round
// Round 878 as published on 2026-12-28, its answer bodies and signatures cut out.
const log = JSON.parse(gunzipSync(readFileSync("test/fixtures/round-000878.lite.json.gz")).toString("utf8")) as Record<string, unknown>;
const real = roundFacts(log)!;
const later = (f: RoundFacts, round: number, over: Partial<RoundFacts> = {}): RoundFacts => ({ ...f, round, ...over });
const index = (from: number, to: number): RoundIndex => ({
  entries: Array.from({ length: to - from + 1 }, (_, k) => ({ round: from + k, endBlock: 1, sha256: "a".repeat(64) })),
  dropped: 0,
});
const desk = (facts: RoundFacts[], words: [number, "MATCH" | "MISMATCH" | "NOT CONFIRMED"][] = []): Desk =>
  buildDesk({ index: index(15, facts.at(-1)!.round), fetchedAt: "2026-12-28T05:00:00Z", facts, words: new Map(words), roles })!;

describe("roundFacts on a real log", () => {
  it("keeps the validator's own figures", () => {
    expect(real).toMatchObject({ round: 878, endBlock: 8756656, formula: "v5-hard-docs", anchor: { start: 34680108, delta: 600 } });
    expect(real.docs).toHaveLength(8);
    expect(real.miners.map((m) => m.uid)).toEqual([3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14]);
    const b = real.miners.find((m) => m.uid === 12)!;
    expect(b.skill).toBe(9336);
    expect(b.scores.reduce((x, y) => x + y, 0) / 8).toBeCloseTo(982.8, 0);
    // The shares are the whole of the miners' emission.
    expect(real.miners.reduce((x, m) => x + m.share, 0)).toBeGreaterThan(999_900);
    expect(real.miners.find((m) => m.uid === 14)!.why).toEqual(Array(8).fill("500"));
  });
  it("is null for a shape it does not know, and never throws", () => {
    for (const x of [null, 1, "a", [], {}, { ...log, docs: [] }, { ...log, miners: [] }, { ...log, miners: [{}] }, { ...log, anchor: null }, { ...log, round: -1 }])
      expect(roundFacts(x)).toBeNull();
  });
  it("never keeps what a miner wrote: a reason is cut to its code", () => {
    expect(shortReason("http_504")).toBe("504");
    expect(shortReason("schema: line_items/23/amount: <b>237466.56</b>")).toBe("schema");
    expect(shortReason("<script>")).toBe("error");
  });
});

describe("the schedule", () => {
  it("round 898 is seeded by the pulse of 2026-12-28 12:14:48 UTC, the validator's own start time", () => {
    expect(new Date(roundTime(real.anchor, 898)).toISOString()).toBe("2026-12-28T12:14:48.000Z");
    expect(pulseAt(pulseTime(35_210_508))).toBe(35_210_508);
    expect(pulseAt(pulseTime(35_210_508) - 1)).toBe(35_210_507);
  });
  it("names the sealed rounds and the next one", () => {
    const now = Date.parse("2026-12-28T05:00:00Z");
    const c = clockAt(real.anchor, 878, now);
    expect(c).toMatchObject({ current: 883, next: 884, nextPulse: 35_210_508, sealed: [879, 880, 881, 882, 883], late: 0 });
    expect(countdown(c.nextAt - now)).toBe("14:48");
    expect(opensAt(real.anchor, 879)).toBeGreaterThan(now);
  });
  it("says so when the feed falls behind the clock", () => {
    expect(clockAt(real.anchor, 878, roundTime(real.anchor, 885)).late).toBe(0);
    expect(clockAt(real.anchor, 878, roundTime(real.anchor, 886))).toMatchObject({ late: 8 });
    expect(clockAt(real.anchor, 878, roundTime(real.anchor, 900)).sealed).toHaveLength(7);
  });
  it("counts down in minutes, then hours, and never below zero", () => {
    expect([countdown(-5), countdown(61_000), countdown(3_600_000)]).toEqual(["00:00", "01:01", "1:00:00"]);
  });
});

describe("the replay", () => {
  it("keeps two requests open to each miner, in document order", () => {
    const round = { r: 1, f: "", b: 0, d: [], m: [[0, 0, 0, 0, [0, 0, 0], [500, 100, 200], 0]] } as unknown as Desk["rounds"][number];
    expect(replay(round, 2)).toEqual({
      answers: [
        { row: 0, doc: 1, start: 0, end: 1 },
        { row: 0, doc: 2, start: 1, end: 3 },
        { row: 0, doc: 0, start: 0, end: 5 },
      ],
      length: 5,
    });
  });
  it("plays every answer of a real round once", () => {
    const { answers, length } = replay(desk([real]).rounds[0]!, 2);
    expect(answers).toHaveLength(88);
    expect(new Set(answers.map((a) => `${a.row}:${a.doc}`)).size).toBe(88);
    expect(length).toBeLessThanOrEqual((20 * 8) / 2);
  });
});

describe("the long chart", () => {
  it("joins the record and the live rounds, live rounds winning", () => {
    const d = desk([later(real, past.to), later(real, past.to + 1)]);
    const c = longChart(d, past, "skill");
    expect([c.from, c.to]).toEqual([15, past.to + 1]);
    expect(c.series.map((s) => s.who.uid)).toEqual(past.miners.map((m) => m.uid));
    expect(past.miners.slice(0, 3).map((m) => m.uid)).toEqual([11, 12, 14]);
    for (const s of c.series) expect(s.values).toHaveLength(past.to + 1 - 15 + 1);
    expect(c.series[1]!.values.at(-1)).toBeCloseTo(0.9336, 3);
  });
  it("leaves a hole where neither has a round", () => {
    const c = longChart(desk([later(real, past.to + 5)]), past, "score");
    expect(c.base.slice(-5)).toEqual([null, null, null, null, real.base / 1000]);
  });
  it("counts a cluster's share once, under its honest member", () => {
    const c = longChart(desk([real]), past, "share");
    const newest = Object.fromEntries(c.series.map((s) => [s.who.uid, s.values[878 - 15]]));
    expect(newest[11]! + newest[12]! + newest[14]!).toBeCloseTo(1, 3);
    expect(newest[11]).toBeCloseTo(5 * 0.0528, 3);
  });
  it("counts a copy the rule has not linked yet under its original", () => {
    const c = longChart(desk([{ ...real, miners: real.miners.map((m) => ({ ...m, cluster: -1 })) }]), past, "share");
    expect(c.series.find((x) => x.who.uid === 11)!.values[878 - 15]).toBeCloseTo(5 * 0.0528, 3);
  });
  it("draws nothing for the rounds our first two miners ran, and true shares right after", () => {
    const c = longChart(desk([real]), past, "share");
    expect(c.series.every((x) => x.values.slice(0, 38 - 15).every((v) => v === null))).toBe(true);
    expect(c.series[0]!.values[41 - 15]).toBeCloseTo(0.8985, 3); // the copies' 3 x 0.287 and its own 0.036
  });
  it("marks a new formula at the round it starts", () => {
    const c = longChart(desk([later(real, past.to + 1, { formula: "v99-next" })]), past, "skill");
    expect(c.formulas.at(-1)).toEqual([past.to + 1, "v99-next"]);
    expect(c.formulas.slice(0, 4)).toEqual([[15, "v1-syn"], [42, "v3-syn-hard"], [46, "v4-syn-llr"], [535, "v5-hard-docs"]]);
  });
  it("smooths without inventing values", () => {
    expect(smooth([1, null, 3], 3)).toEqual([1, null, 3]);
    expect(smooth([0, 3, 6], 3)).toEqual([1.5, 3, 4.5]);
  });
});

describe("rounds after the committed record", () => {
  const block = pastOf(Array.from({ length: 48 }, (_, k) => later(real, past.to + 1 + k)), roles)!;
  const live = Array.from({ length: 48 }, (_, k) => later(real, past.to + 49 + k));
  const joined: Desk = { ...desk(live), past: [block] };
  it("fill the space between the record and the live rounds", () => {
    const c = longChart(joined, past, "share");
    expect(c.to).toBe(past.to + 96);
    // Round 878's miners; those who came later have no answer in a copy of it.
    for (const s of c.series.filter((x) => real.miners.some((m) => m.hotkey === x.who.hotkey))) expect(s.values.slice(-96).every((v) => v !== null)).toBe(true);
    expect(c.series[1]!.values.at(-90)).toBeCloseTo(c.series[1]!.values.at(-1)!, 4);
  });
  it("count towards the totals, which say when a round is missing", () => {
    const valid = real.miners.reduce((a, m) => a + m.why.filter((w) => w === "").length, 0);
    expect(totals(joined, past)).toEqual({ asked: past.asked + 96 * 88, answers: past.answers + 96 * valid, whole: true });
    expect(totals({ ...joined, past: [] }, past)).toEqual({ asked: past.asked + 48 * 88, answers: past.answers + 48 * valid, whole: false });
  });
  it("are the same figures the committed record has for the same round", () => {
    const one = pastOf([real], roles)!;
    expect(there(878)).toHaveLength(3);
    for (const m of there(878)) {
      const x = one.miners.find((y) => y.hotkey === m.hotkey)!;
      for (const k of ["score", "skill", "share"] as const) expect(Math.abs(x[k][0]! - m[k][878 - past.from]!)).toBeLessThanOrEqual(3);
      expect(x.role).toBe(m.role);
    }
  });
  it("are no block when one is missing", () => {
    expect(pastOf([later(real, 900), later(real, 902)], roles)).toBeNull();
    expect(pastOf([], roles)).toBeNull();
  });
});

describe("the committed record", () => {
  it("has one value per round for everyone", () => {
    const n = past.to - past.from + 1;
    expect(past.base).toHaveLength(n);
    for (const m of past.miners) for (const k of ["score", "skill", "share"] as const) expect(m[k]).toHaveLength(n);
    expect(past.asked).toBeGreaterThanOrEqual(73_048);
    expect(past.answers).toBeGreaterThanOrEqual(61_165);
  });
  it("agrees with the real log it was built from", () => {
    const i = 878 - past.from;
    for (const m of there(878)) {
      const live = real.miners.find((x) => x.hotkey === m.hotkey)!;
      expect(m.skill[i]).toBe(live.skill);
      expect(m.score[i]! - live.scores.reduce((a, b) => a + b, 0) / 8).toBeLessThan(1);
    }
  });
});

describe("who is who", () => {
  it("an unknown hotkey is an outside miner, never ours", () => {
    expect(whoIs(14, "5ERCDMWNsPvRKfmVk8Pk4xkuQ5EXmAynavpbmzHtakJw2Q1u", roles)).toMatchObject({ kind: "outside", name: "outside miner" });
    expect(whoIs(12, "5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C", roles)).toMatchObject({ kind: "honest", name: "VLM-b" });
  });
  it("a newcomer with a lower uid does not take an outside miner's colour", () => {
    const d = desk([real]);
    const old = everyone(d, past);
    const more = everyone({ ...d, who: [{ uid: 1, hotkey: "new", name: "outside miner", kind: "outside" }, ...d.who] }, past);
    const hk = "5ERCDMWNsPvRKfmVk8Pk4xkuQ5EXmAynavpbmzHtakJw2Q1u";
    expect(colours(more).get(hk)).toBe(colours(old).get(hk));
    expect(colours(more).get("new")).not.toBe(colours(more).get(hk));
  });
});

describe("the payload", () => {
  it("counts verdicts and shows the newest five links", () => {
    const d = desk([real], [[877, "MISMATCH"], [878, "MATCH"], [876, "NOT CONFIRMED"]]);
    expect(d.match).toEqual({ ok: 1, bad: 1, of: 3 });
    expect(d.chain.map(([r, , w]) => [r, w])).toEqual([[874, "NOT CHECKED"], [875, "NOT CHECKED"], [876, "NOT CONFIRMED"], [877, "MISMATCH"], [878, "MATCH"]]);
  });
  it("is null when no log could be read", () => {
    expect(buildDesk({ index: index(1, 2), fetchedAt: "", facts: [], words: new Map(), roles })).toBeNull();
  });
  it("keeps a verdict it has read when the next answer could not read it", () => {
    const old = desk([real], [[877, "MISMATCH"], [878, "MATCH"]]);
    const next = desk([real], [[877, "NOT CONFIRMED"], [878, "NOT CONFIRMED"]]);
    const got = merge(old, next);
    expect(got.chain.slice(-2).map((c) => c[2])).toEqual(["MISMATCH", "MATCH"]);
    expect(got.match).toEqual(old.match);
    expect(got.rounds).toBe(old.rounds); // nothing to draw again
    expect(merge(next, old).match).toEqual(old.match);
    // The newest log could not be read this time: its round is open all the same, the drawings stay.
    const ahead = { ...next, open: 879, newest: 877, rounds: [] };
    expect(merge(old, ahead)).toMatchObject({ open: 879, newest: 878 });
    expect(merge(ahead, old)).toBe(ahead);
    const other = { ...next, chain: next.chain.map(([r, , w]) => [r, "b".repeat(64), w] as Desk["chain"][number]) };
    expect(merge(old, other).chain.at(-1)![2]).toBe("NOT CONFIRMED"); // another log: the old verdict is not its
  });
  it("says a reason in a word that cannot be taken for a score", () => {
    expect(["500", "no_axon", "cap", "timeout", "anything_new"].map(code)).toEqual(["err", "down", "size", "late", "err"]);
    expect(["504", "no_axon", "anything_new"].map(full)).toEqual(["HTTP 504", "no address on chain", "anything new"]);
  });
  it("averages by document and condition without the copies and floor miners", () => {
    const c = byCondition(desk([real]));
    const n = c.schemas.flatMap((x) => c.tiers.map((t) => c.cell(x, t)?.n ?? 0)).reduce((a, b) => a + b, 0);
    expect(n).toBe(16); // uid 11 and uid 12, eight documents each
    expect(c.tiers.at(-1)).toBe("hard");
  });
  it("gives receipt.v1 and receipt.v2 one row", () => {
    const v2 = later(real, 879, { docs: real.docs.map(([x, t]) => [x.replace("receipt.v1", "receipt.v2"), t]) });
    expect(byCondition(desk([real, v2])).schemas).toEqual(byCondition(desk([real])).schemas);
  });
  it("stays small", () => {
    const d = desk(Array.from({ length: 48 }, (_, k) => later(real, 831 + k)));
    expect(JSON.stringify(d).length).toBeLessThan(90_000);
  });
});

describe("the desk on the page", () => {
  it("opens the three panels its button names, after the button", () => {
    const html = renderToStaticMarkup(createElement(LiveDesk, { initial: desk([real]), history: past }));
    const at = (x: string) => {
      expect(html.split(x).length, x).toBe(2);
      return html.indexOf(x);
    };
    expect(html).toContain("Show three more panels");
    const order = [at('id="desk-long"'), at('id="desk-sheet"'), at('aria-controls="desk-more"'), at('id="desk-more"'), at('id="desk-cloud"'), at('id="desk-cond"'), at('id="desk-params"')];
    expect(order).toEqual([...order].sort((a, b) => a - b));
  });
  it("shows the finished round before any script runs", () => {
    const html = renderToStaticMarkup(createElement(LiveDesk, { initial: desk([real]), history: past }));
    expect(html).toContain('data-state="in"');
    expect(html).not.toMatch(/data-state="(asking|waiting)"/);
  });
  it("gives a row of the replay new props only when one of its answers moves", () => {
    const row = [{ row: 0, doc: 0, start: 0, end: 4 }, { row: 0, doc: 1, start: 0, end: 2 }, { row: 0, doc: 2, start: 2, end: 5 }];
    expect(states(row, 1)).toBe("asking asking waiting");
    expect(states(row, 1.9)).toBe(states(row, 1));
    expect(states(row, 2)).toBe("asking in asking");
    expect(states(row, null)).toBe("in in in");
  });
});

describe("the desk's colours", () => {
  const css = readFileSync("components/live/LiveDesk.module.css", "utf8");
  const token = (n: string) => new RegExp(`--d-${n}: (#[0-9A-F]{6})`).exec(css)![1]!;
  const lum = (h: string) =>
    [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)).reduce((a, c, i) => a + c * [0.2126, 0.7152, 0.0722][i]!, 0);
  const ratio = (a: string, b: string) => {
    const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p) as [number, number];
    return (x + 0.05) / (y + 0.05);
  };
  it("text reaches 4.5:1 on every surface, and the lines' colours 3:1 on the card", () => {
    for (const bg of ["bg", "card", "raise"]) for (const fg of ["text", "muted", "hot", "good", "bad"]) expect(ratio(token(fg), token(bg)), `${fg} on ${bg}`).toBeGreaterThanOrEqual(4.5);
    for (const c of colours(everyone(desk([real]), past)).values()) expect(ratio(c, token("card")), c).toBeGreaterThanOrEqual(3);
  });
  it("gives every answer still to come the same ink, whatever it will score", () => {
    const rule = /\.cell\[data-state="waiting"\],\s*\.table \.cell\[data-state="asking"\] \{([^}]*)\}/.exec(css)!;
    expect(rule[1]).toContain("color: var(--d-text)");
    expect(rule.index).toBeGreaterThan(css.indexOf('.cell[data-level="none"]')); // equal weight, so the later rule wins
  });
  it("scores can be read on every step of the heat scale", () => {
    const steps = [...css.matchAll(/data-level="(\d)"\] \{\s*background: (#[0-9A-F]{6});(?:\s*color: (#[0-9A-F]{6});)?/g)];
    expect(steps.map((m) => m[1])).toEqual(["0", "1", "2", "3", "4"]);
    for (const m of steps) expect(ratio(m[3] ?? token("text"), m[2]!), `level ${m[1]}`).toBeGreaterThanOrEqual(4.5);
  });
});
