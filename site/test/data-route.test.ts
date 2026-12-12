import { gzipSync } from "node:zlib";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GET, maxDuration } from "@/app/data/rounds/[name]/route";

const fetchMock = vi.fn();
beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  process.env.LEDGERLINE_VPS_URL = "http://vps.test:8100";
});
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
  delete process.env.LEDGERLINE_VPS_URL;
});

const get = (name: string) => GET(new Request("http://site/data/rounds/x"), { params: Promise.resolve({ name }) });
const gz = gzipSync(Buffer.from('{"round":5}'));

describe("/data/rounds/<name>", () => {
  it("serves only index.json and round-NNNNNN.json.gz, with no VPS request for anything else", async () => {
    for (const bad of ["../leaderboard.json", "..%2Fx", "round-1.json.gz", "index.json.bak", "round-000005.json", "round-0000050.json.gz", "round-000005.check.json", "", ".env"]) {
      const res = await get(bad);
      expect(res.status, bad).toBe(404);
      expect(res.headers.get("cache-control")).toBe("no-store");
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("passes a log's bytes through unchanged, as an immutable gzip", async () => {
    fetchMock.mockResolvedValue(new Response(gz, { headers: { "content-type": "application/gzip" } }));
    const res = await get("round-000005.json.gz");
    expect(fetchMock.mock.calls[0]![0]).toBe("http://vps.test:8100/rounds/round-000005.json.gz");
    expect(fetchMock.mock.calls[0]![1]).toMatchObject({ redirect: "error" });
    expect(res.status).toBe(200);
    expect(Buffer.from(await res.arrayBuffer()).equals(gz)).toBe(true);
    expect(res.headers.get("content-type")).toBe("application/gzip");
    expect(res.headers.get("content-encoding")).toBeNull();
    expect(res.headers.get("cache-control")).toBe("public, max-age=31536000, s-maxage=31536000, immutable");
    expect(res.headers.get("content-length")).toBeNull();
  });

  it("serves index.json as JSON, uncached (it must match the page that built the recipe)", async () => {
    fetchMock.mockResolvedValue(new Response('{"entries":[]}'));
    const res = await get("index.json");
    expect(fetchMock.mock.calls[0]![0]).toBe("http://vps.test:8100/rounds/index.json");
    expect(await res.text()).toBe('{"entries":[]}');
    expect(res.headers.get("content-type")).toBe("application/json");
    expect(res.headers.get("cache-control")).toBe("no-store");
  });

  it("answers 404 for a file the VPS does not have", async () => {
    fetchMock.mockResolvedValue(new Response("no", { status: 404 }));
    const res = await get("round-000009.json.gz");
    expect(res.status).toBe(404);
    expect(res.headers.get("cache-control")).toBe("no-store");
  });

  it("answers 502 without caching when the VPS fails or does not answer", async () => {
    fetchMock.mockResolvedValue(new Response("boom", { status: 500 }));
    let res = await get("index.json");
    expect(res.status).toBe(502);
    expect(res.headers.get("cache-control")).toBe("no-store");
    expect(await res.text()).toContain("HTTP 500");
    fetchMock.mockRejectedValue(new TypeError("fetch failed"));
    res = await get("index.json");
    expect(res.status).toBe(502);
    expect(res.headers.get("cache-control")).toBe("no-store");
  });

  it("refuses, uncached, a log that is not gzip or that the VPS sent with a Content-Encoding", async () => {
    fetchMock.mockResolvedValue(new Response("<html>oops</html>"));
    let res = await get("round-000005.json.gz");
    expect(res.status).toBe(502);
    expect(res.headers.get("cache-control")).toBe("no-store");
    fetchMock.mockResolvedValue(new Response(gz, { headers: { "content-encoding": "br" } }));
    res = await get("round-000005.json.gz");
    expect(res.status).toBe(502);
    expect(res.headers.get("cache-control")).toBe("no-store");
    expect(await res.text()).toContain("Content-Encoding");
  });

  it("gives up on a silent VPS at 8 s with a 502, inside the function's 15 s", async () => {
    vi.useFakeTimers();
    try {
      fetchMock.mockImplementation((_u: string, init: RequestInit) =>
        new Promise((_res, rej) => init.signal!.addEventListener("abort", () => rej(new Error("aborted")))));
      const p = get("index.json");
      await vi.advanceTimersByTimeAsync(7_999);
      expect(fetchMock).toHaveBeenCalledTimes(1);
      await vi.advanceTimersByTimeAsync(2);
      const res = await p;
      expect(res.status).toBe(502);
      expect(res.headers.get("cache-control")).toBe("no-store");
      expect(await res.text()).toContain("8 s");
      expect(maxDuration).toBeGreaterThan(8);
    } finally {
      vi.useRealTimers();
    }
  });

  it("answers 502 for a file over 4 MiB", async () => {
    fetchMock.mockResolvedValue(new Response("x", { headers: { "content-length": String(4 * 1024 * 1024 + 1) } }));
    const res = await get("round-000005.json.gz");
    expect(res.status).toBe(502);
    expect(res.headers.get("cache-control")).toBe("no-store");
  });
});
