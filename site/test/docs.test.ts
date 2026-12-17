import { readdirSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { MINING_URL } from "@/lib/config";
import { DOCS, docMarkdown, llmsTxt, renderDoc, slugify } from "@/lib/docs";

const DIR = path.join(process.cwd(), "content", "docs");

describe("docs", () => {
  it("has one Markdown file per page, and no file without a page", () => {
    const files = readdirSync(DIR).filter((f) => f.endsWith(".md")).map((f) => f.replace(/\.md$/, "")).sort();
    expect(files).toEqual(DOCS.map((d) => d.slug).sort());
  });

  it("sends Run a miner to the docs page", () => {
    expect(MINING_URL).toBe("/docs/mining");
  });

  for (const d of DOCS) {
    describe(d.slug, () => {
      const md = docMarkdown(d.slug);
      const { blocks, toc } = renderDoc(md);
      const html = blocks.map((b) => (b.kind === "html" ? b.html : "")).join("\n");

      it("renders with an outline of at least two sections", () => {
        expect(toc.length).toBeGreaterThanOrEqual(2);
        expect(new Set(toc.map((t) => t.id)).size).toBe(toc.length);
      });

      it("drops its own h1, which the page head shows", () => {
        expect(html).not.toMatch(/<h1/);
      });

      it("has no relative links, which would break on the site", () => {
        expect(md).not.toMatch(/\]\(\.\.?\//);
        expect(md).not.toMatch(/\]\((?!https?:|\/|#|mailto:)[^)]+\)/);
      });

      it("links only to docs pages that exist", () => {
        for (const m of md.matchAll(/\]\(\/docs\/([a-z-]+)(#[^)]*)?\)/g)) {
          expect(DOCS.map((x) => x.slug)).toContain(m[1]);
        }
      });

      it("links to in-page anchors that exist on the target page", () => {
        for (const m of md.matchAll(/\]\(\/docs\/([a-z-]+)#([^)]+)\)/g)) {
          const target = renderDoc(docMarkdown(m[1]!));
          const ids = [...target.blocks.map((b) => (b.kind === "html" ? b.html : "")).join("").matchAll(/id="([^"]+)"/g)].map((x) => x[1]);
          expect(ids).toContain(m[2]);
        }
      });

      it("keeps code fences as copyable blocks", () => {
        expect(html).not.toMatch(/<pre/);
      });
    });
  }

  it("lists every page in llms.txt", () => {
    const txt = llmsTxt("https://example.test");
    for (const d of DOCS) expect(txt).toContain(`https://example.test/docs/${d.slug}/md`);
  });

  it("makes anchor ids from heading text", () => {
    expect(slugify("6. Read your score")).toBe("6-read-your-score");
    expect(slugify("<code>v4-syn-llr</code>: rare shared mistakes")).toBe("v4-syn-llr-rare-shared-mistakes");
  });
});
