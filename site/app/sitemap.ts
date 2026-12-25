import type { MetadataRoute } from "next";
import { siteOrigin } from "@/lib/config";
import { DOCS } from "@/lib/docs";

/** The site's fixed pages and the docs. Round pages are listed by /rounds, not here. */
export default function sitemap(): MetadataRoute.Sitemap {
  const o = siteOrigin().origin;
  const fixed = ["", "/leaderboard", "/rounds", "/verify", "/try", "/be-the-miner", "/docs"];
  return [...fixed, ...DOCS.map((d) => `/docs/${d.slug}`)].map((p) => ({ url: `${o}${p}` }));
}
