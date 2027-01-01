/** The round pages: what each shows before its hashes, and the one stamp of the site. */
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { gunzipSync, gzipSync } from "node:zlib";
import { createElement as h } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next/cache", () => ({ unstable_cache: <F>(fn: F) => fn }));
vi.mock("@/lib/fetch-json", async (orig) => ({
  ...(await orig<typeof import("@/lib/fetch-json")>()),
  fetchBytes: vi.fn(),
  fetchJson: vi.fn(),
}));

import RoundPage from "@/app/rounds/[i]/page";
import RoundsPage from "@/app/rounds/page";
import { Stamp } from "@/components/Stamp";
import { exhibit } from "@/lib/exhibit";
import { FetchError, fetchBytes, fetchJson } from "@/lib/fetch-json";
import type { RoundIndex } from "@/lib/parse";
import { getRoundFacts } from "@/lib/vps";

const sha = (b: Uint8Array) => createHash("sha256").update(b).digest("hex");
const raw = gunzipSync(readFileSync("test/fixtures/round-000878.lite.json.gz"));
const gz = gzipSync(raw);
const log = JSON.parse(raw.toString("utf8")) as { docs: unknown[]; miners: { uid: number; results: { score: number }[] }[] };
const check = {
  ...(JSON.parse(readFileSync("test/fixtures/selfcheck/match.check.json", "utf8")) as Record<string, unknown>),
  round: 878,
  log_sha256: sha(gz),
};
const row = (round: number, sha256: string) => ({ [round]: { sha256, end_block: round * 150 } });
const index = { ...row(877, "a".repeat(64)), ...row(878, sha(raw)), ...row(exhibit.round, "b".repeat(64)) };
const entry: RoundIndex["entries"][number] = { round: 878, sha256: sha(raw), endBlock: 878 * 150 };

let asked: string[] = [];
/** The VPS with round 878's log and check; "down" refuses the log. */
function serve(logFile: Uint8Array | "down") {
  asked = [];
  vi.mocked(fetchJson).mockResolvedValue(index);
  vi.mocked(fetchBytes).mockImplementation(async (url: string) => {
    asked.push(url);
    if (url.endsWith("round-000878.check.json")) return new TextEncoder().encode(JSON.stringify(check));
    if (!url.endsWith("round-000878.json.gz")) return null;
    if (logFile === "down") throw new FetchError("not reachable");
    return logFile;
  });
}

const page = async (i: number) => renderToStaticMarkup(await RoundPage({ params: Promise.resolve({ i: String(i) }) }));
const text = (html: string) => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

beforeEach(() => {
  serve(gz);
});

describe("getRoundFacts", () => {
  it("reads the round's own log", async () => {
    expect(await getRoundFacts(entry)).toMatchObject({ round: 878, docs: expect.any(Array) as unknown });
  });

  it("is null for a log that cannot be read or is not the indexed one", async () => {
    expect(await getRoundFacts({ ...entry, sha256: "c".repeat(64) })).toBeNull();
    serve("down");
    expect(await getRoundFacts(entry)).toBeNull();
  });
});

describe("a round's page", () => {
  it("shows every document and every miner's mean, before the hashes", async () => {
    const html = await page(878);
    expect(html.indexOf('id="results"')).toBeGreaterThan(0);
    expect(html.indexOf('id="results"')).toBeLessThan(html.indexOf('id="hashes"'));
    const body = html.slice(html.indexOf("<tbody"), html.indexOf("</tbody>"));
    expect(body.match(/<tr>/g)).toHaveLength(log.docs.length);
    const foot = html.slice(html.indexOf("<tfoot"), html.indexOf("</tfoot>"));
    const means = [...foot.matchAll(/<td>([\d.]+)<\/td>/g)].map((m) => Number(m[1]));
    const best = Math.max(...log.miners.map((m) => m.results.reduce((a, r) => a + r.score, 0) / m.results.length));
    expect(means).toHaveLength(log.miners.length);
    expect(means[0]).toBeCloseTo(best, 2);
    expect(means).toEqual([...means].sort((a, b) => b - a));
  });

  it("says whose each miner is", async () => {
    const head = text((await page(878)).match(/<thead>.*?<\/thead>/s)![0]);
    expect(head).toMatch(/uid 11 ours/);
    for (const m of log.miners) expect(head).toMatch(new RegExp(`uid ${m.uid} ${m.uid >= 14 ? "not ours" : "ours"}`));
  });

  it("without its log keeps the stamp, the hashes and the command", async () => {
    serve("down");
    const html = await page(878);
    expect(html).not.toContain('id="results"');
    expect(text(html)).toContain("NOT CONFIRMED round 878");
    expect(html).toContain(sha(raw));
    expect(html).toContain('id="yourself"');
    expect(asked.filter((u) => u.endsWith(".json.gz"))).toHaveLength(1);
  });

  it("opens the home page's round with its sheet, then the three answers, then the whole round", async () => {
    const html = await page(exhibit.round);
    const at = [exhibit.image, 'id="results"', 'id="hashes"'].map((x) => html.indexOf(x));
    expect(at.every((x) => x > 0)).toBe(true);
    expect([...at].sort((a, b) => a - b)).toEqual(at);
    expect(text(html)).toContain(`${exhibit.best.right} of ${exhibit.values}`);
    // No verdict here, so the sheet must not carry its MATCH.
    expect(html).toContain("data-bare");
    expect(text(html)).toContain(`NOT CHECKED round ${exhibit.round}`);
    // The same full table as every other round, so its own log is asked for (here it is not readable).
    expect(asked.some((u) => u.endsWith(`round-${String(exhibit.round).padStart(6, "0")}.json.gz`))).toBe(true);
    expect(html).not.toContain('id="scores"');
  });
});

describe("/rounds", () => {
  it("has the strip above the table and the newest verdict in its head", async () => {
    const html = renderToStaticMarkup(await RoundsPage());
    expect(html.indexOf("Self-check verdicts")).toBeGreaterThan(0);
    expect(html.indexOf("Self-check verdicts")).toBeLessThan(html.indexOf("<table"));
    expect(text(html)).toMatch(/Rounds The newest .*? MATCH round 878/);
  });
});

describe("the stamp", () => {
  it("is the verdict over its round", () => {
    const html = renderToStaticMarkup(h(Stamp, { round: 1043, word: "MATCH", sha: "ab".repeat(32) }));
    expect(text(html).trim()).toBe("MATCH round 1043");
    expect(html).toContain("ab".repeat(32));
    expect(text(renderToStaticMarkup(h(Stamp, { round: 135, word: "MISMATCH", sha: "a", subject: "recomputed" }))).trim()).toBe(
      "MISMATCH round 135 recomputed",
    );
  });

  it("never stretches, and has one border", () => {
    const css = readFileSync("components/Stamp.module.css", "utf8");
    const rule = css.slice(css.indexOf(".stamp {"), css.indexOf("}"));
    expect(rule).toContain("width: fit-content");
    expect(rule).toContain("border: 3px solid");
    expect(rule).not.toContain("outline");
  });
});
