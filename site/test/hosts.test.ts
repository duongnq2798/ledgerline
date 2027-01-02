import { readdirSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { APP, hostRedirects, hostRewrites, MAIN_SECTIONS, MINERS, pagePath } from "@/lib/hosts";

describe("the two hosts", () => {
  it("sends every section of the main site home, and only those", () => {
    // api and data answer on both hosts; a folder in brackets is not part of an address.
    const pages = readdirSync("app", { withFileTypes: true })
      .filter((x) => x.isDirectory() && !x.name.startsWith("(") && !["api", "data"].includes(x.name))
      .map((x) => x.name);
    expect([...MAIN_SECTIONS].sort()).toEqual([...pages, "sitemap.xml"].sort());
    const dash = readdirSync("app/(dash)", { withFileTypes: true }).filter((x) => x.isDirectory());
    expect(dash.map((x) => `/${x.name}`).sort()).toEqual([APP, MINERS].sort());
  });

  it("never loops: no redirect leads to an address that redirects on its own host", () => {
    for (const r of hostRedirects()) {
      const host = r.has[0]!.value;
      const to = new URL(r.destination.replace(":path*", ""), `https://${host}`);
      const again = hostRedirects().find((x) => x.has[0]!.value === to.host && x.source.replace("/:path*", "") === to.pathname.replace(/(.)\/$/, "$1"));
      expect(again, `${host}${r.source}`).toBeUndefined();
      expect(r.permanent).toBe(false);
    }
    expect(hostRewrites()).toEqual([{ source: "/", has: [{ type: "host", value: "app.ledgerlinesubnet.com" }], destination: APP }]);
  });

  it("knows the overview by both of its addresses", () => {
    expect([pagePath("/"), pagePath("/app"), pagePath("/miners/16")]).toEqual(["/app", "/app", "/miners/16"]);
  });
});
