# Ledgerline Plan 6: Public Site and Brand Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:**
- A public Next.js site on Vercel, in `site/`, that a judge can read in 30 seconds. It says what Ledgerline is, shows that it is live (testnet netuid 697, the newest round, the miners and their scores, all read from the VPS), and shows how to check a round: the validator's self-check stamp and the judge's exact recompute command.
- The "audit ledger" brand. Ruled lines, ink and paper, tabular figures, one verified-green, and a stamp per round. It runs on every page of the site and, through a new `ledgerline/brand.py`, on the three Python-rendered VPS pages: the leaderboard, the gateway pages and the self-check round pages.
- Spec §3's bar, checked before and after deploy:
  - proof on the first screen;
  - one command to verify;
  - honest states;
  - performance;
  - accessibility;
  - no-JS rendering;
  - 375/768/1440 px.

**Architecture:**
- `site/` is its own npm project: Next.js 16 App Router, React 19 and TypeScript (strict), with CSS custom properties plus CSS Modules. It has no UI kit, no Tailwind and no analytics.
- Every page is a server component with ISR (`revalidate = 60`). There are only two client components: `CopyButton` and `AsOf`.
- `site/lib/` has two layers:
  - **Pure (unit-tested):** a byte-capped fetch, four validating parsers, the stamp rule, the judge's command and recipe, and formatting.
  - **Cached loaders (`vps.ts`):** `unstable_cache` entries carry their own `fetchedAt`. A failed refresh throws, so the last good value keeps being served. When no good value has ever existed, the page shows "not reachable".
- `ledgerline/brand.py` holds four things:
  - the same colour tokens, with system font stacks;
  - the CSS as a string;
  - the mark as an inline SVG;
  - `page()` and `stamp()` helpers.

  The three VPS pages call it, and only their HTML-producing functions change.
- Python tests keep the site's copies of Python facts equal to the code. Those facts are the recompute command and recipe, the `check.json` format, the gateway's limits, error codes and notices, the example result, and the colour tokens.

**Tech Stack:**
- Next.js 16.5.1 (Turbopack), React and React DOM 19.3.1, TypeScript 6.0.3, vitest 5.1.2.
- `@types/node` 24.19.5, `@types/react` 19.3.3, `@types/react-dom` 19.3.0.
- `@fontsource/{instrument-serif,inter,jetbrains-mono}` 5.3.1: a dev dependency, used only for the OG image's woff files and their licences.
- Node ≥ 24 (v24.12.0 measured) and npm 11.6.2.
- Vercel CLI 66.6.0 and Lighthouse 13.8.0 (through `npx`).
- Python 3.12, pytest and ruff.

**Spec:**
- `docs/superpowers/specs/2026-12-11-ledgerline-site-design.md`, all of it. Its §3 criteria are this plan's acceptance tests (see Self-Review).
- Parent spec `docs/superpowers/specs/2026-12-09-ledgerline-design.md`:
  - §7: publication, HTML escaping;
  - §10: the gateway and the product surface.

**Base:**
- **Branch.** `feat/site` is created by the controller from `feat/gateway-anchors` at execution time (S1); the brief is `.superpowers/sdd/plan6-writing-brief.md`.
- **Where every block was tried.** Every code block and file in Tasks 1–7 was written to a scratch worktree of `26f2a14` (detached) and run there.
- **Site files.** Each task's state was built on its own by removing the later tasks' files:
  - Task 1: `tsc` and vitest;
  - Task 2: `tsc`, `next build`, and the headers under `next start`;
  - Tasks 3 and 4: `tsc` and `next build` with the VPS down;
  - Task 5: the full site. vitest 32/32, `tsc` clean, contrast 34/34, and `next build` with the mock VPS. `next start` served every page with the live numbers. The stale and unknown-round proofs passed.
- **Python files.** With all seven tasks applied, the full suite gave 1053 passed, 12 skipped, and `ruff check .` was clean. The run was:

  ```bash
  .venv/Scripts/python -m pytest -o addopts="--import-mode=importlib"
  ```

  with `ledgerline` importing from the worktree.
- **The plan text itself.** Every file block and diff in this document was extracted into a second, fresh worktree of `26f2a14`, together with the fixture script and the font copies. The result matched the first tree file for file (line endings aside). There, `npm install` reproduced the pins, vitest gave 32/32, `tsc` was clean, contrast gave 34/34, `next build` passed with the VPS down, and the 68 Python tests of Tasks 1 and 5–7 passed, with ruff clean.
- **What was not run at plan time:**
  - Task 8, the screenshot review (controller-run);
  - Task 9 (deploy, Lighthouse and the production checks), because the brief forbids deploying at plan time. Running Lighthouse against the local build was not permitted in the plan-writing session.
- **The lockfile is not given.** Two plan-time installs from the same pins wrote lockfiles that differ in one `"peer": true` line, so Task 1 commits whatever its own `npm install` writes.

**Re-check before dispatch (Task 7):** the Plan 4 fix wave edits `ledgerline/selfcheck.py` and `ledgerline/gateway/app.py`, and the Plan 5 merge may touch `ledgerline/validator/logs.py`.
- Before dispatching Task 7, the controller diffs these files between `26f2a14` and the then-HEAD of `feat/site`:
  - `ledgerline/gateway/pages.py`;
  - `ledgerline/selfcheck.py`;
  - `ledgerline/validator/logs.py`.
- If any HTML-producing function (`page`, `upload_page`, `_accuracy`, `round_page`, `index_page`, `PAGE_FORMAT`, `write_leaderboard`) changed, re-derive the Task 7 diffs on top of HEAD with the rules in D20. Do not apply them blindly.

**Series:**
- Plan 1: core library.
- Plan 2: network.
- Plan 3: mechanism; live: `v4-syn-llr` since round 46.
- Plan 4: gateway and self-check, in its final fix wave.
- Plan 5: photo anchors; written, waiting on photos.
- **Plan 6: public site and brand (this plan).**

**Increments:**
- Tasks 1–5: the site, all local:
  - Task 1: scaffold and pure data layer;
  - Task 2: brand foundation, headers, contrast, OG;
  - Task 3: cached loaders and the home page;
  - Task 4: leaderboard and round pages;
  - Task 5: verify and try pages, README.
- Task 6: `ledgerline/brand.py`.
- Task 7: the three VPS pages in the brand. Code only: they go live with Plan 4 Gate 3 and the Plan 5 Task 8 validator restart, never with a deploy of their own.
- Task 8: the screenshot and three-lens review (controller-run).
- Task 9: Vercel deploy (pre-approved, S11), production evidence, docs, and the `SITE_URL` follow-up.

## Plan-time decisions

The brief's S1–S13 are adopted. Where this plan refines or replaces one, the row says so and why.

