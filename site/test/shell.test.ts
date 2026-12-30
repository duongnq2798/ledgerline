import { createElement as h } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { CommandBlock } from "@/components/CommandBlock";
import { PageHead } from "@/components/PageHead";
import { Provenance } from "@/components/Provenance";
import { SectionHead } from "@/components/SectionHead";
import { Stamp } from "@/components/Stamp";
import { StatusChip } from "@/components/StatusChip";
import { asOfParts, commandSegments, isStale, provenanceLine, STALE_MS, staleNote } from "@/lib/format";
import { commandFor, verifyCommand } from "@/lib/judge";
import { statusText } from "@/lib/words";

describe("statusText", () => {
  it("names the network, the subnet, the latest round and the verdict (F7: never a bare \"round N\" beside the receipt's)", () => {
    expect(statusText(135, "MATCH")).toBe("Live on testnet · netuid 697 · latest round 135 · MATCH");
    expect(statusText(9, "MISMATCH")).toBe("Live on testnet · netuid 697 · latest round 9 · MISMATCH");
  });

  it("says not checked when there is no current verdict", () => {
    expect(statusText(135, null)).toBe("Live on testnet · netuid 697 · latest round 135 · not checked");
    expect(statusText(135, "NOT CHECKED")).toBe("Live on testnet · netuid 697 · latest round 135 · not checked");
  });

  it("says latest checked round when a newer round is published but not checked yet", () => {
    expect(statusText(148, "MATCH", false)).toBe("Live on testnet · netuid 697 · latest checked round 148 · MATCH");
  });
});

describe("isStale", () => {
  const at = "2026-12-13T16:39:00Z";
  const t = Date.parse(at);

  it("is stale only past the limit", () => {
    expect(isStale(at, new Date(t + STALE_MS), STALE_MS)).toBe(false);
    expect(isStale(at, new Date(t + STALE_MS + 1), STALE_MS)).toBe(true);
    expect(isStale(at, new Date(t + 5_000), 1_000)).toBe(true);
  });

  it("treats an unreadable time as stale", () => {
    expect(isStale("garbage", new Date(t), STALE_MS)).toBe(true);
  });
});

describe("provenanceLine", () => {
  it("is one short line while the data is fresh", () => {
    expect(provenanceLine("2026-12-13T16:39:12Z", 4, new Date("2026-12-13T16:41:00Z"))).toBe(
      "Live · fetched 16:39 UTC · 4 sources",
    );
    expect(provenanceLine("2026-12-13T16:39:12Z", 1, new Date("2026-12-13T16:39:30Z"))).toBe(
      "Live · fetched 16:39 UTC · 1 source",
    );
  });

  it("gives the full date and the age once the data is stale", () => {
    expect(provenanceLine("2026-12-13T14:00:00Z", 4, new Date("2026-12-13T16:05:00Z"))).toBe(
      "Stale · fetched 2026-12-13 14:00 UTC (2 h ago) · 4 sources",
    );
  });
});

describe("staleNote", () => {
  it("names the source, its fetch time and its age", () => {
    expect(staleNote("Self-check", "2026-12-13T16:00:00Z", new Date("2026-12-13T16:39:00Z"))).toBe(
      "Self-check is stale: fetched 2026-12-13 16:00 UTC (39 min ago)",
    );
  });
});

describe("asOfParts (F19: no leading space or indent when the age wraps)", () => {
  const at = "2026-12-11T10:04:59Z";

  it("puts the closing punctuation on the time before the browser knows the age", () => {
    expect(asOfParts("fetched", at, null, ".")).toEqual({ head: "fetched 2026-12-11 10:04 UTC.", tail: "" });
  });

  it("starts the age with its bracket, never a space", () => {
    const fresh = asOfParts("fetched", at, { text: "3 min ago", stale: false }, ".");
    expect(fresh).toEqual({ head: "fetched 2026-12-11 10:04 UTC", tail: "(3 min ago)." });
    const stale = asOfParts("checked", at, { text: "2 h ago", stale: true }, "");
    expect(stale).toEqual({ head: "checked 2026-12-11 10:04 UTC", tail: "(stale: 2 h ago)" });
    for (const p of [fresh, stale]) {
      expect(p.tail).toBe(p.tail.trimStart());
      expect(p.head).toBe(p.head.trimEnd());
    }
  });
});

