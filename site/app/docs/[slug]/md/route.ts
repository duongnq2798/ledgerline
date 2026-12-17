import { docBySlug, docMarkdown, DOCS } from "@/lib/docs";

export const dynamic = "force-static";
export const dynamicParams = false;

export function generateStaticParams() {
  return DOCS.map((d) => ({ slug: d.slug }));
}

/** The page's Markdown, as committed: for agents and for "View as Markdown". */
export async function GET(_req: Request, { params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  if (!docBySlug(slug)) return new Response("Not found\n", { status: 404 });
  return new Response(docMarkdown(slug), { headers: { "content-type": "text/markdown; charset=utf-8" } });
}
