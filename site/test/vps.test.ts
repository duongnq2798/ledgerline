import { readFileSync } from "node:fs";
import { beforeEach, describe, expect, it, vi } from "vitest";

// unstable_cache is a pass-through here: these tests are about what a stamp says, not caching.
vi.mock("next/cache", () => ({ unstable_cache: <F>(fn: F) => fn }));
vi.mock("@/lib/fetch-json", async (orig) => ({ ...(await orig<typeof import("@/lib/fetch-json")>()), fetchBytes: vi.fn() }));

import { FetchError, fetchBytes } from "@/lib/fetch-json";
import { parseRoundIndex, type RoundIndex } from "@/lib/parse";
import { getRecentStamps, getStamp, type RoundStamp } from "@/lib/vps";

const dir = "test/fixtures/selfcheck";
const file = (n: string) => new Uint8Array(readFileSync(`${dir}/${n}`));
const fixture = parseRoundIndex(JSON.parse(readFileSync(`${dir}/index.json`, "utf8")));
if (!fixture.ok) throw new Error(fixture.reason);
const e1 = fixture.data.entries[0]!;
// Round 1 is the real fixture; round 2 reuses its hash (only its check file is read in these tests).
const index: RoundIndex = { entries: [e1, { ...e1, round: 2 }], dropped: 0 };

function serve(routes: Record<string, "throw" | "404" | Uint8Array>) {
  vi.mocked(fetchBytes).mockImplementation(async (url: string) => {
    const hit = Object.entries(routes).find(([k]) => url.endsWith(k))?.[1] ?? "404";
    if (hit === "throw") throw new FetchError("not reachable");
    return hit === "404" ? null : hit;
  });
}

beforeEach(() => {
  vi.mocked(fetchBytes).mockReset(); // braces: a returned function would be run as a teardown
});

describe("getRecentStamps", () => {
  it("a failed check read is unconfirmed with its reason, never 'not checked', and costs no other round", async () => {
    serve({ "round-000001.check.json": "throw", "round-000002.check.json": "404" });
    const [two, one] = (await getRecentStamps(index)) as [RoundStamp, RoundStamp]; // newest first
    expect([two.basis, one.basis]).toEqual(["none", "unconfirmed"]);
    expect(one.stamp.word).toBe("NOT CHECKED");
    expect(one.stamp.detail).toContain("not reachable");
    expect(one).toMatchObject({ fetchedAt: null, check: null });
  });

  it("asks once more for a file that failed", async () => {
    let calls = 0;
    vi.mocked(fetchBytes).mockImplementation(async (url: string) => {
      if (url.endsWith("round-000001.check.json") && ++calls === 1) throw new FetchError("no answer within 5 s");
      return url.endsWith("round-000001.check.json") ? file("match.check.json") : url.endsWith("round-000001.json.gz") ? file("round-000001.json.gz") : null;
    });
    expect((await getRecentStamps(index))[1]!.stamp.word).toBe("MATCH");
    expect(calls).toBe(2);
  });

  it("every round is unconfirmed when no file answers", async () => {
    serve({ ".check.json": "throw" });
    expect((await getRecentStamps(index)).map((s) => s.basis)).toEqual(["unconfirmed", "unconfirmed"]);
  });

  it("a missing check file is 'none' and carries the time the files were read", async () => {
    serve({ "round-000001.check.json": file("match.check.json"), "round-000001.json.gz": file("round-000001.json.gz") });
    const [two, one] = (await getRecentStamps(index)) as [RoundStamp, RoundStamp]; // newest first
    expect(two.round).toBe(2);
    expect(two).toMatchObject({ basis: "none", checked: false, check: null });
    expect(two.fetchedAt).toMatch(/^\d{4}-\d\d-\d\dT/);
    expect(one).toMatchObject({ round: 1, basis: "verdict", checked: true });
    expect(one.stamp.word).toBe("MATCH");
  });

  it("a check whose log cannot be read is unconfirmed", async () => {
    serve({ "round-000001.check.json": file("match.check.json"), "round-000001.json.gz": "throw" });
    const one = (await getRecentStamps(index))[1]!;
    expect(one.basis).toBe("unconfirmed");
  });

  it("a check without a verdict yet is 'none'", async () => {
    serve({ "round-000001.check.json": file("no-verdict.check.json"), "round-000001.json.gz": file("round-000001.json.gz") });
    const one = (await getRecentStamps(index))[1]!;
    expect(one).toMatchObject({ basis: "none", checked: true });
  });
});

describe("getStamp", () => {
  it("a failed read is unconfirmed", async () => {
    serve({ "round-000001.check.json": "throw" });
    expect((await getStamp(index, 1)).basis).toBe("unconfirmed");
  });
});
