import { isValidElement, type ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/vps", () => ({
  getRoundIndex: async () => ({
    ok: true, url: "u", fetchedAt: "2026-12-12T00:00:00Z",
    data: { entries: [{ round: 7 }, { round: 8 }] },
  }),
}));

/** Every string `key` prop in the tree (the page is an element tree before it is rendered). */
function findAll(node: ReactNode, key: string): string[] {
  if (Array.isArray(node)) return node.flatMap((n) => findAll(n, key));
  if (!isValidElement(node)) return [];
  const props = node.props as Record<string, ReactNode>;
  const own = typeof props[key] === "string" ? [props[key] as string] : [];
  const nested = Object.values(props).flatMap((v) => (typeof v === "object" ? findAll(v, key) : []));
  return [...own, ...nested.filter((x, i) => nested.indexOf(x) === i && !own.includes(x))];
}

const SAMPLE = [
  "# command: ledgerline verify --round 9 --chain",
  "# captured: 2026-12-12T17:55:41Z (Linux, fresh directory)",
  "# round: 9",
  "downloaded round 9",
  "round 9 formula f",
  "  ok   a",
  "  ok   b",
  "  ok   c",
  "  ok   d",
  "  ok   e",
  "  ok   f",
  "  ok   g",
  "MATCH",
  "# exit: 0",
  "",
].join("\n");

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("/verify", () => {
  it("downloads from the site's /data copy, not the VPS", async () => {
    vi.stubEnv("VERCEL_PROJECT_PRODUCTION_URL", "ledgerline-subnet.vercel.app");
    vi.stubEnv("LEDGERLINE_VPS_URL", "http://77.216.230.5:8100");
    const { default: VerifyPage } = await import("@/app/verify/page");
    const text = findAll(await VerifyPage(), "text").find((t) => t.startsWith("U=")) as string;
    expect(text).toContain("U=https://ledgerline-subnet.vercel.app/data\n");
    expect(text).toContain('curl -fsS -o public/rounds/index.json "$U/rounds/index.json"');
    expect(text).not.toContain("77.216.230.5");
  });
});

describe("transcriptExcerpt", () => {
  it("parses the meta lines, keeps head and tail, counts what is elided, and ends in MATCH", async () => {
    const { transcriptExcerpt } = await import("@/lib/judge");
    const x = transcriptExcerpt(SAMPLE);
    expect(x.meta).toEqual([
      "command: ledgerline verify --round 9 --chain",
      "captured: 2026-12-12T17:55:41Z (Linux, fresh directory)",
      "round: 9",
      "exit: 0",
    ]);
    expect(x.lines).toEqual(["downloaded round 9", "round 9 formula f", "  ok   a", "  ok   b", "  ok   e", "  ok   f", "  ok   g", "MATCH"]);
    expect(x.elided).toBe(2);
    expect(x.lines.at(-1)).toBe("MATCH");
  });
  it("elides nothing when the text is short", async () => {
    const { transcriptExcerpt } = await import("@/lib/judge");
    const x = transcriptExcerpt("# round: 1\nok\nMATCH\n# exit: 0\n");
    expect(x.lines).toEqual(["ok", "MATCH"]);
    expect(x.elided).toBe(0);
  });
  it("reads the committed real transcript: round, time and a MATCH ending", async () => {
    const { transcriptView } = await import("@/lib/judge");
    const { transcriptSource } = await import("@/lib/transcript");
    expect(transcriptSource.endsWith("MATCH\n# exit: 0\n")).toBe(true);
    const v = transcriptView(transcriptSource);
    expect(v.round).toBe(135);
    expect(v.time).toBe("2026-12-12 19:44");
    expect(v.exit).toBe(0);
    expect(v.excerpt.lines.at(-1)).toBe("MATCH");
    expect(v.excerpt.elided).toBeGreaterThan(20);
  });
  it("refuses a transcript without a round or a final verdict", async () => {
    const { transcriptView } = await import("@/lib/judge");
    expect(() => transcriptView("ok\nMATCH\n")).toThrow(/round/);
    expect(() => transcriptView("# round: 1\n# captured: 2026-12-12T17:55:41Z (x)\nok\n# exit: 0\n")).toThrow(/MATCH/);
  });
});

