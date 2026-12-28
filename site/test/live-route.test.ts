import { afterEach, describe, expect, it, vi } from "vitest";
import type { Desk } from "@/lib/desk";

const index = { ok: true, url: "u", fetchedAt: "t", data: { entries: [], dropped: 0 } };
async function get(over: Record<string, unknown>): Promise<Response> {
  vi.resetModules();
  vi.doMock("@/lib/vps", () => ({ getRoundIndex: async () => index, getRecentStamps: async () => [], getDesk: async () => null, ...over }));
  return (await import("@/app/api/live/route")).GET();
}
afterEach(() => vi.doUnmock("@/lib/vps"));

describe("GET /api/live", () => {
  it("answers with the desk, cacheable for seconds only", async () => {
    const res = await get({ getDesk: async () => ({ newest: 878 }) as Desk });
    expect(res.status).toBe(200);
    expect(res.headers.get("cdn-cache-control")).toContain("s-maxage=20");
    expect(res.headers.get("cache-control")).toBe("public, max-age=0, must-revalidate"); // a browser asks each time
    expect(await res.json()).toEqual({ newest: 878 });
  });
  it("answers 503, never cached, when the index or every log is unreadable", async () => {
    for (const over of [{}, { getRoundIndex: async () => ({ ok: false, url: "u", reason: "no answer within 5 s" }) }]) {
      const res = await get(over);
      expect(res.status).toBe(503);
      expect(res.headers.get("cache-control")).toBe("no-store");
      expect(JSON.stringify(await res.json())).not.toContain("http");
    }
  });
});
