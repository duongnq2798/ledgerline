import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { docMarkdown } from "@/lib/docs";

const repo = (p: string) => readFileSync(path.join(process.cwd(), "..", p), "utf8");
const page = docMarkdown("mining");
const flow = repo("ledgerline/start/flow.py");
const joined = flow.replace(/"\s*\n\s*f?"/g, ""); // Python joins neighbouring strings

/** The miner page quotes `ledgerline start`; the code is the source of what it prints. */
describe("the miner page and the command", () => {
  it("shows the command's own steps, in its order", () => {
    const shown = [...page.matchAll(/^== (.+)$/gm)].map((m) => m[1]);
    const real = [...joined.matchAll(/ui\.step\("(.+?)"/g)].map((m) => m[1]);
    expect(shown).toEqual(real);
  });

  it("shows lines the command prints, with the reader's own values left out", () => {
    const screen = page.match(/```text\n([\s\S]+?)```/)![1]!;
    const lines = screen.split("\n").filter((l) => l.startsWith("   "));
    expect(lines.length).toBeGreaterThan(5);
    for (const line of lines)
      for (const part of line.trim().replace(/ \[y\/N\]:$|:$/, "").split(/<[^>]+>(?::8091\b)?/).map((p) => p.trim()).filter((p) => p.length > 3))
        expect([part, joined.includes(part)]).toEqual([part, true]);
  });

  it("quotes the command on the home page as it prints", () => {
    const home = readFileSync(path.join(process.cwd(), "app", "page.tsx"), "utf8");
    for (const line of ["1. The model that reads the pages", "API key (hidden while you paste)", "4. A test round on this machine", "Your mean is ", "A round pays for what is above our OCR baseline"]) {
      expect([line, home.includes(line)]).toEqual([line, true]);
      expect([line, joined.includes(line)]).toEqual([line, true]);
    }
  });

  it("names only options and paths that exist", () => {
    const cli = repo("ledgerline/cli.py");
    const start = cli.slice(cli.indexOf('sub.add_parser("start"'), cli.indexOf('sub.add_parser("miner"'));
    const used = new Set([...`${page}${docMarkdown("mining-by-hand")}`.matchAll(/[ `](--(?:status|dry-run|yes|register|new-model|check-only|check|sample-pages))(?=[ `\n])/g)].map((m) => m[1]!));
    expect([...used].sort()).toEqual(["--check", "--check-only", "--dry-run", "--new-model", "--register", "--status", "--yes"]);
    for (const o of used) expect(start).toContain(`"${o}"`);
    expect(repo("ledgerline/start/service.py")).toContain('NAME = "ledgerline-miner"');
    expect(flow).toContain('"miner.log"');
  });
});
