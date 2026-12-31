/** POST /api/reach {"port": 8091}: is there a miner at the caller's own public address? Used by
 * `ledgerline start` before it registers anything. The body names a port and nothing else: the
 * address is always the caller's, so this cannot be pointed at another machine. What answered is
 * not passed back, and nothing is stored or logged. */

import * as reach from "@/lib/reach";

const MAX_BODY = 1024;
export const maxDuration = 10; // the check itself gives up at 5 s

const json = (status: number, body: object) => Response.json(body, { status, headers: { "Cache-Control": "no-store" } });

async function readPort(req: Request): Promise<number | null> {
  if (Number(req.headers.get("content-length") ?? "0") > MAX_BODY) return null;
  try {
    const text = await req.text(); // Vercel caps a body at about 4.5 MB
    const port = text.length > MAX_BODY ? null : (JSON.parse(text) as { port?: unknown } | null)?.port;
    return typeof port === "number" && Number.isInteger(port) && port >= 1024 && port <= 65535 ? port : null;
  } catch {
    return null;
  }
}

export async function POST(req: Request): Promise<Response> {
  // Another site's page must not make its visitors' browsers run this. A terminal sends no such header.
  if (!["same-origin", null].includes(req.headers.get("sec-fetch-site"))) return json(403, { error: "cross_site" });
  const port = await readPort(req);
  if (port === null) return json(400, { error: "bad_port", detail: 'send {"port": n}, n from 1024 to 65535' });
  const ip = reach.callerAddress(req.headers);
  if (!reach.isPublicIPv4(ip)) return json(200, { ip, ok: false, reason: "unsupported_address" });
  const found = await reach.probeMiner(ip, port);
  return json(200, found === "ok" ? { ip, ok: true } : { ip, ok: false, reason: found });
}
