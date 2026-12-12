/** GET /data/rounds/<name>: the validator's published round files, served from the site's own
 * origin so Vercel's CDN holds them and a judge does not load the shared VPS.
 *
 * Only `index.json` and `round-NNNNNN.json.gz` are served; any other name is a 404 without a
 * request to the VPS. The bytes go through unchanged (the self-check binds the .gz's sha256):
 * read as bytes, never decoded, sent with no Content-Encoding. */

import { vpsUrl } from "@/lib/config";
import { FetchError, fetchBytes } from "@/lib/fetch-json";

const LOG = /^round-\d{6}\.json\.gz$/;
const MAX_BYTES = 8 * 1024 * 1024;
const TIMEOUT_MS = 10_000;

const text = (status: number, body: string) =>
  new Response(body + "\n", {
    status,
    headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" },
  });

export async function GET(_req: Request, { params }: { params: Promise<{ name: string }> }): Promise<Response> {
  const { name } = await params;
  const isLog = LOG.test(name);
  if (name !== "index.json" && !isLog) return text(404, "not found");

  let body: Uint8Array | null;
  try {
    body = await fetchBytes(`${vpsUrl()}/rounds/${name}`, { timeoutMs: TIMEOUT_MS, maxBytes: MAX_BYTES });
  } catch (e) {
    return text(502, `the validator's public files did not answer: ${e instanceof FetchError ? e.message : "failed"}`);
  }
  if (body === null) return text(404, "not found");

  return new Response(new Uint8Array(body).buffer, {
    headers: {
      "Content-Type": isLog ? "application/gzip" : "application/json",
      "Content-Length": String(body.byteLength),
      "Cache-Control": isLog
        ? "public, max-age=31536000, immutable"
        : "public, max-age=0, s-maxage=60, stale-while-revalidate=60",
    },
  });
}
