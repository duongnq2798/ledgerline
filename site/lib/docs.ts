/** The docs section (/docs): one Markdown file per page in content/docs, rendered on the server at
 * build time. The Markdown is the source: the site and GitHub show the same text. */
import { readFileSync } from "node:fs";
import path from "node:path";
import { marked, type Token, type Tokens } from "marked";
import { REPO_URL } from "@/lib/config";

export interface DocPage {
  slug: string;
  /** The page's h1 and the sidebar label. */
  title: string;
  /** One sentence: the page's lead, its meta description and its line in llms.txt. */
  summary: string;
  /** The sidebar group. */
  group: "Mine" | "Check" | "Reference";
}

export const DOCS: DocPage[] = [
  {
    slug: "mining",
    title: "Run a miner",
    summary: "One command takes a machine to a scored miner on testnet netuid 697. It tests your miner against the real scorer before you register.",
    group: "Mine",
  },
  {
    slug: "scoring",
    title: "Scoring and pay",
    summary: "How one answer is scored, how scores become skill, and how skill becomes weight, with the exact rules and a live round worked through.",
    group: "Mine",
  },
  {
    slug: "faq",
    title: "Miner FAQ",
    summary: "Short answers to what miners ask first: cost, models, why a score is 0, copies, and what to do when something looks wrong.",
    group: "Mine",
  },
  {
    slug: "troubleshooting",
    title: "Troubleshooting",
    summary: "Every reason a document can score 0, what it means and what to change, plus the setups that most often fail.",
    group: "Mine",
  },
  {
    slug: "mining-by-hand",
    title: "Run a miner by hand",
    summary: "The same way to a scored miner without the one command: every step, setting and check, typed by you.",
    group: "Mine",
  },
  {
    slug: "verify",
    title: "Recompute a round",
    summary: "Download any published round and recompute its scores, clusters and weights on your machine, with or without the chain checks.",
    group: "Check",
  },
  {
    slug: "mechanism",
    title: "Attacks and limits",
    summary: "Each attack we know of, the code that defends against it, the live evidence, and the limits that are still open.",
    group: "Check",
  },
  {
    slug: "validating",
    title: "Run a validator",
    summary: "What the validator does each round, what it needs, how ours is configured and run, and what a second validator would change.",
    group: "Check",
  },
  {
    slug: "gateway",
    title: "Gateway API",
    summary: "Send an invoice or receipt image, get the schema's JSON and the serving miner's measured accuracy: endpoints, answer, errors and limits.",
    group: "Reference",
  },
  {
    slug: "changelog",
    title: "Formula changelog",
    summary: "Every scoring formula the validator has run, the round it switched in, and what changed in the payout.",
    group: "Reference",
  },
  {
    slug: "roadmap",
    title: "Roadmap",
    summary: "Where the subnet stands, the plans to the hackathon deadline and to mainnet, and the gate it must pass before mainnet.",
    group: "Reference",
  },
  {
    slug: "security",
    title: "Security",
    summary: "The official addresses, what nobody from Ledgerline will ever ask for, how to run a miner safely, and how to report a vulnerability.",
    group: "Reference",
  },
  {
    slug: "glossary",
    title: "Glossary",
    summary: "The words these docs use, from anchor to winner pool, each in a sentence or two.",
    group: "Reference",
  },
];

export const DOC_GROUPS: DocPage["group"][] = ["Mine", "Check", "Reference"];

export function docBySlug(slug: string): DocPage | undefined {
  return DOCS.find((d) => d.slug === slug);
}

const DIR = path.join(process.cwd(), "content", "docs");

/** The page's Markdown, exactly as committed. */
export function docMarkdown(slug: string): string {
  if (!docBySlug(slug)) throw new Error(`no doc page ${slug}`);
  return readFileSync(path.join(DIR, `${slug}.md`), "utf8");
}

/** Where the page's Markdown is on GitHub (the "Edit on GitHub" link). */
export function docSourceUrl(slug: string): string {
  return `${REPO_URL}/blob/main/site/content/docs/${slug}.md`;
}

