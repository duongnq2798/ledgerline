import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { gunzipSync, gzipSync } from "node:zlib";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Desk, History } from "@/lib/desk";
import type { RoundIndex } from "@/lib/parse";

// A cache that behaves as Next's does: one value per key and arguments, and a throw is not kept.
const kept = new Map<string, unknown>();
vi.mock("next/cache", () => ({
  unstable_cache:
    <A extends unknown[], R>(fn: (...a: A) => Promise<R>, key: string[]) =>
    async (...args: A): Promise<R> => {
      const k = JSON.stringify([key, args]);
      if (!kept.has(k)) kept.set(k, await fn(...args));
      return kept.get(k) as R;
    },
}));
vi.mock("@/lib/fetch-json", async (orig) => ({ ...(await orig<typeof import("@/lib/fetch-json")>()), fetchBytes: vi.fn() }));

const log = JSON.parse(gunzipSync(readFileSync("test/fixtures/round-000878.lite.json.gz")).toString("utf8")) as Record<string, unknown>;
const raw = (round: number) => Buffer.from(JSON.stringify({ ...log, round }));
const sha = (b: Uint8Array) => createHash("sha256").update(b).digest("hex");
const indexOf = (from: number, to: number): RoundIndex => ({
  entries: Array.from({ length: to - from + 1 }, (_, k) => ({ round: from + k, endBlock: 1, sha256: sha(raw(from + k)) })),
  dropped: 0,
});

let asked: number[] = [];
async function feed(serve: (round: number) => Uint8Array | "throw") {
  vi.resetModules();
  const { FetchError, fetchBytes } = await import("@/lib/fetch-json");
  vi.mocked(fetchBytes).mockImplementation(async (url: string) => {
    const round = Number(/round-(\d+)\.json\.gz$/.exec(url)?.[1]);
    asked.push(round);
    const out = serve(round);
    if (out === "throw") throw new FetchError("no answer within 10 s");
    return out;
  });
  const { getDesk } = await import("@/lib/vps");
  return (index: RoundIndex, since: number): Promise<Desk | null> => getDesk({ ok: true, url: "u", fetchedAt: "t", data: index }, [], since);
}
beforeEach(() => {
  kept.clear();
  asked = [];
});

describe("getDesk after the committed record has aged", () => {
  it("fills the rounds that left the live window, one block per request, and keeps them for good", async () => {
    const get = await feed((r) => gzipSync(raw(r)));
    const index = indexOf(101, 250); // live: 203 to 250
    const spans = (d: Desk | null) => d!.past.map((p) => [p.from, p.to]);
    expect(spans(await get(index, 100))).toEqual([[101, 148]]);
    expect(spans(await get(index, 100))).toEqual([[101, 148], [149, 196]]);
    asked = [];
    const all = await get(index, 100);
    expect(spans(all)).toEqual([[101, 148], [149, 196], [197, 244]]);
    expect(asked.sort()).toEqual([197, 198, 199, 200, 201, 202]); // the rest were still cached for the live rounds
    asked = [];
    expect(spans(await get(index, 100))).toHaveLength(3);
    expect(asked).toEqual([]);
    const { longChart, totals } = await import("@/lib/desk");
    const record: History = { from: 100, to: 100, asked: 0, answers: 0, formulas: [], base: [0], miners: [] };
    expect(totals(all!, record)).toMatchObject({ asked: 150 * 88, whole: true });
    expect(longChart(all!, record, "score").base.slice(1).every((v) => v !== null)).toBe(true);
  });

  it("asks for nothing older while the record still reaches the live window", async () => {
    const get = await feed((r) => gzipSync(raw(r)));
    expect((await get(indexOf(101, 250), 210))!.past).toEqual([]);
    expect(Math.min(...asked)).toBe(203);
  });

  it("leaves a block out when one of its logs cannot be read, and tries again later", async () => {
    let broken = true;
    const get = await feed((r) => (r === 120 && broken ? "throw" : gzipSync(raw(r))));
    const index = indexOf(101, 196);
    expect((await get(index, 100))!.past).toEqual([]);
    broken = false;
    expect((await get(index, 100))!.past).toHaveLength(1);
  });

  it("keeps the newest rounds when some logs are slow", async () => {
    const get = await feed((r) => (r < 240 ? "throw" : gzipSync(raw(r))));
    const d = (await get(indexOf(101, 250), 210))!;
    expect([d.rounds[0]!.r, d.newest]).toEqual([240, 250]);
  });

  it("stops a long run of slow downloads, keeps what it read, and goes on at the next request", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: 1_000_000 });
    try {
      const get = await feed((r) => {
        vi.setSystemTime(Date.now() + 1500); // 1.5 s a log
        return gzipSync(raw(r));
      });
      const index = indexOf(101, 250);
      const one = (await get(index, 210))!;
      expect(one.newest).toBe(250);
      expect(one.rounds.length).toBeGreaterThan(12);
      expect(one.rounds.length).toBeLessThan(24);
      vi.setSystemTime(Date.now() + 5000);
      const two = (await get(index, 210))!;
      expect(two.rounds.length).toBeGreaterThan(one.rounds.length);
      expect(new Set(asked).size).toBe(asked.length); // nothing was downloaded twice
    } finally {
      vi.useRealTimers();
    }
  });
});
