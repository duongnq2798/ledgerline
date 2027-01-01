/** The inner pages' closed and missing states: what they offer when uploads are off, and the 404's title. */
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

afterEach(() => {
  vi.doUnmock("@/lib/vps");
  vi.doUnmock("@/lib/config");
  vi.resetModules();
});

async function tryPage(gateway: object, uploads: boolean) {
  vi.resetModules();
  vi.doMock("@/lib/vps", () => ({ getGateway: async () => gateway }));
  vi.doMock("@/lib/config", async (real) => ({ ...(await real<object>()), uploadsOpen: () => uploads }));
  const { default: TryPage } = await import("@/app/try/page");
  return renderToStaticMarkup(await TryPage());
}

describe("/try", () => {
  it("invites a visitor's own document only when one can be read here", async () => {
    const open = { state: "open", url: "http://gw.test", fetchedAt: "2026-12-13T10:00:00Z", health: { budgetLeftToday: 5 } };
    expect(await tryPage(open, true)).toContain("Pick a sample or send your own.");
    expect(await tryPage(open, false)).not.toContain("send your own");
    expect(await tryPage({ state: "not-open" }, true)).toContain("Pick a sample and see what a miner read");
  });
});

describe("the 404 page", () => {
  it("has its own title, not the home page's", async () => {
    const { metadata } = await import("@/app/not-found");
    expect(metadata.title).toBe("Not found");
  });
});
