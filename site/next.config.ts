import type { NextConfig } from "next";
import { hostRedirects, hostRewrites } from "./lib/hosts";

// Spec §8. Scripts stay 'unsafe-inline', not nonce-based: a nonce makes every page render per
// request and defeats the 60 s cache. The site injects no user content and loads no third-party
// script, so the inline scripts are Next.js's own (the RSC payload pushes, self.__next_f, and
// the bootstrap). `next dev` also needs 'unsafe-eval' for React's debugging tools.
const dev = process.env.NODE_ENV !== "production";
const csp = [
  "default-src 'self'",
  "img-src 'self' data:",
  "style-src 'self' 'unsafe-inline'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "frame-ancestors 'none'",
  "base-uri 'none'",
  "form-action 'none'",
].join("; ");

const nextConfig: NextConfig = {
  poweredByHeader: false,
  redirects: async () => hostRedirects(),
  rewrites: async () => ({ beforeFiles: hostRewrites(), afterFiles: [], fallback: [] }),
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
      // The miner's set-up script: shown in a browser, so people can read it before they run it.
      { source: "/miner.sh", headers: [{ key: "Content-Type", value: "text/plain; charset=utf-8" }] },
    ];
  },
};

export default nextConfig;
