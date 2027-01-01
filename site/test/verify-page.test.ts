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
  "  ok   missed",
  "  skip images: not re-rendered",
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
    // The header, hash_chain, the chain_* ok lines, every skip (this run checked the chain, so its
    // chain skip is shown too), any FAIL, the proof checks and the verdict. A one-line gap is shown,
    // not marked (mechanism_params between skills and window). Other ok checks and the cluster/u16
    // dumps are counted, never shown.
    expect(x.rows).toEqual([
      "downloaded round 9",
      "round 9 formula f",
      "  ok   hash_chain",
      "  ok   chain_validator: uid 0",
      "  skip chain_log_hash: later",
      { gap: 3 },
      "  skip images: not re-rendered",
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
    expect(x.hidden).toEqual(["  ok   drand_round", "  ok   seed", "  ok   missed", "  cluster ['a', 'b']", "  cluster ['c']", '  u16 {"1": 2}']);
    expect(x.lines.at(-1)).toBe("MATCH");
    // Only line selection: every shown line is a line of the run.
    const body = SAMPLE.split("\n");
    expect(x.lines.every((l) => body.includes(l))).toBe(true);
  });
  it("in a run without --chain, hides its chain skips (it never makes those checks) and shows every other skip", async () => {
    const { transcriptExcerpt } = await import("@/lib/judge");
    const x = transcriptExcerpt(
      ["round 9", "  ok   hash_chain", "  skip chain_validator: no chain read", "  skip chain_anchor: no chain read", "  ok   drand_round",
        "  skip images: x", "  ok   signatures", "MATCH"].join("\n"),
    );
    expect(x.rows).toEqual(["round 9", "  ok   hash_chain", { gap: 3 }, "  skip images: x", "  ok   signatures", "MATCH"]);
    expect(x.hidden).toEqual(["  skip chain_validator: no chain read", "  skip chain_anchor: no chain read", "  ok   drand_round"]);
  });
  it("elides nothing when the text is short", async () => {
    const { transcriptExcerpt } = await import("@/lib/judge");
    const x = transcriptExcerpt("# round: 1\nok\nMATCH\n# exit: 0\n");
    expect(x.lines).toEqual(["ok", "MATCH"]);
    expect(x.rows).toEqual(["ok", "MATCH"]);
    expect(x.elided).toBe(0);
    expect(x.hidden).toEqual([]);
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
    expect(quick).not.toBe(chain);
  });
  it("hides only what the gap notes say (fix round 1): ok checks, the quick run's chain skips, the final dumps", async () => {
    const { quickTranscript, transcript, transcriptText, gapNote } = await import("@/lib/transcript");
    // Every skip that is not a chain check is shown in both runs; the chain run shows its chain skip.
    for (const t of [quickTranscript, transcript])
      expect(transcriptText(t)).toContain("  skip images: not re-rendered (needs the logged Chromium build)");
    expect(transcriptText(transcript)).toMatch(/^  skip chain_log_hash: the latest commitment is round 144/m);
    expect(transcriptText(quickTranscript)).not.toContain("chain_");
    const check = /^\s+(ok|FAIL|skip)\s+(\S+?)(:|$)/;
    for (const [t, chainSkipsHidden] of [[quickTranscript, true], [transcript, false]] as const) {
      expect(t.excerpt.hidden.length).toBeGreaterThan(0);
      for (const line of t.excerpt.hidden) {
        const m = check.exec(line);
        if (!m) {
          expect(line).toMatch(/^  (cluster \[|u16 \{)/);
          continue;
        }
        expect(m[1]).not.toBe("FAIL");
        if (m[1] === "skip") {
          expect(chainSkipsHidden).toBe(true);
          expect(m[2]!.startsWith("chain_")).toBe(true);
        }
      }
    }
    // The notes name exactly those kinds.
    expect(gapNote("the quick run")).toBe(
      "Only lines are left out, none is edited: each “…N more lines…” stands for checks that printed ok, the chain checks the quick run skips, or, at the end, the raw cluster and u16 values. Every other skip is shown.",
    );
  });
  it("hides the latest-round line when the index is down or the latest round is the specimen round", async () => {
    const { vi } = await import("vitest");
    for (const index of [
      { ok: false, url: "u", reason: "fetch failed" },
      { ok: true, url: "u", fetchedAt: "2026-12-12T00:00:00Z", data: { entries: [{ round: 134 }, { round: 135 }] } },
    ]) {
      vi.resetModules();
      vi.doMock("@/lib/vps", () => ({ getRoundIndex: async () => index }));
      const { default: VerifyPage } = await import("@/app/verify/page");
      const html = renderToStaticMarkup(await VerifyPage());
      expect(html).not.toContain("For the latest round");
      expect(html).toContain("Recorded run of this command");
    }
    // Back to the file's own index (rounds 7 and 8) for the tests after this one.
    vi.resetModules();
    vi.doMock("@/lib/vps", () => ({
      getRoundIndex: async () => ({ ok: true, url: "u", fetchedAt: "2026-12-12T00:00:00Z", data: { entries: [{ round: 7 }, { round: 8 }] } }),
    }));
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
    expect(v.excerpt.elided).toBe(14);
  });
  it("refuses a transcript without a round or a final verdict", async () => {
    const { transcriptView } = await import("@/lib/judge");
    expect(() => transcriptView("ok\nMATCH\n")).toThrow(/round/);
    expect(() => transcriptView("# round: 1\n# captured: 2026-12-12T17:55:41Z (x)\nok\n# exit: 0\n")).toThrow(/MATCH/);
  });
});

