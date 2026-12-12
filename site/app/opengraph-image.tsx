import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { ImageResponse } from "next/og";

// Built once at build time. It carries no live figure, so it can never show a stale or invented
// number. Fonts are the OFL woff files in assets/fonts (next/og reads ttf, otf and woff, not woff2).
export const alt = "Ledgerline: every extraction has a receipt. A Bittensor subnet on testnet, netuid 697.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const font = (file: string) => readFile(join(process.cwd(), "assets/fonts", file));

const INK = "#0E100F";
const PAPER = "#ECE8DF";
const PAPER_2 = "rgba(236, 232, 223, 0.68)";
const RULE = "rgba(236, 232, 223, 0.09)";
const VERIFIED = "#7FD6A8";

export default async function Image() {
  const [serif, sans, mono] = await Promise.all([
    font("instrument-serif-latin-400-normal.woff"),
    font("inter-latin-500-normal.woff"),
    font("jetbrains-mono-latin-500-normal.woff"),
  ]);
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "72px 80px",
          background: INK,
          backgroundImage: `repeating-linear-gradient(to bottom, transparent 0px, transparent 47px, ${RULE} 47px, ${RULE} 48px)`,
          color: PAPER,
          fontFamily: "Inter",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 20, fontSize: 36 }}>
          <svg width="48" height="48" viewBox="0 0 16 16">
            <rect x="2" y="2" width="12" height="2" fill={PAPER} />
            <rect x="2" y="7" width="8" height="2" fill={VERIFIED} />
            <rect x="2" y="12" width="12" height="2" fill={PAPER} />
          </svg>
          Ledgerline
        </div>
        <div style={{ display: "flex", maxWidth: 900, fontFamily: "Instrument Serif", fontSize: 112, lineHeight: 1.02, letterSpacing: -2 }}>
          Every extraction has a receipt.
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 10, fontFamily: "JetBrains Mono", fontSize: 26 }}>
          <span style={{ color: VERIFIED }}>Bittensor testnet · netuid 697</span>
          <span style={{ color: PAPER_2 }}>Invoices and receipts to JSON. Every score can be recomputed.</span>
        </div>
      </div>
    ),
    {
      ...size,
      fonts: [
        { name: "Instrument Serif", data: serif, style: "normal", weight: 400 },
        { name: "Inter", data: sans, style: "normal", weight: 500 },
        { name: "JetBrains Mono", data: mono, style: "normal", weight: 500 },
      ],
    },
  );
}
