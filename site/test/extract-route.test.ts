import { createHmac } from "node:crypto";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { addressKey, MAX_BYTES, maxDuration, POST } from "@/app/api/extract/route";

const fetchMock = vi.fn();
beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  process.env.LEDGERLINE_GATEWAY_URL = "http://gw.test:8101";
  process.env.LEDGERLINE_SITE_KEY = "llk_test";
  process.env.LEDGERLINE_VISITOR_SECRET = "only-on-vercel";
});
afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllGlobals();
  delete process.env.LEDGERLINE_GATEWAY_URL;
  delete process.env.LEDGERLINE_SITE_KEY;
  delete process.env.LEDGERLINE_VISITOR_SECRET;
});

const post = (body: BodyInit | null = "file", headers: Record<string, string> = {}, schema = "receipt.v1") =>
  POST(new Request(`https://site/api/extract?schema_id=${schema}`, {
    method: "POST",
    body,
    headers: { "sec-fetch-site": "same-origin", "x-forwarded-for": "198.51.100.7", ...headers },
  }));
const code = async (r: Response) => [r.status, ((await r.json()) as { error: string }).error];

describe("POST /api/extract", () => {
  it("refuses without calling the gateway", async () => {
    expect(await code(await post("x", { "sec-fetch-site": "cross-site" }))).toEqual([403, "cross_site"]);
    expect(await code(await post("x", {}, "passport.v1"))).toEqual([422, "schema_id"]);
    expect(await code(await post(null))).toEqual([400, "empty"]);
    expect(await code(await post(new Uint8Array(MAX_BYTES + 1)))).toEqual([413, "too_large"]);
    for (const name of ["LEDGERLINE_VISITOR_SECRET", "LEDGERLINE_SITE_KEY"]) {
      delete process.env[name];
      expect(await code(await post())).toEqual([503, "not_open"]);
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("forwards the bytes with the site's key and a hash of the visitor, never the address", async () => {
    fetchMock.mockImplementation(async () => Response.json({ ok: 1 }));
    const seen: string[] = [];
    for (const ip of ["198.51.100.7", "198.51.100.7, 10.0.0.1", "198.51.100.8"]) {
      const r = await post("file", { "x-forwarded-for": ip });
      expect([r.status, r.headers.get("cache-control")]).toEqual([200, "no-store"]);
      const [url, init] = fetchMock.mock.lastCall as [string, RequestInit];
      expect(url).toBe("http://gw.test:8101/v1/extract?schema_id=receipt.v1");
      expect(new TextDecoder().decode(init.body as Uint8Array)).toBe("file");
      const h = init.headers as Record<string, string>;
      expect(h.Authorization).toBe("Bearer llk_test");
      expect(h["X-Ledgerline-Visitor"]).toMatch(/^[0-9a-f]{64}$/);
      expect(JSON.stringify(init.headers)).not.toContain("198.51");
      seen.push(h["X-Ledgerline-Visitor"]!);
    }
    // What crosses plain HTTP must not be enough to find the address by trying every one.
    expect(seen[0]).not.toBe(createHmac("sha256", "llk_test").update("198.51.100.7").digest("hex"));
    expect(seen[0]).toBe(seen[1]);
    expect(seen[0]).not.toBe(seen[2]);
  });

  it("passes the gateway's refusal on, and owns up to its own failures", async () => {
    fetchMock.mockResolvedValueOnce(Response.json({ error: "ip_rate", detail: "x" }, { status: 429 }));
    expect(await code(await post())).toEqual([429, "ip_rate"]);
    fetchMock.mockResolvedValueOnce(Response.json({ error: "api_key", detail: "x" }, { status: 401 }));
    expect(await code(await post())).toEqual([502, "gateway"]);
    fetchMock.mockRejectedValueOnce(new TypeError("fetch failed"));
    expect(await code(await post())).toEqual([502, "gateway"]);
    fetchMock.mockRejectedValueOnce(new DOMException("t", "TimeoutError"));
    expect(await code(await post())).toEqual([504, "timeout"]);
    expect(maxDuration).toBe(60);
  });

  it("counts an IPv6 visitor by their /64", () => {
    expect(addressKey("2001:db8:0:1::5")).toBe("2001:db8:0:1");
    expect(addressKey("2001:0DB8:0000:0001:aaaa:bbbb:cccc:dddd")).toBe("2001:db8:0:1");
    expect(addressKey("2001:db8::1")).toBe("2001:db8:0:0");
    expect(addressKey("::ffff:198.51.100.7")).toBe("198.51.100.7");
  });
});
