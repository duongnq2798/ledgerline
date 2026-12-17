import { existsSync, statSync } from "node:fs";
import { describe, expect, it } from "vitest";
import nextConfig from "../next.config";
import { VIDEO_FILE, VIDEO_LINK, VIDEO_POSTER, VIDEO_URL } from "@/lib/config";

describe("demo video", () => {
  it("is served by the site itself: the file and its poster are in public/", () => {
    for (const path of [VIDEO_FILE, VIDEO_POSTER]) {
      expect(path.startsWith("/")).toBe(true);
      expect(existsSync(`public${path}`)).toBe(true);
    }
    // A web encode, small enough to stream from the CDN.
    expect(statSync(`public${VIDEO_FILE}`).size).toBeLessThan(25 * 1024 * 1024);
  });

  it("never links a YouTube cut that is not this video: with no URL, the links go to the file", () => {
    expect(VIDEO_LINK).toBe(VIDEO_URL !== "" ? VIDEO_URL : VIDEO_FILE);
    if (VIDEO_URL === "") expect(VIDEO_LINK).toBe(VIDEO_FILE);
  });

  it("needs no third-party frame or media source: the policy stays same-origin", async () => {
    const rules = await nextConfig.headers!();
    const csp = rules[0]!.headers.find((h) => h.key === "Content-Security-Policy")!.value;
    expect(csp).toContain("default-src 'self'");
    expect(csp).not.toContain("frame-src");
    expect(csp).not.toContain("media-src");
    expect(csp).toContain("frame-ancestors 'none'");
  });
});
