// WCAG 2.2 contrast of every text/background pair the site's CSS uses, in both themes (spec §3.6,
// §4: "a token that fails its use is changed, not excused"). Reads the tokens from
// app/globals.css; translucent tokens are blended over the background they sit on.
// Exit 1 on any failure.
import { readFileSync } from "node:fs";

const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");

function tokens(block) {
  const out = {};
  for (const m of block.matchAll(/--([a-z0-9-]+):\s*([^;]+);/g)) out[m[1]] = m[2].trim();
  return out;
}

const dark = tokens(css.slice(css.indexOf(":root {"), css.indexOf("}")));
const lightStart = css.indexOf("@media (prefers-color-scheme: light)");
const light = { ...dark, ...tokens(css.slice(lightStart, css.indexOf("}", lightStart))) };

function rgba(value) {
  const hex = value.match(/^#([0-9a-f]{6})$/i);
  if (hex) return [0, 2, 4].map((k) => parseInt(hex[1].slice(k, k + 2), 16)).concat(1);
  const fn = value.match(/^rgba\((\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\)$/);
  if (fn) return fn.slice(1).map(Number);
  throw new Error(`unsupported colour ${value}`);
}

function over([r, g, b, a], [R, G, B]) {
  return [r * a + R * (1 - a), g * a + G * (1 - a), b * a + B * (1 - a)];
}

function luminance(rgb) {
  const [r, g, b] = rgb.map((c) => {
    const s = c / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function ratio(fg, bg) {
  const [a, b] = [luminance(fg), luminance(bg)].sort((x, y) => y - x);
  return (a + 0.05) / (b + 0.05);
}

// [foreground, background, minimum, use]
const TEXT = 4.5; // body and small text
const UI = 3; // borders of controls, the focus ring (WCAG 1.4.11)
const pairs = [];
for (const bg of ["ink", "ink-raised"]) {
  for (const fg of ["paper", "paper-2", "paper-3", "verified", "mismatch", "pending"]) {
    pairs.push([fg, bg, TEXT, "text"]);
  }
  pairs.push(["rule-strong", bg, UI, "control border"]);
  pairs.push(["paper", bg, UI, "focus ring"]);
}
pairs.push(["ink", "paper", TEXT, "primary button and selected tab label"]);

let failed = 0;
for (const [name, theme] of [["dark", dark], ["light", light]]) {
  for (const [fg, bg, min, use] of pairs) {
    const base = rgba(theme[bg]);
    const r = ratio(over(rgba(theme[fg]), base), base);
    const ok = r >= min;
    if (!ok) failed += 1;
    console.log(`${ok ? "ok  " : "FAIL"} ${name.padEnd(5)} --${fg} on --${bg}: ${r.toFixed(2)} (>= ${min}, ${use})`);
  }
}

// The tokens every new part uses, in the pairs the pages draw them in.
const site = {};
for (const m of css.matchAll(/--(color-[a-z0-9-]+):\s*(#[0-9a-f]{6});/gi)) site[m[1]] ??= m[2];
const used = [
  ...["ink", "ink-2", "muted", "skip", "accent-text", "green", "error"].flatMap((fg) => ["paper", "paper-2"].map((bg) => [fg, bg])),
  ["ink", "paper-3"],
  ["ink", "accent-soft"],
  ["accent-ink", "accent"],
  ["paper-2", "error"],
  ["on-ink", "ink"],
  ["on-ink-muted", "ink"],
  ...["desk", "desk-lit", "desk-deep"].map((bg) => ["on-ink", bg]),
];
for (const [fg, bg] of used) {
  const r = ratio(rgba(site[`color-${fg}`]), rgba(site[`color-${bg}`]));
  const ok = r >= TEXT;
  if (!ok) failed += 1;
  console.log(`${ok ? "ok  " : "FAIL"} site  --color-${fg} on --color-${bg}: ${r.toFixed(2)} (>= ${TEXT}, text)`);
}
if (failed) {
  console.error(`${failed} pair(s) below their minimum`);
  process.exit(1);
}
