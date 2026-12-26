import { existsSync, readFileSync, statSync } from "node:fs";
import { describe, expect, it } from "vitest";
import nextConfig from "../next.config";
import { VIDEO_CAPTIONS, VIDEO_FILE, VIDEO_LENGTH, VIDEO_LINK, VIDEO_POSTER, VIDEO_URL } from "@/lib/config";

describe("demo video", () => {
  it("is served by the site itself: the file, its poster and its captions are in public/", () => {
    for (const path of [VIDEO_FILE, VIDEO_POSTER, VIDEO_CAPTIONS]) {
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

  it("has captions that run in order and end within the video", () => {
    const vtt = readFileSync(`public${VIDEO_CAPTIONS}`, "utf8");
    expect(vtt.startsWith("WEBVTT\n\n")).toBe(true);
    const at = (t: string) => t.split(":").reduce((sum, part) => sum * 60 + Number(part), 0);
    const cues = [...vtt.matchAll(/^([\d:.]+) --> ([\d:.]+)$/gm)].map((m) => [at(m[1]!), at(m[2]!)] as const);
    expect(cues.length).toBeGreaterThan(20);
    cues.forEach(([from, to], i) => {
      expect(to).toBeGreaterThan(from);
      if (i > 0) expect(from).toBeGreaterThanOrEqual(cues[i - 1]![1]);
    });
    expect(cues.at(-1)![1]).toBeLessThanOrEqual(at(VIDEO_LENGTH));
  });

  it("is the video the README links, with the same length", () => {
    expect(readFileSync("../README.md", "utf8")).toContain(`<a href="${VIDEO_URL}">Demo video (${VIDEO_LENGTH})</a>`);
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
