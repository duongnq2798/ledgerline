/** Deployment settings (spec §8). Server-only: read on each render, never sent to the browser. */

export const NETWORK = "test";
export const NETUID = 697;
export const REPO_URL = "https://github.com/duongnq2798/ledgerline";
/** The miner guide: the site's main call to action (design/BRIEF.md, "Run a miner"), on the site's
 * own docs since 2026-12-17 (the GitHub copy, docs/mining.md, points here). */
export const MINING_URL = "/docs/mining";
/** The one command that sets a miner up: site/public/miner.sh, which hands over to `ledgerline
 * start`. Written out in full, because the reader runs it on another machine. */
export const MINER_COMMAND = "curl -fsSL https://ledgerlinesubnet.com/miner.sh | bash";
export const VPS_DEFAULT = "http://77.216.230.5:8100";
/** The demo video (2:04, made 2026-12-26), served by this site from public/video (a web encode, with
 * its captions as a separate track). Empty: the home page shows no video button. */
export const VIDEO_FILE: string = "/video/ledgerline-demo-v3.mp4";
export const VIDEO_POSTER = "/video/ledgerline-demo-v3-poster.jpg";
export const VIDEO_CAPTIONS = "/video/ledgerline-demo-v3.en.vtt";
export const VIDEO_LENGTH = "2:04";
export const VIDEO_MADE = "2026-12-26";
/** The same video on YouTube, offered as a second place to watch it. Empty: the site links the file
 * instead. */
export const VIDEO_URL: string = "https://youtu.be/52I2P5Yg2vo";
/** The longer video with the pitch (4:42, recorded 2026-12-17), on YouTube only. */
export const PITCH_VIDEO_URL = "https://youtu.be/90gdTK1DvFQ";
export const PITCH_VIDEO_LENGTH = "4:42";
/** Where "Demo video" links point: YouTube once the cut is there, else the file itself. */
export const VIDEO_LINK = VIDEO_URL !== "" ? VIDEO_URL : VIDEO_FILE;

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

/** The site's own gateway key (`ledgerline gateway-key new --site`). A secret: only the upload
 * route reads it. Empty: /try offers no upload of its own and links the gateway's page. */
export function siteKey(): string {
  return (process.env.LEDGERLINE_SITE_KEY ?? "").trim();
}

/** Keys the hash that names a visitor to the gateway. A secret of its own, never sent anywhere: the
 * site key crosses plain HTTP, and whoever has the hash's key can find the address by trying all. */
export function visitorSecret(): string {
  return (process.env.LEDGERLINE_VISITOR_SECRET ?? "").trim();
}

/** Whether this site takes uploads itself: both secrets are set. */
export const uploadsOpen = () => siteKey() !== "" && visitorSecret() !== "";

/** Absolute base for the Open Graph image URL: the production domain on Vercel (the variable
 * Vercel sets), localhost elsewhere. */
export function siteOrigin(): URL {
  const host = process.env.VERCEL_PROJECT_PRODUCTION_URL;
  return new URL(host ? `https://${host}` : `http://localhost:${process.env.PORT ?? 3000}`);
}

/** The main site's home page, as the dashboard links it: its own address in production, because "/" is
 * the dashboard itself on the app host. */
export function homeUrl(): string {
  return process.env.VERCEL_PROJECT_PRODUCTION_URL ? siteOrigin().origin : "/";
}

/** The site's own copy of the published round files (app/data/rounds): what /verify tells a
 * judge to download from. The VPS URL stays the source of truth. */
export function dataUrl(): string {
  return `${siteOrigin().origin}/data`;
}
