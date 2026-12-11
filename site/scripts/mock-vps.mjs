// A local stand-in for the validator's public files (the VPS serves them on port 8100; this
// listens on 8199 by default), to check the site's live and
// failure states without touching the VPS. It serves the test fixtures: leaderboard.json (a real
// copy), and round 1 from test/fixtures/selfcheck (index, log and one check result). Anything
// else is 404. One log line per request, so you can count what the site fetched.
// Usage: node scripts/mock-vps.mjs [port=8199] [check=match|mismatch|no-verdict|none]
// Stop it with Ctrl-C to play "VPS down".
import { readFileSync } from "node:fs";
import { createServer } from "node:http";

const fixture = (p) => readFileSync(new URL(`../test/fixtures/${p}`, import.meta.url));
const port = Number(process.argv[2] ?? 8199);
const check = process.argv[3] ?? "match";
const files = new Map([
  ["/leaderboard.json", fixture("leaderboard.json")],
  ["/rounds/index.json", fixture("selfcheck/index.json")],
  ["/rounds/round-000001.json.gz", fixture("selfcheck/round-000001.json.gz")],
]);
if (check !== "none") {
  files.set("/rounds/round-000001.check.json", fixture(`selfcheck/${check}.check.json`));
}

createServer((req, res) => {
  const body = files.get(new URL(req.url ?? "/", "http://mock").pathname);
  console.log(`${new Date().toISOString()} ${req.method} ${req.url} ${body ? 200 : 404}`);
  res.writeHead(body ? 200 : 404, { "content-type": "application/json" });
  res.end(body ?? "");
}).listen(port, "127.0.0.1", () => console.log(`mock VPS on http://127.0.0.1:${port} (check: ${check})`));
