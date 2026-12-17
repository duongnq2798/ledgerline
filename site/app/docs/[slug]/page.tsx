import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { CommandBlock } from "@/components/CommandBlock";
import { DocsShell } from "@/components/DocsShell";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { docBySlug, docMarkdown, DOCS, docSourceUrl, renderDoc } from "@/lib/docs";
import s from "../docs.module.css";

export const dynamicParams = false;

export function generateStaticParams() {
  return DOCS.map((d) => ({ slug: d.slug }));
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const doc = docBySlug((await params).slug);
  return doc ? { title: doc.title, description: doc.summary } : {};
}

export default async function DocPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const doc = docBySlug(slug);
  if (!doc) notFound();
  const { blocks, toc } = renderDoc(docMarkdown(slug));
  const at = DOCS.indexOf(doc);
  const prev = DOCS[at - 1];
  const next = DOCS[at + 1];
  return (
    <>
      <SiteHeader current="docs" />
      <main id="main">
        <DocsShell current={slug} toc={toc}>
          <article>
            <header className={s.head}>
              <p className={s.kicker}>Docs · {doc.group}</p>
              <h1 className={s.title}>{doc.title}</h1>
              <p className="lead">{doc.summary}</p>
              <p className={s.meta}>
                <a href={`/docs/${slug}/md`}>View as Markdown</a>
                <a href={docSourceUrl(slug)}>Edit on GitHub</a>
              </p>
            </header>
            <div className={s.prose}>
              {blocks.map((b, k) =>
                b.kind === "html" ? (
                  <div key={k} style={{ display: "contents" }} dangerouslySetInnerHTML={{ __html: b.html }} />
                ) : (
                  <CommandBlock
                    key={k}
                    caption={b.caption}
                    text={b.text}
                    copyLabel={`the ${b.lang === "text" ? "output" : "command"} under ${b.caption}`}
                    kind={b.lang === "text" ? "output" : "command"}
                    wrap={b.lang === "json"}
                  />
                ),
              )}
            </div>
            <nav className={s.foot} aria-label="Docs pages, previous and next">
              {prev ? (
                <Link className={s.pager} href={`/docs/${prev.slug}`}>
                  <span>Previous</span>
                  <b>{prev.title}</b>
                </Link>
              ) : (
                <Link className={s.pager} href="/docs">
                  <span>Previous</span>
                  <b>Start here</b>
                </Link>
              )}
              {next && (
                <Link className={`${s.pager} ${s.next}`} href={`/docs/${next.slug}`}>
                  <span>Next</span>
                  <b>{next.title}</b>
                </Link>
              )}
            </nav>
          </article>
        </DocsShell>
      </main>
      <SiteFooter />
    </>
  );
}