/** An anchor id from a heading's text: lower case, words joined by "-". */
export function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/<[^>]+>/g, "")
    .replace(/&[a-z]+;/g, "")
    .replace(/[`*_]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

export type DocBlock =
  | { kind: "html"; html: string }
  | { kind: "code"; lang: string; text: string; caption: string };

export interface RenderedDoc {
  blocks: DocBlock[];
  /** The h2s, for "On this page". */
  toc: { id: string; text: string }[];
}

function plain(html: string): string {
  return html.replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'");
}

/** Markdown to blocks: code fences become CommandBlocks (with a copy button), everything else is
 * HTML. The page's own h1 is dropped (the page head shows the title). Headings get ids; tables
 * get a scroll box so a wide table never widens the page; links that leave the site are marked. */
export function renderDoc(markdown: string): RenderedDoc {
  const tokens = marked.lexer(markdown);
  const blocks: DocBlock[] = [];
  const toc: RenderedDoc["toc"] = [];
  const renderer = new marked.Renderer();
  renderer.heading = function ({ tokens: inline, depth }: Tokens.Heading) {
    const inner = this.parser.parseInline(inline);
    const id = slugify(plain(inner).replace(/\u2019/g, "'"));
    if (depth === 2) toc.push({ id, text: plain(inner) });
    return `<h${depth} id="${id}"><a class="anchor" href="#${id}">${inner}</a></h${depth}>\n`;
  };
  // The apostrophe the rest of the site prints; code keeps its own.
  renderer.text = function (t) {
    return marked.Renderer.prototype.text
      .call(this, t)
      .replace(/([A-Za-z])&#39;(?=(?:s|t|re|ll|ve|d)\b)/g, "$1\u2019")
      .replace(/s&#39;(?= [a-z])/g, "s\u2019");
  };
  renderer.table = function (t: Tokens.Table) {
    const html = marked.Renderer.prototype.table.call(this, t);
    return `<div class="table-scroll" role="region" aria-label="Table" tabindex="0">${html}</div>\n`;
  };
  renderer.link = function ({ href, title, tokens: inline }: Tokens.Link) {
    const inner = this.parser.parseInline(inline);
    const t = title ? ` title="${title}"` : "";
    return `<a href="${href}"${t}>${inner}</a>`;
  };
  let pending: Token[] = [];
  let lastHeading = "";
  const flush = () => {
    if (pending.length === 0) return;
    const list = Object.assign(pending, { links: tokens.links }) as unknown as Parameters<typeof marked.parser>[0];
    blocks.push({ kind: "html", html: marked.parser(list, { renderer }) });
    pending = [];
  };
  for (const tok of tokens) {
    if (tok.type === "heading" && (tok as Tokens.Heading).depth === 1) continue;
    if (tok.type === "heading") lastHeading = (tok as Tokens.Heading).text;
    if (tok.type === "code") {
      flush();
      const code = tok as Tokens.Code;
      const lang = (code.lang ?? "").trim();
      blocks.push({ kind: "code", lang, text: code.text, caption: lastHeading ? `${lastHeading}` : "Command" });
      continue;
    }
    pending.push(tok);
  }
  flush();
  return { blocks, toc };
}

/** llms.txt (llmstxt.org): the docs index for agents, every page with its summary. */
export function llmsTxt(origin: string): string {
  const lines = [
    "# Ledgerline",
    "",
    "> A Bittensor subnet (testnet, netuid 697) where miners turn photos of invoices and receipts into JSON. Every score can be recomputed from the published round logs.",
    "",
    "Each page below is also served as Markdown at /docs/<page>/md.",
    "",
  ];
  for (const g of DOC_GROUPS) {
    lines.push(`## ${g}`, "");
    for (const d of DOCS.filter((x) => x.group === g)) lines.push(`- [${d.title}](${origin}/docs/${d.slug}/md): ${d.summary}`);
    lines.push("");
  }
  lines.push("## Optional", "", `- [Source code](${REPO_URL}): the subnet, the validator, recompute and this site`, "");
  return lines.join("\n");
}
