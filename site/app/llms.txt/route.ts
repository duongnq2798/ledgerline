import { siteOrigin } from "@/lib/config";
import { llmsTxt } from "@/lib/docs";

export const dynamic = "force-static";

/** The docs index for agents (llmstxt.org). */
export function GET() {
  return new Response(llmsTxt(siteOrigin().origin), { headers: { "content-type": "text/plain; charset=utf-8" } });
}