| # | Decision | Why |
|---|---|---|
| D1 | **Layout (S1).** The site lives in `site/` with its own `package.json` (exact pins, `engines.node >=24`), `package-lock.json`, strict `tsconfig.json` (`noUncheckedIndexedAccess`, `types: ["node"]`) and `.gitignore` (`node_modules/`, `.next/`, `.vercel/`, `next-env.d.ts`, `*.tsbuildinfo`). There is no Tailwind, no UI kit and no `@vercel/analytics`/`speed-insights`. The `tsconfig.json` given in Task 1 is the form `next build` leaves untouched. | Spec §8. TypeScript 6 no longer loads `@types/*` by default. Without `types: ["node"]`, Task 1's `tsc` fails on `process` and `node:fs`, because `next-env.d.ts` does not exist before the first build (measured). |
| D2 | **Data layer split by job (S2, refined).** The spec's single `site/lib/data.ts` becomes six files:<br>• `fetch-json.ts`: streamed body with a byte cap; the deadline also covers the body; 404 → `null`; error text without host internals.<br>• `parse.ts`: `parseLeaderboard`, `parseRoundIndex`, `parseCheck`, `parseHealth` → `{ok:true,data}\|{ok:false,reason}`.<br>• `verdict.ts`: the stamp rule.<br>• `judge.ts`: the command and recipe.<br>• `format.ts`.<br>• `config.ts`.<br>The loader (`vps.ts`), not the parser, attaches `fetchedAt`. | Each pure function is small and has its own vitest file. A parser cannot know when its bytes were fetched; the cache entry that fetched them can. |
| D3 | **Parsers.** They check:<br>• types and finite numbers;<br>• ss58 as base58 of 47–48 characters;<br>• sha256 as 64 lowercase hex;<br>• string length caps;<br>• `MAX_ROWS` 1024 and `MAX_ROUNDS` 100,000.<br>Malformed rows are dropped and counted, and unknown fields are ignored. Index keys must be canonical round numbers: `"../74"` and `"073"` are dropped. `parseCheck` accepts exactly what `selfcheck._well_formed` accepts (`version` `ll-selfcheck/1`, every field typed). | Spec §6. A file from the VPS is input, not trust. The check parser must reject the same files the self-check treats as absent, or the site could stamp what the VPS page does not. |
| D4 | **Stamp rule: two hashes (S2).** `check.json`'s `log_sha256` is the sha256 of the **gzip file** (`selfcheck.log_sha256`), while `rounds/index.json` holds the sha256 of the **gunzipped log** (`validator.logs.log_hash`). The site downloads the gzip once per (round, index sha256) and shows MATCH or MISMATCH only when all three hold:<br>• the check is well-formed;<br>• the gzip's sha256 equals `check.log_sha256`;<br>• the gunzipped sha256 equals the index entry.<br>Otherwise it shows NOT CHECKED with a one-line reason. The site never computes a verdict. | `selfcheck.badge` compares the check with the gzip on disk, which the site cannot read. Matching the check against the index alone is impossible (the hashes differ, measured on round 72). Binding both hashes is the self-check's own rule, read over HTTP. Open question 2 asks whether to add `index_sha256` to `check.json` instead. |
| D5 | **Caching (S3).** Classic ISR plus `unstable_cache`, not `cacheComponents`/`"use cache"`:<br>• Every page exports `revalidate = 60`.<br>• Every VPS read is an `unstable_cache` entry (`revalidate: 60`) whose value carries `fetchedAt`.<br>• A loader throws on any failure. `unstable_cache` stores nothing, so the last good value stays, and ISR keeps the last good page.<br>• At build time the throw becomes `{ok:false}`, which renders the honest "not reachable" state. | `fetch(…, {next:{revalidate}})` caches bytes, not the time they were fetched, so "fetched HH:MM UTC" would lie. The four S3 requirements were proven at plan time (Task 3 Steps 6–8):<br>1. One request per file per minute.<br>2. After the VPS died: `x-nextjs-cache: STALE`, then `HIT`, the same numbers and the same "fetched 11:10 UTC". The server logged "revalidating cache with key … not reachable".<br>3. `next build` with the VPS on a dead port exits 0 and the page says "not reachable".<br>4. The browser's `AsOf` marks data older than 10 minutes as stale. Without JS, the server-rendered UTC time stays. |
| D6 | **Check-file reads.**<br>• The newest 48 rounds' `check.json` files (selfcheck `BACKLOG`) are **one** cache entry, read 4 at a time. The home page, `/rounds` and those rounds' own pages all share it.<br>• An older round's page reads its single file.<br>• The log digest is cached for a day per (round, index sha256), and only fetched when a check exists.<br>• Round pages are not built ahead: `generateStaticParams` returns `[]`, and each round renders on its first visit, then is cached. | One entry per round made every refresh fire 48 requests at once. `serve-public` is a `ThreadingHTTPServer` with a listen backlog of 5. Building 48 round pages ahead sent 645 requests per build (measured against a copy of the live data); without the prebuild it sent 104. Visiting round 72 then sent 0 requests (shared entry), and round 20 sent 1. |
| D7 | **Unknown round (S4, refined).**<br>• `^[1-9]\d{0,8}$`, not `^\d{1,9}$`.<br>• Then the round is looked up in the cached index.<br>• A round that is not listed gets `notFound()` before any per-round request. | Leading zeros would make `/rounds/0072` a second URL for round 72 (seen at plan time). Measured: `/rounds/2`, `/99`, `/abc`, `/0001`, `/01` and `/1000000000` are all 404 with 0 requests to the VPS. Residual cost: ISR caches each distinct 404, which costs one render and one cache write, but no VPS request (open question 6). |
| D8 | **Client JS (S5).** Only `CopyButton` and `AsOf` are client components. The JS gate is **145 KB gzip** on `/` (`scripts/js-budget.mjs`; the noModule polyfill and inline scripts are reported, not counted). | Measured on `/`: 138.1 KB gzip of external JS with those two components. Next 16 + React 19 alone are about 130 KB (premium-product-ui §7 says the same). **The spec's 90 KB cannot be met by any Next 16 page.** 145 KB is the tightest gate above the measurement; the user decides (open question 1). |
| D9 | **Stamp motion.** The one-time press (scale 1.04 → 1, 200 ms) plays when the page loads, as a CSS animation that is off under `prefers-reduced-motion`. It is not triggered on viewport entry. | Viewport entry needs an IntersectionObserver, which is a third client component. The large stamps are above the fold on `/` and `/rounds/[i]`, where load and entry coincide. |
| D10 | **Fonts (S6).**<br>• Pages: `next/font/google` for Instrument Serif 400, Inter 400/500 and JetBrains Mono 400/500, self-hosted at build.<br>• OG image: three latin woff files copied from `@fontsource` 5.3.1 into `site/assets/fonts/`, with each package's OFL licence beside them. | No request goes to Google at runtime. `next/og` (Satori) reads TTF, OTF or WOFF, but not WOFF2. Measured sizes: 18,336 B, 31,284 B and 28,208 B. `subsets: ["latin"]` decides only which files are preloaded. The generated CSS already declares the vietnamese faces by `unicode-range`, so the Vietnamese text in `/try`'s example renders in JetBrains Mono, fetched only when used. Adding `"vietnamese"` only added a fourth preload to every page (measured). |
| D11 | **OG image is static.** It shows the mark, the name, the tagline, "Bittensor testnet · netuid 697", and one line on what it does. It has **no live stamp**, which deviates from spec §5. | Social sites cache a card for days. A stamp in it would go stale and could show MATCH after it stops holding. The live stamp is on the page itself (open question 7). |
| D12 | **Headers (S7).**<br>• `poweredByHeader: false`.<br>• The CSP from spec §8. `'unsafe-eval'` is added in `next dev` only.<br>• `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff`, and a `Permissions-Policy` that denies camera, microphone and geolocation.<br>• All of them apply to `/:path*`. | Measured under `next start`: every route, the 404 included, carries all four headers and no `X-Powered-By`. Next 16 puts **14 inline scripts** in `/`'s HTML: the `<script id="_R_">` Turbopack bootstrap, the `(self.__next_f=self.__next_f\|\|[]).push([0])` init, and 12 `self.__next_f.push([1,"…"])` RSC payload chunks (5.0 KB gzip). A nonce would make every page render per request and defeat the 60 s cache. The site injects no user content and has no `dangerouslySetInnerHTML` (grep: 0). That makes `'unsafe-inline'` the documented trade-off. |
| D13 | **Contrast (S8) and two token changes.**<br>• `scripts/contrast.mjs` blends each rgba token over its background and checks 17 pairs per theme: text ≥ 4.5; control borders and the focus ring ≥ 3; the button label ≥ 4.5. It exits 1 on any failure.<br>• Light `--paper-3`: `.55` → `.64`.<br>• New `--rule-strong` (dark `.42`, light `.50`) for control borders. | Spec §4 says "a token that fails its use is changed". Light `--paper-3` at `.55` gives 3.86:1 on `--ink`, which fails 4.5. At `.64` it gives 5.15 (5.36 on raised). `--rule` (0.09 alpha) is a hairline, not a control border. All 34 pairs pass. |
| D14 | **Honest states.** Every live block has a source line: file, round, URL and "fetched HH:MM UTC". `AsOf` turns `--pending` and says "stale: N min ago" after 10 minutes. The states:<br>• **No good data ever:** `VpsDown` with the URL it tried and the reason, and nothing in its place.<br>• **Missing `check.json`:** NOT CHECKED plus one line.<br>• **Unreadable check:** "not confirmed".<br>• **Gateway:** "open", "not open yet" or "unreachable". | Spec §3.4 and §6. A stale marker is shown instead of a "not reachable" banner while good data exists. The data is real; only its age matters. |
| D15 | **`LEDGERLINE_GATEWAY_URL` defaults to empty**, which means "not open yet". The site then sends no request and links no page on 8101. The spec default was `http://77.216.230.5:8101`. | The gateway binds 127.0.0.1 until Plan 4 Gate 4, so a request would always fail and read as "unreachable". Task 9 sets the variable only after a `/health` probe answers. |
| D16 | **Copy (S13).** All copy is English, sentence case, and has no hype words. Every claim was read against the code:<br>• skill = (EMA − baseline)/(1 − baseline) against the RapidOCR baseline, floor 0.02, times a latency multiplier (free up to 8 s, 0.95 at 20 s);<br>• amounts must match exactly; text is scored by character error rate;<br>• clusters by coldkey, identical answers and shared rare mistakes (LLR), live since round 46 (`v4-syn-llr`);<br>• K = 8 documents a round;<br>• recompute exit codes 0, 1, 2 and 3, and what `--chain` checks;<br>• self-check `BACKLOG` 48, 4 attempts, 15 minutes apart;<br>• `daily_calls` counts miner calls; a fallback is a second call.<br>Photo anchors are **omitted**, not "planned". | Spec §5 says photo anchors are "named only once live". The brief's "planned" would be a claim nobody can check today. Adding them to the home page's defences list once anchors are live is a one-line follow-up outside this plan. |
| D17 | **GitHub links hidden** until `LEDGERLINE_REPO_PUBLIC=1`. `/verify` says the repository is not public yet, and that until it is, the validator's self-check runs the command on every round. | Spec §9. The repo is private until before 2027-01-12, and the recompute command needs a checkout. |
| D18 | **Contract tests.** Python tests pin the site's copies of Python facts:<br>• `tests/test_site_contract.py` (Task 1): the judge's command and download recipe byte for byte via a golden file that vitest also reads; `WINDOW` 50; the published fixtures equal what `write_log`+`publish_due` write; the three `check.json` fixtures equal what `run_check` writes.<br>• `tests/test_site_gateway_facts.py` (Task 5): the banner, the privacy text, the schema ids, the caps, the default quotas, the 22 error codes; the `/try` example equals the generator's truth for seed 0, document 4. | The brief: "Pin a golden string in both a vitest test and a pytest test". Without this, a Plan 4 fix to a limit or an error code silently makes `/try` wrong. |
| D19 | **Brand module (S9, part 1).** `ledgerline/brand.py` holds:<br>• `TOKENS` (dark/light), equal to `globals.css` (test);<br>• `CSS` built from them, using system font stacks;<br>• `MARK_SVG`;<br>• `esc` (moved from `gateway/pages.py`, unchanged);<br>• `stamp(i, cls, sha)`;<br>• `page(title, body, nav)`, which escapes the title and the nav;<br>• `SITE_URL`, empty until Task 9, which hides the site link. | Spec §7: one module, the same CSP, nothing loaded. `esc` moves so the self-check no longer imports the gateway package for it. |
| D20 | **The three VPS pages (S9, part 2).**<br>• Only HTML-producing functions change. Every interpolation keeps the same escaper, and the privacy text, the command text and the badge rule are untouched.<br>• Tables are wrapped in `div.scroll`; number cells get `class="n"`.<br>• **No existing test changes**: all page tests pass as they are.<br>• `selfcheck.PAGE_FORMAT` goes `"1"` → `"2"`, so the self-check rewrites each round page once in the new look.<br>• Deploy: the gateway and self-check pages ship with Plan 4 Gate 3 or a later gated deploy. The leaderboard ships with the next gated validator restart (Plan 5 Task 8), never with a restart of its own. | Spec §7. These files are being edited by the Plan 4 fix wave, so this is the last code task, and the controller re-checks it against HEAD first. |
| D21 | **Site URL.** It is recorded after the deploy, in a small follow-up commit:<br>• `brand.SITE_URL` (the VPS pages then link the site);<br>• the root README "Public site" section;<br>• `site/README.md`. | S12. The URL does not exist until the first deploy, and `ledgerline.vercel.app` already answers 200 (someone else's), so the URL will be the one Vercel assigns. |
| D22 | **Mock VPS in Node** (`site/scripts/mock-vps.mjs`). It serves the fixtures, logs one line per request, and has a check-state switch. | The Python `http.server` mock has a listen backlog of 5. On Windows it reset the build's bursts, and the site showed a false "not reachable". The proofs need a request count. |
| D23 | **Visual review (S10)**, run by the controller:<br>• `next start` builds against the real VPS (live) and the mock (every state);<br>• the built-in browser at 375/768/1440 px in dark and light;<br>• the three lenses (spec, hardening, design);<br>• a §3 comparison with the five reference sites;<br>• evidence in `docs/evidence/site/` with only measured values. | premium-product-ui §8 asks for a production build, not the dev server, and every state captured. |
| D24 | **Vercel deploy (S11)**, pre-approved in chat on 2026-12-11:<br>• create the project `ledgerline`, link it, set the env vars for Production, then run `vercel deploy --prod` from `site/`;<br>• measure on the production URL: headers, live data in the HTML, Lighthouse mobile (median of 3), screenshots;<br>• if the page shows "not reachable", **stop and report**: no workaround;<br>• rollback: `vercel rollback <previous deployment>`, or `vercel remove ledgerline --yes` to take it down. | Spec §9. The project is not linked to the private GitHub repo. `site/.vercel/` is gitignored. |
| D25 | **Docs (S12):**<br>• `site/README.md` (Task 5): run, test, settings, caching, deploy, fonts;<br>• a root README "Public site" section and `docs/evidence/site/` (Task 9). | Only measured values go into the evidence. |

## Global Constraints

From the brief (verbatim):
- "Only real, measured values in docs and on the site. Example data is labelled "example"."
- "No analytics, cookies, trackers or third-party runtime requests from visitors' browsers."
- "Never print or commit secrets: mnemonics, API keys, env files, Vercel tokens."
- "USER GATES: git push and PRs; any VPS change; deploy_push.sh; restarts. The Vercel deploy is pre-approved (S11)."
- "Code, comments, docs and commit messages in English. Commit trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`."
- "Python 3.12, ruff line length 100."
- "Stage named files only."

From the spec (verbatim):
- §6: "React escapes all text. No `dangerouslySetInnerHTML` anywhere."
- §7: "The CSP stays exactly as it is: `default-src 'none'; style-src 'unsafe-inline'; …` on the gateway."
- §7: "Escaping and CSP tests are never weakened."
- §9: "Bypassing the block is not an option."

Carried from Plans 1–4:
- Read only public files from the VPS (`http://77.216.230.5:8100/...`). No SSH, and no VPS change in this plan.
- `docs/evidence` is excluded from ruff.
- The full Python suite and `ruff check .` pass after every Python task. In `site/`, `npm test`, `npm run typecheck` and `npm run contrast` pass after every site task.

**User gates (stop and ask; never assume):** `git push` and any PR; any VPS change, including shipping Task 7's pages (Plan 4 Gate 3, Plan 5 Task 8). The Vercel deploy in Task 9 is pre-approved. Its stop condition (VPS blocked from Vercel) is a stop, not a gate to argue past.

## Review Focus

Five ways this plan could fail. Each is pinned by a test or a scripted proof in the task that owns it.
1. **A stamp that lies.** MATCH shown without a self-check result for the log's current bytes, a SKIP counted as a pass, or a malformed `check.json` read as a verdict. Pinned by:
   - `verdictFor` › "shows MATCH and MISMATCH only for a result on the current log bytes" and "is NOT CHECKED for no result, no verdict, other bytes, an unreadable log or an unknown round" (`site/test/verdict.test.ts`, Task 1);
   - `parseCheck` › "treats a file with %s as absent, as _well_formed does" (8 cases);
   - `test_check_fixtures_are_what_run_check_writes` (Task 1).
2. **The judge's command drifting from Python.** Pinned by "prints the judge's command byte for byte as selfcheck.display_command" and "prints the download recipe byte for byte as selfcheck._download" (`site/test/judge.test.ts`), and `test_judge_command_and_recipe_match_selfcheck`. Both read `site/test/fixtures/judge-golden.json`.
3. **An outage shown as data, or a URL that fans out VPS requests.** Pinned by:
   - `fetchBytes` › "refuses a body over the cap…", "gives up at the deadline…";
   - the build-with-the-VPS-down proof (Task 3 Step 6);
   - the STALE/HIT proof (Task 3 Step 8);
   - the unknown-round proof with a request count (Task 4 Step 6).
4. **A VPS page that loses escaping or the CSP, or loads anything from elsewhere.** Pinned by:
   - the unchanged `test_round_pages_escape_log_strings` (`tests/gateway/test_selfcheck.py`);
   - `test_miner_strings_are_escaped_on_the_result_page` and `test_unknown_schema_is_422_and_escaped` (`tests/gateway/test_app.py`);
   - the new `test_vps_pages_link_nowhere_but_the_site` (Task 7) and `test_css_loads_nothing` (Task 6).
5. **Copy that states something the code does not.** A limit, an error code or a colour drifts, or an "example" that is not real. Pinned by:
   - `test_gateway_facts_match_the_gateway`, `test_error_codes_match_the_gateway` and `test_the_example_result_is_generator_truth` (Task 5);
   - `test_tokens_equal_the_site` (Task 6);
   - `npm run contrast` (Task 2).

## File Structure

```
site/package.json, package-lock.json      exact pins; npm scripts                       (Task 1)
site/tsconfig.json, vitest.config.mts     strict TS; vitest (node env, @ alias)         (Task 1)
site/.gitignore                           node_modules, .next, .vercel, next-env.d.ts   (Task 1)
site/lib/config.ts                        env settings, NETUID, REPO_URL, siteOrigin    (Task 1)
site/lib/fetch-json.ts                    bounded fetch (deadline, byte cap)            (Task 1)
site/lib/parse.ts                         four validating parsers                       (Task 1)
site/lib/verdict.ts                       the stamp rule (D4)                           (Task 1)
site/lib/judge.ts                         recompute command and download recipe        (Task 1)
site/lib/format.ts                        UTC time, age, short keys, fixed4            (Task 1)
site/test/*.test.ts, site/test/fixtures/  vitest + real-shape fixtures                  (Task 1)
tests/test_site_contract.py               recipe, fixtures, check.json vs Python        (Task 1)
site/app/globals.css                      tokens, type scale, base styles               (Task 2)
site/app/layout.tsx, not-found.tsx        fonts, metadata, 404                          (Task 2)
site/app/icon.svg, opengraph-image.tsx    favicon, static OG card                       (Task 2)
site/assets/fonts/                        3 woff + OFL licences (OG only)               (Task 2)
site/components/{Mark,SiteHeader,SiteFooter,PageHead}                                   (Task 2)
site/next.config.ts                       security headers                              (Task 2)
site/scripts/contrast.mjs                 WCAG contrast gate                            (Task 2)
site/lib/vps.ts, site/lib/words.ts        cached loaders; plain-words helpers           (Task 3)
site/components/{AsOf,CopyButton,CommandBlock,Figures,LedgerTable,Stamp,VpsDown,Notice} (Task 3)
site/app/page.tsx, home.module.css        landing page                                  (Task 3)
site/scripts/mock-vps.mjs, js-budget.mjs  local VPS stand-in; JS gate                   (Task 3)
site/components/{Hotkey,HashChain}                                                      (Task 4)
site/app/leaderboard/, site/app/rounds/   leaderboard, rounds, round detail             (Task 4)
site/content/gateway.json, receipt-example.json                                         (Task 5)
site/app/verify/, site/app/try/           verify and API pages                          (Task 5)
site/README.md                                                                          (Task 5)
tests/test_site_gateway_facts.py          gateway facts and example vs Python           (Task 5)
ledgerline/brand.py, tests/test_brand.py  VPS brand module                              (Task 6)
ledgerline/gateway/pages.py, ledgerline/selfcheck.py, ledgerline/validator/logs.py,
tests/test_vps_pages_brand.py             the three VPS pages in the brand              (Task 7)
docs/evidence/site/                       review and production evidence                (Tasks 8, 9)
README.md                                 "Public site" section                         (Task 9)
```

All site commands run from `site/` and all Python commands from the repo root. `uv run pytest` is the repo's usual runner; at plan time the same tests ran as `.venv/Scripts/python -m pytest -o addopts="--import-mode=importlib"`.

---

### Task 1: Site scaffold and the pure data layer

**Files:**
- Create: `site/package.json`, `site/tsconfig.json`, `site/vitest.config.mts`, `site/.gitignore`, `site/package-lock.json` (written by npm)
- Create: `site/lib/config.ts`, `site/lib/fetch-json.ts`, `site/lib/parse.ts`, `site/lib/verdict.ts`, `site/lib/judge.ts`, `site/lib/format.ts`
- Create: `site/test/fetch-json.test.ts`, `site/test/parse.test.ts`, `site/test/verdict.test.ts`, `site/test/judge.test.ts`, `site/test/format.test.ts`
- Create: `site/test/fixtures/leaderboard.json`, `site/test/fixtures/rounds-index.json`, `site/test/fixtures/judge-golden.json`, `site/test/fixtures/selfcheck/{index.json,round-000001.json.gz,match.check.json,mismatch.check.json,no-verdict.check.json}`
- Create: `tests/test_site_contract.py`

**Interfaces:**
- **Consumes (Python):**
  - from `ledgerline.selfcheck`: `judge_argv`, `display_command`, `_download`, `WINDOW`, `recompute_argv`, `run_check`, `log_sha256`, `VERSION`, `MAX_ATTEMPTS`;
  - from `ledgerline.validator.logs`: `write_log`, `publish_due`.
- **Consumes (data shapes):**
  - `leaderboard.json`: `{round, rows[], weights_status}`;
  - `rounds/index.json`: `{"<i>": {end_block, sha256}}`;
  - `round-NNNNNN.check.json` as written by `selfcheck.run_check` (`ll-selfcheck/1`);
  - gateway `GET /health`: `{ok, trusted_miners, published_round, budget_left_today}`.
- **Produces (TypeScript, used by Tasks 2–5):**
  - `config.ts`: `NETWORK`, `NETUID`, `REPO_URL`, `VPS_DEFAULT`, `vpsUrl()`, `gatewayUrl()`, `repoPublic()`, `siteOrigin()`.
  - `fetch-json.ts`: `FetchError`, `fetchBytes(url, {timeoutMs=5000, maxBytes=2_000_000})` (returns `Uint8Array | null`, with `null` for a 404), `decodeJson(bytes)`, `fetchJson(url, opts)`.
  - `parse.ts`:
    - `Parsed<T>`, `LeaderboardRow`, `Leaderboard`, `IndexEntry`, `RoundIndex`, `Check`, `Health`;
    - `parseLeaderboard`, `parseRoundIndex`, `parseCheck`, `parseHealth`;
    - `CHECK_VERSION`, `MAX_ROWS`, `MAX_ROUNDS`.
  - `verdict.ts`: `MAX_ATTEMPTS`, `LogDigest {gzSha256, rawSha256}`, `StampWord`, `Stamp {word, detail}`, `verdictFor(index, i, check, digest)`.
  - `judge.ts`: `WINDOW`, `logName(i)`, `stem(i)`, `commandFor(i)`, `downloadRecipe(i, rounds, publicUrl)`.
  - `format.ts`: `formatUtc`, `STALE_MS`, `ageOf`, `shortKey`, `shortSha`, `fixed4`.

- [ ] **Step 1: The npm project**

`site/package.json`:

```json
{
  "name": "ledgerline-site",
  "version": "0.1.0",
  "private": true,
  "engines": {
    "node": ">=24"
  },
  "scripts": {
    "dev": "next dev",
    "build": "next build",
    "start": "next start",
    "test": "vitest run",
    "typecheck": "tsc --noEmit",
    "contrast": "node scripts/contrast.mjs"
  },
  "dependencies": {
    "next": "16.5.1",
    "react": "19.3.1",
    "react-dom": "19.3.1"
  },
  "devDependencies": {
    "@fontsource/instrument-serif": "5.3.1",
    "@fontsource/inter": "5.3.1",
    "@fontsource/jetbrains-mono": "5.3.1",
    "@types/node": "24.19.5",
    "@types/react": "19.3.3",
    "@types/react-dom": "19.3.0",
    "typescript": "6.0.3",
    "vitest": "5.1.2"
  }
}
```

`site/tsconfig.json`: this is the form `next build` leaves unchanged. `types: ["node"]` is required by TypeScript 6 (D1):

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": [
      "dom",
      "dom.iterable",
      "es2023"
    ],
    "allowJs": false,
    "skipLibCheck": true,
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "noEmit": true,
    "esModuleInterop": true,
    "module": "esnext",
    "moduleResolution": "bundler",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "jsx": "react-jsx",
    "incremental": true,
    "types": [
      "node"
    ],
    "plugins": [
      {
        "name": "next"
      }
    ],
    "paths": {
      "@/*": [
        "./*"
      ]
    }
  },
  "include": [
    "next-env.d.ts",
    "**/*.ts",
    "**/*.tsx",
    ".next/types/**/*.ts",
    ".next/dev/types/**/*.ts"
  ],
  "exclude": [
    "node_modules"
  ]
}
```

`site/vitest.config.mts`:

```ts
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL(".", import.meta.url)) } },
  test: { include: ["test/**/*.test.ts"], environment: "node" },
});
```

`site/.gitignore`:

```gitignore
node_modules/
.next/
.vercel/
next-env.d.ts
*.tsbuildinfo
```

Run: `cd site && npm install && npm ls --depth=0`
Expected: `package-lock.json` is written and `npm ls` lists exactly these versions:
- `next@16.5.1`, `react@19.3.1`, `react-dom@19.3.1`;
- `typescript@6.0.3`, `vitest@5.1.2`;
- `@types/node@24.19.5`, `@types/react@19.3.3`, `@types/react-dom@19.3.0`;
- the three `@fontsource/*@5.3.1`.

On Windows, `npm ls` also flags three optional platform packages as `extraneous` (`@img/sharp-wasm32`, `@emnapi/runtime`, `tslib`) and exits 1. That is harmless; it was seen at plan time too.

- [ ] **Step 2: Fixtures with exact bytes**

The fixtures are files the VPS and the self-check really write:
- `leaderboard.json` and `rounds-index.json` were copied from `http://77.216.230.5:8100` on 2026-12-11 (round 72).
- `selfcheck/` holds round 1 as `write_log`+`publish_due` publish it, plus `run_check`'s output for a MATCH, a MISMATCH and an exit-3 run (`tests/test_site_contract.py` re-derives all of them).

The gzip bytes are given in hex because zlib builds differ. `selfcheck/index.json` must have no trailing newline: the contract test compares it byte for byte. Write them with this script, from the repo root:

```bash
cd "$(git rev-parse --show-toplevel)" && uv run python - <<'EOF'
from pathlib import Path

FIX = Path("site/test/fixtures")
(FIX / "selfcheck").mkdir(parents=True, exist_ok=True)
TEXT = {
    "leaderboard.json": r'''{"round":72,"rows":[{"cluster":2,"cluster_size":4,"coldkey":"5DFxvsaFMkc57YgpQcjcS3CgXsHXGN8nwFSU946koFXx8oUp","docs":8,"ema_syn":0.9827703899609581,"hotkey":"5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD","median_latency_s":4.884712721512187,"reasons":{},"rounds":58,"skill":0.9745207057617116,"uid":8,"valid_docs":8,"weight_u16":43388,"winner_pool":true},{"cluster":2,"cluster_size":4,"coldkey":"5ELffsZ4wMBWRkiRt6o2goVzg7cVMB6B8MBVCfmR59DvYihn","docs":8,"ema_syn":0.9827703899609581,"hotkey":"5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np","median_latency_s":4.890211204998195,"reasons":{},"rounds":58,"skill":0.9745207057617116,"uid":9,"valid_docs":8,"weight_u16":43388,"winner_pool":true},{"cluster":2,"cluster_size":4,"coldkey":"5DLsTcZTthdZ9P3VRryhhyqPrp61h8EN7rhudx5dn4aGYD75","docs":8,"ema_syn":0.9827703899609581,"hotkey":"5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo","median_latency_s":4.868531316984445,"reasons":{},"rounds":58,"skill":0.9745207057617116,"uid":10,"valid_docs":8,"weight_u16":43388,"winner_pool":true},{"cluster":2,"cluster_size":4,"coldkey":"5D8CrQsw3fhomjbHNimwUkuJc5QK7ELkBzitE1mFB7YHCFgC","docs":8,"ema_syn":0.9715432639206479,"hotkey":"5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau","median_latency_s":4.8803349645168055,"reasons":{},"rounds":37,"skill":0.9579179360424196,"uid":11,"valid_docs":8,"weight_u16":43388,"winner_pool":true},{"cluster":3,"cluster_size":1,"coldkey":"5EcecqYp4YraMGpRvD13dnecJWuLKUFKW4p9XJPMryjAPsHr","docs":8,"ema_syn":0.9458326245977476,"hotkey":"5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C","median_latency_s":2.549508510506712,"reasons":{},"rounds":36,"skill":0.9198968233835568,"uid":12,"valid_docs":8,"weight_u16":65535,"winner_pool":false},{"cluster":1,"cluster_size":4,"coldkey":"5GCFE4A9mqrXCxinwGTrWrtppUCjaWkNoorKSTnQUR8J8J28","docs":8,"ema_syn":0.32078758714345923,"hotkey":"5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq","median_latency_s":6.106539095504559,"reasons":{},"rounds":58,"skill":0.0,"uid":3,"valid_docs":8,"weight_u16":0,"winner_pool":false},{"cluster":1,"cluster_size":4,"coldkey":"5GCFE4A9mqrXCxinwGTrWrtppUCjaWkNoorKSTnQUR8J8J28","docs":8,"ema_syn":0.0,"hotkey":"5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef","median_latency_s":0.05165975299314596,"reasons":{},"rounds":58,"skill":0.0,"uid":4,"valid_docs":8,"weight_u16":0,"winner_pool":false},{"cluster":1,"cluster_size":4,"coldkey":"5GCFE4A9mqrXCxinwGTrWrtppUCjaWkNoorKSTnQUR8J8J28","docs":8,"ema_syn":0.06320219968507874,"hotkey":"5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ","median_latency_s":0.047203065507346764,"reasons":{},"rounds":58,"skill":0.0,"uid":5,"valid_docs":8,"weight_u16":0,"winner_pool":false},{"cluster":1,"cluster_size":4,"coldkey":"5GCFE4A9mqrXCxinwGTrWrtppUCjaWkNoorKSTnQUR8J8J28","docs":8,"ema_syn":0.0,"hotkey":"5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W","median_latency_s":0.29569952699239366,"reasons":{"body_too_large":3,"cap":5},"rounds":58,"skill":0.0,"uid":6,"valid_docs":0,"weight_u16":0,"winner_pool":false}],"weights_status":"set"}''',
    "rounds-index.json": r'''{"70":{"end_block":8635601,"sha256":"2d56471a3f0432805edcec7430b9c60f870e7ff5385d0bbed11220b307b04b37"},"71":{"end_block":8635751,"sha256":"19cf5870c94b85ab573b9dbe859c316888a619fa030bd0a4ad3bae640f982657"},"72":{"end_block":8635901,"sha256":"944ad5b7e79834810280f6747744ecefc42f587770b9f5471038c787efa3ea04"}}''',
    "selfcheck/index.json": r'''{"1":{"end_block":100,"sha256":"504b6e107108b6698b6531a60ad4d62bdb96438ac38ef675904bf209ef22fcd6"}}''',
    "selfcheck/match.check.json": r'''{"attempts":1,"checked_at":"2026-12-12T12:00:00Z","command":["ledgerline","recompute","--chain","--network","test","--netuid","697","--public","public","--round","1"],"counts":{"fail":0,"ok":1,"skip":1},"duration_s":0.0,"error":null,"exit_code":0,"failed":[],"log_sha256":"d2a73db83f03573bb2263233c531e841c86ae8973fce5395ee6f9fa3c7c0ed73","output":["round 1 formula v4-syn-llr","  ok   rescore","  skip chain_log_hash: older round","MATCH"],"round":1,"skipped":["chain_log_hash"],"tool":{"code_sha":"f53fc05","ledgerline":"0.1.0"},"verdict":"MATCH","version":"ll-selfcheck/1"}''',
    "selfcheck/mismatch.check.json": r'''{"attempts":1,"checked_at":"2026-12-12T12:00:00Z","command":["ledgerline","recompute","--chain","--network","test","--netuid","697","--public","public","--round","1"],"counts":{"fail":1,"ok":0,"skip":0},"duration_s":0.0,"error":null,"exit_code":1,"failed":["u16"],"log_sha256":"d2a73db83f03573bb2263233c531e841c86ae8973fce5395ee6f9fa3c7c0ed73","output":["round 1 formula v4-syn-llr","  FAIL u16: differs","MISMATCH"],"round":1,"skipped":[],"tool":{"code_sha":"f53fc05","ledgerline":"0.1.0"},"verdict":"MISMATCH","version":"ll-selfcheck/1"}''',
    "selfcheck/no-verdict.check.json": r'''{"attempts":1,"checked_at":"2026-12-12T12:00:00Z","command":["ledgerline","recompute","--chain","--network","test","--netuid","697","--public","public","--round","1"],"counts":{"fail":0,"ok":0,"skip":0},"duration_s":0.0,"error":"exit 3: error: inconclusive: not on chain yet","exit_code":3,"failed":[],"log_sha256":"d2a73db83f03573bb2263233c531e841c86ae8973fce5395ee6f9fa3c7c0ed73","output":[],"round":1,"skipped":[],"tool":{"code_sha":"f53fc05","ledgerline":"0.1.0"},"verdict":null,"version":"ll-selfcheck/1"}''',
}
for name, text in TEXT.items():
    (FIX / name).write_bytes(text.encode("utf-8"))  # exact bytes, no trailing newline
(FIX / "selfcheck" / "round-000001.json.gz").write_bytes(bytes.fromhex(
    "1f8b080000000000020a3d8dc10e82301044ff65ce2542f4d45f318654ba6ac3d235db424208ff6e"
    "8bc6db66e7bd990d5e86047bbd1950f4fd9d651861bbb63578884e333b582c9726adb16156184c21"
    "92fe94b7a4dca7ec32c16eff64db7703a567489994fc17559963393b833406e60333581c07efb268"
    "f55f92475aeb5ef996a53914a1ad54a90d124bc2dc1c45a733f60f339f0682bc000000"
))
EOF
```

Run: `sha256sum site/test/fixtures/selfcheck/round-000001.json.gz`
Expected: `d2a73db83f03573bb2263233c531e841c86ae8973fce5395ee6f9fa3c7c0ed73`.

`site/test/fixtures/judge-golden.json` is the output of `display_command(judge_argv(Path("public"), 72, "test", 697))` and `_download("http://77.216.230.5:8100", 72, <rounds 15..72>, "test", 697)`:

```json
{
  "note": "Copied from ledgerline.selfcheck on 2026-12-11 with the published rounds of that day.",
  "round": 72,
  "rounds": [15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72],
  "publicUrl": "http://77.216.230.5:8100",
  "command": "ledgerline recompute --chain --network test --netuid 697 --public public --round 72",
  "recipe": "U=http://77.216.230.5:8100\nmkdir -p public/rounds\ncurl -fsS -o public/rounds/index.json \"$U/rounds/index.json\"\nfor n in 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 43 44 45 46 47 48 49 50 51 52 53 54 55 56 57 58 59 60 61 62 63 64 65 66 67 68 69 70 71 72; do\n  f=$(printf \"round-%06d.json.gz\" \"$n\")\n  curl -fsS -o \"public/rounds/$f\" \"$U/rounds/$f\"\ndone\nledgerline recompute --chain --network test --netuid 697 --public public --round 72"
}
```

- [ ] **Step 3: The failing tests**

`site/test/fetch-json.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { decodeJson, FetchError, fetchBytes, fetchJson } from "@/lib/fetch-json";

const respond = (body: BodyInit | null, init: ResponseInit = {}) =>
  (async () => new Response(body, init)) as unknown as typeof fetch;

describe("fetchBytes", () => {
  it("returns the body, and null for a 404", async () => {
    expect(await fetchJson("http://x/a.json", { fetchImpl: respond('{"a":1}') })).toEqual({ a: 1 });
    expect(await fetchBytes("http://x/a.json", { fetchImpl: respond("no", { status: 404 }) })).toBeNull();
  });

  it("refuses other statuses", async () => {
    await expect(fetchBytes("http://x", { fetchImpl: respond("x", { status: 503 }) })).rejects.toThrow("HTTP 503");
  });

  it("refuses a body over the cap, declared or streamed", async () => {
    const declared = respond("x", { headers: { "content-length": "3000001" } });
    await expect(fetchBytes("http://x", { fetchImpl: declared, maxBytes: 3_000_000 })).rejects.toThrow(FetchError);
    const chunks = new ReadableStream<Uint8Array>({
      pull(c) {
        c.enqueue(new Uint8Array(64 * 1024));
      },
    });
    await expect(fetchBytes("http://x", { fetchImpl: respond(chunks), maxBytes: 1_000_000 })).rejects.toThrow(
      "larger than 1000000 bytes",
    );
  });

  it("gives up at the deadline, also in the middle of the body", async () => {
    const slow = (async (_url: string, init: RequestInit) => {
      const body = new ReadableStream<Uint8Array>({
        start(c) {
          c.enqueue(new Uint8Array(1)); // one byte, then nothing until the abort
          init.signal?.addEventListener("abort", () => c.error(new Error("aborted")));
        },
      });
      return new Response(body);
    }) as unknown as typeof fetch;
    await expect(fetchBytes("http://x", { fetchImpl: slow, timeoutMs: 50 })).rejects.toThrow("no answer within 0.05 s");
  });

  it("reports an unreachable host without the underlying error text", async () => {
    const down = (async () => {
      throw new TypeError("fetch failed: ECONNREFUSED 127.0.0.1:9");
    }) as unknown as typeof fetch;
    await expect(fetchBytes("http://x", { fetchImpl: down })).rejects.toThrow("not reachable");
  });
});

it("refuses bodies that are not JSON (NaN, broken UTF-8)", () => {
  expect(() => decodeJson(new TextEncoder().encode("NaN"))).toThrow("not valid JSON");
  expect(() => decodeJson(new Uint8Array([0x7b, 0xff, 0x7d]))).toThrow(FetchError);
});
```

`site/test/parse.test.ts`:

```ts
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parseCheck, parseHealth, parseLeaderboard, parseRoundIndex } from "@/lib/parse";

const fixture = (name: string): unknown => JSON.parse(readFileSync(`test/fixtures/${name}`, "utf8"));
const clone = <T>(x: T): T => structuredClone(x);
type Obj = Record<string, unknown>;

describe("parseLeaderboard", () => {
  const real = fixture("leaderboard.json") as Obj; // the VPS's leaderboard.json, 2026-12-11

  it("reads the live file", () => {
    const p = parseLeaderboard(real);
    expect(p.ok).toBe(true);
    if (!p.ok) return;
    expect(p.data.round).toBe(72);
    expect(p.data.weightsStatus).toBe("set");
    expect(p.data.rows).toHaveLength(9);
    expect(p.data.dropped).toBe(0);
    expect(p.data.rows[0]).toMatchObject({ uid: 8, cluster: 2, clusterSize: 4, winnerPool: true, weightU16: 43388 });
    expect(p.data.rows.find((r) => r.uid === 6)?.reasons).toEqual([["body_too_large", 3], ["cap", 5]]);
  });

  it("drops a malformed row and counts it, and ignores unknown fields", () => {
    const x = clone(real);
    const rows = x.rows as Obj[];
    rows[0]!.skill = "0.97"; // a string
    rows[1]!.hotkey = "not-an-ss58-address-not-an-ss58-address-xxxxxxx";
    rows[2]!.median_latency_s = 1e309; // Infinity after JSON.parse
    delete rows[3]!.docs; // missing field
    rows[4]!.valid_docs = 99; // more valid than docs
    rows[5]!.ema_photo = 0.5; // a field this site does not know (Plan 5)
    const p = parseLeaderboard(x);
    expect(p.ok && p.data.dropped).toBe(5);
    expect(p.ok && p.data.rows.map((r) => r.uid)).toEqual([3, 4, 5, 6]);
  });

  it("refuses a file without a round, a non-object and an oversized row list", () => {
    const x = clone(real);
    delete x.round;
    expect(parseLeaderboard(x)).toEqual({ ok: false, reason: "leaderboard.json has no valid round" });
    expect(parseLeaderboard([real]).ok).toBe(false);
    const big = clone(real);
    big.rows = Array.from({ length: 1025 }, () => (real.rows as Obj[])[0]);
    expect(parseLeaderboard(big).ok).toBe(false);
  });
});

describe("parseRoundIndex", () => {
  it("reads the live file in round order and drops bad entries", () => {
    const x = fixture("rounds-index.json") as Obj;
    x["73"] = { end_block: 1, sha256: "XYZ" };
    x["../74"] = { end_block: 1, sha256: "0".repeat(64) };
    const p = parseRoundIndex(x);
    expect(p.ok).toBe(true);
    if (!p.ok) return;
    expect(p.data.entries.map((e) => e.round)).toEqual([70, 71, 72]);
    expect(p.data.entries[2]).toEqual({
      round: 72, endBlock: 8635901, sha256: "944ad5b7e79834810280f6747744ecefc42f587770b9f5471038c787efa3ea04",
    });
    expect(p.data.dropped).toBe(2);
  });
});

describe("parseCheck", () => {
  const names = ["match", "mismatch", "no-verdict"];

  it.each(names)("accepts what selfcheck.run_check wrote (%s)", (name) => {
    const p = parseCheck(fixture(`selfcheck/${name}.check.json`));
    expect(p.ok).toBe(true);
  });

  it("keeps the fields the stamp needs", () => {
    const p = parseCheck(fixture("selfcheck/match.check.json"));
    expect(p.ok && p.data).toMatchObject({
      verdict: "MATCH", attempts: 1, counts: { ok: 1, skip: 1, fail: 0 }, skipped: ["chain_log_hash"],
      logSha256: "d2a73db83f03573bb2263233c531e841c86ae8973fce5395ee6f9fa3c7c0ed73",
    });
  });

  const breakers: [string, (c: Obj) => void][] = [
    ["no counts", (c) => delete c.counts],
    ["another version", (c) => (c.version = "ll-selfcheck/2")],
    ["an unknown verdict", (c) => (c.verdict = "PASS")],
    ["a boolean exit code", (c) => (c.exit_code = true)],
    ["a string duration", (c) => (c.duration_s = "1.0")],
    ["output not a list", (c) => (c.output = "MATCH")],
    ["a number in skipped", (c) => (c.skipped = [1])],
    ["no tool commit", (c) => delete (c.tool as Obj).code_sha],
  ];
  it.each(breakers)("treats a file with %s as absent, as _well_formed does", (_, breakIt) => {
    const c = clone(fixture("selfcheck/match.check.json")) as Obj;
    breakIt(c);
    expect(parseCheck(c).ok).toBe(false);
  });
});

describe("parseHealth", () => {
  it("reads the gateway's /health dict (ledgerline/gateway/app.py)", () => {
    const p = parseHealth({ ok: true, trusted_miners: 2, published_round: 72, budget_left_today: 200 });
    expect(p).toEqual({ ok: true, data: { trustedMiners: 2, publishedRound: 72, budgetLeftToday: 200 } });
    expect(parseHealth({ ok: true, trusted_miners: 2, published_round: null, budget_left_today: 0 }).ok).toBe(true);
    expect(parseHealth({ ok: false }).ok).toBe(false);
    expect(parseHealth({ ok: true, trusted_miners: 2, published_round: 72, budget_left_today: -1 }).ok).toBe(false);
  });
});
```

`site/test/verdict.test.ts`:

```ts
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { describe, expect, it } from "vitest";
import { type Check, parseCheck, parseRoundIndex, type RoundIndex } from "@/lib/parse";
import { type LogDigest, verdictFor } from "@/lib/verdict";

// A round published by validator.logs.publish_due and checked by selfcheck.run_check
// (tests/test_site_contract.py regenerates these files and compares).
const dir = "test/fixtures/selfcheck";
const gz = readFileSync(`${dir}/round-000001.json.gz`);
const sha = (b: Uint8Array) => createHash("sha256").update(b).digest("hex");
const digest: LogDigest = { gzSha256: sha(gz), rawSha256: sha(gunzipSync(gz)) };
const index = ((): RoundIndex => {
  const p = parseRoundIndex(JSON.parse(readFileSync(`${dir}/index.json`, "utf8")));
  if (!p.ok) throw new Error(p.reason);
  return p.data;
})();
const check = (name: string): Check => {
  const p = parseCheck(JSON.parse(readFileSync(`${dir}/${name}.check.json`, "utf8")));
  if (!p.ok) throw new Error(p.reason);
  return p.data;
};

describe("verdictFor", () => {
  it("binds the two hashes the way the VPS does", () => {
    expect(index.entries[0]?.sha256).toBe(digest.rawSha256); // index.json: the gunzipped bytes
    expect(check("match").logSha256).toBe(digest.gzSha256); // check.json: the .json.gz bytes
  });

  it("shows MATCH and MISMATCH only for a result on the current log bytes", () => {
    expect(verdictFor(index, 1, check("match"), digest)).toEqual({
      word: "MATCH", detail: "1 checks ok, 1 skipped, 0 failed; checked 2026-12-12T12:00:00Z",
    });
    expect(verdictFor(index, 1, check("mismatch"), digest).word).toBe("MISMATCH");
  });

  it("is NOT CHECKED for no result, no verdict, other bytes, an unreadable log or an unknown round", () => {
    expect(verdictFor(index, 1, null, digest).word).toBe("NOT CHECKED");
    expect(verdictFor(index, 1, check("no-verdict"), digest)).toEqual({
      word: "NOT CHECKED", detail: "no verdict yet (attempt 1 of 4: exit 3: error: inconclusive: not on chain yet)",
    });
    const stale = { ...check("match"), logSha256: "0".repeat(64) };
    expect(verdictFor(index, 1, stale, digest).detail).toMatch(/other log bytes/);
    expect(verdictFor(index, 1, check("match"), null).word).toBe("NOT CHECKED");
    const swapped = { gzSha256: digest.gzSha256, rawSha256: "f".repeat(64) };
    expect(verdictFor(index, 1, check("match"), swapped).detail).toMatch(/does not match its index/);
    expect(verdictFor(index, 2, check("match"), digest).detail).toBe("round 2 is not in the published index");
  });
});
```

`site/test/judge.test.ts`:

```ts
import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { commandFor, downloadRecipe, logName, stem } from "@/lib/judge";

// The same file is read by tests/test_site_contract.py against ledgerline.selfcheck.
const golden = JSON.parse(readFileSync("test/fixtures/judge-golden.json", "utf8")) as {
  round: number; rounds: number[]; publicUrl: string; command: string; recipe: string;
};

it("prints the judge's command byte for byte as selfcheck.display_command", () => {
  expect(commandFor(golden.round)).toBe(golden.command);
});

it("prints the download recipe byte for byte as selfcheck._download", () => {
  expect(downloadRecipe(golden.round, golden.rounds, golden.publicUrl)).toBe(golden.recipe);
  expect(downloadRecipe(7, [7], "")).toContain("U=http://HOST:8100\n");
});

it("names round files as validator.logs.log_name", () => {
  expect(logName(72)).toBe("round-000072.json.gz");
  expect(stem(72)).toBe("round-000072");
});
```

`site/test/format.test.ts`:

```ts
import { expect, it } from "vitest";
import { ageOf, formatUtc, shortKey, STALE_MS } from "@/lib/format";

it("formats a fetch time in UTC with no locale", () => {
  expect(formatUtc("2026-12-11T10:04:59.900Z")).toBe("2026-12-11 10:04 UTC");
});

it("calls data stale after 10 minutes, not before", () => {
  const at = "2026-12-11T10:00:00Z";
  const t = Date.parse(at);
  expect(ageOf(at, t + 30_000)).toEqual({ text: "less than a minute ago", stale: false });
  expect(ageOf(at, t + STALE_MS)).toEqual({ text: "10 min ago", stale: false });
  expect(ageOf(at, t + STALE_MS + 1000)).toEqual({ text: "10 min ago", stale: true });
  expect(ageOf("garbage", t).stale).toBe(true);
});

it("shortens a hotkey to its ends", () => {
  expect(shortKey("5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD")).toBe("5H3sCU…X18zFD");
});
```

Run: `cd site && npx vitest run`
Expected: FAIL. The 5 files cannot resolve `@/lib/...`.

- [ ] **Step 4: The data layer**

`site/lib/config.ts`:

```ts
/** Deployment settings (spec §8). Server-only: read on each render, never sent to the browser. */

export const NETWORK = "test";
export const NETUID = 697;
export const REPO_URL = "https://github.com/duongnq2798/ledgerline";
export const VPS_DEFAULT = "http://77.216.230.5:8100";

function base(value: string | undefined, fallback: string): string {
  const v = (value ?? fallback).trim().replace(/\/+$/, "");
  if (v === "") return "";
  const u = new URL(v); // a malformed value fails loudly at the first render
  if (u.protocol !== "http:" && u.protocol !== "https:") throw new Error("not an http(s) URL");
  return v;
}

/** The public log server (port 8100): leaderboard.json, rounds/index.json, rounds/*. */
export function vpsUrl(): string {
  return base(process.env.LEDGERLINE_VPS_URL, VPS_DEFAULT);
}

/** The gateway (port 8101). Empty until it is public (Plan 4 Gate 4): "not open yet", no fetch. */
export function gatewayUrl(): string {
  return base(process.env.LEDGERLINE_GATEWAY_URL, "");
}

/** The GitHub link is shown only once the repository is public. */
export function repoPublic(): boolean {
  return process.env.LEDGERLINE_REPO_PUBLIC === "1";
}

/** Absolute base for the Open Graph image URL: the production domain on Vercel (the variable
 * Vercel sets), localhost elsewhere. */
export function siteOrigin(): URL {
  const host = process.env.VERCEL_PROJECT_PRODUCTION_URL;
  return new URL(host ? `https://${host}` : `http://localhost:${process.env.PORT ?? 3000}`);
}
```

`site/lib/fetch-json.ts`:

```ts
/** Bounded HTTP reads from the VPS (spec §6): a deadline, a byte cap, no redirects. */

export class FetchError extends Error {}

export interface FetchOptions {
  timeoutMs?: number;
  maxBytes?: number;
  fetchImpl?: typeof fetch;
}

/** The body of `url`, or null for a 404. Throws FetchError for anything else that is not a 200
 * within `timeoutMs` and `maxBytes` (the deadline covers the body too). */
export async function fetchBytes(
  url: string,
  { timeoutMs = 5000, maxBytes = 2_000_000, fetchImpl = fetch }: FetchOptions = {},
): Promise<Uint8Array | null> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetchImpl(url, { signal: ctrl.signal, cache: "no-store", redirect: "error" });
    if (res.status === 404) {
      await res.body?.cancel();
      return null;
    }
    if (!res.ok) {
      await res.body?.cancel();
      throw new FetchError(`HTTP ${res.status}`);
    }
    if (Number(res.headers.get("content-length") ?? "0") > maxBytes) {
      await res.body?.cancel();
      throw new FetchError(`larger than ${maxBytes} bytes`);
    }
    if (res.body === null) return new Uint8Array();
    const reader = res.body.getReader();
    const parts: Uint8Array[] = [];
    let size = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > maxBytes) {
        await reader.cancel();
        throw new FetchError(`larger than ${maxBytes} bytes`);
      }
      parts.push(value);
    }
    const out = new Uint8Array(size);
    let at = 0;
    for (const p of parts) {
      out.set(p, at);
      at += p.byteLength;
    }
    return out;
  } catch (e) {
    if (e instanceof FetchError) throw e;
    throw new FetchError(ctrl.signal.aborted ? `no answer within ${timeoutMs / 1000} s` : "not reachable");
  } finally {
    clearTimeout(timer);
  }
}

/** UTF-8 JSON from bytes; throws FetchError when it is not. */
export function decodeJson(body: Uint8Array): unknown {
  try {
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(body));
  } catch {
    throw new FetchError("not valid JSON");
  }
}

