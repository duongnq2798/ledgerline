/** POST /api/extract?schema_id=<id>: a visitor's file, over HTTPS to this site, then to the
 * gateway (plain HTTP, on the validator's server).
 *
 * The site signs in with its own gateway key and names the visitor by a keyed hash of their
 * address, so the gateway's hourly limit counts people and not this site. The key only opens the
 * share anyone without a key has. Nothing is stored or logged here. */

import { createHmac } from "node:crypto";
import facts from "@/content/gateway.json";
import { gatewayUrl, siteKey, uploadsOpen, visitorSecret } from "@/lib/config";

export const MAX_BYTES = 4 * 1024 * 1024; // Vercel refuses a function body over ~4.5 MB
const TIMEOUT_MS = 55_000; // the gateway gives up by itself at 50 s: two miners, 20 s each, and 10
export const maxDuration = 60;

const error = (status: number, code: string, detail: string) =>
  Response.json({ error: code, detail }, { status, headers: { "Cache-Control": "no-store" } });

/** An IPv6 visitor owns a whole /64, so the hash covers that prefix. */
export function addressKey(ip: string): string {
  if (!ip.includes(":")) return ip;
  const mapped = ip.match(/^::ffff:(\d+\.\d+\.\d+\.\d+)$/i);
  if (mapped) return mapped[1]!;
  const [head = "", tail] = ip.split("::");
  const left = head ? head.split(":") : [];
  const right = tail ? tail.split(":") : [];
  const zeros = tail === undefined ? 0 : Math.max(0, 8 - left.length - right.length);
  return [...left, ...Array<string>(zeros).fill("0"), ...right]
    .slice(0, 4)
    .map((g) => g.toLowerCase().replace(/^0+(?=.)/, ""))
    .join(":");
}

async function readCapped(req: Request): Promise<Uint8Array<ArrayBuffer> | null> {
  if (Number(req.headers.get("content-length") ?? "0") > MAX_BYTES) return null;
  const parts: Uint8Array[] = [];
  let size = 0;
  if (req.body)
    for await (const part of req.body as unknown as AsyncIterable<Uint8Array>) {
      size += part.byteLength;
      if (size > MAX_BYTES) return null;
      parts.push(part);
    }
  const out = new Uint8Array(size);
  let at = 0;
  for (const p of parts) {
    out.set(p, at);
    at += p.byteLength;
  }
  return out;
}

export async function POST(req: Request): Promise<Response> {
  const gw = gatewayUrl();
  const key = siteKey();
  if (gw === "" || !uploadsOpen()) return error(503, "not_open", "uploads through this site are not open");
  // Another site's page must not spend its visitors' readings. A script can call the gateway itself.
  if (req.headers.get("sec-fetch-site") !== "same-origin")
    return error(403, "cross_site", "this address serves the site's own page; the API is the gateway");
  const schema = new URL(req.url).searchParams.get("schema_id") ?? "";
  if (!facts.schemaIds.includes(schema)) return error(422, "schema_id", "unknown schema_id");
  const body = await readCapped(req);
  if (body === null) return error(413, "too_large", `files up to ${MAX_BYTES} bytes`);
  if (body.byteLength === 0) return error(400, "empty", "no file was uploaded");

  // Vercel sets this header itself; a visitor cannot choose it.
  const ip = (req.headers.get("x-forwarded-for") ?? "").split(",")[0]!.trim() || "unknown";
  const visitor = createHmac("sha256", visitorSecret()).update(addressKey(ip)).digest("hex");
  try {
    const res = await fetch(`${gw}/v1/extract?schema_id=${schema}`, {
      method: "POST",
      body,
      headers: {
        Authorization: `Bearer ${key}`,
        "Content-Type": "application/octet-stream",
        "X-Ledgerline-Visitor": visitor,
      },
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    const answer: unknown = await res.json();
    // The site's own key being refused is this site's fault, never the visitor's.
    if (res.status === 401) return error(502, "gateway", "the gateway refused this site's key");
    return Response.json(answer, { status: res.status, headers: { "Cache-Control": "no-store" } });
  } catch (e) {
    const slow = e instanceof DOMException && e.name === "TimeoutError";
    return slow
      ? error(504, "timeout", "the miners did not answer in time")
      : error(502, "gateway", "the gateway did not answer");
  }
}
