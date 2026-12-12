/** GET /data/rounds/<name>: the validator's published round files, served from the site's own
 * origin so Vercel's CDN holds them and a judge does not load the shared VPS.
 *
 * Only `index.json` and `round-NNNNNN.json.gz` are served; any other name is a 404 without a
 * request to the VPS. The bytes go through unchanged (the self-check binds the .gz's sha256):
 * read as bytes, never decoded, sent with no Content-Encoding. */

import { vpsUrl } from "@/lib/config";
import { FetchError, fetchBytes } from "@/lib/fetch-json";

const LOG = /^round-\d{6}\.json\.gz$/;
const MAX_BYTES = 4 * 1024 * 1024; // Vercel's limit for a non-streamed function body is ~4.5 MB
// The fetch gives up at 8 s; the function may run 15 s, so a slow VPS ends in our own 502, never a cut-off.
const TIMEOUT_MS = 8_000;
export const maxDuration = 15;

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
    body = await fetchBytes(`${vpsUrl()}/rounds/${name}`, { timeoutMs: TIMEOUT_MS, maxBytes: MAX_BYTES, refuseEncoded: true });
  } catch (e) {
    return text(502, `the validator's public files did not answer: ${e instanceof FetchError ? e.message : "failed"}`);
  }
  if (body === null) return text(404, "not found");
  // A published log is cached for a year: never cache anything that is not the plain gzip file.
  if (isLog && (body.byteLength < 2 || body[0] !== 0x1f || body[1] !== 0x8b))
    return text(502, "the validator's public files answered with something that is not a gzip file");

  return new Response(new Uint8Array(body).buffer, {
    headers: {
      "Content-Type": isLog ? "application/gzip" : "application/json",
      "Cache-Control": isLog
        ? "public, max-age=31536000, s-maxage=31536000, immutable"
        : "no-store",
    },
  });
}
