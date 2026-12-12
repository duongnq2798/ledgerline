import { describe, expect, it } from "vitest";
import { decodeJson, FetchError, fetchBytes, fetchJson } from "@/lib/fetch-json";

const respond = (body: BodyInit | null, init: ResponseInit = {}) =>
  (async () => new Response(body, init)) as unknown as typeof fetch;

describe("fetchBytes", () => {
  it("returns the body, and null for a 404", async () => {
    expect(await fetchJson("http://x/a.json", { fetchImpl: respond('{"a":1}') })).toEqual({ a: 1 });
    expect(await fetchBytes("http://x/a.json", { fetchImpl: respond("no", { status: 404 }) })).toBeNull();
  });

  it("refuses other statuses", async () => {
    await expect(fetchBytes("http://x", { fetchImpl: respond("x", { status: 503 }) })).rejects.toThrow("HTTP 503");
  });

  it("says which status the server answered, and none when it did not answer", async () => {
    await expect(fetchBytes("http://x", { fetchImpl: respond("x", { status: 503 }) })).rejects.toMatchObject({ status: 503 });
    const refused = (async () => {
      throw new TypeError("fetch failed");
    }) as unknown as typeof fetch;
    await expect(fetchBytes("http://x", { fetchImpl: refused })).rejects.toMatchObject({ message: "not reachable", status: undefined });
  });

  it("refuses a body over the cap, declared or streamed", async () => {
    const declared = respond("x", { headers: { "content-length": "3000001" } });
    await expect(fetchBytes("http://x", { fetchImpl: declared, maxBytes: 3_000_000 })).rejects.toThrow(FetchError);
    const chunks = new ReadableStream<Uint8Array>({
      pull(c) {
        c.enqueue(new Uint8Array(64 * 1024));
      },
    });
    await expect(fetchBytes("http://x", { fetchImpl: respond(chunks), maxBytes: 1_000_000 })).rejects.toThrow(
      "larger than 1000000 bytes",
    );
  });

  it("gives up at the deadline, also in the middle of the body", async () => {
    const slow = (async (_url: string, init: RequestInit) => {
      const body = new ReadableStream<Uint8Array>({
        start(c) {
          c.enqueue(new Uint8Array(1)); // one byte, then nothing until the abort
          init.signal?.addEventListener("abort", () => c.error(new Error("aborted")));
        },
      });
      return new Response(body);
    }) as unknown as typeof fetch;
    await expect(fetchBytes("http://x", { fetchImpl: slow, timeoutMs: 50 })).rejects.toThrow("no answer within 0.05 s");
  });

  it("reports an unreachable host without the underlying error text", async () => {
    const down = (async () => {
      throw new TypeError("fetch failed: ECONNREFUSED 127.0.0.1:9");
    }) as unknown as typeof fetch;
    await expect(fetchBytes("http://x", { fetchImpl: down })).rejects.toThrow("not reachable");
  });
});

it("refuses bodies that are not JSON (NaN, broken UTF-8)", () => {
  expect(() => decodeJson(new TextEncoder().encode("NaN"))).toThrow("not valid JSON");
  expect(() => decodeJson(new Uint8Array([0x7b, 0xff, 0x7d]))).toThrow(FetchError);
});