/** `fetchBytes` then `decodeJson`; null for a 404. */
export async function fetchJson(url: string, opts: FetchOptions = {}): Promise<unknown> {
  const body = await fetchBytes(url, opts);
  return body === null ? null : decodeJson(body);
}
```

`site/lib/parse.ts`:

```ts
/** Hand-written parsers for the VPS's JSON (spec §6). Each returns {ok:true,data} or
 * {ok:false,reason}; unknown fields are ignored; a malformed row is dropped and counted. */

export type Parsed<T> = { ok: true; data: T } | { ok: false; reason: string };

export interface LeaderboardRow {
  uid: number;
  hotkey: string;
  coldkey: string;
  cluster: number | null;
  clusterSize: number | null;
  winnerPool: boolean;
  skill: number;
  emaSyn: number;
  rounds: number;
  medianLatencyS: number | null;
  weightU16: number | null;
  docs: number;
  validDocs: number;
  reasons: [string, number][];
}

export interface Leaderboard {
  round: number;
  weightsStatus: string;
  rows: LeaderboardRow[];
  dropped: number;
}

export interface IndexEntry {
  round: number;
  endBlock: number;
  sha256: string;
}

export interface RoundIndex {
  entries: IndexEntry[]; // ascending by round
  dropped: number;
}

/** The fields of ledgerline.selfcheck's check.json that the site shows ("output" is checked for
 * shape, as selfcheck._well_formed does, and then dropped). */
export interface Check {
  logSha256: string;
  verdict: "MATCH" | "MISMATCH" | null;
  exitCode: number | null;
  checkedAt: string;
  durationS: number;
  attempts: number;
  error: string | null;
  counts: { ok: number; skip: number; fail: number };
  tool: { ledgerline: string; codeSha: string };
  command: string[];
  failed: string[];
  skipped: string[];
}

export interface Health {
  trustedMiners: number;
  publishedRound: number | null;
  budgetLeftToday: number;
}

export const CHECK_VERSION = "ll-selfcheck/1";
export const MAX_ROWS = 1024;
export const MAX_ROUNDS = 100_000;
const SS58 = /^[1-9A-HJ-NP-Za-km-z]{47,48}$/;
const HEX64 = /^[0-9a-f]{64}$/;
const ROUND_KEY = /^\d{1,9}$/;

type Obj = Record<string, unknown>;
const isObj = (x: unknown): x is Obj => typeof x === "object" && x !== null && !Array.isArray(x);
const isInt = (x: unknown): x is number => typeof x === "number" && Number.isSafeInteger(x);
const isNum = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
const isStr = (x: unknown, max: number): x is string => typeof x === "string" && x.length <= max;
const inRange = (x: unknown, lo: number, hi: number): x is number => isNum(x) && x >= lo && x <= hi;
const intIn = (x: unknown, lo: number, hi: number): x is number => isInt(x) && x >= lo && x <= hi;
const strList = (x: unknown): x is string[] => Array.isArray(x) && x.every((s) => typeof s === "string");

function row(r: unknown): LeaderboardRow | null {
  if (!isObj(r)) return null;
  const { uid, hotkey, coldkey, cluster, cluster_size, winner_pool, skill, ema_syn, rounds } = r;
  const { median_latency_s, weight_u16, docs, valid_docs, reasons } = r;
  if (!intIn(uid, 0, 65535) || !isStr(hotkey, 48) || !SS58.test(hotkey)) return null;
  if (!isStr(coldkey, 48) || (coldkey !== "" && !SS58.test(coldkey))) return null;
  if (!(cluster === null || intIn(cluster, 1, MAX_ROWS))) return null;
  if (!(cluster_size === null || intIn(cluster_size, 1, MAX_ROWS))) return null;
  if (typeof winner_pool !== "boolean" || !inRange(skill, 0, 1) || !inRange(ema_syn, 0, 1)) return null;
  if (!intIn(rounds, 0, 10_000_000) || !(median_latency_s === null || inRange(median_latency_s, 0, 3600)))
    return null;
  if (!(weight_u16 === null || intIn(weight_u16, 0, 65535))) return null;
  if (!intIn(docs, 0, 10_000) || !intIn(valid_docs, 0, docs) || !isObj(reasons)) return null;
  const why = Object.entries(reasons);
  if (why.length > 32 || !why.every(([k, v]) => k.length <= 64 && intIn(v, 0, 10_000))) return null;
  return {
    uid, hotkey, coldkey, cluster, clusterSize: cluster_size, winnerPool: winner_pool, skill,
    emaSyn: ema_syn, rounds, medianLatencyS: median_latency_s, weightU16: weight_u16, docs,
    validDocs: valid_docs, reasons: (why as [string, number][]).sort(([a], [b]) => (a < b ? -1 : 1)),
  };
}

export function parseLeaderboard(x: unknown): Parsed<Leaderboard> {
  if (!isObj(x)) return { ok: false, reason: "leaderboard.json is not an object" };
  const { round, weights_status, rows } = x;
  if (!intIn(round, 0, 1e9)) return { ok: false, reason: "leaderboard.json has no valid round" };
  if (!isStr(weights_status, 64)) return { ok: false, reason: "leaderboard.json has no weights_status" };
  if (!Array.isArray(rows) || rows.length > MAX_ROWS)
    return { ok: false, reason: "leaderboard.json rows are missing or too many" };
  const good = rows.map(row).filter((r): r is LeaderboardRow => r !== null);
  good.sort((a, b) => b.skill - a.skill || a.uid - b.uid); // as validator.logs.leaderboard_rows
  return { ok: true, data: { round, weightsStatus: weights_status, rows: good, dropped: rows.length - good.length } };
}

export function parseRoundIndex(x: unknown): Parsed<RoundIndex> {
  if (!isObj(x)) return { ok: false, reason: "rounds/index.json is not an object" };
  const keys = Object.keys(x);
  if (keys.length > MAX_ROUNDS) return { ok: false, reason: "rounds/index.json is too large" };
  const entries: IndexEntry[] = [];
  for (const k of keys) {
    const v = x[k];
    if (!ROUND_KEY.test(k) || !isObj(v)) continue;
    if (!intIn(v.end_block, 0, 1e12) || !isStr(v.sha256, 64) || !HEX64.test(v.sha256)) continue;
    entries.push({ round: Number(k), endBlock: v.end_block, sha256: v.sha256 });
  }
  entries.sort((a, b) => a.round - b.round);
  return { ok: true, data: { entries, dropped: keys.length - entries.length } };
}

/** Accepts exactly what ledgerline.selfcheck._well_formed accepts (one difference JSON forces:
 * Python tells 1.0 from 1, JavaScript cannot, so an integer field written as 1.0 passes here). */
export function parseCheck(x: unknown): Parsed<Check> {
  const bad = (what: string): Parsed<Check> => ({ ok: false, reason: `check.json: ${what}` });
  if (!isObj(x) || x.version !== CHECK_VERSION) return bad("not an ll-selfcheck/1 result");
  const verdict = x.verdict ?? null;
  const exitCode = x.exit_code ?? null;
  const error = x.error ?? null;
  const { log_sha256, checked_at, duration_s, attempts, counts, tool } = x;
  if (typeof log_sha256 !== "string") return bad("log_sha256");
  if (verdict !== null && verdict !== "MATCH" && verdict !== "MISMATCH") return bad("verdict");
  if (exitCode !== null && !isInt(exitCode)) return bad("exit_code");
  if (typeof checked_at !== "string" || !isNum(duration_s) || !isInt(attempts)) return bad("times");
  if (error !== null && typeof error !== "string") return bad("error");
  if (!isObj(counts) || !isInt(counts.ok) || !isInt(counts.skip) || !isInt(counts.fail))
    return bad("counts");
  if (!isObj(tool) || typeof tool.ledgerline !== "string" || typeof tool.code_sha !== "string")
    return bad("tool");
  const { command, failed, skipped, output } = x;
  if (!strList(command) || !strList(failed) || !strList(skipped) || !strList(output)) return bad("lists");
  return {
    ok: true,
    data: {
      logSha256: log_sha256, verdict, exitCode, checkedAt: checked_at, durationS: duration_s,
      attempts, error, counts: { ok: counts.ok, skip: counts.skip, fail: counts.fail },
      tool: { ledgerline: tool.ledgerline, codeSha: tool.code_sha }, command, failed, skipped,
    },
  };
}

export function parseHealth(x: unknown): Parsed<Health> {
  if (!isObj(x) || x.ok !== true) return { ok: false, reason: "/health did not say ok" };
  const { trusted_miners, published_round, budget_left_today } = x;
  if (!intIn(trusted_miners, 0, 1000) || !intIn(budget_left_today, 0, 1_000_000))
    return { ok: false, reason: "/health fields are malformed" };
  if (!(published_round === null || intIn(published_round, 0, 1e9)))
    return { ok: false, reason: "/health published_round is malformed" };
  return {
    ok: true,
    data: { trustedMiners: trusted_miners, publishedRound: published_round, budgetLeftToday: budget_left_today },
  };
}
```

`site/lib/verdict.ts`:

```ts
/** The stamp rule. The site never derives a verdict: it shows the one in the round's check.json
 * only when that result is for the current bytes of the round's log, exactly as
 * ledgerline.selfcheck.badge(current_check(...)) does on the VPS's own round pages. */

import type { Check, RoundIndex } from "./parse";

export const MAX_ATTEMPTS = 4; // ledgerline.selfcheck.MAX_ATTEMPTS

/** sha256 of the published round-NNNNNN.json.gz bytes (what check.json's log_sha256 is) and of
 * its gunzipped bytes (what rounds/index.json's sha256 is). */
export interface LogDigest {
  gzSha256: string;
  rawSha256: string;
}

export type StampWord = "MATCH" | "MISMATCH" | "NOT CHECKED";

export interface Stamp {
  word: StampWord;
  detail: string;
}

export function verdictFor(index: RoundIndex, i: number, check: Check | null, digest: LogDigest | null): Stamp {
  const none = (detail: string): Stamp => ({ word: "NOT CHECKED", detail });
  const entry = index.entries.find((e) => e.round === i);
  if (entry === undefined) return none(`round ${i} is not in the published index`);
  if (check === null) return none("not checked yet: the validator's self-check has no result for this round");
  if (digest === null) return none("not confirmed: the round's log could not be read to compare its hash");
  if (digest.rawSha256 !== entry.sha256) return none("not confirmed: the published log does not match its index entry");
  if (check.logSha256 !== digest.gzSha256) return none("not checked yet: the stored result is for other log bytes");
  if (check.verdict === null)
    return none(`no verdict yet (attempt ${check.attempts} of ${MAX_ATTEMPTS}: ${check.error ?? "no error recorded"})`);
  const n = check.counts;
  return {
    word: check.verdict,
    detail: `${n.ok} checks ok, ${n.skip} skipped, ${n.fail} failed; checked ${check.checkedAt}`,
  };
}
```

`site/lib/judge.ts`:

```ts
/** The judge's commands, byte-identical to ledgerline.selfcheck (pinned in both languages by
 * test/fixtures/judge-golden.json). */

import { NETUID, NETWORK } from "./config";

export const WINDOW = 50; // ledgerline.selfcheck.WINDOW: recompute reads the rounds in (i - 50, i]

export function logName(i: number): string {
  return `round-${String(i).padStart(6, "0")}.json.gz`;
}

export function stem(i: number): string {
  return logName(i).slice(0, -".json.gz".length);
}

/** " ".join(display_command(judge_argv(Path("public"), i, "test", 697))) */
export function commandFor(i: number): string {
  return `ledgerline recompute --chain --network ${NETWORK} --netuid ${NETUID} --public public --round ${i}`;
}

/** selfcheck._download(public_url, i, rounds, "test", 697); `rounds` ascending. */
export function downloadRecipe(i: number, rounds: readonly number[], publicUrl: string): string {
  const need = rounds.filter((j) => i - WINDOW < j && j <= i).join(" ");
  return [
    `U=${publicUrl || "http://HOST:8100"}`,
    "mkdir -p public/rounds",
    'curl -fsS -o public/rounds/index.json "$U/rounds/index.json"',
    `for n in ${need}; do`,
    '  f=$(printf "round-%06d.json.gz" "$n")',
    '  curl -fsS -o "public/rounds/$f" "$U/rounds/$f"',
    "done",
    commandFor(i),
  ].join("\n");
}
```

`site/lib/format.ts`:

```ts
/** Formatting shared by server and client components. No locale APIs: the same text on every
 * machine. */

const pad = (n: number) => String(n).padStart(2, "0");

/** "2026-12-11 10:04 UTC" */
export function formatUtc(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())} UTC`;
}

export const STALE_MS = 10 * 60 * 1000;

/** Relative age of a fetch, and whether it is stale (spec §6: older than 10 minutes). */
export function ageOf(iso: string, nowMs: number): { text: string; stale: boolean } {
  const ms = nowMs - new Date(iso).getTime();
  if (!Number.isFinite(ms)) return { text: "age unknown", stale: true };
  const min = Math.max(0, Math.floor(ms / 60_000));
  const text = min < 1 ? "less than a minute ago" : min < 120 ? `${min} min ago` : `${Math.floor(min / 60)} h ago`;
  return { text, stale: ms > STALE_MS };
}

/** First 6 and last 6 characters of a key: "5H3sCU…X18zFD". The full value is always beside it. */
export function shortKey(key: string): string {
  return key.length <= 14 ? key : `${key.slice(0, 6)}…${key.slice(-6)}`;
}

export function shortSha(sha: string): string {
  return sha.slice(0, 8);
}

/** 4 decimals, as the validator's own leaderboard page prints skill and EMA. */
export function fixed4(x: number): string {
  return x.toFixed(4);
}
```

- [ ] **Step 5: Tests pass, types check**

Run: `cd site && npx vitest run && npx tsc --noEmit`
Expected: `Test Files  5 passed (5)`, `Tests  32 passed (32)`; `tsc` prints nothing.

- [ ] **Step 6: The Python side of the contract**

`tests/test_site_contract.py`:

```python
"""The public site (site/) restates the self-check's command, download recipe and check.json
format. These tests fail when the site's copies (site/test/fixtures) drift from the Python code
(Plan 6 D18)."""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from ledgerline import selfcheck as sc
from ledgerline.validator.logs import publish_due, write_log

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
FIX = SITE / "test" / "fixtures"
NOW = dt.datetime(2026, 12, 12, 12, 0, tzinfo=dt.UTC)


def test_judge_command_and_recipe_match_selfcheck():
    g = json.loads((FIX / "judge-golden.json").read_text(encoding="utf-8"))
    argv = sc.judge_argv(Path("public"), g["round"], "test", 697)
    assert " ".join(sc.display_command(argv)) == g["command"]
    assert sc._download(g["publicUrl"], g["round"], g["rounds"], "test", 697) == g["recipe"]
    assert sc.WINDOW == 50  # site/lib/judge.ts WINDOW


def _published_round_one(tmp_path: Path) -> Path:
    lg = {"version": "ll-round/3", "round": 1, "end_block": 100, "formula": "v4-syn-llr",
          "validator": {"hotkey": "vali", "uid": 0}, "registered": [], "docs": [],
          "miners": [], "skills": {}, "post_state": {"miners": {}}}
    write_log(tmp_path / "rounds", lg)
    publish_due(tmp_path / "rounds", tmp_path / "public", current_block=10**9, tempo=10)
    return tmp_path / "public"


RUNS = {
    "match": (0, ("round 1 formula v4-syn-llr\n  ok   rescore\n"
                  "  skip chain_log_hash: older round\nMATCH\n"), ""),
    "mismatch": (1, "round 1 formula v4-syn-llr\n  FAIL u16: differs\nMISMATCH\n", ""),
    "no-verdict": (3, "", "error: inconclusive: not on chain yet\n"),
}


def test_published_fixtures_are_what_the_validator_writes(tmp_path):
    pub = _published_round_one(tmp_path)
    fix = FIX / "selfcheck"
    assert (pub / "rounds" / "index.json").read_bytes() == (fix / "index.json").read_bytes()
    # gzip bytes depend on the zlib build, so compare what they hold
    gz = "round-000001.json.gz"
    assert gzip.decompress((pub / "rounds" / gz).read_bytes()) == gzip.decompress(
        (fix / gz).read_bytes())


@pytest.mark.parametrize("name", sorted(RUNS))
def test_check_fixtures_are_what_run_check_writes(tmp_path, name):
    pub = _published_round_one(tmp_path)
    code, out, err = RUNS[name]

    def runner(argv, **kw):
        return subprocess.CompletedProcess(argv, code, out, err)

    got = sc.run_check(pub, 1, sc.recompute_argv(pub, 1, "test", 697), code_sha="f53fc05",
                       runner=runner, now=lambda: NOW)
    fix = FIX / "selfcheck"
    want = json.loads((fix / f"{name}.check.json").read_text(encoding="utf-8"))
    got["tool"]["ledgerline"] = want["tool"]["ledgerline"]  # the package version moves on
    skip = ("duration_s", "log_sha256")
    assert {k: v for k, v in got.items() if k not in skip} == {
        k: v for k, v in want.items() if k not in skip}
    assert got["log_sha256"] == sc.log_sha256(pub, 1)  # the gzip file's own sha256 ...
    gz = (fix / "round-000001.json.gz").read_bytes()
    assert want["log_sha256"] == hashlib.sha256(gz).hexdigest()  # ... in the fixture too
    assert want["version"] == sc.VERSION and sc.MAX_ATTEMPTS == 4  # site/lib/parse.ts, verdict.ts
```

Run: `uv run pytest tests/test_site_contract.py -q && uv run ruff check tests/test_site_contract.py`
Expected: `5 passed`; `All checks passed!`

- [ ] **Step 7: Commit**

```bash
git add site/package.json site/package-lock.json site/tsconfig.json site/vitest.config.mts \
  site/.gitignore site/lib/config.ts site/lib/fetch-json.ts site/lib/parse.ts \
  site/lib/verdict.ts site/lib/judge.ts site/lib/format.ts site/test/fetch-json.test.ts \
  site/test/parse.test.ts site/test/verdict.test.ts site/test/judge.test.ts \
  site/test/format.test.ts site/test/fixtures/leaderboard.json \
  site/test/fixtures/rounds-index.json site/test/fixtures/judge-golden.json \
  site/test/fixtures/selfcheck/index.json site/test/fixtures/selfcheck/round-000001.json.gz \
  site/test/fixtures/selfcheck/match.check.json site/test/fixtures/selfcheck/mismatch.check.json \
  site/test/fixtures/selfcheck/no-verdict.check.json tests/test_site_contract.py
git commit -m "site: scaffold and the pure data layer (parsers, stamp rule, recipe)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Brand foundation: tokens, type, header and footer, headers, contrast, OG

**Files:**
- Create: `site/app/globals.css`, `site/scripts/contrast.mjs`
- Create: `site/assets/fonts/instrument-serif-latin-400-normal.woff`, `inter-latin-500-normal.woff`, `jetbrains-mono-latin-500-normal.woff`, `OFL-instrument-serif.txt`, `OFL-inter.txt`, `OFL-jetbrains-mono.txt` (copied, Step 2)
- Create: `site/next.config.ts`, `site/app/layout.tsx`, `site/app/icon.svg`, `site/app/not-found.tsx`, `site/app/opengraph-image.tsx`
- Create: `site/components/Mark.tsx`, `SiteHeader.tsx`, `SiteHeader.module.css`, `SiteFooter.tsx`, `SiteFooter.module.css`, `PageHead.tsx`, `PageHead.module.css`

**Interfaces:**
- **Consumes:** `siteOrigin`, `repoPublic`, `REPO_URL` and `vpsUrl` from `@/lib/config` (Task 1).
- **Produces:**
  - CSS tokens `--ink`, `--ink-raised`, `--paper`, `--paper-2`, `--paper-3`, `--rule`, `--rule-strong`, `--verified`, `--mismatch`, `--pending` (dark in `:root`, light in `@media (prefers-color-scheme: light)`), plus `--serif`, `--sans` and `--mono`;
  - global classes `.wrap`, `.section`, `.lead`, `.muted`, `.small`, `.num`, `.visually-hidden` and `.skip`;
  - components `Mark({size})`, `SiteHeader({current: Section})` (`Section = "home" | "leaderboard" | "rounds" | "verify" | "try"`), `SiteFooter()` and `PageHead({title, children})`.
  - Task 6's `test_tokens_equal_the_site` parses `globals.css`, so keep one `--name: value;` per line in both theme blocks.

- [ ] **Step 1: Tokens and the contrast gate**

`site/app/globals.css`:

```css
/* Ledgerline "audit ledger" tokens (spec 2026-12-11 §4). ledgerline/brand.py holds the same
   values for the VPS pages; tests/test_brand.py compares the two, and scripts/contrast.mjs
   checks every text/background pair below in both themes. One declaration per line. */
:root {
  color-scheme: dark;
  --ink: #0E100F;
  --ink-raised: #151816;
  --paper: #ECE8DF;
  --paper-2: rgba(236, 232, 223, 0.68);
  --paper-3: rgba(236, 232, 223, 0.50);
  --rule: rgba(236, 232, 223, 0.09);
  --rule-strong: rgba(236, 232, 223, 0.42);
  --verified: #7FD6A8;
  --mismatch: #FF6B6B;
  --pending: #E8B55B;
}

@media (prefers-color-scheme: light) {
  :root {
    color-scheme: light;
    --ink: #F6F3EC;
    --ink-raised: #FFFFFF;
    --paper: #151816;
    --paper-2: rgba(21, 24, 22, 0.70);
    --paper-3: rgba(21, 24, 22, 0.64);
    --rule: rgba(21, 24, 22, 0.10);
    --rule-strong: rgba(21, 24, 22, 0.50);
    --verified: #1E7A4C;
    --mismatch: #B42318;
    --pending: #8A5A00;
  }
}

:root {
  --serif: var(--font-display), ui-serif, Georgia, serif;
  --sans: var(--font-ui), system-ui, sans-serif;
  --mono: var(--font-mono), ui-monospace, Menlo, Consolas, monospace;
  --text-xs: 0.8125rem; /* 13 */
  --text-sm: 0.9375rem; /* 15 */
  --text-md: 1.0625rem; /* 17 */
  --text-lg: 1.375rem; /* 22 */
  --text-xl: 2rem; /* 32 */
  --text-2xl: clamp(2.25rem, 1.6rem + 2.6vw, 3rem); /* 36 -> 48 */
  --text-3xl: clamp(2.75rem, 1.9rem + 3.6vw, 4rem); /* 44 -> 64 */
  --quick: 150ms;
}

*,
*::before,
*::after {
  box-sizing: border-box;
}

html {
  background: var(--ink);
  color: var(--paper);
  font-family: var(--sans);
  -webkit-text-size-adjust: 100%;
  scroll-padding-top: 1rem;
}

body {
  margin: 0;
  font-size: var(--text-md);
  line-height: 1.6;
  font-feature-settings: "cv11", "ss01";
}

h1,
h2,
h3 {
  margin: 0;
  font-weight: 500;
  line-height: 1.15;
  text-wrap: balance;
}

h1 {
  font-size: var(--text-2xl);
  letter-spacing: -0.015em;
}

h2 {
  font-size: var(--text-xl);
  letter-spacing: -0.01em;
}

h3 {
  font-size: var(--text-lg);
}

p {
  margin: 0;
  max-width: 66ch;
  text-wrap: pretty;
}

a {
  color: inherit;
  text-decoration-color: var(--rule-strong);
  text-underline-offset: 0.2em;
  transition: text-decoration-color var(--quick);
}

a:hover {
  text-decoration-color: currentColor;
}

:focus-visible {
  outline: 2px solid var(--paper);
  outline-offset: 3px;
  border-radius: 2px;
}

code,
pre,
kbd {
  font-family: var(--mono);
  font-size: 0.92em;
  font-variant-numeric: tabular-nums;
  font-variant-ligatures: none;
}

.num {
  font-family: var(--mono);
  font-variant-numeric: tabular-nums;
}

.wrap {
  width: min(72rem, 100% - 2rem);
  margin-inline: auto;
}

@media (min-width: 40rem) {
  .wrap {
    width: min(72rem, 100% - 3rem);
  }
}

.section {
  border-top: 1px solid var(--rule);
  padding-block: 3rem;
  display: grid;
  gap: 1.25rem;
}

@media (min-width: 48rem) {
  .section {
    padding-block: 4rem;
  }
}

.lead {
  font-size: var(--text-lg);
  line-height: 1.5;
  color: var(--paper-2);
}

.muted {
  color: var(--paper-2);
}

.small {
  font-size: var(--text-sm);
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: -1px;
  padding: 0;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
  border: 0;
}

.skip {
  position: absolute;
  left: 1rem;
  top: -4rem;
  padding: 0.5rem 0.75rem;
  background: var(--paper);
  color: var(--ink);
  z-index: 10;
}

.skip:focus {
  top: 1rem;
}

@media (prefers-reduced-motion: reduce) {
  *,
  *::before,
  *::after {
    animation: none !important;
    transition: none !important;
  }
}
```

`site/scripts/contrast.mjs`:

```js
// WCAG 2.2 contrast of every text/background pair the site's CSS uses, in both themes (spec §3.6,
// §4: "a token that fails its use is changed, not excused"). Reads the tokens from
// app/globals.css; translucent tokens are blended over the background they sit on.
// Exit 1 on any failure.
import { readFileSync } from "node:fs";

const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");

function tokens(block) {
  const out = {};
  for (const m of block.matchAll(/--([a-z0-9-]+):\s*([^;]+);/g)) out[m[1]] = m[2].trim();
  return out;
}

const dark = tokens(css.slice(css.indexOf(":root {"), css.indexOf("}")));
const lightStart = css.indexOf("@media (prefers-color-scheme: light)");
const light = { ...dark, ...tokens(css.slice(lightStart, css.indexOf("}", lightStart))) };