describe("shell components", () => {
  const html = (el: Parameters<typeof renderToStaticMarkup>[0]) => renderToStaticMarkup(el);
  const text = (markup: string) => markup.replace(/<[^>]+>/g, "");

  it("SectionHead prints the serif heading with its anchor id, and no entry label", () => {
    const out = html(h(SectionHead, { title: "Every score has a receipt.", id: "receipt" }));
    expect(out).toMatch(/<h2 id="receipt"[^>]*>Every score has a receipt\.<\/h2>/);
    expect(out).not.toContain("<p");
    expect(html(h(SectionHead, { title: "T", as: "h1" }))).toMatch(/<h1[^>]*>T<\/h1>/);
  });

  it("PageHead with only a title and a lead renders the h1 and the lead, no status", () => {
    const out = html(h(PageHead, { title: "Rounds" }, "Every published round."));
    expect(out).toMatch(/<h1[^>]*>Rounds<\/h1>/);
    expect(out).toContain('<p class="lead">Every published round.</p>');
    expect(out).not.toContain("<a ");
  });

  it("PageHead adds the status", () => {
    const status = h(StatusChip, { round: 135, word: "MATCH", href: "/rounds/135", fetchedAt: null });
    const out = html(h(PageHead, { title: "Leaderboard", status }));
    expect(out).toMatch(/<h1[^>]*>Leaderboard<\/h1>/);
    expect(text(out)).toContain("latest round 135 · MATCH");
  });

  it("StatusChip links to its round and carries the check time in its text", () => {
    const out = html(h(StatusChip, { round: 135, word: null, href: "/rounds/135", fetchedAt: "2026-12-13T16:39:00Z" }));
    expect(out).toMatch(/^<a [^>]*href="\/rounds\/135"/);
    expect(text(out)).toContain("Live on testnet · netuid 697 · latest round 135 · not checked, checked 2026-12-13 16:39 UTC");
    expect(out).not.toContain("aria-live");
  });

  it("Provenance is one line plus a list of every source with its URL", () => {
    const at = new Date(Date.now() - 60_000).toISOString();
    const out = html(
      h(Provenance, {
        fetchedAt: at,
        sources: [
          { label: "Latest round", url: "http://vps/rounds/index.json", fetchedAt: at },
          { label: "Self-check", url: "http://vps/rounds/", fetchedAt: "2026-01-01T00:00:00Z" },
        ],
      }),
    );
    expect(out).toMatch(/Live · fetched \d\d:\d\d UTC · 2 sources/);
    expect(out).toContain("Self-check is stale: fetched 2026-01-01 00:00 UTC");
    expect(out).toContain("<details");
    expect(out).toContain('<a href="http://vps/rounds/index.json">http://vps/rounds/index.json</a>');
  });

  it("Stamp is a link only when given its round's page", () => {
    const args = { round: 135, word: "MATCH" as const, sha: "abcdef0123456789" };
    expect(html(h(Stamp, { ...args, href: "/rounds/135" }))).toMatch(/^<a [^>]*href="\/rounds\/135"[^>]*><p /);
    expect(html(h(Stamp, args))).toMatch(/^<p /);
  });

  it("CommandBlock names its text on the tab and keeps the copy label", () => {
    const out = html(h(CommandBlock, { caption: "c", text: "ls", copyLabel: "the command" }));
    expect(out).toContain(">SHELL</span>");
    expect(out).toContain('aria-label="Text of the command"');
    expect(html(h(CommandBlock, { caption: "c", text: "{}", copyLabel: "x", wrap: true }))).toContain(">JSON</span>");
  });

  it("CommandBlock keeps a one-line command whole: its shown text and its copied text are the command (F14)", () => {
    const text = verifyCommand(135);
    const out = html(h(CommandBlock, { caption: "c", text, copyLabel: "the command" }));
    const pre = out.slice(out.indexOf("<pre"), out.indexOf("</pre>"));
    // The flag groups are spans (wrap points between them on a narrow screen); the text content,
    // tags stripped, is the command byte for byte, so selecting it copies the same line.
    expect(pre.match(/<span class="[^"]*seg[^"]*">/g)).toHaveLength(5);
    expect(pre.replace(/<[^>]+>/g, "").replaceAll("&quot;", '"')).toBe(text);
    // A URL may break after each slash (<wbr>, no character), so it breaks at github.com/ rather
    // than inside a name.
    expect(pre).toContain("git+https:/<wbr/>/<wbr/>github.com/<wbr/>duongnq2798/<wbr/>ledgerline");
    // The Copy button gets the exact single-line command.
    const el = CommandBlock({ caption: "c", text, copyLabel: "the command" });
    const copy = (function find(n: unknown): Record<string, unknown> | null {
      if (!n || typeof n !== "object") return null;
      const node = n as { props?: Record<string, unknown> };
      if (node.props && typeof node.props.text === "string" && "label" in node.props) return node.props;
      for (const v of Object.values(node.props ?? {})) {
        const kids = Array.isArray(v) ? v : [v];
        for (const k of kids) {
          const f = find(k);
          if (f) return f;
        }
      }
      return null;
    })(el);
    expect(copy?.text).toBe(text);
    // Multi-line text and output are left as they are: no groups.
    expect(html(h(CommandBlock, { caption: "c", text: "a\nb --c", copyLabel: "x" }))).not.toMatch(/class="[^"]*seg/);
    expect(html(h(CommandBlock, { caption: "c", text: "a --b", copyLabel: "x", kind: "output" }))).not.toMatch(/class="[^"]*seg/);
  });

  it("CommandBlock labels a transcript OUTPUT, and only there the button says Copy the output", () => {
    const out = html(h(CommandBlock, { caption: "c", text: "MATCH", copyLabel: "the output of round 9", kind: "output" }));
    expect(out).toContain(">OUTPUT</span>");
    expect(out).not.toContain(">SHELL</span>");
    expect(out).toContain('aria-label="Copy the output of round 9"');
    expect(out).toContain(">Copy the output</button>");
    const cmd = html(h(CommandBlock, { caption: "c", text: "ls", copyLabel: "the command" }));
    expect(cmd).toContain(">Copy</button>");
    expect(cmd).not.toContain("Copy the output");
  });
});

