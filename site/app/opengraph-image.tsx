import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { ImageResponse } from "next/og";

// Built once at build time. It carries no live figure, so it can never show a stale or invented
// number. Fonts are the OFL woff files in assets/fonts (next/og reads ttf, otf and woff, not woff2).
// The working paper (design/v2/c): manila ground, quad ruling, ink type, the tangerine MATCH stamp.
export const alt = "Ledgerline: check the validator's math. A Bittensor subnet on testnet, netuid 697.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const font = (file: string) => readFile(join(process.cwd(), "assets/fonts", file));

const PAPER = "#F5F1EA";
const GRID = "#E2DDD4";
const INK = "#14110F";
const MUTED = "#58514C";
const ACCENT = "#FC6B33";

export default async function Image() {
  const [display, text, mono] = await Promise.all([
    font("red-hat-display-latin-600-normal.woff"),
    font("red-hat-text-latin-500-normal.woff"),
    font("red-hat-mono-latin-500-normal.woff"),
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
          padding: "64px 80px",
          background: PAPER,
          backgroundImage: `linear-gradient(${GRID} 1px, transparent 1px), linear-gradient(90deg, ${GRID} 1px, transparent 1px)`,
          backgroundSize: "16px 16px",
          color: INK,
          fontFamily: "Red Hat Text",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 18, fontFamily: "Red Hat Display", fontSize: 40 }}>
          <svg width="44" height="44" viewBox="0 0 16 16">
            <rect x="2" y="2" width="12" height="2" fill={INK} />
            <rect x="2" y="7" width="8" height="2" fill={ACCENT} />
            <rect x="2" y="12" width="12" height="2" fill={INK} />
          </svg>
          Ledgerline
        </div>
        <div style={{ display: "flex", maxWidth: 980, fontFamily: "Red Hat Display", fontSize: 112, lineHeight: 1, letterSpacing: -4 }}>
          Check the validator&apos;s math.
        </div>
        <div style={{ display: "flex", alignItems: "flex-end", justifyContent: "space-between" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 10, fontFamily: "Red Hat Mono", fontSize: 26 }}>
            <span>Bittensor testnet · netuid 697</span>
            <span style={{ color: MUTED }}>Invoices and receipts to JSON.</span>
            <span style={{ color: MUTED }}>Every score can be recomputed.</span>
          </div>
          <div
            style={{
              display: "flex",
              flexShrink: 0,
              padding: "14px 30px",
              borderRadius: 8,
              background: ACCENT,
              border: `3px solid ${INK}`,
              fontFamily: "Red Hat Display",
              fontSize: 44,
              transform: "rotate(-2deg)",
            }}
          >
            MATCH
          </div>
        </div>
      </div>
    ),
    {
      ...size,
      fonts: [
        { name: "Red Hat Display", data: display, style: "normal", weight: 600 },
        { name: "Red Hat Text", data: text, style: "normal", weight: 500 },
        { name: "Red Hat Mono", data: mono, style: "normal", weight: 500 },
      ],
    },
  );
}