function rgba(value) {
  const hex = value.match(/^#([0-9a-f]{6})$/i);
  if (hex) return [0, 2, 4].map((k) => parseInt(hex[1].slice(k, k + 2), 16)).concat(1);
  const fn = value.match(/^rgba\((\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\)$/);
  if (fn) return fn.slice(1).map(Number);
  throw new Error(`unsupported colour ${value}`);
}

function over([r, g, b, a], [R, G, B]) {
  return [r * a + R * (1 - a), g * a + G * (1 - a), b * a + B * (1 - a)];
}

function luminance(rgb) {
  const [r, g, b] = rgb.map((c) => {
    const s = c / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function ratio(fg, bg) {
  const [a, b] = [luminance(fg), luminance(bg)].sort((x, y) => y - x);
  return (a + 0.05) / (b + 0.05);
}

// [foreground, background, minimum, use]
const TEXT = 4.5; // body and small text
const UI = 3; // borders of controls, the focus ring (WCAG 1.4.11)
const pairs = [];
for (const bg of ["ink", "ink-raised"]) {
  for (const fg of ["paper", "paper-2", "paper-3", "verified", "mismatch", "pending"]) {
    pairs.push([fg, bg, TEXT, "text"]);
  }
  pairs.push(["rule-strong", bg, UI, "control border"]);
  pairs.push(["paper", bg, UI, "focus ring"]);
}
pairs.push(["ink", "paper", TEXT, "primary button label"]);

let failed = 0;
for (const [name, theme] of [["dark", dark], ["light", light]]) {
  for (const [fg, bg, min, use] of pairs) {
    const base = rgba(theme[bg]);
    const r = ratio(over(rgba(theme[fg]), base), base);
    const ok = r >= min;
    if (!ok) failed += 1;
    console.log(`${ok ? "ok  " : "FAIL"} ${name.padEnd(5)} --${fg} on --${bg}: ${r.toFixed(2)} (>= ${min}, ${use})`);
  }
}
if (failed) {
  console.error(`${failed} pair(s) below their minimum`);
  process.exit(1);
}
```

Run: `cd site && npm run contrast`
Expected: 34 lines, all starting `ok`, and exit 0. Among them:
- `ok   dark  --paper-3 on --ink: 4.57 (>= 4.5, text)`
- `ok   light --paper-3 on --ink-raised: 5.36 (>= 4.5, text)`
- `ok   light --rule-strong on --ink-raised: 3.40 (>= 3, control border)`

To see the gate fail, set light `--paper-3` back to the spec's `.55` and rerun. It reports `FAIL light --paper-3 on --ink: 3.86` and exits 1. Restore `.64`.

- [ ] **Step 2: Fonts for the OG image (D10)**

```bash
cd site
mkdir -p assets/fonts
cp node_modules/@fontsource/instrument-serif/files/instrument-serif-latin-400-normal.woff assets/fonts/
cp node_modules/@fontsource/inter/files/inter-latin-500-normal.woff assets/fonts/
cp node_modules/@fontsource/jetbrains-mono/files/jetbrains-mono-latin-500-normal.woff assets/fonts/
cp node_modules/@fontsource/instrument-serif/LICENSE assets/fonts/OFL-instrument-serif.txt
cp node_modules/@fontsource/inter/LICENSE assets/fonts/OFL-inter.txt
cp node_modules/@fontsource/jetbrains-mono/LICENSE assets/fonts/OFL-jetbrains-mono.txt
wc -c assets/fonts/*.woff
```

Expected sizes: 18336 (`instrument-serif-latin-400-normal.woff`), 31284 (`inter-latin-500-normal.woff`), 28208 (`jetbrains-mono-latin-500-normal.woff`). Each licence file is the SIL Open Font License 1.1 text of its family.

- [ ] **Step 3: Headers, layout, mark and the shared chrome**

`site/next.config.ts` (D12):

```ts
import type { NextConfig } from "next";

// Spec §8. Scripts stay 'unsafe-inline', not nonce-based: a nonce makes every page render per
// request and defeats the 60 s cache. The site injects no user content and loads no third-party
// script, so the inline scripts are Next.js's own (the RSC payload pushes, self.__next_f, and
// the bootstrap). `next dev` also needs 'unsafe-eval' for React's debugging tools.
const dev = process.env.NODE_ENV !== "production";
const csp = [
  "default-src 'self'",
  "img-src 'self' data:",
  "style-src 'self' 'unsafe-inline'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "frame-ancestors 'none'",
  "base-uri 'none'",
  "form-action 'none'",
].join("; ");

const nextConfig: NextConfig = {
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};

export default nextConfig;
```

`site/app/layout.tsx`:

```tsx
import type { Metadata, Viewport } from "next";
import { Instrument_Serif, Inter, JetBrains_Mono } from "next/font/google";
import { siteOrigin } from "@/lib/config";
import "./globals.css";

// Self-hosted at build time by next/font: no request reaches Google from a visitor's browser.
const display = Instrument_Serif({ weight: "400", subsets: ["latin"], display: "swap", variable: "--font-display" });
const ui = Inter({ weight: ["400", "500"], subsets: ["latin"], display: "swap", variable: "--font-ui" });
const mono = JetBrains_Mono({ weight: ["400", "500"], subsets: ["latin"], display: "swap", variable: "--font-mono" });

export const metadata: Metadata = {
  metadataBase: siteOrigin(),
  title: { default: "Ledgerline: every extraction has a receipt", template: "%s | Ledgerline" },
  description:
    "A Bittensor subnet (testnet, netuid 697) where miners turn photos of invoices and receipts into JSON. Every score can be recomputed from the published logs.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#0E100F" },
    { media: "(prefers-color-scheme: light)", color: "#F6F3EC" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${display.variable} ${ui.variable} ${mono.variable}`}>
      <body>{children}</body>
    </html>
  );
}
```

`site/app/icon.svg` (the mark on a rounded ink square, legible at 16 px):

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16" rx="3" fill="#0E100F"/><rect x="2" y="2" width="12" height="2" fill="#ECE8DF"/><rect x="2" y="7" width="8" height="2" fill="#7FD6A8"/><rect x="2" y="12" width="12" height="2" fill="#ECE8DF"/></svg>
```

`site/components/Mark.tsx`:

```tsx
/** The mark: three rules of a ledger page, the middle one shorter and verified-green (spec §4).
 * Drawn on a 16-unit grid so it stays crisp as a 16 px favicon. Same geometry as app/icon.svg
 * and ledgerline/brand.py MARK_SVG. */
export function Mark({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <rect x="2" y="2" width="12" height="2" fill="currentColor" />
      <rect x="2" y="7" width="8" height="2" fill="var(--verified)" />
      <rect x="2" y="12" width="12" height="2" fill="currentColor" />
    </svg>
  );
}
```

`site/components/SiteHeader.tsx`:

```tsx
import Link from "next/link";
import { REPO_URL, repoPublic } from "@/lib/config";
import { Mark } from "./Mark";
import s from "./SiteHeader.module.css";

export type Section = "home" | "leaderboard" | "rounds" | "verify" | "try";

const LINKS: [Exclude<Section, "home">, string, string][] = [
  ["leaderboard", "/leaderboard", "Leaderboard"],
  ["rounds", "/rounds", "Rounds"],
  ["verify", "/verify", "Verify"],
  ["try", "/try", "Try it"],
];

/** Rendered by each page (not the layout) so the current page is marked without client JS. */
export function SiteHeader({ current }: { current: Section }) {
  return (
    <header className={s.header}>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <div className={`wrap ${s.bar}`}>
        <Link className={s.brand} href="/" aria-current={current === "home" ? "page" : undefined}>
          <Mark />
          Ledgerline
        </Link>
        <nav className={s.nav} aria-label="Main">
          <ul>
            {LINKS.map(([key, href, label]) => (
              <li key={key}>
                <Link href={href} aria-current={current === key ? "page" : undefined}>
                  {label}
                </Link>
              </li>
            ))}
            {repoPublic() && (
              <li>
                <a href={REPO_URL}>GitHub</a>
              </li>
            )}
          </ul>
        </nav>
      </div>
    </header>
  );
}
```

`site/components/SiteHeader.module.css`:

```css
.header {
  border-bottom: 1px solid var(--rule);
}

.bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem 1.5rem;
  padding-block: 1rem;
}

.brand {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  font-weight: 500;
  text-decoration: none;
}

.nav ul {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem 1.25rem;
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: var(--text-sm);
}

.nav a {
  display: inline-block;
  padding-block: 0.375rem;
  color: var(--paper-2);
  text-decoration: none;
  border-bottom: 2px solid transparent;
  transition: color var(--quick), border-color var(--quick);
}

.nav a:hover {
  color: var(--paper);
}

.nav a[aria-current="page"] {
  color: var(--paper);
  border-bottom-color: var(--verified);
}

@media (max-width: 39.99rem) {
  .nav {
    width: 100%;
  }

  .nav ul {
    justify-content: space-between;
  }
}
```

`site/components/SiteFooter.tsx`:

```tsx
import { REPO_URL, repoPublic, vpsUrl } from "@/lib/config";
import s from "./SiteFooter.module.css";

export function SiteFooter() {
  return (
    <footer className={s.footer}>
      <div className={`wrap ${s.cols}`}>
        <div>
          <p>Ledgerline, a subnet built for the 2026 Bittensor Global Hackathon, Track 1.</p>
          <p>No analytics, no cookies, no third-party requests.</p>
          {repoPublic() && (
            <p>
              Source code: <a href={REPO_URL}>{REPO_URL.replace("https://", "")}</a>
            </p>
          )}
        </div>
        <p>
          Data comes from the validator&apos;s public files at <a href={`${vpsUrl()}/`}>{vpsUrl()}</a>:
          leaderboard.json, rounds/index.json, the round logs and their self-check results. Pages
          are refreshed about once a minute and say when their data was fetched.
        </p>
      </div>
    </footer>
  );
}
```

`site/components/SiteFooter.module.css`:

```css
.footer {
  border-top: 1px solid var(--rule);
  margin-top: 2rem;
  padding-block: 2.5rem 3rem;
  font-size: var(--text-sm);
  color: var(--paper-2);
}

.cols {
  display: grid;
  gap: 1rem;
}

@media (min-width: 48rem) {
  .cols {
    grid-template-columns: 1fr 1fr;
    gap: 2rem;
  }
}
```

`site/components/PageHead.tsx`:

```tsx
import type { ReactNode } from "react";
import s from "./PageHead.module.css";

export function PageHead({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className={s.head}>
      <h1>{title}</h1>
      {children && <p className="lead">{children}</p>}
    </div>
  );
}
```

`site/components/PageHead.module.css`:

```css
.head {
  display: grid;
  gap: 1rem;
  padding-block: 2.5rem 2rem;
}

@media (min-width: 48rem) {
  .head {
    padding-block: 3.5rem 2.5rem;
  }
}
```

`site/app/not-found.tsx`:

```tsx
import Link from "next/link";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";

export default function NotFound() {
  return (
    <>
      <SiteHeader current="home" />
      <main id="main" className="wrap">
        <PageHead title="Not found">
          There is no page here. A round number that is not in the published index has no page either.
        </PageHead>
        <p>
          <Link href="/rounds">Published rounds</Link>
        </p>
      </main>
      <SiteFooter />
    </>
  );
}
```

`site/app/opengraph-image.tsx` (static, D11):

```tsx
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { ImageResponse } from "next/og";

// Built once at build time. It carries no live figure, so it can never show a stale or invented
// number. Fonts are the OFL woff files in assets/fonts (next/og reads ttf, otf and woff, not woff2).
export const alt = "Ledgerline: every extraction has a receipt. A Bittensor subnet on testnet, netuid 697.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const font = (file: string) => readFile(join(process.cwd(), "assets/fonts", file));

const INK = "#0E100F";
const PAPER = "#ECE8DF";
const PAPER_2 = "rgba(236, 232, 223, 0.68)";
const RULE = "rgba(236, 232, 223, 0.09)";
const VERIFIED = "#7FD6A8";

export default async function Image() {
  const [serif, sans, mono] = await Promise.all([
    font("instrument-serif-latin-400-normal.woff"),
    font("inter-latin-500-normal.woff"),
    font("jetbrains-mono-latin-500-normal.woff"),
  ]);
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "72px 80px",
          background: INK,
          backgroundImage: `repeating-linear-gradient(to bottom, transparent 0px, transparent 47px, ${RULE} 47px, ${RULE} 48px)`,
          color: PAPER,
          fontFamily: "Inter",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 20, fontSize: 36 }}>
          <svg width="48" height="48" viewBox="0 0 16 16">
            <rect x="2" y="2" width="12" height="2" fill={PAPER} />
            <rect x="2" y="7" width="8" height="2" fill={VERIFIED} />
            <rect x="2" y="12" width="12" height="2" fill={PAPER} />
          </svg>
          Ledgerline
        </div>
        <div style={{ display: "flex", maxWidth: 900, fontFamily: "Instrument Serif", fontSize: 112, lineHeight: 1.02, letterSpacing: -2 }}>
          Every extraction has a receipt.
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 10, fontFamily: "JetBrains Mono", fontSize: 26 }}>
          <span style={{ color: VERIFIED }}>Bittensor testnet · netuid 697</span>
          <span style={{ color: PAPER_2 }}>Invoices and receipts to JSON. Every score can be recomputed.</span>
        </div>
      </div>
    ),
    {
      ...size,
      fonts: [
        { name: "Instrument Serif", data: serif, style: "normal", weight: 400 },
        { name: "Inter", data: sans, style: "normal", weight: 500 },
        { name: "JetBrains Mono", data: mono, style: "normal", weight: 500 },
      ],
    },
  );
}
```

- [ ] **Step 4: Build and check the headers**

Run: `cd site && npx tsc --noEmit && npx next build`
Expected: the build exits 0, and the route table lists `/_not-found`, `/icon.svg` and `/opengraph-image`.

Start `npx next start -p 3100` in a second shell, then:

```bash
for p in / /nope /icon.svg /opengraph-image; do
  curl -s -o /dev/null -D h.txt "http://127.0.0.1:3100$p"
  echo "$p $(head -1 h.txt | tr -d '\r') csp=$(grep -ci '^content-security-policy: default-src' h.txt)" \
    "ref=$(grep -ci '^referrer-policy: no-referrer' h.txt) nosniff=$(grep -ci '^x-content-type-options: nosniff' h.txt)" \
    "perm=$(grep -ci '^permissions-policy' h.txt) powered=$(grep -ci '^x-powered-by' h.txt)"
done; rm -f h.txt
```

Expected (measured at plan time):

```
/ HTTP/1.1 404 Not Found csp=1 ref=1 nosniff=1 perm=1 powered=0
/nope HTTP/1.1 404 Not Found csp=1 ref=1 nosniff=1 perm=1 powered=0
/icon.svg HTTP/1.1 200 OK csp=1 ref=1 nosniff=1 perm=1 powered=0
/opengraph-image HTTP/1.1 200 OK csp=1 ref=1 nosniff=1 perm=1 powered=0
```

`/` is 404 until Task 3 adds the home page. Open `http://127.0.0.1:3100/opengraph-image` and check by eye that the five text lines do not overlap or clip. Stop the server.

- [ ] **Step 5: Commit**

```bash
git add site/app/globals.css site/scripts/contrast.mjs site/assets/fonts/instrument-serif-latin-400-normal.woff \
  site/assets/fonts/inter-latin-500-normal.woff site/assets/fonts/jetbrains-mono-latin-500-normal.woff \
  site/assets/fonts/OFL-instrument-serif.txt site/assets/fonts/OFL-inter.txt \
  site/assets/fonts/OFL-jetbrains-mono.txt site/next.config.ts site/app/layout.tsx site/app/icon.svg \
  site/app/not-found.tsx site/app/opengraph-image.tsx site/components/Mark.tsx \
  site/components/SiteHeader.tsx site/components/SiteHeader.module.css site/components/SiteFooter.tsx \
  site/components/SiteFooter.module.css site/components/PageHead.tsx site/components/PageHead.module.css
git commit -m "site: audit-ledger tokens, type, chrome, security headers, contrast gate, OG card

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Cached loaders and the home page

**Files:**
- Create: `site/lib/vps.ts`, `site/lib/words.ts`
- Create: `site/components/AsOf.tsx`, `AsOf.module.css`, `CopyButton.tsx`, `CopyButton.module.css`, `CommandBlock.tsx`, `CommandBlock.module.css`, `Figures.tsx`, `Figures.module.css`, `LedgerTable.tsx`, `LedgerTable.module.css`, `Stamp.tsx`, `Stamp.module.css`, `VpsDown.tsx`, `Notice.module.css`
- Create: `site/app/page.tsx`, `site/app/home.module.css`
- Create: `site/scripts/mock-vps.mjs`, `site/scripts/js-budget.mjs`

**Interfaces:**
- **Consumes:** Task 1's parsers, `verdictFor`, `fetchBytes`/`fetchJson`/`decodeJson`, `logName`/`stem`/`downloadRecipe`, `format.ts` and `config.ts`; Task 2's chrome.
- **Produces:**
  - `vps.ts`:
    - `Live<T> = {ok:true,data,fetchedAt,url} | {ok:false,reason,url}`;
    - `RECENT = 48`;
    - `getLeaderboard()`, `getRoundIndex()`;
    - `RoundStamp {round, stamp, check, checked}`;
    - `getStamp(index, i)`, `getRecentStamps(index)` (newest first);
    - `GatewayState = {state:"not-open"} | {state:"open",health,fetchedAt,url} | {state:"unreachable",reason,url}`;
    - `getGateway()`.
  - `words.ts`: `weightsMeaning(status, anyWeight)`, `clusterText(row)`, `reasonsText(row)`.
  - Components:
    - `AsOf({at})` (client);
    - `CopyButton({text,label})` (client);
    - `CommandBlock({caption,text,copyLabel})`;
    - `Figures({items: Figure[], source})`, where `Figure = {label, value, note?}`;
    - `LedgerTable({caption, head, children})`;
    - `Stamp({round, word, sha, large?})` and `StampWordTag({word})`;
    - `VpsDown({url, reason})`;
    - `Notice.module.css` (`.notice`, `.title`).

- [ ] **Step 1: The cached loaders (D5, D6)**

`site/lib/vps.ts`:

```ts
/** Cached reads of the VPS (spec §6; plan D5). Server-only.
 *
 * Each read is an `unstable_cache` entry keyed by its URL (and, for derived values, by the
 * round's index sha256), so every page shares one VPS request per path per minute. A failed
 * refresh throws inside the cache, so nothing is stored and the last good value keeps being
 * served (stale-while-revalidate); the value carries its own `fetchedAt`. Only when there has
 * never been a good value does a loader return `{ ok: false }`, which pages render as the honest
 * "VPS not reachable" state. */

import { createHash } from "node:crypto";
import { gunzipSync } from "node:zlib";
import { unstable_cache } from "next/cache";
import { gatewayUrl, vpsUrl } from "./config";
import { decodeJson, FetchError, fetchBytes, fetchJson } from "./fetch-json";
import { logName, stem } from "./judge";
import {
  type Check, type Health, type Leaderboard, parseCheck, parseHealth, parseLeaderboard,
  parseRoundIndex, type RoundIndex,
} from "./parse";
import { type LogDigest, type Stamp, verdictFor } from "./verdict";

export type Live<T> =
  | { ok: true; data: T; fetchedAt: string; url: string }
  | { ok: false; reason: string; url: string };

export const RECENT = 48; // the self-check covers the newest 48 published rounds (selfcheck.BACKLOG)
const MINUTE = 60;
const DAY = 86_400;
// VPS requests in flight from one render. serve-public (cli.PublicServer) is a ThreadingHTTPServer:
// a listen backlog of 5, at most 64 connections served at once.
const PARALLEL = 4;

type Fresh<T> = { data: T; fetchedAt: string };
const now = () => new Date().toISOString();

async function live<T>(url: string, read: () => Promise<Fresh<T>>): Promise<Live<T>> {
  try {
    return { ok: true, url, ...(await read()) };
  } catch (e) {
    return { ok: false, url, reason: e instanceof Error ? e.message : "failed" };
  }
}

function must<T>(p: { ok: true; data: T } | { ok: false; reason: string }): T {
  if (!p.ok) throw new FetchError(p.reason);
  return p.data;
}

async function required(url: string): Promise<unknown> {
  const body = await fetchJson(url);
  if (body === null) throw new FetchError("not found (404)");
  return body;
}

const leaderboard = unstable_cache(
  async (base: string): Promise<Fresh<Leaderboard>> => ({
    data: must(parseLeaderboard(await required(`${base}/leaderboard.json`))),
    fetchedAt: now(),
  }),
  ["ll-leaderboard-1"],
  { revalidate: MINUTE },
);

const roundIndex = unstable_cache(
  async (base: string): Promise<Fresh<RoundIndex>> => ({
    data: must(parseRoundIndex(await required(`${base}/rounds/index.json`))),
    fetchedAt: now(),
  }),
  ["ll-round-index-1"],
  { revalidate: MINUTE },
);

/** A missing or malformed check.json is null ("not checked yet"), as selfcheck.read_check does;
 * only a failed request throws. */
async function readCheck(base: string, i: number): Promise<Check | null> {
  const body = await fetchBytes(`${base}/rounds/${stem(i)}.check.json`);
  if (body === null) return null;
  try {
    const p = parseCheck(decodeJson(body));
    return p.ok ? p.data : null;
  } catch {
    return null;
  }
}

const checkFile = unstable_cache(readCheck, ["ll-check-1"], { revalidate: MINUTE });

/** The check files of the newest rounds as one cache entry, read PARALLEL at a time, shared by
 * the home page, /rounds and those rounds' own pages. One entry, so a refresh sends at most
 * PARALLEL requests at once, where one entry per round would refresh them all together, and
 * each file is read about once a minute however many pages show it. Older rounds' pages use
 * `checkFile`. */
const checkFiles = unstable_cache(
  async (base: string, rounds: number[]): Promise<(Check | null)[]> => {
    const out: (Check | null)[] = [];
    for (let k = 0; k < rounds.length; k += PARALLEL) {
      out.push(...(await Promise.all(rounds.slice(k, k + PARALLEL).map((i) => readCheck(base, i)))));
    }
    return out;
  },
  ["ll-checks-1"],
  { revalidate: MINUTE },
);

/** The two hashes of a round's published log, cached per (round, index sha256): a log with the
 * same index entry is the same file, so it is downloaded about once a day, not every minute. */
const logDigest = unstable_cache(
  async (base: string, i: number, _indexSha: string): Promise<LogDigest> => {
    const gz = await fetchBytes(`${base}/rounds/${logName(i)}`, { timeoutMs: 10_000, maxBytes: 8_000_000 });
    if (gz === null) throw new FetchError(`${logName(i)} not found`);
    const raw = gunzipSync(gz, { maxOutputLength: 64_000_000 });
    const sha = (b: Uint8Array) => createHash("sha256").update(b).digest("hex");
    return { gzSha256: sha(gz), rawSha256: sha(raw) };
  },
  ["ll-log-digest-1"],
  { revalidate: DAY },
);

const health = unstable_cache(
  async (gw: string): Promise<Fresh<Health>> => {
    const body = await fetchJson(`${gw}/health`, { timeoutMs: 3000, maxBytes: 64_000 });
    if (body === null) throw new FetchError("/health not found (404)");
    return { data: must(parseHealth(body)), fetchedAt: now() };
  },
  ["ll-health-1"],
  { revalidate: MINUTE },
);

export function getLeaderboard(): Promise<Live<Leaderboard>> {
  const base = vpsUrl();
  return live(`${base}/leaderboard.json`, () => leaderboard(base));
}

export function getRoundIndex(): Promise<Live<RoundIndex>> {
  const base = vpsUrl();
  return live(`${base}/rounds/index.json`, () => roundIndex(base));
}

export interface RoundStamp {
  round: number;
  stamp: Stamp;
  /** The check result, only when it is for the log's current bytes. */
  check: Check | null;
  /** Whether the round has a check file at all (the VPS then has a round page too). */
  checked: boolean;
}

/** The stamp for round i, given its check.json (null: none, undefined: could not be read). The
 * log's hashes are read only when there is a check. A request that fails with nothing cached is
 * shown as "not confirmed", never as a verdict. */
async function stampFor(index: RoundIndex, i: number, check: Check | null | undefined): Promise<RoundStamp> {
  const entry = index.entries.find((e) => e.round === i);
  if (!entry) return { round: i, stamp: verdictFor(index, i, null, null), check: null, checked: false };
  if (check === undefined) {
    const detail = "not confirmed: the round's check file could not be read";
    return { round: i, stamp: { word: "NOT CHECKED", detail }, check: null, checked: false };
  }
  let digest: LogDigest | null = null;
  if (check) {
    try {
      digest = await logDigest(vpsUrl(), i, entry.sha256);
    } catch {
      // verdictFor says "not confirmed: the round's log could not be read"
    }
  }
  const current = check !== null && digest !== null && digest.rawSha256 === entry.sha256
    && check.logSha256 === digest.gzSha256;
  return { round: i, stamp: verdictFor(index, i, check, digest), check: current ? check : null, checked: check !== null };
}

export async function getStamp(index: RoundIndex, i: number): Promise<RoundStamp> {
  const recent = newest(index);
  let check: Check | null | undefined;
  try {
    if (!index.entries.some((e) => e.round === i)) check = null;
    else if (recent.includes(i)) check = (await checkFiles(vpsUrl(), recent))[recent.indexOf(i)] ?? null;
    else check = await checkFile(vpsUrl(), i);
  } catch {
    check = undefined;
  }
  return stampFor(index, i, check);
}

/** The newest RECENT published rounds, newest first: the key of the shared check-file entry. */
function newest(index: RoundIndex): number[] {
  return index.entries.slice(-RECENT).map((e) => e.round).reverse();
}

/** Stamps for the newest RECENT rounds, newest first. */
export async function getRecentStamps(index: RoundIndex): Promise<RoundStamp[]> {
  const rounds = newest(index);
  let checks: (Check | null | undefined)[];
  try {
    checks = await checkFiles(vpsUrl(), rounds);
  } catch {
    checks = rounds.map(() => undefined);
  }
  const out: RoundStamp[] = [];
  for (let k = 0; k < rounds.length; k += PARALLEL) {
    const batch = rounds.slice(k, k + PARALLEL);
    out.push(...(await Promise.all(batch.map((i, j) => stampFor(index, i, checks[k + j])))));
  }
  return out;
}

export type GatewayState =
  | { state: "not-open" }
  | { state: "open"; health: Health; fetchedAt: string; url: string }
  | { state: "unreachable"; reason: string; url: string };

export async function getGateway(): Promise<GatewayState> {
  const gw = gatewayUrl();
  if (gw === "") return { state: "not-open" };
  const r = await live(`${gw}/health`, () => health(gw));
  return r.ok
    ? { state: "open", health: r.data, fetchedAt: r.fetchedAt, url: gw }
    : { state: "unreachable", reason: r.reason, url: gw };
}
```

`site/lib/words.ts`:

```ts
/** Wording shared by pages, mirroring the validator's own leaderboard page
 * (ledgerline/validator/logs.py write_leaderboard). */

import type { LeaderboardRow } from "./parse";

/** What weights_status means, in the validator's words. */
export function weightsMeaning(status: string, anyWeight: boolean): string {
  if (status === "set" || status === "fallback") return "submitted on chain";
  if (anyWeight) return "not due; the weight column shows the vector last set";
  if (status.endsWith(":unconfirmed"))
    return "the last vector was sent just before a restart and its outcome is unknown";
  return "not set: no weight vector reached the chain in this round";
}

/** "#2 (4 members, winner pool)", as the validator's page prints a cluster. */
export function clusterText(r: LeaderboardRow): string {
  if (r.cluster === null || r.clusterSize === null) return "none";
  const members = `${r.clusterSize} member${r.clusterSize === 1 ? "" : "s"}`;
  return `#${r.cluster} (${members}${r.winnerPool ? ", winner pool" : ""})`;
}

export function reasonsText(r: LeaderboardRow): string {
  return r.reasons.map(([k, v]) => `${k} ×${v}`).join(", ");
}
```

- [ ] **Step 2: Components**

The two client components come first.

`site/components/CopyButton.tsx` is hidden until hydrated, and says "Copied" only after the clipboard write resolves:

```tsx
"use client";

import { useState, useSyncExternalStore } from "react";
import s from "./CopyButton.module.css";

const noop = () => () => {};

/** Copies `text`. Says "Copied" only after the clipboard accepted it (the phase follows the real
 * outcome). Hidden until hydrated: without JavaScript there is no dead button, and the text it
 * copies stays selectable beside it. */
export function CopyButton({ text, label }: { text: string; label: string }) {
  const hydrated = useSyncExternalStore(noop, () => true, () => false);
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState("copied");
    } catch {
      setState("failed");
    }
    window.setTimeout(() => setState("idle"), 2500);
  }

  return (
    <>
      <button type="button" className={s.button} onClick={copy} hidden={!hydrated} aria-label={`Copy ${label}`}>
        {state === "copied" ? "Copied" : "Copy"}
      </button>
      <span role="status" className={state === "failed" ? s.failed : "visually-hidden"}>
        {state === "copied" ? `${label} copied` : state === "failed" ? "Could not copy: select the text and copy it" : ""}
      </span>
    </>
  );
}
```

`site/components/CopyButton.module.css`:

```css
.button {
  min-height: 2.25rem;
  padding: 0.25rem 0.875rem;
  border: 1px solid var(--rule-strong);
  border-radius: 999px;
  background: var(--ink);
  color: var(--paper);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
  transition: border-color var(--quick), transform var(--quick);
}

.button:hover {
  border-color: var(--paper);
}

@media (prefers-reduced-motion: no-preference) {
  .button:active {
    transform: scale(0.98);
  }
}

.failed {
  font-size: var(--text-sm);
  color: var(--pending);
}
```

`site/components/AsOf.tsx` (the server renders the UTC time; the browser adds the age and the stale mark):

```tsx
"use client";

import { useSyncExternalStore } from "react";
import { ageOf, formatUtc } from "@/lib/format";
import s from "./AsOf.module.css";

const TICK_MS = 30_000;
const subscribe = (tick: () => void) => {
  const t = window.setInterval(tick, TICK_MS);
  return () => window.clearInterval(t);
};
const clientNow = () => Math.floor(Date.now() / TICK_MS) * TICK_MS;
const serverNow = () => null;

/** "fetched 2026-12-11 10:04 UTC" on the server; in the browser it adds the age, and says
 * "stale" in the pending colour once the data is older than 10 minutes (spec §6). A cached page
 * cannot know its own age, so only the browser can say this. */
export function AsOf({ at }: { at: string }) {
  const now = useSyncExternalStore(subscribe, clientNow, serverNow);
  const age = now === null ? null : ageOf(at, now);
  return (
    <span className={age?.stale ? s.stale : undefined}>
      fetched {formatUtc(at)}
      {age && (age.stale ? `, stale: ${age.text}` : `, ${age.text}`)}
    </span>
  );
}
```

`site/components/AsOf.module.css`:

```css
.stale {
  color: var(--pending);
}
```

`site/components/Stamp.tsx` (the signature: the words carry the verdict, colour only repeats it):

```tsx
import { shortSha } from "@/lib/format";
import type { StampWord } from "@/lib/verdict";
import s from "./Stamp.module.css";

const tone = (word: StampWord) => (word === "NOT CHECKED" ? "" : s[word]);

/** ROUND n / verdict word / short sha. `sha` is the log's sha256 from rounds/index.json. */
export function Stamp({ round, word, sha, large = false }: { round: number; word: StampWord; sha: string; large?: boolean }) {
  return (
    <p className={`${s.stamp} ${tone(word)} ${large ? s.large : ""}`}>
      <span className={s.round}>Round {round}</span>
      <span className={s.word}>{word}</span>
      <span className={s.sha}>sha256 {shortSha(sha)}</span>
    </p>
  );
}

export function StampWordTag({ word }: { word: StampWord }) {
  return <span className={`${s.inline} ${tone(word)}`}>{word}</span>;
}
```

`site/components/Stamp.module.css` (the 200 ms press, off under reduced motion, D9):

```css
/* The stamp (spec §4): a bordered, rotated mono badge. Colour never carries the verdict alone:
   the word is always printed. */
.stamp {
  display: inline-grid;
  justify-items: start;
  gap: 0.125rem;
  margin: 0;
  padding: 0.625rem 1rem 0.75rem;
  border: 2px solid currentColor;
  border-radius: 6px;
  outline: 1px solid currentColor;
  outline-offset: 3px;
  font-family: var(--mono);
  text-transform: uppercase;
  letter-spacing: 0.06em;
  line-height: 1.2;
  transform: rotate(-6deg);
  color: var(--pending);
}

.MATCH {
  color: var(--verified);
}

.MISMATCH {
  color: var(--mismatch);
}

.round,
.sha {
  font-size: var(--text-xs);
}

.sha {
  text-transform: none;
  letter-spacing: 0.02em;
}

.word {
  font-size: var(--text-lg);
  font-weight: 500;
  letter-spacing: 0.1em;
}

.large .word {
  font-size: var(--text-xl);
}

/* The one-time press (spec §4 motion): plays once when the page paints. */
@media (prefers-reduced-motion: no-preference) {
  .stamp {
    animation: press 200ms ease-out both;
  }
}

@keyframes press {
  from {
    transform: rotate(-6deg) scale(1.04);
  }
  to {
    transform: rotate(-6deg) scale(1);
  }
}

/* The inline form for table cells: the same word and colour, no rotation. */
.inline {
  display: inline-block;
  padding: 0 0.375rem;
  border: 1px solid currentColor;
  border-radius: 4px;
  font-family: var(--mono);
  font-size: var(--text-xs);
  letter-spacing: 0.06em;
  white-space: nowrap;
  color: var(--pending);
}
```

`site/components/CommandBlock.tsx`:

```tsx
import { CopyButton } from "./CopyButton";
import s from "./CommandBlock.module.css";

/** A mono block with a copy button (spec §4). The text is a real command, never edited for show. */
export function CommandBlock({ caption, text, copyLabel }: { caption: string; text: string; copyLabel: string }) {
  return (
    <figure className={s.block}>
      <figcaption className={s.caption}>{caption}</figcaption>
      <div className={s.frame}>
        <pre className={s.pre} tabIndex={0}>
          <code>{text}</code>
        </pre>
        <div className={s.actions}>
          <CopyButton text={text} label={copyLabel} />
        </div>
      </div>
    </figure>
  );
}
```

`site/components/CommandBlock.module.css`:

```css
.block {
  margin: 0;
  display: grid;
  gap: 0.5rem;
  min-width: 0;
}

