// Gzipped size of the JavaScript a first visit to a route downloads (spec §3.5). Reads the
// prerendered HTML from .next/server/app, so run it after `next build`. noModule scripts are
// legacy polyfills that modern browsers skip, so they are listed but not counted.
// Usage: node scripts/js-budget.mjs [page=index] [budgetKB=90]   (page: index, leaderboard, ...)
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

const page = process.argv[2] ?? "index";
const budget = Number(process.argv[3] ?? 90) * 1024;
const html = readFileSync(join(".next", "server", "app", `${page}.html`), "utf8");
const tags = new Map();
for (const m of html.matchAll(/<script([^>]*)\ssrc="([^"]+)"([^>]*)>/g)) {
  tags.set(m[2], /nomodule/i.test(m[1] + m[3]));
}
let counted = 0;
for (const [src, legacy] of tags) {
  const file = join(".next", decodeURIComponent(src.replace(/^\/_next\//, "")));
  const gz = gzipSync(readFileSync(file), { level: 9 }).length;
  if (!legacy) counted += gz;
  console.log(`${(gz / 1024).toFixed(1).padStart(7)} KB  ${src}${legacy ? "  (noModule, not counted)" : ""}`);
}
const inline = [...html.matchAll(/<script(?![^>]*\ssrc=)[^>]*>([\s\S]*?)<\/script>/g)].map((m) => m[1]).join("");
const inlineGz = gzipSync(Buffer.from(inline), { level: 9 }).length;
console.log(`external JS ${(counted / 1024).toFixed(1)} KB gzip (budget ${budget / 1024} KB)`);
console.log(`inline scripts ${(inlineGz / 1024).toFixed(1)} KB gzip (RSC payload and bootstrap, not counted)`);
if (counted > budget) {
  console.error("FAIL: over budget");
  process.exit(1);
}
console.log("OK");
