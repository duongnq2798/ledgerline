import { isValidElement, type ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/vps", () => ({
  getRoundIndex: async () => ({
    ok: true, url: "u", fetchedAt: "2026-12-12T00:00:00Z",
    data: { entries: [{ round: 7 }, { round: 8 }] },
  }),
}));

function find(node: ReactNode, key: string): unknown {
  if (Array.isArray(node)) return node.map((n) => find(n, key)).find((v) => v !== undefined);
  if (!isValidElement(node)) return undefined;
  const props = node.props as Record<string, ReactNode>;
  if (typeof props[key] === "string") return props[key];
  return find(props.children, key);
}

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("/verify", () => {
  it("downloads from the site's /data copy, not the VPS", async () => {
    vi.stubEnv("VERCEL_PROJECT_PRODUCTION_URL", "ledgerline-subnet.vercel.app");
    vi.stubEnv("LEDGERLINE_VPS_URL", "http://77.216.230.5:8100");
    const { default: VerifyPage } = await import("@/app/verify/page");
    const text = find(await VerifyPage(), "text") as string;
    expect(text).toContain("U=https://ledgerline-subnet.vercel.app/data\n");
    expect(text).toContain('curl -fsS -o public/rounds/index.json "$U/rounds/index.json"');
    expect(text).not.toContain("77.216.230.5");
  });
});