describe("verify page order", () => {
  it("puts the command and its output directly under the lede, then Requirements, steps, stamps, late logs, manual download (F31, F4)", async () => {
    const { default: VerifyPage } = await import("@/app/verify/page");
    const html = renderToStaticMarkup(await VerifyPage());
    expect(html).not.toContain('id="output"');
    const ids = ["command", "requirements", "steps", "words", "late", "download"].map((id) => html.indexOf(`id="${id}"`));
    expect(ids.every((i) => i >= 0)).toBe(true);
    expect([...ids].sort((a, b) => a - b)).toEqual(ids);
  });
  it("shows both commands in tabs that work without script, and the real output", async () => {
    const { default: VerifyPage } = await import("@/app/verify/page");
    const { verifyCommand } = await import("@/lib/judge");
    const html = renderToStaticMarkup(await VerifyPage());
    expect(html).toContain(verifyCommand(8).replaceAll('"', "&quot;"));
    expect(html).toContain(`${verifyCommand(8)} --chain`.replaceAll('"', "&quot;"));
    expect(html).toContain('type="radio"');
    // F27: tab names say what each command is and where it runs.
    expect(html).toMatch(/<label[^>]*>Quick check \(any OS\)<\/label>/);
    expect(html).toMatch(/<label[^>]*>Full chain check \(Linux\/macOS\)<\/label>/);
    // F4: each tab panel holds its own command and the recorded run of that kind of command.
    const panels = html.split('data-tab="').slice(3);
    expect(panels).toHaveLength(2);
    const [quick, chain] = panels as [string, string];
    expect(quick.startsWith("plain")).toBe(true);
    expect(quick).toContain(verifyCommand(8).replaceAll('"', "&quot;") + "<");
    expect(quick).toContain("skip chain_validator: no chain read");
    expect(quick).not.toContain("--chain<");
    expect(quick).toContain("Recorded run of round 135, 2026-12-13 03:40 UTC, Linux; yours prints its own numbers");
    expect(chain.startsWith("chain")).toBe(true);
    expect(chain).toContain(`${verifyCommand(8)} --chain`.replaceAll('"', "&quot;"));
    expect(chain).toContain("ok   chain_validator: log: uid 0");
    expect(chain).toContain("Recorded run of round 135, 2026-12-12 19:44 UTC, Linux; yours prints its own numbers");
    expect(html).toMatch(/more check lines/);
    expect(html).toContain("https://docs.astral.sh/uv/getting-started/installation/");
    // --chain claims only what runs for a concrete round (I1): no weights, no log commitment.
    expect(html).toContain("the seed&#x27;s hash-chain commitment and the drand pulse the chain stores");
    expect(html).not.toMatch(/weights against the chain|validator&#x27;s\s+commitment/);
    // Requirements (R15), compact (F31): one line for uv, the OS notes behind a disclosure.
    expect(html).toMatch(/Needs <a href="https:\/\/docs\.astral\.sh\/uv\/getting-started\/installation\/">uv<\/a>; <code[^>]*>--python 3\.12<\/code> fetches Python 3\.12 if needed\./);
    const req = html.slice(html.indexOf('id="requirements"'), html.indexOf('id="output"'));
    expect(req).toMatch(/<details[^>]*><summary>Linux, macOS and Windows<\/summary>/);
    expect(req).toMatch(/On Windows<\/strong> the extra installs nothing/);
    expect(html).toContain("<details");
    expect(html).not.toContain("—");
    // F5: the repository is public; the code link never depends on an env variable.
    expect(html).toContain('The code is at <a href="https://github.com/duongnq2798/ledgerline">github.com/duongnq2798/ledgerline</a>.');
    expect(html).not.toContain("not public yet");
  });
});

describe("downloadRecipe", () => {
  it("is unchanged for the golden round", async () => {
    const { downloadRecipe, commandFor } = await import("@/lib/judge");
    const r = downloadRecipe(8, [7, 8, 9], "https://x/data");
    expect(r.split("\n").at(-1)).toBe(commandFor(8));
    expect(r).toContain("for n in 7 8 9; do");
  });
});