describe("the repository links (F5: the repository is public, so they never depend on an env variable)", () => {
  it("header and footer link GitHub, the README and the licence with no LEDGERLINE_REPO_PUBLIC set", async () => {
    const { vi } = await import("vitest");
    vi.stubEnv("LEDGERLINE_REPO_PUBLIC", "");
    const { SiteHeader } = await import("@/components/SiteHeader");
    const { SiteFooter } = await import("@/components/SiteFooter");
    const { REPO_URL } = await import("@/lib/config");
    const head = renderToStaticMarkup(h(SiteHeader, { current: "home" }));
    const foot = renderToStaticMarkup(h(SiteFooter));
    vi.unstubAllEnvs();
    expect(head).toContain(`href="${REPO_URL}" aria-label="GitHub repository"`);
    expect(foot).toContain(`<a href="${REPO_URL}">GitHub</a>`);
    expect(foot).toContain(`<a href="${REPO_URL}#readme">README</a>`);
    expect(foot).toContain(`<a href="${REPO_URL}/blob/main/LICENSE">MIT License</a>`);
  });

  it("config no longer exports repoPublic", async () => {
    const config = await import("@/lib/config");
    expect("repoPublic" in config).toBe(false);
  });
});

describe("the site's title (F16: the same line as the home H1)", () => {
  it("is \"check the validator's math\" in the page title, the Open Graph image and its alt text", async () => {
    const { readFileSync } = await import("node:fs");
    const layout = readFileSync("app/layout.tsx", "utf8");
    const og = readFileSync("app/opengraph-image.tsx", "utf8");
    const home = readFileSync("app/page.tsx", "utf8");
    expect(layout).toContain(`default: "Ledgerline: check the validator's math"`);
    expect(og).toContain(`alt = "Ledgerline: check the validator's math.`);
    expect(og).toContain("Check the validator&apos;s math.");
    expect(home).toContain("Check the validator&apos;s math.</h1>");
  });
});

