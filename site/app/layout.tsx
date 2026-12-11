import type { Metadata, Viewport } from "next";
import { Instrument_Serif, Inter, JetBrains_Mono } from "next/font/google";
import { siteOrigin } from "@/lib/config";
import "./globals.css";

// Self-hosted at build time by next/font: no request reaches Google from a visitor's browser.
const display = Instrument_Serif({ weight: "400", subsets: ["latin"], display: "swap", variable: "--font-display" });
const ui = Inter({ weight: ["400", "500"], subsets: ["latin"], display: "swap", variable: "--font-ui" });
const mono = JetBrains_Mono({ weight: ["400", "500"], subsets: ["latin"], display: "swap", variable: "--font-mono" });

export const metadata: Metadata = {
  metadataBase: siteOrigin(),
  title: { default: "Ledgerline: every extraction has a receipt", template: "%s | Ledgerline" },
  description:
    "A Bittensor subnet (testnet, netuid 697) where miners turn photos of invoices and receipts into JSON. Every score can be recomputed from the published logs.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#0E100F" },
    { media: "(prefers-color-scheme: light)", color: "#F6F3EC" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${display.variable} ${ui.variable} ${mono.variable}`}>
      <body>{children}</body>
    </html>
  );
}