describe("verify page order", () => {
  it("puts the command and its run directly under the lede, with Requirements and the manual download in the same section, then steps, stamps, late logs (F31, F4)", async () => {
    const { default: VerifyPage } = await import("@/app/verify/page");
    const html = renderToStaticMarkup(await VerifyPage());
    expect(html).not.toContain('id="output"');
    const ids = ["command", "requirements", "download", "steps", "words", "late"].map((id) => html.indexOf(`id="${id}"`));
    expect(ids.every((i) => i >= 0)).toBe(true);
    expect([...ids].sort((a, b) => a - b)).toEqual(ids);
    expect(html.slice(0, html.indexOf("</main>")).match(/<h2/g)).toHaveLength(4); // the two folded parts are no sections of their own
  });
  it("shows both commands in tabs that work without script, each for the recorded round, beside its own run (F12)", async () => {
    const { default: VerifyPage } = await import("@/app/verify/page");
    const { verifyCommand } = await import("@/lib/judge");
    const html = renderToStaticMarkup(await VerifyPage());
    // The text with the tags taken out: a command shown as flag groups (F14) reads whole.
    const shown = (h: string) => h.replace(/<[^>]+>/g, "").replaceAll("&quot;", '"');
    // F12: the commands are for round 135, the round both recorded runs are of, so command and
    // output match exactly; the latest round (8 here) has its own command in each tab.
    expect(html).toContain('type="radio"');
    // F27: tab names say what each command is and where it runs.
    expect(html).toMatch(/<label[^>]*>Quick check \(any OS\)<\/label>/);
    expect(html).toMatch(/<label[^>]*>Full chain check \(Linux\/macOS\)<\/label>/);
    const panels = html.split('data-tab="').slice(3);
    expect(panels).toHaveLength(2);
    const [quick, chain] = panels as [string, string];
    expect(quick.startsWith("plain")).toBe(true);
    expect(shown(quick)).toContain(verifyCommand(135));
    expect(shown(quick)).not.toMatch(/--round \d+ --chain/);
    expect(shown(quick)).toContain("The newest public round, 8.");
    expect(shown(quick)).toContain(verifyCommand(8));
    expect(shown(chain)).toContain(`${verifyCommand(8)} --chain`);
    // Each tab's run card is of its own recorded run, stamped, and links to the whole of it.
    for (const [panel, file] of [[quick, "verify-transcript-nochain.json"], [chain, "verify-transcript.json"]] as const) {
      expect(panel).toContain("A recorded run of ledgerline verify on round 135");
      expect(panel).toMatch(/data-word="MATCH"[^>]*>MATCH</);
      expect(panel).toContain(`/blob/main/site/content/${file}"`);
      expect(panel).toContain("<summary>The output as text</summary>");
    }
    expect(quick).toContain("31 checks: 24 ok, 7 skip, 0 FAIL");
    expect(quick).toContain("Recorded run of this command, 2026-12-13 03:40 UTC, Linux.");
    expect(quick).toContain("  ok   signatures: verified, 80 responses");
    expect(quick).not.toContain("chain_validator");
    expect(chain.startsWith("chain")).toBe(true);
    expect(shown(chain)).toContain(`${verifyCommand(135)} --chain`);
    expect(chain).toContain("ok   chain_validator: log: uid 0");
    expect(chain).toContain("Recorded run of this command, 2026-12-12 19:44 UTC, Linux.");
    expect(html).not.toContain("yours prints its own numbers");
    expect(html).toMatch(/…\d+ more lines…/);
    expect(html).not.toContain("more check lines");
    const { gapNote } = await import("@/lib/transcript");
    expect(html).toContain(gapNote("the quick run"));
    expect(html).toContain("https://docs.astral.sh/uv/getting-started/installation/");
    // --chain claims only what runs for a concrete round (I1): no weights, no log commitment.
    expect(html).toContain("the seed’s hash-chain commitment and the drand pulse the chain stores");
    expect(html).not.toMatch(/weights against the chain|validator’s\s+commitment/);
    // Requirements (R15), compact (F31): one line for uv, the OS notes behind a disclosure.
    expect(html).toMatch(/Needs git and <a href="https:\/\/docs\.astral\.sh\/uv\/getting-started\/installation\/">uv<\/a>; <code[^>]*>--python 3\.12<\/code> fetches Python 3\.12 if needed\./);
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
