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
  "  ok   hash_chain",
  "  ok   chain_validator: uid 0",
  "  skip chain_log_hash: later",
  "  ok   drand_round",
  "  ok   seed",
  "  ok   signatures: verified",
  "  ok   rescore: 80 responses",
  "  ok   baseline",
  "  FAIL formula: x",
  "  ok   skills",
  "  ok   mechanism_params",
  "  ok   window: 49 earlier round(s)",
  "  ok   clusters",
  "  ok   payout",
  "  ok   state_hash",
  "  ok   weights_status: set",
  "  cluster ['a', 'b']",
  "  cluster ['c']",
  "  u16 {\"1\": 2}",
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
  it("parses the meta lines and keeps, verbatim, the lines that carry the proof (F13)", async () => {
    const { transcriptExcerpt } = await import("@/lib/judge");
    const x = transcriptExcerpt(SAMPLE);
    expect(x.meta).toEqual([
      "command: ledgerline verify --round 9 --chain",
      "captured: 2026-12-12T17:55:41Z (Linux, fresh directory)",
      "round: 9",
      "exit: 0",
    ]);
    // The header, hash_chain, the chain_* ok lines, any FAIL, the proof checks and the verdict.
    // A one-line gap is shown, not marked (mechanism_params between skills and window). The chain
    // skip, the other checks and the cluster/u16 dumps are counted, never shown.
    expect(x.rows).toEqual([
      "downloaded round 9",
      "round 9 formula f",
      "  ok   hash_chain",
      "  ok   chain_validator: uid 0",
      { gap: 3 },
      "  ok   signatures: verified",
      "  ok   rescore: 80 responses",
      "  ok   baseline",
      "  FAIL formula: x",
      "  ok   skills",
      "  ok   mechanism_params",
      "  ok   window: 49 earlier round(s)",
      "  ok   clusters",
      "  ok   payout",
      "  ok   state_hash",
      "  ok   weights_status: set",
      { gap: 3 },
      "MATCH",
    ]);
    expect(x.lines).toEqual(x.rows.filter((r) => typeof r === "string"));
    expect(x.elided).toBe(6);
    expect(x.lines.at(-1)).toBe("MATCH");
    // Only line selection: every shown line is a line of the run.
    const body = SAMPLE.split("\n");
    expect(x.lines.every((l) => body.includes(l))).toBe(true);
  });
  it("elides nothing when the text is short", async () => {
    const { transcriptExcerpt } = await import("@/lib/judge");
    const x = transcriptExcerpt("# round: 1\nok\nMATCH\n# exit: 0\n");
    expect(x.lines).toEqual(["ok", "MATCH"]);
    expect(x.rows).toEqual(["ok", "MATCH"]);
    expect(x.elided).toBe(0);
  });
  it("shows the proof lines of the committed runs, and the two tabs' excerpts differ (F13)", async () => {
    const { quickTranscript, transcript, transcriptText } = await import("@/lib/transcript");
    const quick = transcriptText(quickTranscript);
    const chain = transcriptText(transcript);
    for (const text of [quick, chain]) {
      for (const check of ["hash_chain", "signatures", "rescore", "skills", "clusters", "payout", "state_hash", "weights_status"])
        expect(text).toMatch(new RegExp(`^  ok   ${check}\\b`, "m"));
      expect(text).toContain("  ok   window: 49 earlier round(s) 86..134");
      expect(text).not.toContain("  cluster [");
      expect(text).not.toContain("  u16 {");
      expect(text).toMatch(/^…\d+ more lines…$/m);
      expect(text.split("\n").at(-1)).toBe("MATCH");
    }
    // The quick run's chain skips are elided; the chain run shows its chain_* ok lines.
    expect(quick).not.toContain("skip chain_");
    expect(quick).not.toContain("chain_validator");
    expect(chain).toContain("  ok   chain_validator: log: uid 0");
    expect(chain).toContain("  ok   chain_drand: drand round 34761108");
    expect(chain).not.toContain("skip chain_log_hash");
    expect(quick).not.toBe(chain);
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
    expect(v.excerpt.elided).toBe(17);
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
  it("shows both commands in tabs that work without script, each for the recorded round, beside its own run (F12)", async () => {
    const { default: VerifyPage } = await import("@/app/verify/page");
    const { verifyCommand } = await import("@/lib/judge");
    const html = renderToStaticMarkup(await VerifyPage());
    // The text with the tags taken out: a command shown as flag groups (F14) reads whole.
    const shown = (h: string) => h.replace(/<[^>]+>/g, "").replaceAll("&quot;", '"');
    // F12: the commands are for round 135, the round both recorded runs are of, so command and
    // output match exactly; the latest round (8 here) is named once, under the tabs.
    expect(html).toContain('type="radio"');
    // F27: tab names say what each command is and where it runs.
    expect(html).toMatch(/<label[^>]*>Quick check \(any OS\)<\/label>/);
    expect(html).toMatch(/<label[^>]*>Full chain check \(Linux\/macOS\)<\/label>/);
    const panels = html.split('data-tab="').slice(3);
    expect(panels).toHaveLength(2);
    const [quick, chain] = panels as [string, string];
    expect(quick.startsWith("plain")).toBe(true);
    expect(shown(quick)).toContain(verifyCommand(135));
    expect(quick).not.toContain("--chain");
    expect(shown(quick)).not.toContain(verifyCommand(8));
    expect(quick).toContain("Recorded run of this command, 2026-12-13 03:40 UTC, Linux.");
    expect(quick).toContain("  ok   signatures: verified, 80 responses");
    expect(quick).not.toContain("chain_validator");
    expect(chain.startsWith("chain")).toBe(true);
    expect(shown(chain)).toContain(`${verifyCommand(135)} --chain`);
    expect(chain).toContain("ok   chain_validator: log: uid 0");
    expect(chain).toContain("Recorded run of this command, 2026-12-12 19:44 UTC, Linux.");
    expect(html).not.toContain("yours prints its own numbers");
    const after = html.slice(html.lastIndexOf('data-tab="chain"'));
    expect(after).toContain("For the latest round (8), replace 135 with 8.");
    expect(html).toMatch(/…\d+ more lines…/);
    expect(html).not.toContain("more check lines");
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