.caption {
  font-size: var(--text-sm);
  color: var(--paper-2);
}

.frame {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
  gap: 0.75rem;
  padding: 1rem;
  border: 1px solid var(--rule);
  border-left: 3px solid var(--verified);
  border-radius: 6px;
  background: var(--ink-raised);
}

.pre {
  margin: 0;
  overflow-x: auto;
  font-size: var(--text-sm);
  line-height: 1.6;
  white-space: pre;
}

.actions {
  display: grid;
  justify-items: end;
  gap: 0.25rem;
}
```

`site/components/Figures.tsx`:

```tsx
import type { ReactNode } from "react";
import s from "./Figures.module.css";

export interface Figure {
  label: string;
  value: ReactNode;
  note?: ReactNode;
}

export function Figures({ items, source }: { items: Figure[]; source: ReactNode }) {
  return (
    <div className={s.strip}>
      <dl className={s.figures}>
        {items.map((f) => (
          <div className={s.figure} key={f.label}>
            <dt className={s.label}>{f.label}</dt>
            <dd className={s.value}>{f.value}</dd>
            {f.note && <dd className={s.note}>{f.note}</dd>}
          </div>
        ))}
      </dl>
      <p className={s.source}>{source}</p>
    </div>
  );
}
```

`site/components/Figures.module.css`:

```css
/* The live strip (spec §4): labelled figures between two rules, with a source line. */
.strip {
  display: grid;
  gap: 1rem;
}

.figures {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 1rem;
  margin: 0;
  border-top: 1px solid var(--rule-strong);
  border-bottom: 1px solid var(--rule-strong);
}

.figure {
  display: grid;
  align-content: start;
  gap: 0.25rem;
  padding: 1rem 0 1.125rem;
  border-top: 1px solid var(--rule);
}

.figure:nth-child(-n + 2) {
  border-top: 0;
}

/* One row from 60rem: figures side by side, split by hairlines. */
@media (min-width: 60rem) {
  .figures {
    grid-template-columns: none;
    grid-auto-flow: column;
    grid-auto-columns: minmax(0, 1fr);
    column-gap: 0;
  }

  .figure {
    border-top: 0;
    padding-right: 1rem;
  }

  .figure + .figure {
    padding-left: 1rem;
    border-left: 1px solid var(--rule);
  }
}

.label {
  font-size: var(--text-sm);
  color: var(--paper-2);
}

.value {
  margin: 0;
  font-family: var(--serif);
  font-size: var(--text-xl);
  line-height: 1.05;
  font-variant-numeric: tabular-nums;
}

.note {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--paper-3);
}

.source {
  font-size: var(--text-xs);
  color: var(--paper-3);
}
```

`site/components/LedgerTable.tsx`:

```tsx
import type { ReactNode } from "react";
import s from "./LedgerTable.module.css";

