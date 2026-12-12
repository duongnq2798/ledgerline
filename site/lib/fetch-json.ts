/** Bounded HTTP reads from the VPS (spec §6): a deadline, a byte cap, no redirects. */

export class FetchError extends Error {
  /** The HTTP status when the server answered (a status other than 200 and 404, or a body over
   * the cap); undefined when it did not answer. */
  readonly status: number | undefined;
  constructor(message: string, status?: number) {
    super(message);
    this.status = status;
  }
}

export interface FetchOptions {
  timeoutMs?: number;
  maxBytes?: number;
  /** Refuse an answer that carries a Content-Encoding (the bytes must be the file's own). */
  refuseEncoded?: boolean;
  fetchImpl?: typeof fetch;
}

/** The body of `url`, or null for a 404. Throws FetchError for anything else that is not a 200
 * within `timeoutMs` and `maxBytes` (the deadline covers the body too). */
export async function fetchBytes(
  url: string,
  { timeoutMs = 5000, maxBytes = 2_000_000, refuseEncoded = false, fetchImpl = fetch }: FetchOptions = {},
): Promise<Uint8Array | null> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetchImpl(url, { signal: ctrl.signal, cache: "no-store", redirect: "error" });
    if (res.status === 404) {
      await res.body?.cancel();
      return null;
    }
    if (!res.ok) {
      await res.body?.cancel();
      throw new FetchError(`HTTP ${res.status}`, res.status);
    }
    if (refuseEncoded && res.headers.has("content-encoding")) {
      await res.body?.cancel();
      throw new FetchError("sent with a Content-Encoding");
    }
    if (Number(res.headers.get("content-length") ?? "0") > maxBytes) {
      await res.body?.cancel();
      throw new FetchError(`larger than ${maxBytes} bytes`, res.status);
    }
    if (res.body === null) return new Uint8Array();
    const reader = res.body.getReader();
    const parts: Uint8Array[] = [];
    let size = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > maxBytes) {
        await reader.cancel();
        throw new FetchError(`larger than ${maxBytes} bytes`, res.status);
      }
      parts.push(value);
    }
    const out = new Uint8Array(size);
    let at = 0;
    for (const p of parts) {
      out.set(p, at);
      at += p.byteLength;
    }
    return out;
  } catch (e) {
    if (e instanceof FetchError) throw e;
    throw new FetchError(ctrl.signal.aborted ? `no answer within ${timeoutMs / 1000} s` : "not reachable");
  } finally {
    clearTimeout(timer);
  }
}

/** UTF-8 JSON from bytes; throws FetchError when it is not. */
export function decodeJson(body: Uint8Array): unknown {
  try {
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(body));
  } catch {
    throw new FetchError("not valid JSON");
  }
}

/** `fetchBytes` then `decodeJson`; null for a 404. */
export async function fetchJson(url: string, opts: FetchOptions = {}): Promise<unknown> {
  const body = await fetchBytes(url, opts);
  return body === null ? null : decodeJson(body);
}
