/** GET /api/live: the live desk's data, read again by the open home page about every 30 s. It comes
 * from the same minute-long cache as the pages, so many visitors cost the VPS no extra request. */

import { getDesk, getRecentStamps, getRoundIndex } from "@/lib/vps";

export const dynamic = "force-dynamic";
export const maxDuration = 60; // a cold cache reads 48 logs, 4 at a time

export async function GET(): Promise<Response> {
  const index = await getRoundIndex();
  const desk = index.ok ? await getDesk(index, await getRecentStamps(index.data)) : null;
  if (!desk) return Response.json({ error: "the validator's public files could not be read" }, { status: 503, headers: { "Cache-Control": "no-store" } });
  return Response.json(desk, { headers: { "Cache-Control": "public, max-age=0, s-maxage=20, stale-while-revalidate=60" } });
}