/** `head` and `children` are a <thead> row and <tbody> rows; number cells take className="n". */
export function LedgerTable({ caption, head, children }: { caption: ReactNode; head: ReactNode; children: ReactNode }) {
  return (
    <div className={s.scroll} role="region" aria-label="Scrollable table" tabIndex={0}>
      <table className={s.table}>
        <caption className={s.caption}>{caption}</caption>
        <thead>{head}</thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
```

`site/components/LedgerTable.module.css`:

```css
/* The ledger table (spec §4): hairline rows, mono right-aligned figures, a sticky header inside
   its own scroll container, so a wide table never scrolls the page. */
.scroll {
  max-height: min(75vh, 48rem);
  overflow: auto;
  border-top: 1px solid var(--rule-strong);
  border-bottom: 1px solid var(--rule);
}

.table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
}

.caption {
  caption-side: top;
  padding-block: 0 0.75rem;
  text-align: left;
  color: var(--paper-2);
}

.table th,
.table td {
  padding: 0.55rem 0.75rem;
  border-bottom: 1px solid var(--rule);
  text-align: left;
  vertical-align: baseline;
  white-space: nowrap;
}

.table thead th {
  position: sticky;
  top: 0;
  z-index: 1;
  background: var(--ink);
  font-weight: 500;
  color: var(--paper-2);
  box-shadow: inset 0 -1px 0 var(--rule-strong);
}

.table :global(.n) {
  text-align: right;
  font-family: var(--mono);
  font-variant-numeric: tabular-nums;
}

.table tbody tr:hover {
  background: var(--ink-raised);
}
```

`site/components/VpsDown.tsx`:

```tsx
import s from "./Notice.module.css";

/** The honest state when there has never been good data to show (spec §3.4, §6). */
export function VpsDown({ url, reason }: { url: string; reason: string }) {
  return (
    <div className={s.notice} role="status">
      <p className={s.title}>The validator&apos;s public files are not reachable</p>
      <p className="small">
        This page tried <code>{url}</code> and got: {reason}. Nothing is shown in its place. The
        page tries again about once a minute.
      </p>
    </div>
  );
}
```

`site/components/Notice.module.css`:

```css
.notice {
  display: grid;
  gap: 0.5rem;
  padding: 1rem 1.25rem;
  border: 1px dashed var(--rule-strong);
  border-radius: 6px;
}

.title {
  font-size: var(--text-md);
  font-weight: 500;
  color: var(--pending);
}
```

- [ ] **Step 3: The home page**

`site/app/page.tsx`:

```tsx
import Link from "next/link";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { type Figure, Figures } from "@/components/Figures";
import { LedgerTable } from "@/components/LedgerTable";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { Stamp } from "@/components/Stamp";
import { VpsDown } from "@/components/VpsDown";
import { vpsUrl } from "@/lib/config";
import { fixed4, shortKey } from "@/lib/format";
import { downloadRecipe } from "@/lib/judge";
import { getGateway, getLeaderboard, getRecentStamps, getRoundIndex } from "@/lib/vps";
import { clusterText } from "@/lib/words";
import s from "./home.module.css";

export const revalidate = 60;

export default async function Home() {
  const [board, index, gateway] = await Promise.all([getLeaderboard(), getRoundIndex(), getGateway()]);
  const stamps = index.ok ? await getRecentStamps(index.data) : [];
  const newest = index.ok ? index.data.entries.at(-1) : undefined;
  const hero = stamps.find((x) => x.stamp.word !== "NOT CHECKED") ?? stamps[0];
  const heroEntry = hero && index.ok ? index.data.entries.find((e) => e.round === hero.round) : undefined;
  const count = (w: string) => stamps.filter((x) => x.stamp.word === w).length;

  const figures: Figure[] = [];
  if (newest) figures.push({ label: "Latest published round", value: newest.round, note: `end block ${newest.endBlock}` });
  if (board.ok) {
    const top = board.data.rows[0];
    figures.push({ label: "Miners scored", value: board.data.rows.length, note: `in round ${board.data.round}` });
    if (top) figures.push({ label: "Top skill", value: fixed4(top.skill), note: `uid ${top.uid}` });
  }
  if (index.ok)
    figures.push({
      label: `Self-check, newest ${stamps.length} round${stamps.length === 1 ? "" : "s"}`,
      value: `${count("MATCH")} MATCH`,
      note: `${count("MISMATCH")} MISMATCH, ${count("NOT CHECKED")} not checked`,
    });
  figures.push(
    gateway.state === "open"
      ? { label: "Gateway", value: "Open", note: `${gateway.health.budgetLeftToday} extractions left today` }
      : { label: "Gateway", value: gateway.state === "not-open" ? "Not open yet" : "Unreachable" },
  );

  return (
    <>
      <SiteHeader current="home" />
      <main id="main" className="wrap">
        <section className={s.hero} aria-labelledby="tagline">
          <div className={s.copy}>
            <h1 id="tagline" className={s.tagline}>
              Every extraction has a receipt.
            </h1>
            <p className="lead">
              Ledgerline is a Bittensor subnet on testnet, netuid 697. Miners turn photos of invoices
              and receipts into JSON. A validator scores every answer against a known truth, publishes
              the full log, and checks each round by recomputing it from that log.
            </p>
          </div>
          <div className={s.proof}>
            {hero && heroEntry ? (
              <>
                <Stamp round={hero.round} word={hero.stamp.word} sha={heroEntry.sha256} large />
                <p className={s.proofText}>
                  {hero.stamp.word === "NOT CHECKED"
                    ? `Round ${hero.round} is the newest published round. No round has a self-check result yet (${hero.stamp.detail}); the command below checks any round.`
                    : `The validator re-ran ledgerline recompute on round ${hero.round}'s published log: ${hero.stamp.detail}.`}{" "}
                  <Link href={`/rounds/${hero.round}`}>Round {hero.round} in full</Link>
                </p>
                {index.ok && (
                  <p className={s.proofText}>
                    From rounds/index.json, <AsOf at={index.fetchedAt} />.
                  </p>
                )}
              </>
            ) : (
              <VpsDown url={index.url} reason={index.ok ? "no published rounds yet" : index.reason} />
            )}
          </div>
          <div className={s.actions}>
            <Link className={s.primary} href="/try">
              Try an extraction
            </Link>
            <Link className={s.secondary} href="/verify">
              Verify a round
            </Link>
          </div>
        </section>

        <section className="section" aria-labelledby="live">
          <h2 id="live" className="visually-hidden">
            Live figures
          </h2>
          <Figures
            items={figures}
            source={
              board.ok && index.ok ? (
                <>
                  From leaderboard.json (round {board.data.round}), rounds/index.json and the newest{" "}
                  {stamps.length} check files at {vpsUrl()}; <AsOf at={board.fetchedAt} />.
                </>
              ) : (
                `Not shown: ${[board, index].filter((x) => !x.ok).map((x) => x.url).join(" and ")} could not be read.`
              )
            }
          />
        </section>

        <section className="section" aria-labelledby="how">
          <h2 id="how">How a round works</h2>
          <ol className={s.steps}>
            <li>
              <h3>The validator makes the test</h3>
              <p className="muted">
                Each round it generates 8 invoices and receipts from a seed nobody can choose: a hash
                chain committed on chain, mixed with a public drand pulse. It knows the right value
                of every field.
              </p>
            </li>
            <li>
              <h3>Miners extract</h3>
              <p className="muted">
                Every miner gets the same 8 images and returns JSON for each, signed with its hotkey.
                Amounts must match exactly; text is scored by character error rate.
              </p>
            </li>
            <li>
              <h3>Scores, weights, then the log</h3>
              <p className="muted">
                The validator scores every field, sets weights on chain through commit-reveal, and
                publishes the round&apos;s full log two tempos later, so anyone can recompute it.
              </p>
            </li>
          </ol>
        </section>

        <section className="section" aria-labelledby="defenses">
          <h2 id="defenses">What stops gaming</h2>
          <ul className={s.defenses}>
            <li>
              <h3>Scores stay hidden until weights are revealed</h3>
              <p className="muted">
                Weights go on chain through commit-reveal (2 tempos of 360 blocks), and each log is
                published only after that, so no one can copy the scores in time.
              </p>
            </li>
            <li>
              <h3>Copies are paid as one miner</h3>
              <p className="muted">
                Hotkeys that share a coldkey, return identical answers, or share too many rare mistakes
                form one cluster, and its members split one miner&apos;s weight. Live since round 46
                (formula v4-syn-llr); see the cluster column on the <Link href="/leaderboard">leaderboard</Link>.
              </p>
            </li>
            <li>
              <h3>New documents with known answers</h3>
              <p className="muted">
                Every round&apos;s documents are generated fresh, so there is nothing to memorise, and
                the validator knows every right value. Their seed is fixed in advance by the committed
                hash chain and the drand pulse, so nobody picks them, and recompute checks it.
              </p>
            </li>
          </ul>
          <p className={s.limit}>
            What this does not stop: one person running several genuinely different extraction
            pipelines. No rule based on answers can; the aim is that this costs as much as running
            honest miners.
          </p>
        </section>

        <section className="section" aria-labelledby="top">
          <h2 id="top">Top of the leaderboard</h2>
          {board.ok ? (
            <>
              <LedgerTable
                caption={`The 5 highest skills in published round ${board.data.round}.`}
                head={
                  <tr>
                    <th scope="col">UID</th>
                    <th scope="col">Hotkey</th>
                    <th scope="col">Cluster</th>
                    <th scope="col" className="n">Skill</th>
                    <th scope="col" className="n">Weight (u16)</th>
                  </tr>
                }
              >
                {board.data.rows.slice(0, 5).map((r) => (
                  <tr key={r.hotkey}>
                    <td className="n">{r.uid}</td>
                    <td>
                      <code title={r.hotkey}>{shortKey(r.hotkey)}</code>
                    </td>
                    <td>{clusterText(r)}</td>
                    <td className="n">{fixed4(r.skill)}</td>
                    <td className="n">{r.weightU16 ?? "not set"}</td>
                  </tr>
                ))}
              </LedgerTable>
              <p>
                <Link href="/leaderboard">All {board.data.rows.length} miners</Link>
              </p>
            </>
          ) : (
            <VpsDown url={board.url} reason={board.reason} />
          )}
        </section>

        <section className="section" aria-labelledby="check">
          <h2 id="check">Check a round yourself</h2>
          {newest && index.ok ? (
            <>
              <p className="muted">
                These commands download round {newest.round}&apos;s log, the earlier rounds recompute
                reads and the index, then replay the round against the chain. MATCH means every
                score and weight came out the same. <Link href="/verify">What each step does</Link>
              </p>
              <CommandBlock
                caption={`Round ${newest.round}: download and recompute (Linux or macOS, in a checkout of the Ledgerline repository after uv sync --extra chain)`}
                text={downloadRecipe(newest.round, index.data.entries.map((e) => e.round), vpsUrl())}
                copyLabel={`the commands for round ${newest.round}`}
              />
            </>
          ) : (
            <VpsDown url={index.url} reason={index.ok ? "no published rounds yet" : index.reason} />
          )}
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
```

`site/app/home.module.css`:

```css
.hero {
  display: grid;
  gap: 2rem;
  padding-block: 2.5rem 3rem;
  grid-template-areas: "copy" "proof" "actions";
}

@media (min-width: 60rem) {
  .hero {
    grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr);
    grid-template-areas: "copy proof" "actions proof";
    align-items: center;
    padding-block: 4.5rem 5rem;
    column-gap: 4rem;
  }
}

.copy {
  grid-area: copy;
  display: grid;
  gap: 1.25rem;
}

.tagline {
  font-family: var(--serif);
  font-weight: 400;
  font-size: var(--text-3xl);
  line-height: 1.05;
  letter-spacing: -0.02em;
}

.actions {
  grid-area: actions;
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem;
  align-self: start;
}

.primary,
.secondary {
  display: inline-flex;
  align-items: center;
  min-height: 2.75rem;
  padding: 0.5rem 1.25rem;
  border-radius: 999px;
  font-weight: 500;
  text-decoration: none;
  transition: transform var(--quick), border-color var(--quick);
}

.primary {
  background: var(--paper);
  color: var(--ink);
}

.secondary {
  border: 1px solid var(--rule-strong);
}

.secondary:hover {
  border-color: var(--paper);
}

@media (prefers-reduced-motion: no-preference) {
  .primary:hover,
  .secondary:hover {
    transform: translateY(-1px);
  }
}

/* The ledger page the stamp is pressed onto: the one texture on the site (ruled lines). */
.proof {
  grid-area: proof;
  display: grid;
  gap: 1.25rem;
  justify-items: start;
  padding: 2rem 1.5rem 1.5rem;
  border: 1px solid var(--rule);
  border-radius: 8px;
  background-color: var(--ink-raised);
  background-image: repeating-linear-gradient(to bottom, transparent 0 31px, var(--rule) 31px 32px);
}

.proofText {
  font-size: var(--text-sm);
  color: var(--paper-2);
}

.steps {
  display: grid;
  gap: 1.5rem;
  margin: 0;
  padding: 0;
  list-style: none;
  counter-reset: step;
}

@media (min-width: 48rem) {
  .steps {
    grid-template-columns: repeat(3, 1fr);
    gap: 2rem;
  }
}

.steps li {
  counter-increment: step;
  display: grid;
  gap: 0.5rem;
  align-content: start;
  padding-top: 1rem;
  border-top: 1px solid var(--rule-strong);
}

.steps li::before {
  content: counter(step);
  font-family: var(--mono);
  font-size: var(--text-xs);
  color: var(--paper-3);
}

.defenses {
  display: grid;
  gap: 1.5rem;
  margin: 0;
  padding: 0;
  list-style: none;
}

@media (min-width: 48rem) {
  .defenses {
    grid-template-columns: repeat(3, 1fr);
    gap: 2rem;
  }
}

.defenses li {
  display: grid;
  gap: 0.5rem;
  align-content: start;
}

.limit {
  font-size: var(--text-sm);
  color: var(--paper-2);
  border-left: 2px solid var(--rule-strong);
  padding-left: 1rem;
}
```

- [ ] **Step 4: The local VPS stand-in and the JS gate**

`site/scripts/mock-vps.mjs` (D22):

```js
// A local stand-in for the validator's public files (port 8100), to check the site's live and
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
```

`site/scripts/js-budget.mjs` (D8):

```js
// Gzipped size of the JavaScript a first visit to a route downloads (spec §3.5). Reads the
// prerendered HTML from .next/server/app, so run it after `next build`. noModule scripts are
// legacy polyfills that modern browsers skip, so they are listed but not counted.
// Usage: node scripts/js-budget.mjs [page=index] [budgetKB=90]   (page: index, leaderboard, ...)
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

const page = process.argv[2] ?? "index";
const budget = Number(process.argv[3] ?? 90) * 1024;
const html = readFileSync(join(".next", "server", "app", `${page}.html`), "utf8");
const tags = new Map();
for (const m of html.matchAll(/<script([^>]*)\ssrc="([^"]+)"([^>]*)>/g)) {
  tags.set(m[2], /nomodule/i.test(m[1] + m[3]));
}
let counted = 0;
for (const [src, legacy] of tags) {
  const file = join(".next", decodeURIComponent(src.replace(/^\/_next\//, "")));
  const gz = gzipSync(readFileSync(file), { level: 9 }).length;
  if (!legacy) counted += gz;
  console.log(`${(gz / 1024).toFixed(1).padStart(7)} KB  ${src}${legacy ? "  (noModule, not counted)" : ""}`);
}
const inline = [...html.matchAll(/<script(?![^>]*\ssrc=)[^>]*>([\s\S]*?)<\/script>/g)].map((m) => m[1]).join("");
const inlineGz = gzipSync(Buffer.from(inline), { level: 9 }).length;
console.log(`external JS ${(counted / 1024).toFixed(1)} KB gzip (budget ${budget / 1024} KB)`);
console.log(`inline scripts ${(inlineGz / 1024).toFixed(1)} KB gzip (RSC payload and bootstrap, not counted)`);
if (counted > budget) {
  console.error("FAIL: over budget");
  process.exit(1);
}
console.log("OK");
```

- [ ] **Step 5: Unit tests and types still pass**

Run: `cd site && npx vitest run && npx tsc --noEmit`
Expected: `32 passed`; `tsc` prints nothing.

- [ ] **Step 6: Proof 1: the build succeeds with the VPS down (S3.3)**

Run: `cd site && rm -rf .next && LEDGERLINE_VPS_URL=http://127.0.0.1:9 npx next build && grep -c "public files are not reachable" .next/server/app/index.html`
Expected: the build exits 0, `/` is listed with Revalidate `1m`, and the count is at least 1. The prerendered home page shows the honest state and no figure.

- [ ] **Step 7: Proof 2: live data in the server HTML, one request per file**

Shell A: `cd site && node scripts/mock-vps.mjs 8199 | tee mock.log`.

Shell B:

```bash
cd site && rm -rf .next && LEDGERLINE_VPS_URL=http://127.0.0.1:8199 npx next build
grep -o "0\.9745\|>MATCH<\|Round 1" .next/server/app/index.html | sort | uniq -c
node scripts/js-budget.mjs index 145
```

Expected:
- `0.9745` (the top skill, uid 8 in the fixture), `>MATCH<` and `Round 1` each appear at least once.
- `mock.log` shows each of `/leaderboard.json`, `/rounds/index.json`, `/rounds/round-000001.check.json` and `/rounds/round-000001.json.gz` fetched at most twice: once per build worker, from a shared cache entry.
- JS: `external JS 138.1 KB gzip (budget 145 KB)` and `OK` (measured at plan time; ±1 KB if a dependency's patch build differs).
- `node scripts/js-budget.mjs index` (the spec's 90 KB) exits 1 with `FAIL: over budget`. That result is expected and recorded under open question 1.

- [ ] **Step 8: Proof 3: a failed refresh keeps the last good page (S3.2)**

Shell B: `LEDGERLINE_VPS_URL=http://127.0.0.1:8199 npx next start -p 3100`.

Shell C, with the mock still up:

```bash
curl -s http://127.0.0.1:3100/ | grep -o "fetched <!-- -->[0-9: -]*UTC" | sort -u   # note the time
```

Stop the mock (Ctrl-C in shell A), wait 70 seconds, then:

```bash
for n in 1 2; do
  curl -s -D h.txt http://127.0.0.1:3100/ -o p.html
  echo "$(grep -i x-nextjs-cache h.txt | tr -d '\r') $(grep -o '>MATCH<' p.html | head -1)" \
       "$(grep -o '0\.9745' p.html | head -1) $(grep -o 'fetched <!-- -->[0-9: -]*UTC' p.html | sort -u)"
done; rm -f h.txt p.html
```

Expected (measured at plan time):

```
x-nextjs-cache: STALE >MATCH< 0.9745 fetched <!-- -->2026-12-11 11:10 UTC
x-nextjs-cache: HIT >MATCH< 0.9745 fetched <!-- -->2026-12-11 11:10 UTC
```

The fetched time is the one noted before the mock stopped. Shell B logs `revalidating cache with key: … [Error]: not reachable`, and nothing in the page changes. Open `/` in a browser: after 10 minutes `AsOf` reads "stale: … ago" in `--pending`. Stop the server, and delete `mock.log`.

- [ ] **Step 9: Commit**

```bash
git add site/lib/vps.ts site/lib/words.ts site/components/AsOf.tsx site/components/AsOf.module.css \
  site/components/CopyButton.tsx site/components/CopyButton.module.css site/components/CommandBlock.tsx \
  site/components/CommandBlock.module.css site/components/Figures.tsx site/components/Figures.module.css \
  site/components/LedgerTable.tsx site/components/LedgerTable.module.css site/components/Stamp.tsx \
  site/components/Stamp.module.css site/components/VpsDown.tsx site/components/Notice.module.css \
  site/app/page.tsx site/app/home.module.css site/scripts/mock-vps.mjs site/scripts/js-budget.mjs
git commit -m "site: cached VPS loaders with honest failure, home page with the live stamp

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Leaderboard, rounds and the round page

**Files:**
- Create: `site/components/Hotkey.tsx`, `Hotkey.module.css`, `HashChain.tsx`, `HashChain.module.css`
- Create: `site/app/leaderboard/page.tsx`, `site/app/rounds/page.tsx`, `site/app/rounds/[i]/page.tsx`, `site/app/rounds/[i]/round.module.css`

**Interfaces:**
- **Consumes:**
  - from `vps.ts`: `getLeaderboard`, `getRoundIndex`, `getRecentStamps`, `getStamp`, `RECENT`;
  - from `words.ts`: `weightsMeaning`, `clusterText`, `reasonsText`;
  - from `judge.ts`: `downloadRecipe`, `logName`, `stem`;
  - Task 3's components.
- **Produces:**
  - routes `/leaderboard`, `/rounds` and `/rounds/[i]`, each `revalidate = 60`;
  - `Hotkey({value, what})`, short form plus copy of the full value;
  - `HashChain({entry, prev})`.

- [ ] **Step 1: Hotkey and hash chain**

`site/components/Hotkey.tsx`:

```tsx
import { shortKey } from "@/lib/format";
import { CopyButton } from "./CopyButton";
import s from "./Hotkey.module.css";

/** A shortened ss58 key with the full value on hover, for screen readers, and on copy. */
export function Hotkey({ value, what }: { value: string; what: string }) {
  return (
    <span className={s.key}>
      <code title={value}>
        <span aria-hidden="true">{shortKey(value)}</span>
        <span className="visually-hidden">{value}</span>
      </code>
      <CopyButton text={value} label={what} />
    </span>
  );
}
```

`site/components/Hotkey.module.css`:

```css
.key {
  display: inline-flex;
  align-items: baseline;
  gap: 0.5rem;
}
```

`site/components/HashChain.tsx`:

```tsx
import Link from "next/link";
import type { IndexEntry } from "@/lib/parse";
import s from "./HashChain.module.css";

/** The sha256 of round i's log and of round i-1's, full length (never shortened for comparison). */
export function HashChain({ entry, prev }: { entry: IndexEntry; prev: IndexEntry | undefined }) {
  return (
    <ol className={s.chain} aria-label="Hash chain">
      <li className={s.link}>
        <span className={s.label}>Round {entry.round} log, sha256</span>
        <span className={s.hash}>{entry.sha256}</span>
      </li>
      <li className={s.link}>
        {prev ? (
          <>
            <span className={s.label}>
              Round <Link href={`/rounds/${prev.round}`}>{prev.round}</Link> log, sha256
            </span>
            <span className={s.hash}>{prev.sha256}</span>
          </>
        ) : (
          <span className={s.label}>Round {entry.round - 1} is not in the published index.</span>
        )}
      </li>
    </ol>
  );
}
```

`site/components/HashChain.module.css`:

```css
/* Two hashes joined by a short vertical rule: round i and the round before it. */
.chain {
  display: grid;
  gap: 0;
  margin: 0;
  padding: 0;
  list-style: none;
}

.link {
  display: grid;
  gap: 0.125rem;
  padding: 0.5rem 0 0.5rem 1.25rem;
  border-left: 2px solid var(--rule-strong);
  min-width: 0;
}

.link:first-child {
  border-left-color: var(--verified);
}

.hash {
  font-family: var(--mono);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.label {
  font-size: var(--text-xs);
  color: var(--paper-2);
}
```

- [ ] **Step 2: The leaderboard**

`site/app/leaderboard/page.tsx`:

```tsx
import type { Metadata } from "next";
import { AsOf } from "@/components/AsOf";
import { Hotkey } from "@/components/Hotkey";
import { LedgerTable } from "@/components/LedgerTable";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { VpsDown } from "@/components/VpsDown";
import { fixed4 } from "@/lib/format";
import { getLeaderboard } from "@/lib/vps";
import { clusterText, reasonsText, weightsMeaning } from "@/lib/words";

export const revalidate = 60;
export const metadata: Metadata = { title: "Leaderboard" };

export default async function LeaderboardPage() {
  const board = await getLeaderboard();
  return (
    <>
      <SiteHeader current="leaderboard" />
      <main id="main" className="wrap">
        <PageHead title="Leaderboard">
          Every miner the validator scored in the latest published round, highest skill first. Skill
          compares a miner&apos;s accuracy with the validator&apos;s own OCR baseline: 0 is no better
          than the baseline, 1 is every field right with answers inside 8 seconds.
        </PageHead>
        {board.ok ? (
          <section className="section" aria-label="Miners">
            <p>
              Weights in round {board.data.round}: <code>{board.data.weightsStatus}</code> (
              {weightsMeaning(board.data.weightsStatus, board.data.rows.some((r) => r.weightU16 !== null))}).
            </p>
            <p className="muted small">
              A cluster is a set of hotkeys linked by a shared coldkey or by their answers; it is paid as
              one miner and its members split that weight equally. Weights are on chain only after
              commit-reveal, so this page is two tempos behind the chain on purpose.
            </p>
            <LedgerTable
              caption={
                <>
                  Published round {board.data.round}, from leaderboard.json, <AsOf at={board.fetchedAt} />
                  {board.data.dropped > 0 && `; ${board.data.dropped} malformed rows not shown`}.
                </>
              }
              head={
                <tr>
                  <th scope="col" className="n">UID</th>
                  <th scope="col">Hotkey</th>
                  <th scope="col">Cluster</th>
                  <th scope="col" className="n">Skill</th>
                  <th scope="col" className="n">EMA, generated docs</th>
                  <th scope="col" className="n">Rounds</th>
                  <th scope="col" className="n">Median latency (s)</th>
                  <th scope="col" className="n">Submitted weight (u16)</th>
                  <th scope="col" className="n">Valid docs</th>
                  <th scope="col">Reasons</th>
                </tr>
              }
            >
              {board.data.rows.map((r) => (
                <tr key={r.hotkey}>
                  <td className="n">{r.uid}</td>
                  <td>
                    <Hotkey value={r.hotkey} what={`hotkey of uid ${r.uid}`} />
                  </td>
                  <td>{clusterText(r)}</td>
                  <td className="n">{fixed4(r.skill)}</td>
                  <td className="n">{fixed4(r.emaSyn)}</td>
                  <td className="n">{r.rounds}</td>
                  <td className="n">{r.medianLatencyS === null ? "none" : r.medianLatencyS.toFixed(1)}</td>
                  <td className="n">{r.weightU16 ?? "not set"}</td>
                  <td className="n">
                    {r.validDocs}/{r.docs}
                  </td>
                  <td>{reasonsText(r) || "none"}</td>
                </tr>
              ))}
            </LedgerTable>
          </section>
        ) : (
          <VpsDown url={board.url} reason={board.reason} />
        )}
      </main>
      <SiteFooter />
    </>
  );
}
```

- [ ] **Step 3: The rounds list**

`site/app/rounds/page.tsx`:

```tsx
import type { Metadata } from "next";
import Link from "next/link";
import { AsOf } from "@/components/AsOf";
import { LedgerTable } from "@/components/LedgerTable";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { StampWordTag } from "@/components/Stamp";
import { VpsDown } from "@/components/VpsDown";
import { vpsUrl } from "@/lib/config";
import { shortSha } from "@/lib/format";
import { logName } from "@/lib/judge";
import { getRecentStamps, getRoundIndex, RECENT } from "@/lib/vps";

export const revalidate = 60;
export const metadata: Metadata = { title: "Rounds" };

export default async function RoundsPage() {
  const index = await getRoundIndex();
  const stamps = index.ok ? await getRecentStamps(index.data) : [];
  const byRound = new Map(index.ok ? index.data.entries.map((e) => [e.round, e]) : []);
  return (
    <>
      <SiteHeader current="rounds" />
      <main id="main" className="wrap">
        <PageHead title="Rounds">
          The newest {RECENT} published rounds. Each round&apos;s log is published two tempos after it
          ends, and the validator&apos;s self-check recomputes it from that log.
        </PageHead>
        {index.ok ? (
          <section className="section" aria-label="Published rounds">
            <p className="muted small">
              MATCH or MISMATCH is the self-check&apos;s own result for the log&apos;s current bytes. NOT
              CHECKED means there is no such result yet: the self-check has not run, has not reached a
              verdict, or ran on other bytes.
            </p>
            <LedgerTable
              caption={
                <>
                  From rounds/index.json and the rounds&apos; check files at {vpsUrl()}, <AsOf at={index.fetchedAt} />.
                </>
              }
              head={
                <tr>
                  <th scope="col" className="n">Round</th>
                  <th scope="col" className="n">End block</th>
                  <th scope="col">Log sha256</th>
                  <th scope="col">Self-check</th>
                  <th scope="col">Raw log</th>
                </tr>
              }
            >
              {stamps.map(({ round, stamp }) => {
                const e = byRound.get(round);
                return (
                  <tr key={round}>
                    <td className="n">
                      <Link href={`/rounds/${round}`}>{round}</Link>
                    </td>
                    <td className="n">{e?.endBlock}</td>
                    <td>
                      <code title={e?.sha256}>{e ? shortSha(e.sha256) : ""}</code>
                    </td>
                    <td>
                      <StampWordTag word={stamp.word} />
                    </td>
                    <td>
                      <a href={`${vpsUrl()}/rounds/${logName(round)}`}>{logName(round)}</a>
                    </td>
                  </tr>
                );
              })}
            </LedgerTable>
          </section>
        ) : (
          <VpsDown url={index.url} reason={index.reason} />
        )}
      </main>
      <SiteFooter />
    </>
  );
}
```

- [ ] **Step 4: The round page (D6, D7)**

`site/app/rounds/[i]/page.tsx`:

```tsx
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { HashChain } from "@/components/HashChain";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { Stamp } from "@/components/Stamp";
import { VpsDown } from "@/components/VpsDown";
import { vpsUrl } from "@/lib/config";
import { downloadRecipe, logName, stem } from "@/lib/judge";
import { getRoundIndex, getStamp } from "@/lib/vps";
import s from "./round.module.css";

export const revalidate = 60;

type Props = { params: Promise<{ i: string }> };

/** A round number as the site writes it: 1 to 999999999, no sign, no leading zero. */
const ROUND = /^[1-9]\d{0,8}$/;

/** No round is built ahead: each is rendered on its first visit, then cached like every page
 * (the documented way to get that is an empty list). Building 48 rounds ahead made one build
 * send over 600 requests to the VPS, as parallel workers each refreshed the check files. */
export async function generateStaticParams(): Promise<{ i: string }[]> {
  return [];
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { i } = await params;
  return { title: ROUND.test(i) ? `Round ${i}` : "Round" };
}

export default async function RoundPage({ params }: Props) {
  const { i: raw } = await params;
  if (!ROUND.test(raw)) notFound(); // before any request: a random id costs the VPS nothing
  const i = Number(raw);
  const index = await getRoundIndex();
  if (!index.ok) {
    return (
      <>
        <SiteHeader current="rounds" />
        <main id="main" className="wrap">
          <PageHead title={`Round ${i}`} />
          <VpsDown url={index.url} reason={index.reason} />
        </main>
        <SiteFooter />
      </>
    );
  }
  const entry = index.data.entries.find((e) => e.round === i);
  if (!entry) notFound(); // not published: no per-round file is fetched
  const prev = index.data.entries.find((e) => e.round === i - 1);
  const { stamp, check, checked } = await getStamp(index.data, i);
  const rounds = index.data.entries.map((e) => e.round);

  return (
    <>
      <SiteHeader current="rounds" />
      <main id="main" className="wrap">
        <PageHead title={`Round ${i}`}>
          Ended at block {entry.endBlock}. Its log is public, and this is what the validator&apos;s
          self-check says about it.
        </PageHead>
        <section className="section" aria-label="Self-check">
          <div className={s.top}>
            <Stamp round={i} word={stamp.word} sha={entry.sha256} large />
            <div className={s.side}>
              <p>{stamp.detail}.</p>
              <HashChain entry={entry} prev={prev} />
              <p className="muted small">
                Each log records the sha256 of the one before it, and recompute checks that link.
                From rounds/index.json, <AsOf at={index.fetchedAt} />.
              </p>
            </div>
          </div>
        </section>
        {check && (
          <section className="section" aria-labelledby="run">
            <h2 id="run">The self-check run</h2>
            <dl className={s.facts}>
              <dt>Result</dt>
              <dd>
                {check.counts.ok} ok, {check.counts.skip} skipped, {check.counts.fail} failed (exit{" "}
                {check.exitCode ?? "none"})
              </dd>
              <dt>Skipped, not counted as passed</dt>
              <dd>{check.skipped.join(", ") || "none"}</dd>
              <dt>Failed</dt>
              <dd>{check.failed.join(", ") || "none"}</dd>
              <dt>Checked at</dt>
              <dd>{check.checkedAt}</dd>
              <dt>Duration</dt>
              <dd>{check.durationS} s, attempt {check.attempts}</dd>
              <dt>Tool</dt>
              <dd>
                ledgerline {check.tool.ledgerline} at commit <code>{check.tool.codeSha}</code>
              </dd>
              <dt>Command</dt>
              <dd>
                <code>{check.command.join(" ")}</code>
              </dd>
            </dl>
          </section>
        )}
        <section className="section" aria-labelledby="yourself">
          <h2 id="yourself">Check it yourself</h2>
          <CommandBlock
            caption={`Round ${i}: download this log, the rounds it depends on and the index, then recompute against the chain`}
            text={downloadRecipe(i, rounds, vpsUrl())}
            copyLabel={`the commands for round ${i}`}
          />
          <p className="small muted">
            Raw files: <a href={`${vpsUrl()}/rounds/${logName(i)}`}>{logName(i)}</a>
            {checked && (
              <>
                {" "}and the validator&apos;s own page,{" "}
                <a href={`${vpsUrl()}/rounds/${stem(i)}.html`}>{stem(i)}.html</a>
              </>
            )}
            .
          </p>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
```

`site/app/rounds/[i]/round.module.css`:

```css
.top {
  display: grid;
  gap: 2rem;
  align-items: start;
}

@media (min-width: 48rem) {
  .top {
    grid-template-columns: auto minmax(0, 1fr);
    gap: 3rem;
  }
}

.side {
  display: grid;
  gap: 1.25rem;
  min-width: 0;
}

.facts {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: 0.375rem 1.25rem;
  margin: 0;
  font-size: var(--text-sm);
}

.facts dt {
  color: var(--paper-2);
}

.facts dd {
  margin: 0;
  overflow-wrap: anywhere;
}
```

- [ ] **Step 5: Build with the mock and read the pages**

Shell A: `cd site && node scripts/mock-vps.mjs 8199 | tee mock.log`.

Shell B: `cd site && npx tsc --noEmit && rm -rf .next && LEDGERLINE_VPS_URL=http://127.0.0.1:8199 npx next build && LEDGERLINE_VPS_URL=http://127.0.0.1:8199 npx next start -p 3100`.

Expected:
- The route table has `○ /leaderboard 1m`, `○ /rounds 1m` and `● /rounds/[i]`. No round page is prebuilt.

Shell C:

```bash
curl -s http://127.0.0.1:3100/leaderboard | grep -o "0\.9745\|Submitted weight (u16)\|5H3sCU" | sort -u
curl -s http://127.0.0.1:3100/rounds | grep -o ">MATCH<" | head -1
curl -s http://127.0.0.1:3100/rounds/1 | grep -o ">MATCH<\|1 checks ok, 1 skipped, 0 failed\|--round 1" | sort -u
```

Expected:
- the first command prints all three strings;
- the second prints `>MATCH<`;
- the third prints all three strings. "1 checks ok" is the Python badge's own wording.

- [ ] **Step 6: Proof 4: an unknown round costs no VPS request (S4)**

```bash
for p in 2 99 abc 0001 01 1000000000; do
  b=$(grep -c " GET " mock.log)
  c=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:3100/rounds/$p")
  a=$(grep -c " GET " mock.log)
  echo "/rounds/$p $c VPS requests: $((a-b))"
done
```

Expected (measured at plan time): six lines `/rounds/<p> 404 VPS requests: 0`. Stop the server and the mock, and delete `mock.log`.

- [ ] **Step 7: Commit**

```bash
git add site/components/Hotkey.tsx site/components/Hotkey.module.css site/components/HashChain.tsx \
  site/components/HashChain.module.css site/app/leaderboard/page.tsx site/app/rounds/page.tsx \
  "site/app/rounds/[i]/page.tsx" "site/app/rounds/[i]/round.module.css"
git commit -m "site: leaderboard, rounds and round pages; unknown rounds 404 without a VPS request

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Verify and Try pages, gateway facts, site README

**Files:**
- Create: `tests/test_site_gateway_facts.py`
- Create: `site/content/gateway.json`, `site/content/receipt-example.json`
- Create: `site/app/verify/page.tsx`, `site/app/verify/verify.module.css`, `site/app/try/page.tsx`
- Create: `site/README.md`

**Interfaces:**
- **Consumes (Python):**
  - `ledgerline.gateway.pages.BANNER` and `PRIVACY`;
  - `ledgerline.gateway.inputs.MAX_UPLOAD_BYTES`, `MAX_PIXELS`, `MAX_SIDE`, `MAX_ASPECT`;
  - `ledgerline.config.gateway_settings` and `gateway_key_daily`;
  - `ledgerline.schemas.registry.SCHEMA_IDS`;
  - the gateway sources (`ledgerline/gateway/*.py`), scanned for `(status, "code")` pairs and `{"error": ...}` responses;
  - `ledgerline.gen.round.plan_round`, `build_truth` and `truth_sha256`.
- **Consumes (TypeScript):** `getRoundIndex`, `getGateway`, `downloadRecipe`, `WINDOW`, `repoPublic`, `REPO_URL`, `vpsUrl`, and the Task 3 components.
- **Produces:**
  - routes `/verify` and `/try`;
  - `content/gateway.json`: `note`, `banner`, `privacy`, `schemaIds`, `maxUploadBytes`, `maxPixels`, `maxSide`, `maxAspect`, `defaults{ipPerHour,keyDaily,dailyCalls,maxInflight}`, `errors[[status, code, when]]`;
  - `content/receipt-example.json`.

- [ ] **Step 1: The failing facts test (D18)**

`tests/test_site_gateway_facts.py`:

```python
"""The public site's /try page restates the gateway's limits, error codes and notices
(site/content/gateway.json) and shows one example result (site/content/receipt-example.json).
These tests fail when the copy drifts from the code (Plan 6 D18)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ledgerline.config import gateway_key_daily, gateway_settings
from ledgerline.gateway import inputs, pages
from ledgerline.gen.round import build_truth, plan_round, truth_sha256
from ledgerline.schemas.registry import SCHEMA_IDS

ROOT = Path(__file__).resolve().parents[1]
FACTS = ROOT / "site" / "content" / "gateway.json"
VLM = "5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau"


def test_gateway_facts_match_the_gateway(tmp_path):
    f = json.loads(FACTS.read_text(encoding="utf-8"))
    assert f["banner"] == pages.BANNER and f["privacy"] == pages.PRIVACY
    assert f["schemaIds"] == list(SCHEMA_IDS)
    assert (f["maxUploadBytes"], f["maxPixels"], f["maxSide"], f["maxAspect"]) == (
        inputs.MAX_UPLOAD_BYTES, inputs.MAX_PIXELS, inputs.MAX_SIDE, inputs.MAX_ASPECT)
    s = gateway_settings({"LEDGERLINE_WALLET_HOTKEY": "gateway",
                          "LEDGERLINE_GATEWAY_TRUSTED": f"{VLM}@http://127.0.0.1:8091",
                          "LEDGERLINE_PUBLIC_DIR": str(tmp_path / "public"),
                          "LEDGERLINE_GATEWAY_DIR": str(tmp_path / "gateway")})
    assert f["defaults"] == {"ipPerHour": s.ip_per_hour, "keyDaily": gateway_key_daily({}),
                             "dailyCalls": s.daily_calls, "maxInflight": s.max_inflight}


def test_error_codes_match_the_gateway():
    f = json.loads(FACTS.read_text(encoding="utf-8"))
    site = {(status, code) for status, code, _ in f["errors"]}
    src = "".join(p.read_text(encoding="utf-8")
                  for p in (ROOT / "ledgerline" / "gateway").glob("*.py"))
    raised = {(int(s), c) for s, c in re.findall(r"\((4\d\d|5\d\d), \"([a-z_]+)\"", src)}
    responded = {(int(s), c) for c, s in re.findall(
        r"\{\"error\": \"([a-z_]+)\", \"detail\": [^}]*\}, (\d{3})", src, flags=re.DOTALL)}
    # bad_form is the upload page's own form error; the site documents the JSON API
    assert site == (raised | responded) - {(400, "bad_form")}


def test_the_example_result_is_generator_truth():
    # /try labels it "the true fields of a document the generator makes from seed 00...00
    # (document 4, receipt.v1)"; its hash is pinned in tests/golden/truth_v1.json
    example = json.loads((ROOT / "site" / "content" / "receipt-example.json").read_text(
        encoding="utf-8"))
    doc = plan_round(bytes(32), 8)[4]
    assert doc.schema_id == "receipt.v1"
    assert json.loads(json.dumps(build_truth(doc).truth)) == example
    assert truth_sha256(example) == (
        "4b1ccb9b63ec4a4a4357a3643ec7213b89fac11d9ebe3eb682e51fefe06fff26")
```

Run: `uv run pytest tests/test_site_gateway_facts.py -q`
Expected: FAIL, `FileNotFoundError` for `site/content/gateway.json` and `site/content/receipt-example.json`.

- [ ] **Step 2: The facts the site restates**

`site/content/gateway.json`:

```json
{
  "note": "Facts about the gateway, copied from ledgerline/gateway and ledgerline/config.py; tests/test_site_contract.py checks every value against the Python source.",
  "banner": "Demo service on Bittensor testnet: do not upload sensitive documents (no IDs, bank statements, medical or personal records).",
  "privacy": "Your file is handled in memory and is never written to disk or to logs on this server. We keep only the time, the schema, the file's size, type and SHA-256, which miner answered and how long it took. Your IP address is held in memory for the hourly limit and is never stored. Photo metadata (EXIF, GPS) is removed and the image is scaled to at most 2048 pixels before it leaves this server. The miner sends that image to its third-party vision-model API to read it, and keeps the extracted JSON (not the image) in memory for up to 30 minutes, so the same upload again is answered from memory.",
  "schemaIds": ["commercial_invoice.v1", "receipt.v1", "vn_einvoice.v1"],
  "maxUploadBytes": 10485760,
  "maxPixels": 50000000,
  "maxSide": 2048,
  "maxAspect": 8,
  "defaults": {"ipPerHour": 10, "keyDaily": 20, "dailyCalls": 200, "maxInflight": 2},
  "errors": [
    [401, "api_key", "no API key, or one that is not valid"],
    [503, "keys_unavailable", "the key store could not be read"],
    [429, "ip_rate", "more than the hourly limit from one address"],
    [503, "daily_cap", "the whole service's daily budget is used up (resets 00:00 UTC)"],
    [429, "key_quota", "this key's daily quota is used up (resets 00:00 UTC)"],
    [503, "busy", "two extractions are already running"],
    [413, "too_large", "the body is over the size limit"],
    [408, "slow_upload", "the upload did not arrive within 30 s"],
    [422, "schema_id", "an unknown schema_id"],
    [400, "empty", "no file was uploaded"],
    [415, "heic", "a HEIC/HEIF photo: send a JPEG"],
    [415, "unsupported_type", "not a PNG, JPEG or PDF"],
    [413, "too_many_pixels", "over the pixel limit"],
    [422, "bad_aspect", "an image more than 8 times longer than it is wide"],
    [413, "too_detailed", "the image does not fit the miners' 3 MiB limit even as a JPEG"],
    [422, "undecodable", "the file could not be decoded as an image"],
    [415, "pdf_unavailable", "PDF uploads are not enabled on this server"],
    [422, "pdf_unreadable", "the PDF could not be rendered"],
    [422, "pdf_pages", "the PDF has more than one page"],
    [422, "pdf_page_size", "the PDF page is larger than 200 inches"],
    [502, "no_answer", "no trusted miner returned a usable answer"],
    [504, "timeout", "the miners did not answer in time"]
  ]
}
```

`site/content/receipt-example.json` holds the true fields of document 4 of the generator's round for seed `00…00`. Its `truth_sha256` is pinned in `tests/golden/truth_v1.json`:

```json
{
  "invoice_number": "#491882",
  "issue_date": "2026-10-01",
  "currency": "VND",
  "seller": {
    "name": "Quán Hòa Bình",
    "address": "Số 436 Lý Thường Kiệt, Phường Bến Thành, TP. Hà Nội",
    "tax_id": "6836922638"
  },
  "payment_method": "card",
  "subtotal": 782000,
  "tax_total": 62560,
  "total": 844560,
  "arithmetic_consistent": true,
  "line_items": [
    {
      "description": "Nước rửa chén 750ml",
      "quantity": 1,
      "unit_price": 38000,
      "amount": 38000
    },
    {
      "description": "Gạo ST25 túi 5kg",
      "quantity": 3,
      "unit_price": 180000,
      "amount": 540000
    },
    {
      "description": "Giấy in A4 70gsm (ram)",
      "quantity": 3,
      "unit_price": 68000,
      "amount": 204000
    }
  ]
}
```

Run: `uv run pytest tests/test_site_gateway_facts.py -q && uv run ruff check tests/test_site_gateway_facts.py`
Expected: `3 passed`; `All checks passed!`

If the Plan 4 fix wave has changed a limit, an error code or the privacy text by the time this runs, the test names the difference. Copy the code's value into `gateway.json`, never the other way round.

- [ ] **Step 3: The verify page**

`site/app/verify/page.tsx`:

```tsx
import type { Metadata } from "next";
import Link from "next/link";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { StampWordTag } from "@/components/Stamp";
import { VpsDown } from "@/components/VpsDown";
import { REPO_URL, repoPublic, vpsUrl } from "@/lib/config";
import { downloadRecipe, WINDOW } from "@/lib/judge";
import { getRoundIndex } from "@/lib/vps";
import s from "./verify.module.css";

export const revalidate = 60;
export const metadata: Metadata = { title: "Verify a round" };

export default async function VerifyPage() {
  const index = await getRoundIndex();
  const newest = index.ok ? index.data.entries.at(-1) : undefined;
  return (
    <>
      <SiteHeader current="verify" />
      <main id="main" className="wrap">
        <PageHead title="Verify a round">
          Every score on this site can be recomputed from the published logs with one command. The
          validator runs the same command on its own rounds and stamps the result.
        </PageHead>
        <section className="section" aria-labelledby="newest">
          <h2 id="newest" className="visually-hidden">
            The commands
          </h2>
          {newest && index.ok ? (
            <CommandBlock
              caption={`The newest published round, ${newest.round} (from rounds/index.json, fetched with this page)`}
              text={downloadRecipe(newest.round, index.data.entries.map((e) => e.round), vpsUrl())}
              copyLabel={`the commands for round ${newest.round}`}
            />
          ) : (
            <VpsDown url={index.url} reason={index.ok ? "no published rounds yet" : index.reason} />
          )}
          {index.ok && (
            <p className="small muted">
              Index <AsOf at={index.fetchedAt} />. For another round, open it from{" "}
              <Link href="/rounds">Rounds</Link>.
            </p>
          )}
          <p className="small">
            Run it on Linux or macOS with Python 3.12, in a checkout of the Ledgerline repository after{" "}
            <code>uv sync --extra chain</code>. Without chain access, drop{" "}
            <code>--chain --network test --netuid 697</code> and add <code>--skip-signatures</code>.{" "}
            {repoPublic() ? (
              <>
                The code is at <a href={REPO_URL}>{REPO_URL.replace("https://", "")}</a>.
              </>
            ) : (
              <>The repository is not public yet; until it is, the validator&apos;s self-check runs this command on every round.</>
            )}
          </p>
        </section>

        <section className="section" aria-labelledby="steps">
          <h2 id="steps">What the commands do</h2>
          <ol className={s.steps}>
            <li>
              <h3>Download</h3>
              <p className="muted">
                The round&apos;s log, the published rounds in the {WINDOW} before it (recompute reads them
                for the moving averages and the clusters) and <code>rounds/index.json</code>, from the
                validator&apos;s public files.
              </p>
            </li>
            <li>
              <h3>Recompute</h3>
              <p className="muted">
                <code>ledgerline recompute</code> regenerates the round&apos;s documents from its seed,
                checks every miner&apos;s signature, rescores every answer and replays the clusters and
                weights. With <code>--chain</code> it also checks the log against the validator&apos;s
                commitment on chain and the drand pulse the chain stores.
              </p>
            </li>
            <li>
              <h3>Compare</h3>
              <p className="muted">
                Each check prints one line: <code>ok</code>, <code>FAIL</code>, or <code>skip</code> with
                the reason it could not run. The last line is the verdict, and the exit code says the
                same: 0 MATCH, 1 MISMATCH, 2 an input or setup error, 3 inconclusive.
              </p>
            </li>
          </ol>
        </section>

        <section className="section" aria-labelledby="words">
          <h2 id="words">What a stamp means</h2>
          <dl className={s.words}>
            <dt>
              <StampWordTag word="MATCH" />
            </dt>
            <dd>
              The validator&apos;s self-check ran recompute on this exact log and every check that ran
              passed. Skipped checks are listed on the round&apos;s page and never count as passed.
            </dd>
            <dt>
              <StampWordTag word="MISMATCH" />
            </dt>
            <dd>The self-check ran on this exact log and at least one check failed; the round page names it.</dd>
            <dt>
              <StampWordTag word="NOT CHECKED" />
            </dt>
            <dd>
              No result for the log&apos;s current bytes: the self-check has not run yet, it has not
              reached a verdict (it tries up to 4 times, 15 minutes apart), or the log changed after it
              ran. The site never fills this in itself.
            </dd>
          </dl>
        </section>

        <section className="section" aria-labelledby="late">
          <h2 id="late">Why logs are two tempos late</h2>
          <p className="muted">
            Weights are set with commit-reveal: the chain keeps a validator&apos;s weights hidden for two
            tempos (commit_reveal_period 2, a tempo is 360 blocks). A log holds every score, so
            publishing it sooner would reveal the weights before the chain does. Each log is published
            once 2 tempos (720 blocks) have passed since its round ended.
          </p>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
```

`site/app/verify/verify.module.css`:

```css
.steps {
  display: grid;
  gap: 1.5rem;
  margin: 0;
  padding: 0 0 0 1.25rem;
}

.steps li {
  display: grid;
  gap: 0.375rem;
  padding-left: 0.25rem;
}

.steps li::marker {
  font-family: var(--mono);
  color: var(--paper-3);
}

.words {
  display: grid;
  gap: 0.5rem 2rem;
  margin: 0;
}

@media (min-width: 48rem) {
  .words {
    grid-template-columns: 10rem minmax(0, 1fr);
  }
}

.words dd {
  margin: 0 0 1rem;
  color: var(--paper-2);
}
```

- [ ] **Step 4: The try page (D15)**

`site/app/try/page.tsx`:

```tsx
import type { Metadata } from "next";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { LedgerTable } from "@/components/LedgerTable";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import facts from "@/content/gateway.json";
import example from "@/content/receipt-example.json";
import notice from "@/components/Notice.module.css";
import { getGateway } from "@/lib/vps";

export const revalidate = 60;
export const metadata: Metadata = { title: "Try an extraction" };

const MiB = 1024 * 1024;

export default async function TryPage() {
  const gw = await getGateway();
  const host = gw.state === "not-open" ? "http://HOST:8101" : gw.url;
  const curl = [
    'curl -H "Authorization: Bearer $KEY" -H "Content-Type: image/jpeg" \\',
    "  --data-binary @photo.jpg \\",
    `  "${host}/v1/extract?schema_id=receipt.v1"`,
  ].join("\n");
  return (
    <>
      <SiteHeader current="try" />
      <main id="main" className="wrap">
        <PageHead title="Try an extraction">
          Send a photo or a one-page PDF of a receipt or invoice and get its fields back as JSON, read
          by one of the subnet operator&apos;s own miners.
        </PageHead>

        <section className="section" aria-labelledby="status">
          <h2 id="status" className="visually-hidden">
            Gateway status
          </h2>
          {gw.state === "open" ? (
            <div className={notice.notice}>
              <p>
                The gateway is open: {gw.health.budgetLeftToday} extractions are left in today&apos;s
                budget (from <code>{gw.url}/health</code>, <AsOf at={gw.fetchedAt} />).
              </p>
              <p>
                <a href={`${gw.url}/`}>Open the upload page</a>. It is plain HTTP on the validator&apos;s
                server, so your file crosses the network unencrypted.
              </p>
            </div>
          ) : gw.state === "not-open" ? (
            <div className={notice.notice} role="status">
              <p className={notice.title}>The public endpoint is not open yet</p>
              <p className="small">
                There is no upload page to link to yet. This page describes the API it will serve, with
                the limits already in its code.
              </p>
            </div>
          ) : (
            <div className={notice.notice} role="status">
              <p className={notice.title}>The gateway did not answer</p>
              <p className="small">
                <code>{gw.url}/health</code>: {gw.reason}. Try again later.
              </p>
            </div>
          )}
          <p className="small">
            <strong>{facts.banner}</strong>
          </p>
        </section>

        <section className="section" aria-labelledby="api">
          <h2 id="api">The API</h2>
          <p className="muted">
            <code>POST /v1/extract?schema_id=…</code> with the file as the raw request body, its type in{" "}
            <code>Content-Type</code> and an API key in <code>Authorization: Bearer</code>. Keys are
            free and given out by hand while the subnet is on testnet. <code>schema_id</code> is one of{" "}
            {facts.schemaIds.map((id, k) => (
              <span key={id}>
                {k > 0 && (k === facts.schemaIds.length - 1 ? " or " : ", ")}
                <code>{id}</code>
              </span>
            ))}
            .
          </p>
          <CommandBlock caption="A request (set KEY to your API key)" text={curl} copyLabel="the curl command" />
          <p className="muted">
            The answer is JSON with <code>result</code> (the fields), <code>confidence</code> (per field,
            when the miner gives one), <code>served_by</code> (the miner&apos;s hotkey, uid, latency and
            every miner tried), <code>accuracy</code> (that miner&apos;s measured accuracy on generated
            documents of the same type, from the published logs: there is no ground truth for an
            upload), <code>upload</code> (size, sha256, and what was sent on) and the privacy{" "}
            <code>notice</code>.
          </p>
          <CommandBlock
            caption="Example of the result format, not a recorded call: the true fields of a document the generator makes from seed 00…00 (document 4, receipt.v1; its sha256 4b1ccb9b… is in tests/golden/truth_v1.json)"
            text={JSON.stringify(example, null, 2)}
            copyLabel="the example"
          />
        </section>

        <section className="section" aria-labelledby="limits">
          <h2 id="limits">Limits</h2>
          <ul className="muted">
            <li>
              Files up to {facts.maxUploadBytes / MiB} MiB: PNG, JPEG, or a PDF with one page. HEIC photos
              are refused: send a JPEG.
            </li>
            <li>
              Images up to {facts.maxPixels.toLocaleString("en-US")} pixels, no more than {facts.maxAspect}{" "}
              times longer than wide. The image is scaled to at most {facts.maxSide} pixels and its
              metadata removed before it leaves the server.
            </li>
            <li>
              {facts.defaults.ipPerHour} extractions per hour from one address, {facts.defaults.keyDaily}{" "}
              per day per API key, {facts.defaults.dailyCalls} miner calls a day for the whole service (a retry on a second
              miner is a second call),{" "}
              {facts.defaults.maxInflight} at a time. These are the defaults in the code; the live budget
              is shown above once the gateway is open.
            </li>
          </ul>
          <LedgerTable
            caption="Errors: the HTTP status and the error code in the JSON answer"
            head={
              <tr>
                <th scope="col" className="n">Status</th>
                <th scope="col">Code</th>
                <th scope="col">When</th>
              </tr>
            }
          >
            {facts.errors.map(([status, code, when]) => (
              <tr key={String(code)}>
                <td className="n">{status}</td>
                <td>
                  <code>{code}</code>
                </td>
                <td>{when}</td>
              </tr>
            ))}
          </LedgerTable>
        </section>

        <section className="section" aria-labelledby="privacy">
          <h2 id="privacy">Privacy</h2>
          <p>{facts.privacy}</p>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
```

- [ ] **Step 5: The site README (D25)**

`site/README.md`:

````markdown
# Ledgerline public site

The public face of the Ledgerline subnet: live leaderboard, published rounds with the
validator's self-check stamp, how to verify a round, and the extraction API. Next.js 16 (App
Router), React 19, TypeScript, CSS Modules. No UI kit, no analytics, no cookies, no
third-party requests from a visitor's browser.

## Run it

```sh
npm ci
npm test            # vitest: parsers, verdict rule, recipe, formatting, bounded fetch
npm run typecheck   # tsc --noEmit
npm run contrast    # WCAG contrast of every token pair, both themes
npm run build       # works with the VPS down: pages then say so
npm start           # http://localhost:3000
node scripts/js-budget.mjs index 145   # JS shipped to / (gzip), after a build
```

Node 24 or newer. Three Python tests (run with the rest of the suite) check that this site's
copies still match the Python code: `tests/test_site_contract.py` (the self-check's command,
download recipe and check.json format), `tests/test_site_gateway_facts.py` (the gateway's
limits, error codes and notices) and `tests/test_brand.py` (the colour tokens).

To see the live and failure states without the VPS, run `node scripts/mock-vps.mjs` (port 8199)
and build with `LEDGERLINE_VPS_URL=http://127.0.0.1:8199`; stop the mock to play "VPS down".

## Settings

All server-side; nothing is sent to the browser.

| Variable | Default | Meaning |
|---|---|---|
| `LEDGERLINE_VPS_URL` | `http://77.216.230.5:8100` | The validator's public files (serve-public) |
| `LEDGERLINE_GATEWAY_URL` | empty | The gateway; empty shows "not open yet" and fetches nothing |
| `LEDGERLINE_REPO_PUBLIC` | unset | `1` shows the GitHub links |

## Data and caching

Pages are static and regenerated at most once a minute (`revalidate = 60`); a round's page is
rendered on its first visit and then cached the same way. VPS reads go through `unstable_cache`
entries shared by every page (the newest 48 rounds' check files are one entry, read 4 at a
time), so the VPS sees about one request per file per minute however many people visit. A
failed refresh keeps the last good data, and every figure says when it was fetched; the
browser marks it "stale" after 10 minutes. With no good data ever, a page says the VPS is not
reachable and shows nothing in its place. A round number that is not in `rounds/index.json`
is a 404 without any request for that round.

The stamp on a round is the validator's own self-check result (`round-NNNNNN.check.json`),
shown only when it is for the current bytes of the round's log: the site checks the log's
gzip sha256 against the check and its gunzipped sha256 against `rounds/index.json`. The site
never computes a verdict itself.

## Deploy

Vercel project `ledgerline`, root directory `site/`, the three variables above, Production
only. Roll back with `vercel rollback` (or `vercel remove ledgerline` to take it down).

## Fonts

Instrument Serif, Inter and JetBrains Mono: self-hosted by `next/font` at build time. The Open
Graph image uses the woff files in `assets/fonts/` (SIL Open Font License 1.1, licence texts
beside them), from the @fontsource packages.
````

- [ ] **Step 6: The full site, every check**

Shell A: `cd site && node scripts/mock-vps.mjs 8199`.

Shell B:

```bash
cd site && npx vitest run && npx tsc --noEmit && npm run contrast > /dev/null && echo contrast-ok
grep -rn "dangerouslySetInnerHTML" app components lib | wc -l
rm -rf .next && LEDGERLINE_VPS_URL=http://127.0.0.1:8199 npx next build
node scripts/js-budget.mjs index 145
LEDGERLINE_VPS_URL=http://127.0.0.1:8199 npx next start -p 3100
```

Expected:
- vitest reports `32 passed`; `contrast-ok`; the grep prints `0`.
- The route table:

  ```
  ┌ ○ /                         1m      1y
  ├ ○ /_not-found
  ├ ○ /icon.svg
  ├ ○ /leaderboard              1m      1y
  ├ ○ /opengraph-image
  ├ ○ /rounds                   1m      1y
  ├ ● /rounds/[i]
  ├ ○ /try                      1m      1y
  └ ○ /verify                   1m      1y
  ```

- JS: `138.1 KB` and `OK`.

Shell C:

```bash
for p in / /leaderboard /rounds /rounds/1 /verify /try; do
  curl -s -D h.txt "http://127.0.0.1:3100$p" -o p.html
  printf "%-13s %s csp=%s | " "$p" "$(head -1 h.txt | cut -d' ' -f2)" "$(grep -ci '^content-security-policy' h.txt)"
  for w in "0.9745" "MATCH" "ledgerline recompute --chain --network test --netuid 697 --public public --round 1" \
           "not open yet" "not public yet"; do grep -q -- "$w" p.html && printf "[%s] " "${w:0:24}"; done; echo
done
grep -c 'href="[^"]*:8101' p.html; rm -f h.txt p.html
```

Expected (measured at plan time):

```
/             200 csp=1 | [0.9745] [MATCH] [ledgerline recompute --c]
/leaderboard  200 csp=1 | [0.9745]
/rounds       200 csp=1 | [MATCH]
/rounds/1     200 csp=1 | [MATCH] [ledgerline recompute --c]
/verify       200 csp=1 | [MATCH] [ledgerline recompute --c] [not public yet]
/try          200 csp=1 | [not open yet]
0
```

The last line is the count of links from `/try` to port 8101. With the gateway not open there are none; the curl example uses `http://HOST:8101`.

Then the gateway's "unreachable" state:
- Stop the server.
- Rebuild with `LEDGERLINE_GATEWAY_URL=http://127.0.0.1:8199 LEDGERLINE_VPS_URL=http://127.0.0.1:8199`. The mock answers `/health` with 404.
- Run `grep -o "The gateway did not answer[^.]*" .next/server/app/try.html`. It prints the sentence with `/health not found (404)`.

Stop the server and the mock.

- [ ] **Step 7: Commit**

```bash
git add tests/test_site_gateway_facts.py site/content/gateway.json site/content/receipt-example.json \
  site/app/verify/page.tsx site/app/verify/verify.module.css site/app/try/page.tsx site/README.md
git commit -m "site: verify and try pages; gateway facts pinned to the gateway's code

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: The brand module for the VPS pages

**Files:**
- Create: `ledgerline/brand.py`, `tests/test_brand.py`

**Interfaces:**
- **Consumes:** `site/app/globals.css` (Task 2), read by the test only.
- **Produces** (used by Task 7):
  - `brand.SITE_URL: str` (`""` until Task 9) and `SITE_LABEL`;
  - `TOKENS: dict[str, dict[str, str]]`, keyed `"dark"` and `"light"`;
  - `CSS: str` and `MARK_SVG: str`;
  - `esc(x) -> str` (`html.escape`, quotes and all; `None` → `""`);
  - `stamp(i: int, cls: str, sha: str) -> str`, where `cls` is `"MATCH" | "MISMATCH" | "none"`;
  - `page(title: str, body: str, nav: Sequence[tuple[str, str]] = ()) -> str`. It escapes the title and the nav. The body is the caller's already-escaped HTML.

- [ ] **Step 1: The failing test**

`tests/test_brand.py`:

```python
"""ledgerline/brand.py: the VPS pages' look, kept equal to the public site's tokens (Plan 6 D19)."""

from __future__ import annotations

import re
from pathlib import Path

from ledgerline import brand

CSS = (Path(__file__).resolve().parents[1] / "site" / "app" / "globals.css").read_text(
    encoding="utf-8")


def _block(start: int) -> dict[str, str]:
    body = CSS[start:CSS.index("}", start)]
    return dict(re.findall(r"--([a-z0-9-]+):\s*([^;]+);", body))


def test_tokens_equal_the_site():
    light = CSS.index("@media (prefers-color-scheme: light)")
    assert _block(CSS.index(":root {")) == brand.TOKENS["dark"]
    assert _block(light) == brand.TOKENS["light"]


def test_css_loads_nothing():
    for bad in ("url(", "@import", "@font-face", "http"):
        assert bad not in brand.CSS
    for theme in ("dark", "light"):
        for k, v in brand.TOKENS[theme].items():
            assert f"--{k}:{v};" in brand.CSS


def test_page_escapes_title_and_nav(monkeypatch):
    monkeypatch.setattr(brand, "SITE_URL", "")
    html = brand.page('<b>"x"</b>', "<p>body</p>", [('/a"b', "<i>n</i>")])
    assert "<title>&lt;b&gt;&quot;x&quot;&lt;/b&gt;</title>" in html
    assert 'href="/a&quot;b"' in html and "&lt;i&gt;n&lt;/i&gt;" in html
    assert "<p>body</p>" in html and "<script" not in html and "http" not in html


def test_site_link_only_when_set(monkeypatch):
    monkeypatch.setattr(brand, "SITE_URL", "https://ledgerline.example")
    assert '<a href="https://ledgerline.example">Public site</a>' in brand.page("t", "")


def test_stamp_words():
    assert '<p class="stamp MATCH">' in brand.stamp(7, "MATCH", "ab" * 32)
    assert "<b>MISMATCH</b>" in brand.stamp(7, "MISMATCH", "ab" * 32)
    s = brand.stamp(7, "none", "ab" * 32)
    assert '<p class="stamp none">' in s and "<b>NOT CHECKED</b>" in s
    assert "sha256 abababab</small>" in s and "Round 7" in s
```

Run: `uv run pytest tests/test_brand.py -q`
Expected: FAIL, `ImportError: cannot import name 'brand' from 'ledgerline'`.

- [ ] **Step 2: The module**

`ledgerline/brand.py`:

```python
"""Ledgerline's "audit ledger" brand for the pages the Python services render: the gateway's
upload, result and error pages, the self-check's round pages and the validator's leaderboard page
(spec 2026-12-11 §4, §7). The colour tokens are the public site's (site/app/globals.css;
tests/test_brand.py keeps the two equal). Fonts are system stacks: these pages load nothing, and
the gateway's CSP is default-src 'none'. Callers escape every value they put in a body."""

from __future__ import annotations

import html
from collections.abc import Sequence
from typing import Any

SITE_URL = ""  # the public site, set after its first deploy (Plan 6 Task 9); "" shows no link
SITE_LABEL = "Public site"

TOKENS: dict[str, dict[str, str]] = {
    "dark": {
        "ink": "#0E100F",
        "ink-raised": "#151816",
        "paper": "#ECE8DF",
        "paper-2": "rgba(236, 232, 223, 0.68)",
        "paper-3": "rgba(236, 232, 223, 0.50)",
        "rule": "rgba(236, 232, 223, 0.09)",
        "rule-strong": "rgba(236, 232, 223, 0.42)",
        "verified": "#7FD6A8",
        "mismatch": "#FF6B6B",
        "pending": "#E8B55B",
    },
    "light": {
        "ink": "#F6F3EC",
        "ink-raised": "#FFFFFF",
        "paper": "#151816",
        "paper-2": "rgba(21, 24, 22, 0.70)",
        "paper-3": "rgba(21, 24, 22, 0.64)",
        "rule": "rgba(21, 24, 22, 0.10)",
        "rule-strong": "rgba(21, 24, 22, 0.50)",
        "verified": "#1E7A4C",
        "mismatch": "#B42318",
        "pending": "#8A5A00",
    },
}

_SERIF = 'ui-serif,"Iowan Old Style",Georgia,serif'
_SANS = 'system-ui,-apple-system,"Segoe UI",Roboto,sans-serif'
_MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"


def _vars(theme: str) -> str:
    return "".join(f"--{k}:{v};" for k, v in TOKENS[theme].items())


CSS = (
    f":root{{color-scheme:dark;{_vars('dark')}}}"
    f"@media (prefers-color-scheme:light){{:root{{color-scheme:light;{_vars('light')}}}}}"
    "*{box-sizing:border-box}"
    "html{background:var(--ink);color:var(--paper)}"
    f"body{{font:16px/1.6 {_SANS};max-width:64rem;margin:0 auto;padding:0 1rem 3rem}}"
    "header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;"
    "gap:.5rem 1.5rem;padding:1rem 0;margin-bottom:2rem;border-bottom:1px solid var(--rule)}"
    ".brand{display:inline-flex;align-items:center;gap:.5rem;font-weight:600}"
    "nav{display:flex;flex-wrap:wrap;gap:.25rem 1.25rem;font-size:.9375rem}"
    "nav a{color:var(--paper-2)}"
    f"h1{{font:400 2.25rem/1.15 {_SERIF};letter-spacing:-.01em;margin:0 0 1rem}}"
    "h2{font-size:1.25rem;font-weight:600;line-height:1.3;margin:2.5rem 0 .75rem}"
    "p{max-width:70ch}"
    "a{color:inherit;text-decoration-color:var(--rule-strong);text-underline-offset:.2em}"
    "a:hover{text-decoration-color:currentColor}"
    ":focus-visible{outline:2px solid var(--paper);outline-offset:3px}"
    f"code,pre{{font-family:{_MONO};font-size:.9em;font-variant-numeric:tabular-nums}}"
    "pre{background:var(--ink-raised);border:1px solid var(--rule);"
    "border-left:3px solid var(--verified);border-radius:6px;padding:1rem;overflow:auto}"
    ".scroll{overflow:auto;border-top:1px solid var(--rule-strong)}"
    "table{border-collapse:collapse;width:100%;font-size:.9375rem}"
    "td,th{padding:.5rem .75rem;border-bottom:1px solid var(--rule);text-align:left;"
    "vertical-align:baseline;white-space:nowrap}"
    "th{color:var(--paper-2);font-weight:500}"
    f".n{{text-align:right;font-family:{_MONO};font-variant-numeric:tabular-nums}}"
    ".muted{color:var(--paper-2)}"
    ".banner{border:1px dashed var(--pending);border-radius:6px;padding:.75rem 1rem}"
    ".err{color:var(--mismatch)}"
    ".MATCH{color:var(--verified)}.MISMATCH{color:var(--mismatch)}.none{color:var(--pending)}"
    f".stamp{{display:inline-grid;gap:.125rem;margin:.5rem 0 1.5rem;padding:.625rem 1rem .75rem;"
    "border:2px solid currentColor;border-radius:6px;outline:1px solid currentColor;"
    f"outline-offset:3px;font-family:{_MONO};text-transform:uppercase;letter-spacing:.06em;"
    "line-height:1.2;transform:rotate(-6deg)}"
    ".stamp b{font-size:1.5rem;font-weight:600;letter-spacing:.1em}"
    ".stamp small{font-size:.8125rem}.stamp small+b+small{text-transform:none}"
    "select,input,button{font:inherit}"
    "select,input[type=file]{background:var(--ink-raised);color:var(--paper);"
    "border:1px solid var(--rule-strong);border-radius:6px;padding:.4rem .6rem}"
    "button{background:var(--paper);color:var(--ink);border:0;border-radius:999px;"
    "padding:.55rem 1.4rem;font-weight:600;cursor:pointer}"
    ".mark-mid{fill:var(--verified)}"
)

# Three rules of a ledger page on a 16-unit grid, the middle one shorter and verified-green: the
# same geometry as site/components/Mark.tsx and site/app/icon.svg.
MARK_SVG = (
    '<svg width="20" height="20" viewBox="0 0 16 16" aria-hidden="true" focusable="false">'
    '<rect x="2" y="2" width="12" height="2" fill="currentColor"/>'
    '<rect class="mark-mid" x="2" y="7" width="8" height="2"/>'
    '<rect x="2" y="12" width="12" height="2" fill="currentColor"/></svg>'
)


def esc(x: Any) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def stamp(i: int, cls: str, sha: str) -> str:
    """The stamp: round, verdict word, short sha256 of the log (its rounds/index.json entry).
    `cls` is selfcheck.badge's class: MATCH, MISMATCH, or none (shown as NOT CHECKED)."""
    word = cls if cls in ("MATCH", "MISMATCH") else "NOT CHECKED"
    cls = cls if cls in ("MATCH", "MISMATCH") else "none"
    return (f'<p class="stamp {cls}"><small>Round {int(i)}</small><b>{word}</b>'
            f"<small>sha256 {esc(sha[:8])}</small></p>")


def page(title: str, body: str, nav: Sequence[tuple[str, str]] = ()) -> str:
    """A whole page. `title` and the nav's (href, label) pairs are escaped here; `body` is HTML
    the caller built with every value in it escaped."""
    links = "".join(f'<a href="{esc(h)}">{esc(t)}</a>' for h, t in nav)
    if SITE_URL:
        links += f'<a href="{esc(SITE_URL)}">{esc(SITE_LABEL)}</a>'
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{esc(title)}</title><style>{CSS}</style></head><body>"
        f'<header><span class="brand">{MARK_SVG}Ledgerline</span><nav>{links}</nav></header>'
        f"<main>{body}</main></body></html>"
    )
```

- [ ] **Step 3: Pass and lint**

Run: `uv run pytest tests/test_brand.py -q && uv run ruff check ledgerline/brand.py tests/test_brand.py`
Expected: `5 passed`; `All checks passed!`

- [ ] **Step 4: Commit**

```bash
git add ledgerline/brand.py tests/test_brand.py
git commit -m "brand: audit-ledger CSS, mark, stamp and page shell for the VPS pages

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: The three VPS pages in the brand

> **Controller: re-check before dispatch.** These three files are edited by the Plan 4 fix wave (and may be by the Plan 5 merge). Run:
>
> ```bash
> git diff 26f2a14 HEAD -- ledgerline/gateway/pages.py ledgerline/selfcheck.py ledgerline/validator/logs.py
> ```
>
> If an HTML-producing function changed (`page`, `upload_page`, `_accuracy`, `round_page`, `index_page`, `PAGE_FORMAT`, `write_leaderboard`), give the implementer the HEAD versions and the D20 rules instead of the diffs below:
> - same escaper on every interpolation;
> - texts untouched;
> - tables in `div.scroll`;
> - number cells `class="n"`;
> - `brand.page` with the nav;
> - bump `PAGE_FORMAT` by one.
>
> Shipping these pages to the VPS is **not** part of this task (USER GATE; D20).

**Files:**
- Create: `tests/test_vps_pages_brand.py`
- Modify:
  - `ledgerline/gateway/pages.py`: imports, `CSS`/`esc` removed, `NAV`, `page`, `upload_page`, `_accuracy`;
  - `ledgerline/selfcheck.py`: imports, `CSS` → `_NAV`, `round_page`, `index_page`, `PAGE_FORMAT`;
  - `ledgerline/validator/logs.py`: import, `_LB_NAV`, `write_leaderboard`.

**Interfaces:**
- **Consumes:** `brand.page`, `brand.stamp`, `brand.esc` (Task 6), and `validator.logs.log_hash`.
- **Produces:** the same functions with the same signatures and the same text. `gateway.pages.esc` is now `brand.esc` re-exported under the same name, so `from ledgerline.gateway.pages import esc` keeps working. `selfcheck.PAGE_FORMAT == "2"`.

- [ ] **Step 1: The failing test**

`tests/test_vps_pages_brand.py`:

```python
"""The three Python-rendered VPS pages in the shared brand (Plan 6 D20): they load nothing and
link off-site only to the public site."""

from __future__ import annotations

import re

from ledgerline import brand
from ledgerline import selfcheck as sc
from ledgerline.gateway import pages
from ledgerline.validator.logs import write_leaderboard


def test_vps_pages_link_nowhere_but_the_site(monkeypatch, tmp_path):
    monkeypatch.setattr(brand, "SITE_URL", "https://ledgerline.example")
    lg = {"round": 3, "end_block": 9, "formula": "v4-syn-llr", "miners": [], "skills": {}}
    write_leaderboard(tmp_path)  # no published rounds yet
    out = [
        pages.upload_page(["receipt.v1"], [{"hotkey": "5" * 48, "skill": 0.5}], 10),
        pages.error_page(429, "ip_rate", "slow down"),
        sc.round_page(lg, 3, None, [1, 2, 3], "http://203.0.113.7:8100", "test", 697),
        sc.index_page([(3, None)]),
        (tmp_path / "index.html").read_text(encoding="utf-8"),
    ]
    for html in out:
        assert "<script" not in html and "src=" not in html and "url(" not in html
        hrefs = re.findall(r'href="([^"]*)"', html)
        assert [h for h in hrefs if "//" in h] == ["https://ledgerline.example"]
        assert brand.MARK_SVG in html
    assert '<p class="stamp none"><small>Round 3</small><b>NOT CHECKED</b>' in out[2]
```

Run: `uv run pytest tests/test_vps_pages_brand.py -q`
Expected: FAIL, `AssertionError: assert [] == ['https://ledgerline.example']`. The old pages carry no site link.

- [ ] **Step 2: The gateway pages**

```diff
diff --git a/ledgerline/gateway/pages.py b/ledgerline/gateway/pages.py
index 2c1e311..8ce660d 100644
--- a/ledgerline/gateway/pages.py
+++ b/ledgerline/gateway/pages.py
@@ -1,13 +1,15 @@
 """The gateway's HTML pages. Every value that reaches a page goes through `esc` (spec §7: miner
-strings are HTML-escaped on every page); the pages load no scripts and nothing off-site."""
+strings are HTML-escaped on every page); the pages load no scripts and nothing off-site. The look
+is the shared brand (ledgerline/brand.py)."""
 
 from __future__ import annotations
 
-import html
 import json
 from collections.abc import Mapping, Sequence
 from typing import Any
 
+from .. import brand
+from ..brand import esc
 from .inputs import MAX_SIDE, MAX_UPLOAD_BYTES
 
 BANNER = ("Demo service on Bittensor testnet: do not upload sensitive documents (no IDs, bank "
@@ -20,15 +22,7 @@ PRIVACY = (
     f"{MAX_SIDE} pixels before it leaves this server. The miner sends that image to its "
     "third-party vision-model API to read it, and keeps the extracted JSON (not the image) in "
     "memory for up to 30 minutes, so the same upload again is answered from memory.")
-CSS = ("body{font:15px/1.5 system-ui,sans-serif;max-width:56rem;margin:1rem auto;padding:0 1rem}"
-       ".banner{background:#fff3cd;border:1px solid #e0c25c;padding:.6rem .8rem}"
-       "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:.2rem .5rem;"
-       "text-align:left}pre{background:#f6f6f6;padding:.6rem;overflow:auto}"
-       ".err{color:#a00}code{background:#f0f0f0}")
-
-
-def esc(x: Any) -> str:
-    return html.escape("" if x is None else str(x), quote=True)
+NAV = (("/", "Upload"), ("/leaderboard", "Leaderboard"), ("/rounds", "Round logs and recompute"))
 
 
 def _num(x: Any, digits: int = 3) -> str:
@@ -36,19 +30,15 @@ def _num(x: Any, digits: int = 3) -> str:
 
 
 def page(title: str, body: str) -> str:
-    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
-            f'content="width=device-width,initial-scale=1"><title>{esc(title)}</title>'
-            f"<style>{CSS}</style></head><body><p class=\"banner\"><b>{esc(BANNER)}</b></p>"
-            f"<h1>{esc(title)}</h1>{body}"
-            '<p><a href="/">Upload</a> | <a href="/leaderboard">Leaderboard</a> | '
-            '<a href="/rounds">Round logs and recompute</a></p></body></html>')
+    return brand.page(title, f'<p class="banner"><b>{esc(BANNER)}</b></p><h1>{esc(title)}</h1>'
+                      f"{body}", NAV)
 
 
 def upload_page(schema_ids: Sequence[str], miners: Sequence[Mapping[str, Any]],
                 ip_per_hour: int) -> str:
     opts = "".join(f'<option value="{esc(s)}">{esc(s)}</option>' for s in schema_ids)
-    rows = "".join(f"<tr><td><code>{esc(m['hotkey'])}</code></td><td>{_num(m['skill'])}</td>"
-                   "</tr>" for m in miners)
+    rows = "".join(f"<tr><td><code>{esc(m['hotkey'])}</code></td>"
+                   f'<td class="n">{_num(m["skill"])}</td></tr>' for m in miners)
     return page("Ledgerline document extraction", (
         "<p>Upload a photo (PNG or JPEG) or a one-page PDF of a receipt or invoice and get the "
         "fields back as JSON, read by a miner on the Ledgerline subnet.</p>"
@@ -63,7 +53,8 @@ def upload_page(schema_ids: Sequence[str], miners: Sequence[Mapping[str, Any]],
         f"<h2>Privacy</h2><p>{esc(PRIVACY)}</p>"
         "<h2>Who answers</h2><p>Only the subnet operator's own miners (the trusted lane), the "
         "best published skill first. Skill comes from the validator's published rounds.</p>"
-        f"<table><tr><th>Miner hotkey</th><th>Published skill</th></tr>{rows}</table>"
+        '<div class="scroll"><table><tr><th>Miner hotkey</th><th class="n">Published skill</th>'
+        f"</tr>{rows}</table></div>"
         "<h2>API</h2><p>With an API key (free daily quota):</p><pre>"
         + esc('curl -H "Authorization: Bearer $KEY" -H "Content-Type: image/jpeg" \\\n'
               '  --data-binary @photo.jpg \\\n'
@@ -75,7 +66,7 @@ def _accuracy(ctx: Mapping[str, Any]) -> str:
     m = ctx.get("miner")
     if m is None:
         return out + "<p>No published round scores this miner yet.</p>"
-    out += ("<table>"
+    out += ('<div class="scroll"><table>'
             f"<tr><th>Published round</th><td>{_num(ctx['published_round'])} "
             f"(formula {esc(ctx['formula'])})</td></tr>"
             f"<tr><th>Skill</th><td>{_num(m['skill'])}</td></tr>"
@@ -83,12 +74,13 @@ def _accuracy(ctx: Mapping[str, Any]) -> str:
             f"<tr><th>Rounds scored</th><td>{_num(m['rounds_scored'])}</td></tr>"
             f"<tr><th>Median latency (s)</th><td>{_num(m['median_latency_s'], 2)}</td></tr>"
             f"<tr><th>Latest round</th><td>{_num(m['latest_round_valid_docs'])} valid of "
-            f"{_num(m['latest_round_docs'])} documents</td></tr></table>")
+            f"{_num(m['latest_round_docs'])} documents</td></tr></table></div>")
     s = ctx.get("schema")
     if s is None:
         return out + "<p>No published scores for this miner on this document type yet.</p>"
-    fields = "".join(f"<tr><td><code>{esc(p)}</code></td><td>{_num(f['n'])}</td>"
-                     f"<td>{_num(f['exact'], 2)}</td><td>{_num(f['mean_value'], 2)}</td></tr>"
+    fields = "".join(f'<tr><td><code>{esc(p)}</code></td><td class="n">{_num(f["n"])}</td>'
+                     f'<td class="n">{_num(f["exact"], 2)}</td>'
+                     f'<td class="n">{_num(f["mean_value"], 2)}</td></tr>'
                      for p, f in s["fields"].items())
     return out + (
         f"<p>On <code>{esc(s['schema_id'])}</code> in published rounds {_num(s['rounds'][0])} to "
@@ -96,8 +88,9 @@ def _accuracy(ctx: Mapping[str, Any]) -> str:
         f"answers, mean document accuracy {_num(s['mean_doc_acc'])}, line-item F1 "
         f"{_num(s['line_items_f1'])}.</p><p>Per field: how often the answer was exact, and the "
         "mean field value (+1 exact, down to -3 for a wrong critical field).</p>"
-        "<table><tr><th>Field</th><th>Answers</th><th>Exact share</th><th>Mean value</th></tr>"
-        f"{fields}</table>")
+        '<div class="scroll"><table><tr><th>Field</th><th class="n">Answers</th>'
+        '<th class="n">Exact share</th><th class="n">Mean value</th></tr>'
+        f"{fields}</table></div>")
 
 
 def result_page(schema_id: str, answer: Mapping[str, Any]) -> str:
```

- [ ] **Step 3: The self-check pages**

```diff
diff --git a/ledgerline/selfcheck.py b/ledgerline/selfcheck.py
index 9ae8ee6..b127649 100644
--- a/ledgerline/selfcheck.py
+++ b/ledgerline/selfcheck.py
@@ -31,9 +31,11 @@ from pathlib import Path
 from typing import Any
 
 from . import __version__
+from .brand import esc as _esc  # quotes and all
+from .brand import page as _page
+from .brand import stamp as _stamp
 from .canon import canonical_json
-from .gateway.pages import esc as _esc  # the gateway's escaper: quotes and all
-from .validator.logs import load_index, log_name
+from .validator.logs import load_index, log_hash, log_name
 from .validator.state import atomic_write
 
 log = logging.getLogger("ledgerline.selfcheck")
@@ -215,10 +217,7 @@ def run_check(public: Path, i: int, argv: Sequence[str], *, code_sha: str,
 
 # --- pages -------------------------------------------------------------------------------------
 
-CSS = ("body{font:15px/1.5 system-ui,sans-serif;max-width:60rem;margin:1rem auto;padding:0 1rem}"
-       "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:.2rem .5rem}"
-       "pre{background:#f6f6f6;padding:.6rem;overflow:auto}.MATCH{color:#060}"
-       ".MISMATCH{color:#a00}.none{color:#666}")
+_NAV = (("index.html", "All rounds"), ("../", "Leaderboard"))
 
 
 def badge(c: dict[str, Any] | None) -> tuple[str, str]:
@@ -250,8 +249,8 @@ def round_page(lg: dict[str, Any], i: int, c: dict[str, Any] | None, rounds: Seq
     cls, text = badge(c)
     uid = {m.get("hotkey"): m.get("uid") for m in lg.get("miners") or []}
     skills = sorted((lg.get("skills") or {}).items(), key=lambda kv: (-kv[1], kv[0]))
-    rows = "".join(f"<tr><td>{_esc(uid.get(hk))}</td><td><code>{_esc(hk)}</code></td>"
-                   f"<td>{_esc(f'{s:.4f}')}</td></tr>" for hk, s in skills)
+    rows = "".join(f'<tr><td class="n">{_esc(uid.get(hk))}</td><td><code>{_esc(hk)}</code></td>'
+                   f'<td class="n">{_esc(f"{s:.4f}")}</td></tr>' for hk, s in skills)
     detail = ""
     if c is not None:
         skipped = ", ".join(c.get("skipped") or []) or "none"
@@ -262,39 +261,38 @@ def round_page(lg: dict[str, Any], i: int, c: dict[str, Any] | None, rounds: Seq
                   f"<p>Skipped (not counted as passed): {_esc(skipped)}. Failed: "
                   f"{_esc(failed)}.</p><pre>{_esc(chr(10).join(c.get('output') or []))}</pre>")
     v = lg.get("validator") or {}
-    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Round {i}'
-            f"</title><style>{CSS}</style></head><body><h1>Round {i}</h1>"
-            f"<p>End block {_esc(lg.get('end_block'))}, formula {_esc(lg.get('formula'))}, "
-            f"validator <code>{_esc(v.get('hotkey'))}</code> (uid {_esc(v.get('uid'))}), "
-            f"{len(lg.get('docs') or [])} documents, {len(lg.get('miners') or [])} miners, "
-            f"weights {_esc((lg.get('weights') or {}).get('status'))}.</p>"
-            f'<p><a href="{_esc(log_name(i))}">Raw round log</a> | '
-            f'<a href="index.html">All rounds</a> | <a href="../">Leaderboard</a></p>'
-            f'<h2>Validator self-check: <span class="{cls}">{_esc(text)}</span></h2>{detail}'
-            "<h2>Check it yourself</h2><p>Download this round, the rounds it depends on and the "
-            "index, then recompute against the chain (in a checkout of the Ledgerline "
-            "repository with the <code>chain</code> extra, <code>uv sync --extra chain</code>, "
-            "on Linux or macOS; without chain access, drop "
-            "<code>--chain --network ... --netuid ...</code> and add "
-            "<code>--skip-signatures</code>):</p>"
-            f"<pre>{_esc(_download(public_url, i, rounds, network, netuid))}</pre>"
-            "<h2>Skills</h2><table><tr><th>uid</th><th>Hotkey</th><th>Skill</th></tr>"
-            f"{rows}</table></body></html>")
+    return _page(f"Round {i}", (
+        f"<h1>Round {i}</h1>{_stamp(i, cls, log_hash(lg))}"
+        f"<p>End block {_esc(lg.get('end_block'))}, formula {_esc(lg.get('formula'))}, "
+        f"validator <code>{_esc(v.get('hotkey'))}</code> (uid {_esc(v.get('uid'))}), "
+        f"{len(lg.get('docs') or [])} documents, {len(lg.get('miners') or [])} miners, "
+        f"weights {_esc((lg.get('weights') or {}).get('status'))}.</p>"
+        f'<p><a href="{_esc(log_name(i))}">Raw round log</a></p>'
+        f'<h2>Validator self-check: <span class="{cls}">{_esc(text)}</span></h2>{detail}'
+        "<h2>Check it yourself</h2><p>Download this round, the rounds it depends on and the "
+        "index, then recompute against the chain (in a checkout of the Ledgerline "
+        "repository with the <code>chain</code> extra, <code>uv sync --extra chain</code>, "
+        "on Linux or macOS; without chain access, drop "
+        "<code>--chain --network ... --netuid ...</code> and add "
+        "<code>--skip-signatures</code>):</p>"
+        f"<pre>{_esc(_download(public_url, i, rounds, network, netuid))}</pre>"
+        '<h2>Skills</h2><div class="scroll"><table><tr><th class="n">uid</th><th>Hotkey</th>'
+        f'<th class="n">Skill</th></tr>{rows}</table></div>'), _NAV)
 
 
 def index_page(entries: Sequence[tuple[int, dict[str, Any] | None]]) -> str:
     rows = ""
     for i, c in entries:
         cls, text = badge(c)
-        rows += (f'<tr><td><a href="{stem(i)}.html">{i}</a></td><td class="{cls}">'
+        rows += (f'<tr><td class="n"><a href="{stem(i)}.html">{i}</a></td><td class="{cls}">'
                  f'{_esc(text)}</td><td><a href="{log_name(i)}">log</a></td></tr>')
-    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Rounds</title>'
-            f"<style>{CSS}</style></head><body><h1>Published rounds</h1>"
-            '<p><a href="../">Leaderboard</a></p><table><tr><th>Round</th>'
-            f"<th>Validator self-check</th><th>Raw</th></tr>{rows}</table></body></html>")
+    return _page("Rounds", (
+        "<h1>Published rounds</h1>"
+        '<div class="scroll"><table><tr><th class="n">Round</th><th>Validator self-check</th>'
+        f"<th>Raw</th></tr>{rows}</table></div>"), _NAV)
 
 
-PAGE_FORMAT = "1"  # bump when round_page's markup changes: every page is then rewritten
+PAGE_FORMAT = "2"  # bump when round_page's markup changes: every page is then rewritten
 _KEY = re.compile(rb"^<!-- ll-inputs ([0-9a-f]{64}) -->\n")
 
 
```

- [ ] **Step 4: The leaderboard page**

```diff
diff --git a/ledgerline/validator/logs.py b/ledgerline/validator/logs.py
index 456f8f8..65a01b7 100644
--- a/ledgerline/validator/logs.py
+++ b/ledgerline/validator/logs.py
@@ -45,6 +45,7 @@ from collections import Counter
 from pathlib import Path
 from typing import Any
 
+from .. import brand
 from ..canon import canonical_json, sha256_hex
 from .state import atomic_write
 
@@ -223,16 +224,17 @@ def leaderboard_rows(log: dict[str, Any]) -> list[dict[str, Any]]:
     return rows
 
 
+_LB_NAV = (("rounds/index.html", "Rounds and self-check"),)
+
+
 def write_leaderboard(public_dir: Path) -> None:
     public_dir = Path(public_dir)
     log = latest_published(public_dir)
     e = html.escape
     if log is None:
-        page = (
-            "<!doctype html><meta charset=utf-8><title>Ledgerline leaderboard</title>"
-            "<h1>Ledgerline</h1><p>No published rounds yet. Logs are published "
-            f"{PUBLISH_TEMPOS} tempos after each round.</p>"
-        )
+        page = brand.page("Ledgerline leaderboard", (
+            "<h1>Leaderboard</h1><p>No published rounds yet. Logs are published "
+            f"{PUBLISH_TEMPOS} tempos after each round.</p>"), _LB_NAV)
         atomic_write(public_dir / "index.html", page.encode())
         return
     rows = leaderboard_rows(log)
@@ -258,32 +260,31 @@ def write_leaderboard(public_dir: Path) -> None:
                 f"{', winner pool' if r['winner_pool'] else ''})")
 
     trs = "".join(
-        f"<tr><td>{e(str(r['uid']))}</td><td><code>{e(r['hotkey'])}</code></td>"
+        f'<tr><td class="n">{e(str(r["uid"]))}</td><td><code>{e(r["hotkey"])}</code></td>'
         f"<td>{cluster_cell(r)}</td>"
-        f"<td>{r['skill']:.4f}</td><td>{r['ema_syn']:.4f}</td><td>{r['rounds']}</td>"
-        f"<td>{'' if r['median_latency_s'] is None else format(r['median_latency_s'], '.1f')}</td>"
-        f"<td>{'not set' if r['weight_u16'] is None else r['weight_u16']}</td>"
-        f"<td>{r['valid_docs']}/{r['docs']}</td>"
+        f'<td class="n">{r["skill"]:.4f}</td><td class="n">{r["ema_syn"]:.4f}</td>'
+        f'<td class="n">{r["rounds"]}</td>'
+        '<td class="n">'
+        f"{'' if r['median_latency_s'] is None else format(r['median_latency_s'], '.1f')}</td>"
+        f'<td class="n">{"not set" if r["weight_u16"] is None else r["weight_u16"]}</td>'
+        f'<td class="n">{r["valid_docs"]}/{r["docs"]}</td>'
         f"<td>{e(', '.join(f'{k}×{v}' for k, v in sorted(r['reasons'].items())))}</td></tr>"
         for r in rows
     )
     published = sorted(int(i) for i in load_index(public_dir / "rounds"))
     links = " ".join(f'<a href="rounds/{log_name(i)}">{i}</a>' for i in published[-50:])
-    page = (
-        "<!doctype html><meta charset=utf-8><title>Ledgerline leaderboard</title>"
-        "<style>body{font:14px system-ui;margin:2rem}td,th{padding:.3rem .6rem;"
-        "border-bottom:1px solid #ddd;text-align:left}code{font-size:12px}</style>"
-        f"<h1>Ledgerline: leaderboard v0</h1><p>As of published round {int(log['round'])} "
+    page = brand.page("Ledgerline leaderboard", (
+        f"<h1>Leaderboard</h1><p>As of published round {int(log['round'])} "
         f"(published {PUBLISH_TEMPOS} tempos after it ran, so scores cannot undo "
         "commit-reveal). Skill is relative to the validator's OCR baseline.</p>"
         f"<p>Weights in this round: <b>{e(weights_status)}</b> ({meaning}).</p>"
         f"<p>Formula <b>{e(str(log.get('formula', '?')))}</b>. A cluster is a set of hotkeys "
         "linked by a shared coldkey or by their answers; it is paid as one miner and its "
         "members split that weight equally.</p>"
-        "<table><tr><th>UID</th><th>Hotkey</th><th>Cluster</th><th>Skill</th><th>EMA syn</th>"
-        "<th>Rounds</th>"
-        "<th>Median latency (s)</th><th>Submitted weight (u16; revealed after commit-reveal)</th>"
-        "<th>Valid docs</th><th>Reasons</th>"
-        f"</tr>{trs}</table><h2>Round logs</h2><p>{links}</p>"
-    )
+        '<div class="scroll"><table><tr><th class="n">UID</th><th>Hotkey</th><th>Cluster</th>'
+        '<th class="n">Skill</th><th class="n">EMA syn</th><th class="n">Rounds</th>'
+        '<th class="n">Median latency (s)</th>'
+        '<th class="n">Submitted weight (u16; revealed after commit-reveal)</th>'
+        '<th class="n">Valid docs</th><th>Reasons</th>'
+        f"</tr>{trs}</table></div><h2>Round logs</h2><p>{links}</p>"), _LB_NAV)
     atomic_write(public_dir / "index.html", page.encode())
```

- [ ] **Step 5: The new test and every existing page test pass unchanged**

Run: `uv run pytest tests/test_vps_pages_brand.py tests/test_brand.py tests/gateway/test_app.py tests/gateway/test_selfcheck.py tests/validator/test_logs.py -q`
Expected: `60 passed`. No existing test was edited: `git diff --stat -- tests/gateway tests/validator` prints nothing.

Run: `uv run pytest -q && uv run ruff check .`
Expected: the whole suite passes (at plan time: `1053 passed, 12 skipped` with Tasks 1–7 applied on `26f2a14`), and ruff prints `All checks passed!`

- [ ] **Step 6: Commit**

```bash
git add ledgerline/gateway/pages.py ledgerline/selfcheck.py ledgerline/validator/logs.py \
  tests/test_vps_pages_brand.py
git commit -m "vps pages: gateway, self-check and leaderboard pages in the shared brand

Code only: the gateway and self-check pages ship with Plan 4 Gate 3 (or a later
gated deploy), the leaderboard with the next gated validator restart.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Screenshot matrix and the three-lens review (controller-run)

The controller runs this task, not a subagent: it needs the built-in browser and judgement (D23). It changes code only through fix rounds, and each fix round is test-first in the task that owns the file.

**Files:**
- Create: `docs/evidence/site/review.md` and `docs/evidence/site/screens/*.png`
- Modify: only what a ruling fixes (at most two fix rounds)

**Interfaces:**
- **Consumes:** the full site (Tasks 1–5), `scripts/mock-vps.mjs`, and the real VPS (public GETs).
- **Produces:** rulings in the form "Ruling: … — why — cost if wrong", and screenshots named `<route>-<width>-<theme>[-<state>].png`.

- [ ] **Step 1: Live build against the real VPS**

```bash
cd site && rm -rf .next && npx next build && npx next start -p 3100
```

The default `LEDGERLINE_VPS_URL` is the real VPS. A build sends about 100 GETs (two workers, 48 check files each; D6), at most 4 in flight per worker. That is the same load a Vercel build sends.

- [ ] **Step 2: The matrix**

In the built-in browser, capture:
- `/`, `/leaderboard`, `/rounds`, the newest round's `/rounds/<i>`, `/verify`, `/try` and `/rounds/999999` (404);
- at 375, 768 and 1440 px wide;
- in dark (the default) and light (`resize_window` with `colorScheme`).

Judge the default theme first. Then the states, from mock builds (`node scripts/mock-vps.mjs 8199 <check>` plus `LEDGERLINE_VPS_URL=http://127.0.0.1:8199`), at 375 and 1440 px in dark:

| State | How |
|---|---|
| MATCH stamp | mock `match` |
| MISMATCH stamp | mock `mismatch` |
| NOT CHECKED stamp | mock `none` |
| VPS never reachable | build with `LEDGERLINE_VPS_URL=http://127.0.0.1:9` |
| Stale | mock `match`, open `/`, stop the mock, wait 11 minutes, reload |
| Gateway unreachable | also set `LEDGERLINE_GATEWAY_URL=http://127.0.0.1:8199` (the mock 404s `/health`) |
| Copy button, copied and failed | click "Copy" on `/verify`, and once with the clipboard permission denied |
| No JavaScript | disable JS, reload `/` and `/rounds/<i>`: the content is the same, without the copy buttons and relative ages |

Read every word in every shot.

- [ ] **Step 3: Three lenses (premium-product-ui §8)**

Run them one after another and log each finding with a ruling.
- **Spec lens.** Spec §3 criteria 1–4 and 6–8, plus §4 and §5, checked item by item against the shots and the code:
  - the hero carries the round, the newest checked stamp and "as of";
  - the command is byte-identical (the vitest golden);
  - the example is labelled;
  - every live block has a source and an age;
  - tables have captions and `scope` headers;
  - `aria-current` marks the page.
- **Hardening lens.**
  - Run `node scripts/js-budget.mjs index 145` and the same for `leaderboard`, `rounds`, `verify` and `try`.
  - Check headers with curl, and run a keyboard-only pass on every page: visible focus, a skip link, no trap.
  - Turn on reduced motion (emulate `prefers-reduced-motion: reduce`): the stamp must not animate.
  - Check `role="status"` on the copy result, and run `grep -rn dangerouslySetInnerHTML app components lib` (0).
  - Check the network panel on `/`: every request goes to the site's own origin.
- **Design lens.**
  - Hierarchy and the three voices: serif display, sans UI, mono data.
  - The tabular figures align. There is no orphan in a heading.
  - The stamp reads at 375 px. The ledger rules are even. Tables scroll inside their container and never the page.
  - There is no layout shift when fonts load. Colour is never the only signal.
  - Every state is as crafted as the live one, and the copy never contradicts itself.
  - **Blocking** = anything a judge would notice in 10 seconds.

- [ ] **Step 4: Side by side with the reference sites (spec §3)**

Open Chutes (SN64), Targon (SN4), Macrocosmos, Gradients (SN56), Templar (SN3) and bittensor.com at 1440 and 375 px. Record, per criterion 1–8, what each shows and what Ledgerline shows, in a table in `review.md`. Record only what was seen and measured, with dates. Do not score their performance; Lighthouse runs on our production URL in Task 9.

- [ ] **Step 5: Fix rounds (at most two)**

Verify each finding first. Fix real ones test-first in the owning file, then rebuild and re-shoot the affected cells. Record wrong ones with evidence.

- [ ] **Step 6: Commit the evidence**

```bash
git add docs/evidence/site/review.md docs/evidence/site/screens
git commit -m "site: screenshot matrix and three-lens review (Plan 6 Task 8)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

`docs/evidence/site/screens` contains only the PNGs this task wrote. Check with `git status --short docs/evidence/site` before staging.

---

### Task 9: Vercel deploy, production evidence, docs, site URL (S11, pre-approved)

The user asked in chat on 2026-12-11 to deploy to Vercel when done. That approval covers:
- creating and linking the project `ledgerline` under the logged-in account;
- setting its Production environment variables;
- `vercel deploy --prod` from `site/`.

It does **not** cover `git push`, a PR or any VPS change. **Stop and report** (D24) if any of these happens:
- the production page shows "not reachable";
- the project name is refused for a reason other than "already exists";
- a build fails twice.

**Files:**
- Create: `docs/evidence/site/production.md`, `docs/evidence/site/lighthouse-mobile-{1,2,3}.json`, `docs/evidence/site/screens/prod-*.png`
- Modify: `ledgerline/brand.py` (`SITE_URL`), `tests/test_brand.py` (one test), `site/README.md` (Deploy section), `README.md` ("Public site" section)
- Not committed: `site/.vercel/` (gitignored)

**Interfaces:**
- **Consumes:** the full site and `brand.SITE_URL`.
- **Produces:** the production URL `$SITE`, which Step 4 sets from the CLI output, plus measured evidence.

- [ ] **Step 1: Preflight (read-only)**

```bash
vercel --version && vercel whoami
cd site && npm ci && npm test && npm run typecheck && npm run contrast > /dev/null && cd ..
curl -s -m 10 -o /dev/null -w "vps %{http_code}\n" http://77.216.230.5:8100/leaderboard.json
curl -s -m 5 http://77.216.230.5:8101/health || echo "gateway: not public"
```

Expected:
- the CLI version and the account name;
- 32 tests pass;
- `vps 200`;
- the gateway line is either a `/health` JSON with `"ok": true` (Gate 4 done) or `gateway: not public`.

- [ ] **Step 2: Create and link the project**

```bash
cd site
vercel project list | grep -w ledgerline || vercel project create ledgerline
vercel link --yes --project ledgerline
cd ..
```

Expected:
- `site/.vercel/project.json` exists, and `git status --short site` does not list `.vercel`;
- the project is not connected to a Git repository (`vercel project inspect ledgerline` shows no Git link).

- [ ] **Step 3: Environment variables (Production)**

```bash
cd site
vercel env add LEDGERLINE_VPS_URL --environment production --value http://77.216.230.5:8100 --no-sensitive --yes
vercel env add LEDGERLINE_REPO_PUBLIC --environment production --value 0 --no-sensitive --yes
# Only if Step 1 showed the gateway's /health (D15):
# vercel env add LEDGERLINE_GATEWAY_URL --environment production --value http://77.216.230.5:8101 --no-sensitive --yes
vercel env ls production
cd ..
```

Expected: `vercel env ls` lists `LEDGERLINE_VPS_URL` and `LEDGERLINE_REPO_PUBLIC`, and `LEDGERLINE_GATEWAY_URL` only if it was added. These are not secrets; print them freely.

- [ ] **Step 4: Deploy**

```bash
cd site && vercel deploy --prod --yes 2>&1 | tee ../deploy.log && cd ..
```

Expected: the build log shows `next build` with the same route table as Task 5 Step 6, and the CLI prints a `Production:` URL.

Set `SITE` to the project's production domain, `https://` included and with no trailing slash. It is the domain `vercel project inspect ledgerline` lists; `ledgerline.vercel.app` is taken (D21), so it will differ. Record the deployment URL from `deploy.log` for rollback.

Rollback:
- `vercel rollback <previous production deployment URL> --yes`;
- or, to take the site down, `vercel remove ledgerline --yes`.

Delete `deploy.log` after copying the two URLs into `production.md`.

- [ ] **Step 5: Production checks (spec §3, §8)**

```bash
curl -sI "$SITE/" | grep -iE "^HTTP|^content-security-policy|^referrer-policy|^x-content-type-options|^permissions-policy|^x-powered-by|^x-vercel-cache"
curl -s -o /dev/null -w "%{http_code} /rounds/999999\n" "$SITE/rounds/999999"
python - "$SITE" http://77.216.230.5:8100 <<'EOF'
import html, json, re, sys, urllib.request

site, vps = sys.argv[1].rstrip("/"), sys.argv[2].rstrip("/")
lb = json.load(urllib.request.urlopen(f"{vps}/leaderboard.json", timeout=10))
page = urllib.request.urlopen(f"{site}/", timeout=30).read().decode("utf-8")
page = re.sub(r"<script[\s\S]*?</script>", "", page)
text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<!-- -->|<[^>]+>", " ", page)))
top = max(lb["rows"], key=lambda r: r["skill"])
for want in (f"in round {lb['round']}", f"Top skill {top['skill']:.4f}"):
    print(f"{want!r}: {'present' if want in text else 'MISSING'}")
print("STOP: the VPS is not reachable from the site" if "not reachable" in text
      else "the site shows live VPS data")
EOF
```

Expected:
- `HTTP/2 200`, the four security headers, no `x-powered-by`;
- `404 /rounds/999999`;
- both checks `present`, and `the site shows live VPS data`.

The check script was run at plan time against `next start` and the mock VPS. It printed `'in round 72': present`, `'Top skill 0.9745': present` and `the site shows live VPS data`. If a new round was published between the two reads, a check shows `MISSING`; wait a minute and rerun. If it prints `STOP`, Vercel cannot reach port 8100. Stop here and report it with the page's "tried … and got: …" line. Do not work around it (spec §9).

- [ ] **Step 6: Lighthouse, mobile, median of 3 (spec §3.5)**

Run Lighthouse alone on an idle machine (premium-product-ui §7):

```bash
mkdir -p docs/evidence/site
for n in 1 2 3; do
  npx -y lighthouse@13.8.0 "$SITE/" --quiet --chrome-flags="--headless=new" \
    --only-categories=performance,accessibility,best-practices,seo \
    --output=json --output-path="docs/evidence/site/lighthouse-mobile-$n.json"
done
python - <<'EOF'
import json, statistics
runs = [json.load(open(f"docs/evidence/site/lighthouse-mobile-{n}.json", encoding="utf-8"))
        for n in (1, 2, 3)]
def med(f):
    return statistics.median(f(r) for r in runs)
for cat in ("performance", "accessibility", "best-practices", "seo"):
    print(f"{cat}: {[round(r['categories'][cat]['score'] * 100) for r in runs]} "
          f"median {med(lambda r: r['categories'][cat]['score'] * 100):.0f}")
for audit, unit in (("largest-contentful-paint", "ms"), ("cumulative-layout-shift", ""),
                    ("total-blocking-time", "ms")):
    print(f"{audit}: median {med(lambda r: r['audits'][audit]['numericValue']):.3f} {unit}")
print("benchmarkIndex:", [r["environment"]["benchmarkIndex"] for r in runs])
EOF
```

Gates:
- spec §3.5: Performance ≥ 95, Accessibility 100, Best Practices 100, SEO 100, CLS < 0.02;
- premium-product-ui §7: CLS 0, TBT ≤ 150 ms.

LCP < 1.5 s is a desktop gate. Run once more with `--preset=desktop --output-path=docs/evidence/site/lighthouse-desktop.json` and read `largest-contentful-paint`.

Record the medians, the three runs and the benchmark index. A miss is recorded as measured. Fix it test-first if the cause is ours, and redeploy. **Never loosen a gate to pass.** If the machine was loaded, mark the run "load-flaky" with its numbers and rerun. *(Not run at plan time: the brief forbids deploying, and running Lighthouse locally was not permitted in the plan-writing session.)*

- [ ] **Step 7: Production screenshots**

In the built-in browser, at 375 and 1440 px in dark and light, capture `$SITE/`, `/rounds/<newest>` and `/try`. Save them as `docs/evidence/site/screens/prod-<route>-<width>-<theme>.png`.

- [ ] **Step 8: The evidence file**

Write `docs/evidence/site/production.md`. Use only values from Steps 1–7:
- date;
- `$SITE` and the deployment URL;
- the Vercel CLI version;
- the env var names (not needed as secrets; values may be shown);
- the header lines;
- the live-data check output;
- the Lighthouse table (three runs and the median);
- the `/` JS gzip from Task 5 (`node scripts/js-budget.mjs index 145`);
- the screenshot list;
- the rollback command.

- [ ] **Step 9: Docs and the site URL follow-up (D21, D25)**

```bash
SITE_LINE="SITE_URL = \"$SITE\"  # the public site (Plan 6 Task 9); \"\" shows no link"
sed -i "s|^SITE_URL = \"\".*|$SITE_LINE|" ledgerline/brand.py
grep -n "^SITE_URL" ledgerline/brand.py
cat >> tests/test_brand.py <<'EOF'


def test_site_url_is_the_deployed_site():
    assert brand.SITE_URL.startswith("https://") and not brand.SITE_URL.endswith("/")
EOF
cat >> site/README.md <<EOF

Production: $SITE (deployed with \`vercel deploy --prod\` from \`site/\`; evidence in
\`docs/evidence/site/production.md\`).
EOF
cat >> README.md <<EOF

## Public site

$SITE is the public face of the subnet: the live leaderboard, every published round with the
validator's self-check stamp, how to recompute a round yourself, and the extraction API. It
reads only the files the validator already publishes on port 8100, about once a minute, and
sends nothing to third parties. Code: \`site/\` (see \`site/README.md\`); evidence:
\`docs/evidence/site/\`.
EOF
uv run pytest tests/test_brand.py tests/test_vps_pages_brand.py -q && uv run ruff check ledgerline/brand.py tests/test_brand.py
```

Expected:
- `grep` shows `SITE_URL = "https://…"`;
- `7 passed`: Task 6's 5 tests, the new one, and Task 7's test, which monkeypatches its own URL. These commands were run at plan time with a stand-in URL;
- `All checks passed!`

The VPS pages show the link only after their next gated deploy (D20).

- [ ] **Step 10: Commit (two commits; push stays a USER GATE)**

```bash
git add docs/evidence/site/production.md docs/evidence/site/lighthouse-mobile-1.json \
  docs/evidence/site/lighthouse-mobile-2.json docs/evidence/site/lighthouse-mobile-3.json \
  docs/evidence/site/lighthouse-desktop.json docs/evidence/site/screens site/README.md README.md
git commit -m "site: production deploy evidence and the Public site section

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git add ledgerline/brand.py tests/test_brand.py
git commit -m "brand: link the deployed public site from the VPS pages

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

`docs/evidence/site/screens` holds only this plan's PNGs. Check with `git status --short` before staging.

---

## Self-Review

**Spec §3 coverage** (the acceptance tests):

| § | Criterion | Where it is built | Where it is checked |
|---|---|---|---|
| 3.1 | Proof on the first screen | Task 3 (`page.tsx` hero: newest checked stamp, round, "as of") | Task 3 Step 7, Task 8 |
| 3.2 | One command, byte-identical | Task 1 (`judge.ts`), Tasks 3–5 (CommandBlock) | `judge.test.ts`, `test_judge_command_and_recipe_match_selfcheck`, Task 5 Step 6 |
| 3.3 | Real product sample | Task 5: `curl` request and a labelled example result (generator truth) | `test_the_example_result_is_generator_truth`. **Gap:** no recorded real response until the gateway is public (open question 3) |
| 3.4 | Honest states everywhere | Tasks 3–5 (`Live<T>`, `AsOf`, `VpsDown`, gateway states, NOT CHECKED reasons) | Task 3 Steps 6 and 8, Task 5 Step 6, Task 8 state matrix |
| 3.5 | Performance | D8 (two client components), static ISR | Task 3 Step 7 (138.1 KB vs 90 KB: **not met**, open question 1), Task 9 Step 6 (Lighthouse) |
| 3.6 | Accessibility | Task 2 (tokens, focus, skip link, reduced motion), Tasks 3–4 (captions, `scope`, words on stamps) | `npm run contrast` (34/34), Task 8 keyboard and reduced-motion pass, Lighthouse accessibility (Task 9) |
| 3.7 | Works without JS | Server components; JS only adds copy buttons and ages | Task 8 no-JS shots |
| 3.8 | Responsive 375/768/1440, tables scroll inside | `LedgerTable` scroll region, `Figures` grid | Task 8 matrix |

**Other spec sections:**
- §4 brand: tokens, type, mark, stamp, motion; deviations D9 and D13.
- §5 pages: all seven routes; OG deviation D11; photo anchors D16.
- §6 data layer: D2–D7 and D14.
- §7 VPS pages: Tasks 6–7, D19–D20.
- §8 tech and headers: D1, D10 and D12; tests in Tasks 1, 5, 6 and 7.
- §9 risks: Task 9 Step 5's STOP, D21 and D17, the stamp honesty in D4, and the VPS load in D6.

**Placeholder scan.**
- Every file a task creates is given whole, except two kinds of generated file:
  - `package-lock.json` (npm) and the copied font and licence files (exact `cp` commands from pinned packages);
  - the Task 7 diffs, which are exact against `26f2a14` and guarded by the re-check note.
- `$SITE` in Task 9 is a value the deploy prints. The steps say where to read it, and every use is exact once it is set.

**Type consistency.**
- `Live<T>`, `RoundStamp`, `GatewayState`, `Stamp`/`StampWord`, `LogDigest`, `Check` and `IndexEntry` are each defined once (Tasks 1 and 3) and used with the same fields everywhere.
- `brand.page(title, body, nav)` and `brand.stamp(i, cls, sha)` have the same signatures in Task 6 and in every Task 7 call.
- The D-numbers cited in code comments match this table: `vps.ts` cites D5, the contract tests D18, `test_brand.py` D19, and `test_vps_pages_brand.py` D20.

**Verified at plan time** (scratch worktree of `26f2a14`):
- vitest 32/32 and `tsc` clean, for the Task 1 state alone and for the full site;
- `next build` exit 0 for the Task 2, 3 and 4 states (the last two with the VPS on a dead port) and for the full site (mock VPS);
- headers on 4 routes;
- contrast 34/34;
- the JS on `/`: 138.1 KB gzip external (inline 5.0 KB, noModule 38.6 KB not counted); 14 inline scripts;
- a build sends 8 VPS requests (mock) or 104 (copy of the live data);
- `/rounds/<unknown>` gives 404 with 0 requests;
- STALE then HIT with the data and the fetched time kept;
- Python: `test_site_contract` 5, `test_site_gateway_facts` 3, `test_brand` 5, and Task 7's 60-test page set; the full suite 1053 passed and 12 skipped; ruff clean.

**Not verified at plan time:**
- Task 8 (screenshots, by design controller-run);
- Task 9 (deploy, production checks, Lighthouse);
- the `npm install` on the implementer's machine reproducing the same lockfile (pins are exact, transitive versions may differ).

**Open questions for the user:**
1. **JS budget.** Spec §3.5 says 90 KB gzip on `/`. The measurement is 138.1 KB with only two tiny client components, and Next 16 + React 19 alone are about 130 KB. The plan gates at 145 KB. Accept 145 KB, or change the stack (a static export would still ship React)?
2. **Check-to-index binding.** `check.json` records the gzip's sha256, while `index.json` records the raw log's. The site downloads each log once a day per round to bind them (D4). Adding `index_sha256` to `check.json` before Plan 4 Gate 3 would let the site skip that download. Change Plan 4 now, or keep D4?
3. **Real response on `/try`.** There is none until Plan 4 Gate 4 opens the gateway. Then record one real `curl` and its response into `site/content/` as a follow-up?
4. **Merge order.** Plan 5 Task 8 restarts the validator and also edits `ledgerline/validator/logs.py`. Merge Plan 6 Task 7 before Plan 5 Task 8, so the restart ships the new leaderboard page?
5. **URL.** `ledgerline.vercel.app` answers 200, so it is taken. Accept the assigned `*.vercel.app` URL, or add a custom domain later?
6. **ISR 404s.** Each distinct unknown round id costs one render and one cache write, but no VPS request. Acceptable for a testnet demo?
7. **OG card.** It has no live stamp (D11). Is a static card acceptable?
