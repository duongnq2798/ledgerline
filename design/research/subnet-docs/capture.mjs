// Research capture: for each subnet, the home page and the docs entry page.
// Saves viewport + full-page JPEGs and a JSON of what the page offers (nav, sidebar, signals).
import { chromium } from "file:///C:/Users/eric/node_modules/playwright/index.mjs";
import fs from "node:fs";
const sites = JSON.parse(fs.readFileSync("sites.json", "utf8"));
const only = process.argv.slice(2);
const b = await chromium.launch();
const ctx = await b.newContext({ viewport: { width: 1440, height: 900 }, userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36" });
const out = {};
async function grab(url, file) {
  const p = await ctx.newPage();
  const r = { url, ok: false };
  try {
    const resp = await p.goto(url, { waitUntil: "domcontentloaded", timeout: 45000 });
    await p.waitForLoadState("networkidle", { timeout: 15000 }).catch(() => {});
    await p.waitForTimeout(2500);
    r.status = resp?.status(); r.final = p.url(); r.ok = true;
    // dismiss cookie banners politely: decline/close only
    for (const t of ["Reject", "Decline", "Reject all", "Only necessary", "Necessary only"]) { const btn = p.getByRole("button", { name: t, exact: false }).first(); if (await btn.isVisible().catch(() => false)) { await btn.click().catch(() => {}); break; } }
    await p.screenshot({ path: `shots/${file}-top.jpg`, type: "jpeg", quality: 72 });
    const h = await p.evaluate(() => document.documentElement.scrollHeight);
    await p.setViewportSize({ width: 1440, height: Math.min(h, 9000) }).catch(() => {});
    await p.waitForTimeout(800);
    await p.screenshot({ path: `shots/${file}-full.jpg`, type: "jpeg", quality: 60, fullPage: false });
    await p.setViewportSize({ width: 1440, height: 900 });
    Object.assign(r, await p.evaluate(() => {
      const txt = (e) => (e.innerText || e.textContent || "").trim().replace(/\s+/g, " ");
      const links = (sel) => [...document.querySelectorAll(sel)].map((a) => ({ t: txt(a).slice(0, 80), h: a.href })).filter((x) => x.t);
      const gen = document.querySelector('meta[name="generator"]')?.content || "";
      const html = document.documentElement.outerHTML;
      const fw = gen || (html.includes("docusaurus") ? "Docusaurus" : html.includes("gitbook") ? "GitBook" : html.includes("mintlify") ? "Mintlify" : html.includes("nextra") ? "Nextra" : html.includes("vitepress") ? "VitePress" : html.includes("mkdocs") ? "MkDocs" : html.includes("readme.io") || html.includes("readme.com") ? "ReadMe" : html.includes("_next") ? "Next.js" : html.includes("framer") ? "Framer" : html.includes("webflow") ? "Webflow" : "");
      return {
        title: document.title,
        description: document.querySelector('meta[name="description"]')?.content || "",
        framework: fw,
        h1: [...document.querySelectorAll("h1")].map(txt).slice(0, 3),
        headings: [...document.querySelectorAll("h2")].map(txt).filter(Boolean).slice(0, 30),
        header: links("header a, [role=banner] a").slice(0, 40),
        sidebar: links("aside a, nav[class*=side] a, [class*=sidebar] a, [class*=Sidebar] a, nav[aria-label*=ocs] a, .menu a").slice(0, 200),
        footer: links("footer a").slice(0, 60),
        signals: {
          search: !!document.querySelector('input[type=search], [class*=search i], [aria-label*=search i], button[class*=DocSearch]'),
          editOnGithub: /edit (this page|on github)/i.test(document.body.innerText),
          lastUpdated: /last updated/i.test(document.body.innerText),
          apiRef: /api reference|api ref|openapi|endpoints?/i.test(document.body.innerText),
          changelog: /changelog|release notes/i.test(document.body.innerText),
          discord: /discord/i.test(html),
          github: /github\.com/i.test(html),
          darkToggle: /dark mode|toggle theme|color mode|theme/i.test(html),
        },
        words: document.body.innerText.split(/\s+/).length,
      };
    }));
  } catch (e) { r.error = String(e).slice(0, 200); }
  await p.close();
  return r;
}
async function extra(base) {
  const res = {};
  for (const path of ["/llms.txt", "/sitemap.xml", "/robots.txt"]) {
    try { const u = new URL(path, base).href; const r = await fetch(u, { redirect: "follow" }); const t = r.ok ? await r.text() : ""; res[path] = r.ok && !/<html/i.test(t.slice(0, 300)) ? { ok: true, bytes: t.length, urls: (t.match(/<loc>/g) || []).length } : { ok: false, status: r.status }; } catch (e) { res[path] = { ok: false }; }
  }
  return res;
}
for (const s of sites) {
  if (only.length && !only.includes(s.slug)) continue;
  const rec = { ...s };
  rec.homePage = await grab(s.home, `${s.slug}-home`);
  if (s.docs) { rec.docsPage = await grab(s.docs, `${s.slug}-docs`); rec.docsFiles = await extra(s.docs); }
  out[s.slug] = rec;
  fs.writeFileSync(`data/${s.slug}.json`, JSON.stringify(rec, null, 1));
  console.log(s.slug, rec.homePage.status ?? rec.homePage.error, rec.docsPage?.status ?? rec.docsPage?.error ?? "-", rec.docsPage?.framework ?? "", "sidebar", rec.docsPage?.sidebar?.length ?? 0);
}
await b.close();
