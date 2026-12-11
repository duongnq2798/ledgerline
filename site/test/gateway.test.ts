import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// unstable_cache as Next 16 runs it: one entry per argument list, and a refresh that throws keeps
// serving the last good value (stale-while-revalidate). In "serve-stale" mode a stored value is
// returned without a refresh, as a page served from the cache between renders would show it.
const cache = vi.hoisted(() => ({ mode: "refresh" as "refresh" | "serve-stale" }));
vi.mock("next/cache", () => ({
  unstable_cache: <A extends unknown[], R>(fn: (...a: A) => Promise<R>) => {
    const store = new Map<string, R>();
    return async (...a: A): Promise<R> => {
      const key = JSON.stringify(a);
      if (cache.mode === "serve-stale" && store.has(key)) return store.get(key)!;
      try {
        store.set(key, await fn(...a));
      } catch (e) {
        if (!store.has(key)) throw e;
      }
      return store.get(key)!;
    };
  },
}));
// fetchJson goes through the mocked fetchBytes, so the test does not depend on which one vps.ts calls.
vi.mock("@/lib/fetch-json", async (orig) => {
  const real = await orig<typeof import("@/lib/fetch-json")>();
  const fetchBytes = vi.fn();
  const fetchJson = async (url: string, o?: object) => {
    const b = (await fetchBytes(url, o)) as Uint8Array | null;
    return b === null ? null : real.decodeJson(b);
  };
  return { ...real, fetchBytes, fetchJson };
});

import { FetchError, fetchBytes } from "@/lib/fetch-json";
import { getGateway } from "@/lib/vps";
import { gatewayWord } from "@/lib/words";

const T0 = new Date("2026-12-12T10:00:00Z");
const OK = new TextEncoder().encode(JSON.stringify({ ok: true, trusted_miners: 3, published_round: 93, budget_left_today: 196 }));
let n = 0;

/** A gateway URL of its own per test, so no test sees another's cache entry. */
function useGateway(): string {
  const url = `http://gw-${++n}.test:8101`;
  vi.stubEnv("LEDGERLINE_GATEWAY_URL", url);
  return url;
}

function answer(with_: Uint8Array | null | Error) {
  vi.mocked(fetchBytes).mockImplementation(async () => {
    if (with_ instanceof Error) throw with_;
    return with_;
  });
}

beforeEach(() => {
  vi.mocked(fetchBytes).mockReset();
  cache.mode = "refresh";
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(T0);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllEnvs();
});

describe("getGateway", () => {
  it("is 'not open yet' with no request while the URL is empty (D15)", async () => {
    vi.stubEnv("LEDGERLINE_GATEWAY_URL", "");
    const g = await getGateway();
    expect(g).toEqual({ state: "not-open" });
    expect(gatewayWord(g)).toBe("Not open yet");
    expect(fetchBytes).not.toHaveBeenCalled();
  });

  it("is open on a good /health, with the time it was read", async () => {
    const url = useGateway();
    answer(OK);
    const g = await getGateway();
    expect(g).toMatchObject({ state: "open", url, fetchedAt: T0.toISOString() });
    expect(g.state === "open" && g.health.budgetLeftToday).toBe(196);
    expect(gatewayWord(g)).toBe("Open");
  });

  it("a failed refresh after a good value is 'not answering', never the old 'open'", async () => {
    useGateway();
    answer(OK);
    expect((await getGateway()).state).toBe("open");
    vi.setSystemTime(new Date(T0.getTime() + 61_000));
    answer(new FetchError("not reachable"));
    const g = await getGateway();
    expect(g).toMatchObject({ state: "unreachable", reason: "not reachable", stale: false });
    expect(gatewayWord(g)).toBe("Not answering");
  });

  it("a good value older than 3 minutes is 'not answering', and says when it was read", async () => {
    useGateway();
    answer(OK);
    await getGateway();
    cache.mode = "serve-stale";
    vi.setSystemTime(new Date(T0.getTime() + 2 * 60_000));
    expect((await getGateway()).state).toBe("open");
    vi.setSystemTime(new Date(T0.getTime() + 3 * 60_000 + 1));
    const g = await getGateway();
    expect(g).toMatchObject({ state: "unreachable", stale: true, fetchedAt: T0.toISOString() });
    expect(g.state === "unreachable" && g.reason).toBe("no answer read in the last 3 minutes");
  });

  it("a non-200 answer says what it answered, not that it did not answer", async () => {
    useGateway();
    answer(null); // fetchBytes' 404
    const g = await getGateway();
    expect(g).toMatchObject({ state: "failing", reason: "answered HTTP 404 (not found)", fetchedAt: T0.toISOString() });
    expect(gatewayWord(g)).toBe("Health check failed");

    useGateway();
    answer(new FetchError("HTTP 503", 503));
    expect(await getGateway()).toMatchObject({ state: "failing", reason: "answered HTTP 503" });
  });

  it("a 200 that is not a health report is a failed check", async () => {
    useGateway();
    answer(new TextEncoder().encode('{"ok": false}'));
    expect(await getGateway()).toMatchObject({ state: "failing", reason: "answered, but /health did not say ok" });
    useGateway();
    answer(new TextEncoder().encode("<html>"));
    expect(await getGateway()).toMatchObject({ state: "failing", reason: "answered, but not valid JSON" });
  });

  it("a non-200 after a good value replaces it", async () => {
    useGateway();
    answer(OK);
    await getGateway();
    answer(new FetchError("HTTP 502", 502));
    expect(await getGateway()).toMatchObject({ state: "failing", reason: "answered HTTP 502" });
  });
});
