/** Deployment settings (spec §8). Server-only: read on each render, never sent to the browser. */

export const NETWORK = "test";
export const NETUID = 697;
export const REPO_URL = "https://github.com/duongnq2798/ledgerline";
/** The miner guide: the site's main call to action (design/BRIEF.md, "Run a miner"). */
export const MINING_URL = `${REPO_URL}/blob/main/docs/mining.md`;
export const VPS_DEFAULT = "http://77.216.230.5:8100";
/** The demo and pitch video (4:53, recorded 2026-12-13), served by this site from public/video
 * (a web encode of the captioned cut). Empty: the home page shows no video button. */
export const VIDEO_FILE: string = "/video/ledgerline-demo.mp4";
export const VIDEO_POSTER = "/video/ledgerline-demo-poster.jpg";
export const VIDEO_LENGTH = "4:53";
/** The same video on YouTube, offered as a second place to watch it. */
export const VIDEO_URL = "https://youtu.be/Be1WdSiw2XY";

function base(value: string | undefined, fallback: string): string {
  const v = (value ?? fallback).trim().replace(/\/+$/, "");
  if (v === "") return "";
  const u = new URL(v); // a malformed value fails loudly at the first render
  if (u.protocol !== "http:" && u.protocol !== "https:") throw new Error("not an http(s) URL");
  return v;
}

/** The public log server (port 8100): leaderboard.json, rounds/index.json, rounds/*. */
export function vpsUrl(): string {
  return base(process.env.LEDGERLINE_VPS_URL, VPS_DEFAULT);
}

/** The gateway (port 8101). Empty until it is public (Plan 4 Gate 4): "not open yet", no fetch. */
export function gatewayUrl(): string {
  return base(process.env.LEDGERLINE_GATEWAY_URL, "");
}

/** Absolute base for the Open Graph image URL: the production domain on Vercel (the variable
 * Vercel sets), localhost elsewhere. */
export function siteOrigin(): URL {
  const host = process.env.VERCEL_PROJECT_PRODUCTION_URL;
  return new URL(host ? `https://${host}` : `http://localhost:${process.env.PORT ?? 3000}`);
}

/** The site's own copy of the published round files (app/data/rounds): what /verify tells a
 * judge to download from. The VPS URL stays the source of truth. */
export function dataUrl(): string {
  return `${siteOrigin().origin}/data`;
}