describe("the header at phone widths (F6: the wordmark is never hidden, so the mark never reads as a menu button)", () => {
  it("has no rule that hides the wordmark", async () => {
    const { readFileSync } = await import("node:fs");
    const css = readFileSync("components/SiteHeader.module.css", "utf8");
    const rules = [...css.matchAll(/\.wordmark\s*\{([^}]*)\}/g)].map((m) => m[1]!);
    for (const r of rules) expect(r).not.toMatch(/clip-path|display:\s*none|visibility:\s*hidden|width:\s*1px/);
  });
});

describe("chipParts (the chip never leaves its verdict alone on a line)", () => {
  it("keeps the round and the verdict in one part", async () => {
    const { chipParts } = await import("@/components/StatusChip");
    expect(chipParts(statusText(150, "MATCH"))).toEqual(["Live on testnet", "netuid 697", "latest round 150 · MATCH"]);
    expect(chipParts("a")).toEqual(["a"]);
  });
});

describe("commandSegments (F14: a long command wraps at its flags)", () => {
  it("groups each flag with its value, and the program words, without changing a byte", () => {
    expect(commandSegments(verifyCommand(135))).toEqual([
      "uvx",
      "--python 3.12",
      '--from "ledgerline[chain] @ git+https://github.com/duongnq2798/ledgerline"',
      "ledgerline verify",
      "--round 135",
    ]);
    expect(commandSegments(`${verifyCommand(135)} --chain`)?.slice(-2)).toEqual(["--round 135", "--chain"]);
    expect(commandSegments(commandFor(8))).toEqual([
      "ledgerline recompute", "--chain", "--network test", "--netuid 697", "--public public", "--round 8",
    ]);
    for (const t of [verifyCommand(135), verifyCommand(null), commandFor(8)]) expect(commandSegments(t)!.join(" ")).toBe(t);
  });
  it("is null for text it cannot split losslessly: several lines, doubled spaces, an open quote", () => {
    expect(commandSegments("a\nb")).toBeNull();
    expect(commandSegments("a  --b")).toBeNull();
    expect(commandSegments('a --b "c')).toBeNull();
    expect(commandSegments("")).toBeNull();
  });
});

describe("the menu and the footer", () => {
  it("name each page once and send every miner link to the guide", async () => {
    const { SiteHeader } = await import("@/components/SiteHeader");
    const { SiteFooter } = await import("@/components/SiteFooter");
    const { MINING_URL } = await import("@/lib/config");
    const head = renderToStaticMarkup(h(SiteHeader, { current: "home" }));
    const foot = renderToStaticMarkup(h(SiteFooter));
    for (const out of [head, foot]) {
      expect(out).toMatch(/href="\/be-the-miner"[^>]*>Score an answer</);
      expect(out).toMatch(new RegExp(`href="${MINING_URL}"[^>]*>Run a miner<`));
      expect(out).not.toMatch(/Be the miner|Miner guide/);
    }
    const hrefs = [...foot.matchAll(/<li><a[^>]*href="([^"]+)"/g)].map((m) => m[1]!);
    expect(hrefs.length).toBeGreaterThan(12);
    expect(new Set(hrefs).size).toBe(hrefs.length);
  });

  it("every docs link in the footer is a page that exists", async () => {
    const { SiteFooter } = await import("@/components/SiteFooter");
    const { DOCS } = await import("@/lib/docs");
    const slugs = [...renderToStaticMarkup(h(SiteFooter)).matchAll(/href="\/docs\/([^"#]+)"/g)].map((m) => m[1]!);
    expect(slugs.length).toBeGreaterThan(4);
    for (const slug of slugs) expect(DOCS.map((d) => d.slug)).toContain(slug);
  });

  it("the header stays in reach, except where the page holds its own bars; the menu needs no script", async () => {
    const { SiteHeader } = await import("@/components/SiteHeader");
    expect(renderToStaticMarkup(h(SiteHeader, { current: "docs" }))).toContain("data-stay");
    const miner = renderToStaticMarkup(h(SiteHeader, { current: "miner" }));
    expect(miner).not.toContain("data-stay");
    expect(miner).toContain("<details");
  });
});
