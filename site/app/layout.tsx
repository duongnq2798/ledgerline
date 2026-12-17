import type { Metadata, Viewport } from "next";
import { Red_Hat_Display, Red_Hat_Mono, Red_Hat_Text } from "next/font/google";
import { siteOrigin } from "@/lib/config";
import "./globals.css";

// Self-hosted at build time by next/font: no request reaches Google from a visitor's browser.
// The working paper's one family (design/v2/c): Display for heads, Text for reading, Mono for what
// is copied or measured.
const display = Red_Hat_Display({ weight: "600", subsets: ["latin"], display: "swap", variable: "--font-display" });
const ui = Red_Hat_Text({ weight: ["400", "500"], subsets: ["latin"], display: "swap", variable: "--font-ui" });
const mono = Red_Hat_Mono({ weight: ["400", "500"], subsets: ["latin"], display: "swap", variable: "--font-mono" });

export const metadata: Metadata = {
  metadataBase: siteOrigin(),
  title: { default: "Ledgerline: check the validator's math", template: "%s | Ledgerline" },
  description:
    "A Bittensor subnet (testnet, netuid 697) where miners turn photos of invoices and receipts into JSON. Every score can be recomputed from the published logs.",
};

export const viewport: Viewport = {
  themeColor: "#14110F",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the inline script adds "js" to <html> before the first paint, so
    // the run card can hide its lines until they land without hiding them from no-JS readers.
    <html lang="en" className={`${display.variable} ${ui.variable} ${mono.variable}`} suppressHydrationWarning>
      <body>
        <script dangerouslySetInnerHTML={{ __html: "document.documentElement.classList.add('js')" }} />
        {children}
      </body>
    </html>
  );
}
