# Plan 6 Task 8: screenshot matrix and three-lens review

The screenshots in `docs/evidence/site/screens/` are scripted Playwright captures (headless Chromium 159.0.8154.6, device scale factor 1, viewport height 900, full page). Headless Chromium hides scrollbars. Nobody took them by hand, and nothing was edited after capture.

## Final re-shoot after fix round 2 (build 2fdef5d)

**View these three first** (all in `docs/evidence/site/screens/`):
1. `leaderboard-375-dark-copyfailed.png`: when a hotkey copy fails, the message covers the key and its Copy button and never goes away (new finding N1).
2. `try-1440-dark.png`: the recorded call is now shown whole, with request_id and sha256 in the caption. The caption runs the full 1150 px width (N2).
3. `home-375-dark-notconfirmed.png`: the hero stamp now reads NOT CONFIRMED (C / R2 fixed).

**Result:**
- Fix round 2 items A–K: 11 fixed, 0 not fixed.
- Round-1 findings R1–R10: 8 fixed, 1 partly fixed (R3), 1 not fixed (R9).
- New findings: 0 Blocking, 1 Important (N1), 4 Minor (N2–N5).

- **When:** 2026-12-11, 20:02–20:25 UTC.
- **Build:** worktree `E:/1Hackathon2026/ledgerline-site`, branch `feat/site`, commit `2fdef5d0724242f76334472e566782876f6fdb07`. The tree is clean apart from the untracked `docs/evidence/site/`.
- **Scope:** I changed no site code and committed nothing. Every PNG was deleted and re-captured from this build: 103 PNGs.
  - The 101 PNGs from re-shoot 1 were re-taken. The round-90 names are now round-91.
  - Two are new: `leaderboard-375-dark-copyfailed.png` and `leaderboard-1440-dark-copyfailed.png`.
- **States:** each state was produced as in the re-shoot 1 table below, including the scratchpad NOT CONFIRMED mock and the clock-emulated stale state ("(stale: 12 min ago)." in `rgb(232, 181, 91)` on all 6 shots).
  - Live data: newest round 91. The gateway was open with 196 calls left.
  - Mock states use fixture round 1, and leaderboard round 72.

### Verdicts, fix round 2 (A–K)

| Item | Round 2 re-shoot |
|---|---|
| A. Hotkey floating popover | **Fixed.** The failure message floats over the cell: row heights stay 54.1/54.6/54.6 px before and after. Page width stays 375 and 1440. The table box stays 1114/343 and 1152/1152 wide and 600/600 high. The popover lies inside the box (not clipped). Success shows "Copied" with the status "Copied hotkey of uid 9", and the clipboard holds the full 48-character key. The failure path has a new problem: N1. |
| B. No max-height on any scroll box | **Fixed.** scrollHeight equals clientHeight for all 30 scroll boxes at 375/768/1440 (table below). /rounds shows all 48 rows; the /try recorded call shows all of its JSON (4080 px at 1440). |
| C. Hero NOT CONFIRMED label | **Fixed.** `home-*-dark-notconfirmed.png`: the stamp reads "ROUND 1 / NOT CONFIRMED" in amber. This matches /rounds and /rounds/1, and the figure "1 not confirmed (could not be read)". |
| D. Nowrap flags | **Fixed.** /verify 1440: "--chain" ends a line and "--network test --netuid 697" starts the next. No flag is split (`verify-1440-dark.png`). |
| E. AsOf spacing | **Fixed** as asked. There is no "UTC ." any more, and the time never splits from "UTC". A residue remains: N3. |
| F. Real table captions | **Fixed.** One `<caption>` each on home, /leaderboard, /rounds and /try. The regions are named by the caption ("Top five miners by skill", "Miners in the latest published round", "Newest published rounds", "Errors"), not by the source line. |
| G. Recorded-call caption with request_id and sha256 | **Fixed.** "Request ce21d9d365050e4152f892f0580698c7" and "sha256 dcc1598422b84432dd3452b1950e1e4d3f4733561cec6cfd66e1f59eb783c071" equal `request_id` and `upload.sha256` in `site/content/recorded-call.json`, and both values show in the JSON block. |
| H. Banner weight 500 | **Fixed.** The /try `<strong>` has computed `font-weight: 500` in Inter, so there is no faux bold. |
| I. Gateway-down "Unreachable" | **Fixed.** The home figure reads "Gateway / Unreachable"; the source line is "could not be read: /health not found (404)." with no nested parentheses. See N4 on the word. |
| J. /verify wording | **Fixed.** "Run them …" pairs with "the same commands", and the closing sentence says "runs these commands on every round". With the VPS down it reads "Once the files are reachable this page shows the commands …". |
| K. Limits measure | **Fixed.** The Limits list at 1440 runs x≈184 to x≈895, about 710 px, like the other prose on the page. |

### Verdicts, round-1 findings (R1–R10)

| # | Sev. | Round 2 re-shoot |
|---|---|---|
| R1 | Important | **Fixed** (B). No box overflows vertically, so a vertical cue is no longer needed. |
| R2 | Important | **Fixed** (C). |
| R3 | Minor | **Partly fixed** (G). The caption now names the request and the upload's sha256, so the call can be matched to the JSON, and "as it was sent" became "pretty-printed". Still left: the time (17:42 UTC) and "with an API key" cannot be checked from the JSON, and the sentence "Its latency, 0.011 s, was answered from the miner's 30-minute memory" is unchanged. |
| R4 | Minor | **Fixed** (E). The residue is N3. |
| R5 | Minor | **Fixed** (H). |
| R6 | Minor | **Fixed** (I). |
| R7 | Minor | **Fixed** (F). |
| R8 | Minor | **Fixed** (J). |
| R9 | Minor | **Not fixed.** At 375 the /rounds source line still breaks as "http://77.216.230.5:8100/rounds/index.json" / ", fetched 2026-12-11 20:02 UTC" (`rounds-375-dark.png`). |
| R10 | Minor | **Fixed** (K). |

The status of the 27 first-pass findings is unchanged from re-shoot 1 (table below). Finding 23 (flags split on /verify) is now fixed by D, so 20, 21, 26 and 27 stay open by ruling.

### NEW FINDINGS (final re-shoot)

N1. **Design / accessibility — Important.** A failed hotkey copy on /leaderboard leaves a message that covers the key and its button, and that message never goes away.
- To reproduce, make `navigator.clipboard.writeText` reject (init script), then click Copy on the uid 9 row. The script is `task8/hotkeyfail.py`.
- The message "Could not copy: select the text and copy it" (amber on `rgb(21, 24, 22)`, 224×43 px) is centred on the row. At both widths it covers the shortened key, the Copy button and part of the UID: `leaderboard-375-dark-copyfailed.png`, `leaderboard-1440-dark-copyfailed.png`.
- It has `pointer-events: auto`. `elementFromPoint` at the button centre and at the key centre both return the popover, and a triple-click on the key times out. Neither the advice nor a retry can be acted on.
- It stays after Escape, after a click elsewhere, after a click on itself, after Tab away, and after 8 s. Only a reload clears it.
- The advice is wrong for this cell even without the popover. Selecting the key before the failure gives "5H6vz2…fzF3np", the shortened form, not the hotkey.
- The /verify command block's failure message is unaffected: it sits below the block and holds for 2.95 s or more as before.
- Owner: `site/components/CopyButton.tsx` and `CopyButton.module.css` (floating), and `site/components/Hotkey.tsx`.

N2. **Design / copy — Minor.** The /try recorded-call caption runs the full content width: about 1150 px per line at 1440, against about 710 px for Limits and the other prose. It also breaks "0.011" / "s" across lines (`try-1440-dark.png`, at y≈1345). Owner: `site/app/try/page.tsx`.

N3. **Typography — Minor.** The AsOf age box (sized to "(less than a minute ago).") often wraps onto its own line:
- With JS, that line starts with a visible 0.3em indent: " (less than a minute ago)." (`home-1440-dark.png`, Gateway source line; `rounds-375-dark.png`; `verify-1440-dark.png`).
- Without JS, the same wrap leaves a lone "." on its own line, e.g. the Gateway line in `home-1440-dark-nojs.png`. The no-JS text diff shows "." in place of "(less than a minute ago)." on 6 lines of / and 2 of /rounds/91. Nothing else differs except the Copy buttons.
- Owner: `site/components/AsOf.tsx` and `AsOf.module.css`.

N4. **Copy — Minor.** In the gateway-down state the figure says "Unreachable", but the gateway answered: its own source line says "/health not found (404)". A word like "Not answering" or "Health check failed" fits both a refused connection and an error status. Evidence: `home-1440-dark-gatewaydown.png`. Owner: `site/app/page.tsx`.

N5. **Keyboard — Minor.** Every scroll region is a tab stop (`tabIndex={0}`, unconditional, in `LedgerTable.tsx:13` and `CommandBlock.tsx:13`), even when it has nothing to scroll. Removing max-height (B) raised the count from 5 to 10 page/width cases:
- 1440: home top-five, /leaderboard, /rounds and the /try Errors table;
- 768: home and /rounds;
- 375: the wrapped /try recorded-call and example blocks.

Focus lands on a box that scrolls nothing (outline visible, no trap).

### Measurements (final re-shoot)

**Warm CLS, live build.** Five routes × 3 widths, two measured loads per cell (load 1 / load 2), with the whole script run twice.

Pass 1 (max 0.0053):

| Width | / | /rounds | /verify | /leaderboard | /try |
|---|---|---|---|---|---|
| 375 | 0.0000 / 0.0000 | 0.0053 / 0.0053 | 0.0000 / 0.0000 | 0.0026 / 0.0026 | 0.0020 / 0.0020 |
| 768 | 0.0004 / 0.0004 | 0.0012 / 0.0012 | 0.0010 / 0.0010 | 0.0013 / 0.0013 | 0.0010 / 0.0010 |
| 1440 | 0.0008 / 0.0008 | 0.0009 / 0.0009 | 0.0003 / 0.0003 | 0.0004 / 0.0004 | 0.0003 / 0.0003 |

Pass 2 (max 0.0053):

| Width | / | /rounds | /verify | /leaderboard | /try |
|---|---|---|---|---|---|
| 375 | 0.0000 / 0.0000 | 0.0053 / 0.0053 | 0.0000 / 0.0000 | 0.0026 / 0.0026 | 0.0020 / 0.0020 |
| 768 | 0.0009 / 0.0009 | 0.0026 / 0.0026 | 0.0010 / 0.0010 | 0.0013 / 0.0013 | 0.0010 / 0.0010 |
| 1440 | 0.0008 / 0.0008 | 0.0009 / 0.0009 | 0.0003 / 0.0003 | 0.0004 / 0.0004 | 0.0003 / 0.0003 |

The worst cell, /rounds at 375 (0.0053 in both passes), comes from shifts of the AsOf age text nodes. Every cell is under 0.1 by a factor of 19. The full-page capture CLS (cold, per shot) was at most 0.0053 across all 92 measured shots.

**Scroll boxes (live build, round 91).** The edge cue layer is present on every box. There is no vertical overflow anywhere.

| Width | Page | Box (accessible name) | scrollHeight / clientHeight | scrollWidth / clientWidth | edge cue layer |
|---|---|---|---|---|---|
| 375 | home | DIV "Top five miners by skill" | 280 / 280 | 544 / 343 | yes |
| 375 | home | PRE "Text of the commands for round 91" | 192 / 192 | 1341 / 307 | yes |
| 375 | leaderboard | DIV "Miners in the latest published round" | 600 / 600 | 1114 / 343 | yes |
| 375 | rounds | DIV "Newest published rounds" | 2149 / 2149 | 493 / 343 | yes |
| 375 | round-91 | PRE "Text of the commands for round 91" | 192 / 192 | 1341 / 307 | yes |
| 375 | verify | PRE "Text of the commands for round 91" | 192 / 192 | 1341 / 307 | yes |
| 375 | try | PRE "Text of the curl command" | 72 / 72 | 563 / 307 | yes |
| 375 | try | PRE "Text of the recorded call" | 4968 / 4968 | 307 / 307 | yes |
| 375 | try | PRE "Text of the example" | 936 / 936 | 307 / 307 | yes |
| 375 | try | DIV "Errors" | 1022 / 1022 | 1009 / 343 | yes |
| 768 | home | DIV "Top five miners by skill" | 256 / 256 | 720 / 720 | yes |
| 768 | home | PRE "Text of the commands for round 91" | 192 / 192 | 1341 / 684 | yes |
| 768 | leaderboard | DIV "Miners in the latest published round" | 600 / 600 | 1114 / 720 | yes |
| 768 | rounds | DIV "Newest published rounds" | 2125 / 2125 | 720 / 720 | yes |
| 768 | round-91 | PRE "Text of the commands for round 91" | 192 / 192 | 1341 / 684 | yes |
| 768 | verify | PRE "Text of the commands for round 91" | 192 / 192 | 1341 / 684 | yes |
| 768 | try | PRE "Text of the curl command" | 72 / 72 | 684 / 684 | yes |
| 768 | try | PRE "Text of the recorded call" | 4176 / 4176 | 684 / 684 | yes |
| 768 | try | PRE "Text of the example" | 840 / 840 | 684 / 684 | yes |
| 768 | try | DIV "Errors" | 1022 / 1022 | 1009 / 720 | yes |
| 1440 | home | DIV "Top five miners by skill" | 256 / 256 | 1152 / 1152 | yes |
| 1440 | home | PRE "Text of the commands for round 91" | 192 / 192 | 1341 / 1116 | yes |
| 1440 | leaderboard | DIV "Miners in the latest published round" | 600 / 600 | 1152 / 1152 | yes |
| 1440 | rounds | DIV "Newest published rounds" | 2125 / 2125 | 1152 / 1152 | yes |
| 1440 | round-91 | PRE "Text of the commands for round 91" | 192 / 192 | 1341 / 1116 | yes |
| 1440 | verify | PRE "Text of the commands for round 91" | 192 / 192 | 1341 / 1116 | yes |
| 1440 | try | PRE "Text of the curl command" | 72 / 72 | 1116 / 1116 | yes |
| 1440 | try | PRE "Text of the recorded call" | 4080 / 4080 | 1116 / 1116 | yes |
| 1440 | try | PRE "Text of the example" | 840 / 840 | 1116 / 1116 | yes |
| 1440 | try | DIV "Errors" | 1022 / 1022 | 1152 / 1152 | yes |

**Page width at 375.** All 36 shots at 375 have `scrollWidth` 375, in every state: live, nojs, gateway-not-open, match, mismatch, notchecked, notconfirmed, stale, vpsdown and gatewaydown. All 92 metric rows have `scrollWidth` equal to the viewport. After the hotkey failure the page is still 375 and 1440 wide (N1).

**Hotkey copy on /leaderboard (uid 9 row).**

| Width | Mode | Button | Status text | Status rect (l,t,r,b) | Inside table box | Row heights before → after |
|---|---|---|---|---|---|---|
| 375 | denied | Copy | Could not copy: select the text and copy it | 48,436,272,479 | yes | 54.1/54.6/54.6 → same |
| 375 | granted | Copied | Copied hotkey of uid 9 (visually hidden) | n/a | n/a | same; clipboard = full key |
| 1440 | denied | Copy | Could not copy: select the text and copy it | 176,732,400,775 | yes | same |
| 1440 | granted | Copied | Copied hotkey of uid 9 (visually hidden) | n/a | n/a | same; clipboard = full key |

**/verify copy:** granted → "Copied"; no grant and denied → "Could not copy: select the text and copy it", visible and still present after 2.95 s, at 375 and 1440 (`verify-*-dark-copied.png`, `verify-*-dark-copyfailed.png`).

**Stamp colours (inline tags):**

| Theme | MATCH | MISMATCH | NOT CHECKED | NOT CONFIRMED |
|---|---|---|---|---|
| Dark | rgb(127, 214, 168) | rgb(255, 107, 107) | rgb(232, 181, 91) | rgb(232, 181, 91) |
| Light | rgb(30, 122, 76) | rgb(180, 35, 24) | rgb(138, 90, 0) | rgb(138, 90, 0) |

These match the tokens. Reduced motion: the stamp's `press` animation runs with `no-preference` and is `none` with `reduce`.

**Hardening:**

| Check | Result |
|---|---|
| JS budget, `node scripts/js-budget.mjs <page> 145` | index 138.3 KB, leaderboard 138.3 KB, rounds 137.9 KB, verify 138.3 KB, try 138.3 KB: all OK under the 145 KB gate (D8). |
| Headers, `curl -sI` on 8 routes (/, /leaderboard, /rounds, /rounds/91, /verify, /try, /rounds/999999, /does-not-exist) | Content-Security-Policy 8/8, Referrer-Policy 8/8, X-Content-Type-Options 8/8, Permissions-Policy 8/8, X-Powered-By 0/8. Status 6× 200, 2× 404. |
| `grep -rn dangerouslySetInnerHTML app components lib` | 0 |
| Requests on `/` (5 s) | 24, all to `http://localhost:3100/` |
| Keyboard | The skip link is the first stop on all 7 pages (`home-1440-dark-skiplink.png`), and there is no trap. Tab stops per page: home 16, /leaderboard 17, /rounds 104, /rounds/91 12, /verify 10, /try 15, 404 8. After the skip link and Tab, focus is on "Round 91 in full" with a 2 px solid outline. |
| No-JS | Text parity holds except for the AsOf age (N3) and the Copy buttons, which are absent without JS by design. |

Raw outputs are in the scratchpad `task8/r2/`: `cls-pass1.txt`, `cls-pass2.txt`, `overflow-live.txt`, `metrics.jsonl`, `hotkey*.txt`, `copy.txt`, `kb.txt`, `budget.txt`, `headers.txt`, `net-home.txt` and `text/`.

### Servers (final re-shoot)

I stopped every `next start` and mock I started, by its own process id. Afterwards no process listens on 3100 or 8199. `site/.next` now holds a **live** build of 2fdef5d (`LEDGERLINE_GATEWAY_URL=http://77.216.230.5:8101`).

---

## Re-shoot after fix round 1 (build 3b3ae93), kept for the record

The PNG names and numbers in this section describe the 3b3ae93 capture. The PNGs themselves have since been replaced by the 2fdef5d capture above, and the round-90 files are now round-91.

**View these four first** (all in `docs/evidence/site/screens/`):
1. `home-1440-dark.png`: live hero (round 90, MATCH), figures, top 5 and the command block with its new soft edge.
2. `try-1440-dark.png`: the new "Recorded call" block. Its JSON sits in a 480 px box that shows only the first two line items (new finding R1).
3. `rounds-1440-dark.png`: the inline tags are green now. The table is still a 673 px vertical box cut through row 76, with no vertical cue (R1).
4. `home-375-dark-notconfirmed.png`: the hero stamp prints NOT CHECKED for a round that /rounds and /rounds/1 call NOT CONFIRMED (R2). Compare `round-1-375-dark-notconfirmed.png`.

**Result:**
- Original findings: 21 fixed, 1 partly fixed (22), 5 not fixed (20, 21, 26 and 27 left by ruling; 23 addressed but not fixed).
- New findings: 0 Blocking, 2 Important, 8 Minor (list below).

- **When:** 2026-12-11, 19:36–19:55 UTC.
- **Build:** worktree `E:/1Hackathon2026/ledgerline-site`, branch `feat/site`, commit `3b3ae93257bfe67e7f7f3255d834397937885b2d`. The tree is clean apart from the untracked `docs/evidence/site/`.
- **Tooling:** Playwright and headless Chromium as in the first pass. `device_scale_factor` 1, viewport height 900, full-page PNGs. Headless Chromium hides scrollbars.
- **Scope:** I changed no site code and committed nothing. All PNGs from the first pass were deleted and re-captured.

### States (re-shoot)

| State (suffix) | How |
|---|---|
| live (none) | `LEDGERLINE_GATEWAY_URL=http://77.216.230.5:8101` for both build and start; VPS at its default. Newest round 90; gateway open, 196 calls left. |
| `-gateway-not-open` | Build and start with `LEDGERLINE_VPS_URL=http://77.216.230.5:8100` and the gateway unset (home and /try). |
| `-match`, `-mismatch`, `-notchecked` | `node scripts/mock-vps.mjs 8199 match\|mismatch\|none`, `LEDGERLINE_VPS_URL=http://127.0.0.1:8199`, gateway unset. |
| `-notconfirmed` (**new**) | A scratchpad-only mock (`task8/mock-unconfirmed.mjs`, not in the repo). It serves the fixture index, leaderboard and `match.check.json` for round 1, but 404s `round-000001.json.gz`, so the site cannot confirm the check (basis "unconfirmed"). |
| `-vpsdown` | `LEDGERLINE_VPS_URL=http://127.0.0.1:9`, no mock. |
| `-gatewaydown` | Mock `match`; VPS and gateway both `http://127.0.0.1:8199` (the mock 404s `/health`). |
| `-stale` | Mock `match` build. Opened `/`, killed the mock (19:44:34 UTC), waited 65 s, loaded `/` and `/rounds` to trigger revalidation, waited 8 s, then captured with **Playwright `page.clock.install()` at now + 11 min** (clock emulation, not a real wait). Last good data was served; each AsOf read "(stale: 12 min ago)." in `rgb(232, 181, 91)`. |
| `-copied`, `-copyfailed` | /verify, live. Copied: clipboard permission granted. Failed: `writeText` rejected by an init script; with no grant it also fails in headless Chromium. |
| `-nojs` | Live, `java_script_enabled=False`, `/` and `/rounds/90`. |
| `-skiplink` | Live, `/` at 1440 after one Tab, 700×120 clip. |

### Matrix (101 PNGs)

- **Live matrix (42):** `{home, leaderboard, rounds, round-90, verify, try, 404}-{375,768,1440}-{dark,light}.png`.
- **States (59, dark, 375 and 1440):**
  - `home|rounds|round-1|verify-*-match`
  - `home|rounds|round-1-*-mismatch`
  - `home|rounds|round-1-*-notchecked`
  - `home|rounds|round-1-*-notconfirmed`
  - `home|rounds|round-1-*-stale`
  - `home|leaderboard|rounds|round-1|verify-*-vpsdown`
  - `home|try-*-gatewaydown`
  - `home|try-*-gateway-not-open`
  - `verify-*-copied`, `verify-*-copyfailed`
  - `home|round-90-*-nojs`
  - `home-1440-dark-skiplink`
- **Changes against the first pass:**
  - `round-89-*` (8 files) were replaced by `round-90-*`, because the live index now ends at round 90.
  - `*-notconfirmed` (8 files) were added.
  - No other name changed.

### Re-shoot measurements

**Warm-cache CLS.** Live build, dark. One context per width; each route was loaded once to warm the cache, then twice more. Values are first / second measured load, 1.5 s after `load`.

| Width | / | /rounds | /verify | /leaderboard | /try |
|---|---|---|---|---|---|
| 375 | 0.0000 / 0.0000 | 0.0050 / 0.0050 | 0.0000 / 0.0000 | 0.0025 / 0.0025 | 0.0019 / 0.0019 |
| 768 | 0.0009 / 0.0009 | 0.0025 / 0.0025 | 0.0009 / 0.0009 | 0.0012 / 0.0012 | 0.0009 / 0.0009 |
| 1440 | 0.0004 / 0.0004 | 0.0008 / 0.0008 | 0.0003 / 0.0003 | 0.0004 / 0.0004 | 0.0003 / 0.0003 |

The remaining shifts come from `#text` nodes only. All values are under the spec's 0.02.

**Document scrollWidth vs viewport.** Every page and every state equals the viewport at 375, 768 and 1440: 86 shots, 0 overflowing (table below). The first pass's 406 px on VPS-down home is now 375.

<details><summary>All 86 shots: scrollWidth and CLS (capture pass; home is a cold load per context)</summary>

| Shot | HTTP | doc scrollWidth | viewport | CLS |
|---|---|---|---|---|
| home-375-dark | 200 | 375 | 375 | 0.0000 |
| leaderboard-375-dark | 200 | 375 | 375 | 0.0025 |
| rounds-375-dark | 200 | 375 | 375 | 0.0050 |
| round-90-375-dark | 200 | 375 | 375 | 0.0000 |
| verify-375-dark | 200 | 375 | 375 | 0.0000 |
| try-375-dark | 200 | 375 | 375 | 0.0019 |
| 404-375-dark | 404 | 375 | 375 | 0.0000 |
| home-768-dark | 200 | 768 | 768 | 0.0009 |
| leaderboard-768-dark | 200 | 768 | 768 | 0.0012 |
| rounds-768-dark | 200 | 768 | 768 | 0.0025 |
| round-90-768-dark | 200 | 768 | 768 | 0.0018 |
| verify-768-dark | 200 | 768 | 768 | 0.0009 |
| try-768-dark | 200 | 768 | 768 | 0.0009 |
| 404-768-dark | 404 | 768 | 768 | 0.0000 |
| home-1440-dark | 200 | 1440 | 1440 | 0.0008 |
| leaderboard-1440-dark | 200 | 1440 | 1440 | 0.0004 |
| rounds-1440-dark | 200 | 1440 | 1440 | 0.0008 |
| round-90-1440-dark | 200 | 1440 | 1440 | 0.0006 |
| verify-1440-dark | 200 | 1440 | 1440 | 0.0003 |
| try-1440-dark | 200 | 1440 | 1440 | 0.0003 |
| 404-1440-dark | 404 | 1440 | 1440 | 0.0000 |
| home-375-light | 200 | 375 | 375 | 0.0000 |
| leaderboard-375-light | 200 | 375 | 375 | 0.0025 |
| rounds-375-light | 200 | 375 | 375 | 0.0023 |
| round-90-375-light | 200 | 375 | 375 | 0.0000 |
| verify-375-light | 200 | 375 | 375 | 0.0000 |
| try-375-light | 200 | 375 | 375 | 0.0019 |
| 404-375-light | 404 | 375 | 375 | 0.0000 |
| home-768-light | 200 | 768 | 768 | 0.0004 |
| leaderboard-768-light | 200 | 768 | 768 | 0.0012 |
| rounds-768-light | 200 | 768 | 768 | 0.0025 |
| round-90-768-light | 200 | 768 | 768 | 0.0008 |
| verify-768-light | 200 | 768 | 768 | 0.0009 |
| try-768-light | 200 | 768 | 768 | 0.0009 |
| 404-768-light | 404 | 768 | 768 | 0.0000 |
| home-1440-light | 200 | 1440 | 1440 | 0.0008 |
| leaderboard-1440-light | 200 | 1440 | 1440 | 0.0004 |
| rounds-1440-light | 200 | 1440 | 1440 | 0.0008 |
| round-90-1440-light | 200 | 1440 | 1440 | 0.0003 |
| verify-1440-light | 200 | 1440 | 1440 | 0.0003 |
| try-1440-light | 200 | 1440 | 1440 | 0.0003 |
| 404-1440-light | 404 | 1440 | 1440 | 0.0000 |
| home-375-dark-gateway-not-open | 200 | 375 | 375 | 0.0000 |
| try-375-dark-gateway-not-open | 200 | 375 | 375 | 0.0000 |
| home-1440-dark-gateway-not-open | 200 | 1440 | 1440 | 0.0008 |
| try-1440-dark-gateway-not-open | 200 | 1440 | 1440 | 0.0000 |
| home-375-dark-match | 200 | 375 | 375 | 0.0000 |
| rounds-375-dark-match | 200 | 375 | 375 | 0.0050 |
| round-1-375-dark-match | 200 | 375 | 375 | 0.0019 |
| verify-375-dark-match | 200 | 375 | 375 | 0.0000 |
| home-1440-dark-match | 200 | 1440 | 1440 | 0.0010 |
| rounds-1440-dark-match | 200 | 1440 | 1440 | 0.0008 |
| round-1-1440-dark-match | 200 | 1440 | 1440 | 0.0006 |
| verify-1440-dark-match | 200 | 1440 | 1440 | 0.0003 |
| home-375-dark-mismatch | 200 | 375 | 375 | 0.0000 |
| rounds-375-dark-mismatch | 200 | 375 | 375 | 0.0050 |
| round-1-375-dark-mismatch | 200 | 375 | 375 | 0.0019 |
| home-1440-dark-mismatch | 200 | 1440 | 1440 | 0.0010 |
| rounds-1440-dark-mismatch | 200 | 1440 | 1440 | 0.0008 |
| round-1-1440-dark-mismatch | 200 | 1440 | 1440 | 0.0006 |
| home-375-dark-notchecked | 200 | 375 | 375 | 0.0000 |
| rounds-375-dark-notchecked | 200 | 375 | 375 | 0.0050 |
| round-1-375-dark-notchecked | 200 | 375 | 375 | 0.0019 |
| home-1440-dark-notchecked | 200 | 1440 | 1440 | 0.0010 |
| rounds-1440-dark-notchecked | 200 | 1440 | 1440 | 0.0008 |
| round-1-1440-dark-notchecked | 200 | 1440 | 1440 | 0.0006 |
| home-375-dark-notconfirmed | 200 | 375 | 375 | 0.0000 |
| rounds-375-dark-notconfirmed | 200 | 375 | 375 | 0.0040 |
| round-1-375-dark-notconfirmed | 200 | 375 | 375 | 0.0019 |
| home-1440-dark-notconfirmed | 200 | 1440 | 1440 | 0.0006 |
| rounds-1440-dark-notconfirmed | 200 | 1440 | 1440 | 0.0008 |
| round-1-1440-dark-notconfirmed | 200 | 1440 | 1440 | 0.0006 |
| home-375-dark-vpsdown | 200 | 375 | 375 | 0.0000 |
| leaderboard-375-dark-vpsdown | 200 | 375 | 375 | 0.0000 |
| rounds-375-dark-vpsdown | 200 | 375 | 375 | 0.0000 |
| round-1-375-dark-vpsdown | 200 | 375 | 375 | 0.0000 |
| verify-375-dark-vpsdown | 200 | 375 | 375 | 0.0000 |
| home-1440-dark-vpsdown | 200 | 1440 | 1440 | 0.0000 |
| leaderboard-1440-dark-vpsdown | 200 | 1440 | 1440 | 0.0000 |
| rounds-1440-dark-vpsdown | 200 | 1440 | 1440 | 0.0000 |
| round-1-1440-dark-vpsdown | 200 | 1440 | 1440 | 0.0000 |
| verify-1440-dark-vpsdown | 200 | 1440 | 1440 | 0.0000 |
| home-375-dark-gatewaydown | 200 | 375 | 375 | 0.0000 |
| try-375-dark-gatewaydown | 200 | 375 | 375 | 0.0000 |
| home-1440-dark-gatewaydown | 200 | 1440 | 1440 | 0.0010 |
| try-1440-dark-gatewaydown | 200 | 1440 | 1440 | 0.0000 |

</details>

**Scroll boxes and cues (live).** "cue" = a `radial-gradient` scroll-edge layer is present on the box. Every overflowing box has one. The layers are left and right only; there is no top or bottom cue for vertical overflow (R1).

| Width | Page | doc scrollWidth / viewport | Overflowing boxes: element x(scrollW/clientW) y(scrollH/clientH) cue | Tab stops that do not overflow |
|---|---|---|---|---|
| 375 | home | 375 / 375 | DIV x 544/343 y 280/280 cue; PRE x 1341/307 y 192/192 cue | none |
| 375 | leaderboard | 375 / 375 | DIV x 1114/343 y 600/600 cue | none |
| 375 | rounds | 375 / 375 | DIV x 493/343 y 2149/673 cue | none |
| 375 | round-90 | 375 / 375 | PRE x 1341/307 y 192/192 cue | none |
| 375 | verify | 375 / 375 | PRE x 1341/307 y 192/192 cue | none |
| 375 | try | 375 / 375 | PRE x 563/307 y 72/72 cue; PRE x 307/307 y 4968/480 cue; PRE x 307/307 y 936/480 cue; DIV x 1009/343 y 1022/673 cue | none |
| 375 | 404 | 375 / 375 | none | none |
| 768 | home | 768 / 768 | PRE x 1341/684 y 192/192 cue | DIV |
| 768 | leaderboard | 768 / 768 | DIV x 1114/720 y 600/600 cue | none |
| 768 | rounds | 768 / 768 | DIV x 720/720 y 2125/673 cue | none |
| 768 | round-90 | 768 / 768 | PRE x 1341/684 y 192/192 cue | none |
| 768 | verify | 768 / 768 | PRE x 1341/684 y 192/192 cue | none |
| 768 | try | 768 / 768 | PRE x 684/684 y 4176/480 cue; PRE x 684/684 y 840/480 cue; DIV x 1009/720 y 1022/673 cue | PRE |
| 768 | 404 | 768 / 768 | none | none |
| 1440 | home | 1440 / 1440 | PRE x 1341/1116 y 192/192 cue | DIV |
| 1440 | leaderboard | 1440 / 1440 | none | DIV |
| 1440 | rounds | 1440 / 1440 | DIV x 1152/1152 y 2125/673 cue | none |
| 1440 | round-90 | 1440 / 1440 | PRE x 1341/1116 y 192/192 cue | none |
| 1440 | verify | 1440 / 1440 | PRE x 1341/1116 y 192/192 cue | none |
| 1440 | try | 1440 / 1440 | PRE x 1116/1116 y 4080/480 cue; PRE x 1116/1116 y 840/480 cue; DIV x 1152/1152 y 1022/673 cue | PRE |
| 1440 | 404 | 1440 / 1440 | none | none |

**Inline stamp tag colours (computed, /verify legend and /rounds).**

| Scheme | MATCH | MISMATCH | NOT CHECKED | NOT CONFIRMED | Tokens (verified / mismatch / pending) |
|---|---|---|---|---|---|
| dark | rgb(127, 214, 168) | rgb(255, 107, 107) | rgb(232, 181, 91) | rgb(232, 181, 91) | #7fd6a8 / #ff6b6b / #e8b55b |
| light | rgb(30, 122, 76) | rgb(180, 35, 24) | rgb(138, 90, 0) | rgb(138, 90, 0) | #1e7a4c / #b42318 / #8a5a00 |

Each tag matches its token. On the state builds, /rounds showed MISMATCH (`rounds-*-mismatch`), NOT CHECKED (`-notchecked`) and NOT CONFIRMED (`-notconfirmed`) in the table.

**JS budget.**

```
### node scripts/js-budget.mjs index 145
external JS 138.3 KB gzip (budget 145 KB)
inline scripts 5.4 KB gzip (RSC payload and bootstrap, not counted)
OK
### node scripts/js-budget.mjs leaderboard 145
external JS 138.3 KB gzip (budget 145 KB)
inline scripts 4.2 KB gzip (RSC payload and bootstrap, not counted)
OK
### node scripts/js-budget.mjs rounds 145
external JS 137.9 KB gzip (budget 145 KB)
inline scripts 7.0 KB gzip (RSC payload and bootstrap, not counted)
OK
### node scripts/js-budget.mjs verify 145
external JS 138.3 KB gzip (budget 145 KB)
inline scripts 4.3 KB gzip (RSC payload and bootstrap, not counted)
OK
### node scripts/js-budget.mjs try 145
external JS 138.3 KB gzip (budget 145 KB)
inline scripts 7.1 KB gzip (RSC payload and bootstrap, not counted)
OK
```

**Headers.** All 8 routes checked: `/`, `/leaderboard`, `/rounds`, `/rounds/90`, `/verify`, `/try`, `/rounds/999999` (404) and `/does-not-exist` (404).
- Every route carries `Content-Security-Policy`, `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff` and `Permissions-Policy`. The CSP string is unchanged from the first pass.
- There is no `X-Powered-By`.
- Status lines: 6 × `HTTP/1.1 200 OK`, 2 × `HTTP/1.1 404 Not Found`.
- Full lines: `task8/r1/headers.txt`, in the format of the first-pass block.

**dangerouslySetInnerHTML.** `grep -rn dangerouslySetInnerHTML app components lib | wc -l` → `0`.

**Requests on /.** 24 requests, all to `http://localhost:3100`: 0 to any other origin. The list matches the first pass except for chunk names: the document, 3 woff2 files, 2 CSS files, 8 JS chunks and 10 RSC prefetches.

**Keyboard (1440, dark).**

| Page | Tab stops | First stop | Stops without focus style | End |
|---|---|---|---|---|
| home | 16 | Skip to content | 0 | focus left the page (no trap) |
| leaderboard | 17 | Skip to content | 0 | focus left the page (no trap) |
| rounds | 104 | Skip to content | 0 | focus left the page (no trap) |
| round-90 | 12 | Skip to content | 0 | focus left the page (no trap) |
| verify | 10 | Skip to content | 0 | focus left the page (no trap) |
| try | 15 | Skip to content | 0 | focus left the page (no trap) |
| 404 | 8 | Skip to content | 0 | focus left the page (no trap) |

- Skip link then Tab lands on "Round 90 in full" with `#main`.
- The table and pre regions are now named (finding 22).

**Copy (role=status).**
- Copied: the button reads "Copied"; the status reads "Copied the commands for round 90" (visually hidden).
- Failed: "Could not copy: select the text and copy it", still shown after 2.95 s.
- The clipboard held the full block.

**No JavaScript.** `diff` of `inner_text`, 1440, with and without JS: the only differences are the relative ages and one "Copy" per page (/ and /rounds/90). Without JS each source line ends "UTC ." (R4).

**Recorded call (/try) against `site/content/recorded-call.json`.**

Checked true from the JSON:
- `schema_id` receipt.v1
- `served_by.uid` 11
- `served_by.latency_s` 0.011
- `accuracy.miner.median_latency_s` 4.7884, which the caption gives as "4.8 s"
- 6 line items; quantity × unit_price = amount for all 6
- items sum 1,197,000 = `subtotal`
- `tax_total` 95,760 = 8.00 % of subtotal
- `total` 1,292,760 = subtotal + tax

What the JSON displayed is:
- It is `JSON.stringify(recorded, null, 2)`, the same content re-indented. The file is one line.
- Its keys are `schema_id, result, confidence, served_by, accuracy, upload, notice`.

Caption claims not checkable from the JSON: the time "2026-12-11 17:42 UTC", "with an API key", "a generated receipt", and "an identical image had just been sent" (R3).

### Original findings: re-shoot status (detail under each finding in the first-pass list below)

| # | Sev. | Status |
|---|---|---|
| 1 | Blocking | fixed |
| 2 | Blocking | fixed |
| 3–8 | Important | fixed (all six) |
| 9–19 | Minor | fixed (all eleven) |
| 20, 21 | Minor | not fixed (ruling) |
| 22 | Minor | partly fixed |
| 23 | Minor | not fixed |
| 24, 25 | Minor | fixed |
| 26, 27 | Minor | not fixed (ruling) |

### NEW FINDINGS (re-shoot)

R1. **Design — Important.** Vertical scroll boxes cut their content with no vertical cue. The scroll-edge layers are left and right only.
- /rounds: the table box has `max-height: min(75vh, 48rem)` and shows 14 rows plus half of row 76 of 48. scrollHeight/clientHeight is 2125/673 at 1440 and 2149/673 at 375.
- /try "Recorded call": the box has `max-height: 30rem` (4080/480 at 1440). Only the first two line items show; `served_by`, `accuracy` and `upload`, the parts the caption describes, are hidden. The example box is 840/480 and the error table 1022/673.
- In full-page shots, and to a judge scrolling the page, these look truncated. The /rounds box existed in the first pass too (page height 1441 px with 48 rows); I missed it then.
- Evidence: `rounds-1440-dark.png`, `try-1440-dark.png`.
- Owner: `site/components/LedgerTable.module.css` (line 19), `site/components/CommandBlock.module.css` (line 29).

R2. **Spec (stamp words) — Important.** For an unconfirmed round the home hero stamp prints "NOT CHECKED".
- /rounds prints "NOT CONFIRMED" and /rounds/1 prints the stamp "NOT CONFIRMED" for the same round. /verify defines the two words differently.
- The hero text below it says "Its self-check result could not be confirmed", and the figure says "1 not confirmed".
- Evidence: `home-375-dark-notconfirmed.png` vs `round-1-375-dark-notconfirmed.png`, `rounds-375-dark-notconfirmed.png`.
- Owner: `site/app/page.tsx`. The hero `Stamp` gets no `label`.

R3. **Copy — Minor.** The /try recorded-call caption makes claims a reader cannot check from the JSON shown, which has no time, key or source fields:
- "Recorded 2026-12-11 17:42 UTC", "with an API key", "The upload was a generated receipt", "an identical image had just been sent";
- "the gateway's answer as it was sent", while the page re-indents a one-line file;
- grammar: "Its latency, 0.011 s, was answered from the miner's 30-minute memory".

The numbers are all true (see above). Owner: `site/app/try/page.tsx`.

R4. **Copy / typography — Minor.** AsOf punctuation and breaks:
- Without JS every source line ends "fetched 2026-12-11 19:37 UTC ." with a space before the full stop (`home-1440-dark-nojs.png`).
- With JS the reserved age box pushes "UTC (less than a minute ago)." onto its own line and splits the time from "UTC": "fetched 2026-12-11 19:36" / "UTC (less than a minute ago)." (`home-1440-dark.png` source lines, `verify-1440-dark.png`).

Owner: `site/components/AsOf.tsx`, `AsOf.module.css`.

R5. **Typography — Minor.** The /try banner "Demo service on Bittensor testnet: …" is a `<strong>` (`app/try/page.tsx:76`). Inter is loaded only at 400 and 500 (`app/layout.tsx:8`), so the browser synthesizes bold, which is visibly smeared in `try-1440-dark.png`. This existed in the first pass; I missed it then. Owner: `site/app/try/page.tsx` or `site/app/layout.tsx`.

R6. **Copy — Minor.** Gateway down:
- The home figure value "Check failed" sits beside the Self-check figure and reads like a self-check result.
- Its source line nests parentheses: "could not be read (/health not found (404))".

Evidence: `home-1440-dark-gatewaydown.png`. Owner: `site/app/page.tsx`.

R7. **Spec §3.6 wording — Minor.** No table has a `<caption>` any more (0 on every page). The name comes from `aria-labelledby` on the `table` and the region, pointing at the source paragraph, so a screen reader hears the whole source line as the table name. For example: "Published round 90, from http://77.216.230.5:8100/leaderboard.json, fetched … (less than a minute ago)". This is accessible, but the spec and brief say "captions". Owner: `site/components/LedgerTable.tsx`.

R8. **Copy — Minor.** /verify mixes number: "Run them on Linux …" and "the validator runs the same commands", then "the validator's self-check runs this command on every round". Owner: `site/app/verify/page.tsx`.

R9. **Copy / typography — Minor.** At 375 the /rounds source line breaks before its comma: "http://77.216.230.5:8100/rounds/index.json" / ", fetched 2026-12-11 19:36 UTC" (`rounds-375-dark.png`). Owner: `site/app/rounds/page.tsx` (with the URL's `overflow-wrap: anywhere`).

R10. **Design — Minor.** The /try "Limits" list runs about 1100 px per line at 1440 (x≈184 to x≈1283 in `try-1440-dark.png`), where the other prose on the page is held to about 700 px. Owner: `site/app/try/page.tsx` / `globals.css`.

### Servers (re-shoot)

Every `next start` and mock started for the re-shoot was stopped; `netstat` showed no listener on 3100 or 8199. `site/.next` holds the last state build (gateway down), so rebuild before running js-budget or a server.

---

## First pass (build 2713adc), kept for the record

Everything below was measured on 2713adc. The PNG names it cites were overwritten by the re-shoot (the round page is now `round-90-*`, not `round-89-*`), and its measurements are superseded by the section above. Each original finding carries its re-shoot status. The reference-site table is unchanged.

- **When:** 2026-12-11, 18:47–19:20 UTC (live matrix captured 18:55 UTC; reference sites 19:14–19:17 UTC).
- **Build:** worktree `E:/1Hackathon2026/ledgerline-site`, branch `feat/site`, commit `2713adcd51636c990e4f72702741df9e2cdee4db` (clean tree). Next.js 16.5.1 (Turbopack), `next build` then `next start -p 3100`.
- **Tooling:** Playwright (Python, `.venv`) driving headless Chromium; `device_scale_factor` 1; full-page PNGs; viewport height 900 (812 not used). Headless Chromium hides scrollbars, so a scroll container shows no scrollbar in these PNGs.
- **Scope:** capture and first-pass findings only. No site code was changed and nothing was committed.

### How each state was produced

| State (PNG suffix) | How |
|---|---|
| live (no suffix) | `rm -rf .next && LEDGERLINE_GATEWAY_URL=http://77.216.230.5:8101 npx next build`, then `next start` with the same env. `LEDGERLINE_VPS_URL` default (real VPS `http://77.216.230.5:8100`). Newest round 89; gateway `/health` answered `{"ok":true,"trusted_miners":2,"published_round":89,"budget_left_today":196}`. |
| `-gateway-not-open` | First live build, without `LEDGERLINE_GATEWAY_URL` (D15 default: "not open yet", no gateway request). Home and /try, 375 and 1440 dark. |
| `-match` / `-mismatch` / `-notchecked` | `node scripts/mock-vps.mjs 8199 <match\|mismatch\|none>`, build and start with `LEDGERLINE_VPS_URL=http://127.0.0.1:8199` (gateway unset). Mock round is round 1, so the round page is `round-1`. |
| `-vpsdown` | Build and start with `LEDGERLINE_VPS_URL=http://127.0.0.1:9`, no mock. |
| `-gatewaydown` | Mock `match`, `LEDGERLINE_VPS_URL` and `LEDGERLINE_GATEWAY_URL` both `http://127.0.0.1:8199` (the mock 404s `/health`). |
| `-stale` | Mock `match` build. Opened `/`, killed the mock (taskkill, 19:06:55 UTC), waited 65 s, loaded `/` and `/rounds` to trigger ISR revalidation against the dead mock, waited 8 s, then captured with **Playwright `page.clock.install()` set to now + 11 min** (clock emulation, not an 11-minute wait). The server kept serving the last good data (fetched 19:06 UTC); every AsOf line turned `rgb(232, 181, 91)` (`--pending`, dark) and read "stale: 12 min ago" (the 375 round page, whose index entry was fetched at 19:03, read "stale: 15 min ago"). |
| `-copied` / `-copyfailed` | /verify on the live build, viewport-only PNG taken 250 ms after clicking the first Copy. Copied: `grant_permissions(["clipboard-read","clipboard-write"])`. Failed: an init script makes `navigator.clipboard.writeText` reject with `NotAllowedError`; a context with no clipboard grant failed the same way in headless Chromium. |
| `-nojs` | Live build, `java_script_enabled=False`, `/` and `/rounds/89`. |
| `-skiplink` | Live build, `/` at 1440, one Tab press, 700×120 clip. |

Fixture artefacts (not site defects): in mock states the leaderboard fixture is round 72 while the index lists only round 1, and the check fixtures say `checked 2026-12-12T12:00:00Z`.

### Matrix (95 PNGs in `docs/evidence/site/screens/`)

Live matrix, 42 PNGs: `{home, leaderboard, rounds, round-89, verify, try, 404}-{375,768,1440}-{dark,light}.png` (404 = `/rounds/999999`, HTTP 404).

States (375 and 1440, dark), 53 PNGs:
- MATCH: `home-*-dark-match`, `rounds-*-dark-match`, `round-1-*-dark-match`, `verify-*-dark-match`
- MISMATCH: `home-*-dark-mismatch`, `rounds-*-dark-mismatch`, `round-1-*-dark-mismatch`
- NOT CHECKED: `home-*-dark-notchecked`, `rounds-*-dark-notchecked`, `round-1-*-dark-notchecked`
- VPS never reachable: `{home, leaderboard, rounds, round-1, verify}-*-dark-vpsdown`
- Stale: `{home, rounds, round-1}-*-dark-stale`
- Gateway unreachable: `{home, try}-*-dark-gatewaydown`
- Gateway not open (D15 default): `{home, try}-*-dark-gateway-not-open`
- Copy: `verify-{375,1440}-dark-copied`, `verify-{375,1440}-dark-copyfailed` (viewport only)
- No JavaScript: `{home, round-89}-{375,1440}-dark-nojs`
- Focus: `home-1440-dark-skiplink` (clip)

No-JS check (`diff` of `inner_text` with and without JS, 1440 dark): on `/` the only differences are the relative ages (", 1 min ago" removed from 6 source lines) and one "Copy"; on `/rounds/89` the relative ages on the two source lines and one "Copy". Content otherwise identical.

### Hardening lens

#### JS budget (D8 gate 145 KB; spec §3.5 says 90 KB)

```
### node scripts/js-budget.mjs index 145
    7.5 KB  /_next/static/chunks/2mq-pu4_mzyzw.js
   46.3 KB  /_next/static/chunks/2kditb2q_1a8m.js
   70.4 KB  /_next/static/chunks/0rv3z29efv-iz.js
    4.5 KB  /_next/static/chunks/turbopack-27u243h3tbor7.js
    3.4 KB  /_next/static/chunks/12zzghlqdi8c5.js
    4.1 KB  /_next/static/chunks/2fyfnd69ku7kk.js
   38.6 KB  /_next/static/chunks/0cz1d0mv5g_q7.js  (noModule, not counted)
    1.9 KB  /_next/static/chunks/3b2e2hlmp0878.js
external JS 138.1 KB gzip (budget 145 KB)
inline scripts 5.3 KB gzip (RSC payload and bootstrap, not counted)
OK
exit 0
### node scripts/js-budget.mjs leaderboard 145
    7.5 KB  /_next/static/chunks/2mq-pu4_mzyzw.js
   46.3 KB  /_next/static/chunks/2kditb2q_1a8m.js
   70.4 KB  /_next/static/chunks/0rv3z29efv-iz.js
    4.5 KB  /_next/static/chunks/turbopack-27u243h3tbor7.js
    3.4 KB  /_next/static/chunks/12zzghlqdi8c5.js
    4.1 KB  /_next/static/chunks/2fyfnd69ku7kk.js
   38.6 KB  /_next/static/chunks/0cz1d0mv5g_q7.js  (noModule, not counted)
    1.9 KB  /_next/static/chunks/3b2e2hlmp0878.js
external JS 138.1 KB gzip (budget 145 KB)
inline scripts 4.3 KB gzip (RSC payload and bootstrap, not counted)
OK
exit 0
### node scripts/js-budget.mjs rounds 145
    7.5 KB  /_next/static/chunks/2mq-pu4_mzyzw.js
   46.3 KB  /_next/static/chunks/2kditb2q_1a8m.js
   70.4 KB  /_next/static/chunks/0rv3z29efv-iz.js
    4.5 KB  /_next/static/chunks/turbopack-27u243h3tbor7.js
    3.4 KB  /_next/static/chunks/12zzghlqdi8c5.js
    3.7 KB  /_next/static/chunks/0s90t1kz7dbf9.js
   38.6 KB  /_next/static/chunks/0cz1d0mv5g_q7.js  (noModule, not counted)
    1.9 KB  /_next/static/chunks/3b2e2hlmp0878.js
external JS 137.8 KB gzip (budget 145 KB)
inline scripts 7.0 KB gzip (RSC payload and bootstrap, not counted)
OK
exit 0
### node scripts/js-budget.mjs verify 145
    7.5 KB  /_next/static/chunks/2mq-pu4_mzyzw.js
   46.3 KB  /_next/static/chunks/2kditb2q_1a8m.js
   70.4 KB  /_next/static/chunks/0rv3z29efv-iz.js
    4.5 KB  /_next/static/chunks/turbopack-27u243h3tbor7.js
    3.4 KB  /_next/static/chunks/12zzghlqdi8c5.js
    4.1 KB  /_next/static/chunks/2fyfnd69ku7kk.js
   38.6 KB  /_next/static/chunks/0cz1d0mv5g_q7.js  (noModule, not counted)
    1.9 KB  /_next/static/chunks/3b2e2hlmp0878.js
external JS 138.1 KB gzip (budget 145 KB)
inline scripts 4.2 KB gzip (RSC payload and bootstrap, not counted)
OK
exit 0
### node scripts/js-budget.mjs try 145
    7.5 KB  /_next/static/chunks/2mq-pu4_mzyzw.js
   46.3 KB  /_next/static/chunks/2kditb2q_1a8m.js
   70.4 KB  /_next/static/chunks/0rv3z29efv-iz.js
    4.5 KB  /_next/static/chunks/turbopack-27u243h3tbor7.js
    3.4 KB  /_next/static/chunks/12zzghlqdi8c5.js
    4.1 KB  /_next/static/chunks/2fyfnd69ku7kk.js
   38.6 KB  /_next/static/chunks/0cz1d0mv5g_q7.js  (noModule, not counted)
    1.9 KB  /_next/static/chunks/3b2e2hlmp0878.js
external JS 138.1 KB gzip (budget 145 KB)
inline scripts 5.8 KB gzip (RSC payload and bootstrap, not counted)
OK
exit 0
$ node scripts/js-budget.mjs index 90   (spec value)
FAIL: over budget
external JS 138.1 KB gzip (budget 90 KB)
```

#### Headers (curl -sI, live build; filtered to the security and cache lines)

```
### curl -sI http://localhost:3100/
HTTP/1.1 200 OK
Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
Referrer-Policy: no-referrer
X-Content-Type-Options: nosniff
Permissions-Policy: camera=(), microphone=(), geolocation=()
x-nextjs-cache: STALE
Cache-Control: s-maxage=60, stale-while-revalidate=31535940
Content-Type: text/html; charset=utf-8
### curl -sI http://localhost:3100/leaderboard
HTTP/1.1 200 OK
Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
Referrer-Policy: no-referrer
X-Content-Type-Options: nosniff
Permissions-Policy: camera=(), microphone=(), geolocation=()
x-nextjs-cache: STALE
Cache-Control: s-maxage=60, stale-while-revalidate=31535940
Content-Type: text/html; charset=utf-8
### curl -sI http://localhost:3100/rounds
HTTP/1.1 200 OK
Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
Referrer-Policy: no-referrer
X-Content-Type-Options: nosniff
Permissions-Policy: camera=(), microphone=(), geolocation=()
x-nextjs-cache: HIT
Cache-Control: s-maxage=60, stale-while-revalidate=31535940
Content-Type: text/html; charset=utf-8
### curl -sI http://localhost:3100/rounds/89
HTTP/1.1 200 OK
Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
Referrer-Policy: no-referrer
X-Content-Type-Options: nosniff
Permissions-Policy: camera=(), microphone=(), geolocation=()
x-nextjs-cache: STALE
Cache-Control: s-maxage=60, stale-while-revalidate=31535940
Content-Type: text/html; charset=utf-8
### curl -sI http://localhost:3100/verify
HTTP/1.1 200 OK
Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
Referrer-Policy: no-referrer
X-Content-Type-Options: nosniff
Permissions-Policy: camera=(), microphone=(), geolocation=()
x-nextjs-cache: STALE
Cache-Control: s-maxage=60, stale-while-revalidate=31535940
Content-Type: text/html; charset=utf-8
### curl -sI http://localhost:3100/try
HTTP/1.1 200 OK
Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
Referrer-Policy: no-referrer
X-Content-Type-Options: nosniff
Permissions-Policy: camera=(), microphone=(), geolocation=()
x-nextjs-cache: STALE
Cache-Control: s-maxage=60, stale-while-revalidate=31535940
Content-Type: text/html; charset=utf-8
### curl -sI http://localhost:3100/rounds/999999
HTTP/1.1 404 Not Found
Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
Referrer-Policy: no-referrer
X-Content-Type-Options: nosniff
Permissions-Policy: camera=(), microphone=(), geolocation=()
x-nextjs-cache: STALE
Cache-Control: s-maxage=60, stale-while-revalidate=31535940
Content-Type: text/html; charset=utf-8
### curl -sI http://localhost:3100/does-not-exist
HTTP/1.1 404 Not Found
Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
Referrer-Policy: no-referrer
X-Content-Type-Options: nosniff
Permissions-Policy: camera=(), microphone=(), geolocation=()
Cache-Control: private, no-cache, no-store, max-age=0, must-revalidate
x-nextjs-cache: HIT
Content-Type: text/html; charset=utf-8
### curl -sI http://localhost:3100/opengraph-image
HTTP/1.1 200 OK
Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
Referrer-Policy: no-referrer
X-Content-Type-Options: nosniff
Permissions-Policy: camera=(), microphone=(), geolocation=()
x-nextjs-cache: HIT
cache-control: public, max-age=0, must-revalidate
content-type: image/png
### curl -sI http://localhost:3100/icon.svg
HTTP/1.1 200 OK
Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
Referrer-Policy: no-referrer
X-Content-Type-Options: nosniff
Permissions-Policy: camera=(), microphone=(), geolocation=()
x-nextjs-cache: HIT
cache-control: public, max-age=0, must-revalidate
content-type: image/svg+xml
```

No `X-Powered-By` on any route. No `Strict-Transport-Security` locally (expected from Vercel; Task 9 checks production).

#### dangerouslySetInnerHTML

```
$ grep -rn dangerouslySetInnerHTML app components lib | wc -l   (in site/)
0
```

#### Requests on / (live build, 1440, load + 5 s, every request)

```
GET 200 document http://localhost:3100/
GET 200 font http://localhost:3100/_next/static/media/5f7025a340c0f0da-s.p.27fa3ydrbgk29.woff2
GET 200 font http://localhost:3100/_next/static/media/9a321a2c78eff0b5-s.p.1bkzbscqrt8rl.woff2
GET 200 font http://localhost:3100/_next/static/media/d902bc2bfdd0a4cb-s.p.1g73gv09-xcb6.woff2
GET 200 stylesheet http://localhost:3100/_next/static/chunks/0h-wgr0py6ojp.css
GET 200 stylesheet http://localhost:3100/_next/static/chunks/2zu-1sg3za4d_.css
GET 200 script http://localhost:3100/_next/static/chunks/3b2e2hlmp0878.js
GET 200 script http://localhost:3100/_next/static/chunks/2mq-pu4_mzyzw.js
GET 200 script http://localhost:3100/_next/static/chunks/2kditb2q_1a8m.js
GET 200 script http://localhost:3100/_next/static/chunks/0rv3z29efv-iz.js
GET 200 script http://localhost:3100/_next/static/chunks/turbopack-27u243h3tbor7.js
GET 200 script http://localhost:3100/_next/static/chunks/12zzghlqdi8c5.js
GET 200 script http://localhost:3100/_next/static/chunks/2fyfnd69ku7kk.js
GET 200 fetch http://localhost:3100/leaderboard?_rsc=5CB68i4pnAekjehf
GET 200 fetch http://localhost:3100/rounds?_rsc=5CB68i4pnAekjehf
GET 200 fetch http://localhost:3100/verify?_rsc=5CB68i4pnAekjehf
GET 200 fetch http://localhost:3100/try?_rsc=5CB68i4pnAekjehf
GET 200 fetch http://localhost:3100/rounds/89?_rsc=5CB68i4pnAekjehf
GET 200 fetch http://localhost:3100/?_rsc=8nTjltbQWvg6NcbE
GET 200 fetch http://localhost:3100/leaderboard?_rsc=q4jWR_Tp_bJEcoi9
GET 200 fetch http://localhost:3100/rounds?_rsc=-FNdpqngX8gX8WT4
GET 200 fetch http://localhost:3100/verify?_rsc=KANEHskUKfeUsuHH
GET 200 fetch http://localhost:3100/try?_rsc=kcowYo6y_AcD1A-e
GET 200 script http://localhost:3100/_next/static/chunks/0s90t1kz7dbf9.js
total 24
```

All 24 requests go to `http://localhost:3100` (the site's own origin). Seven are RSC prefetches of linked routes. On /rounds at 1440×900, 4 round pages (86–89) were prefetched on load.

#### Keyboard-only pass (1440, dark; Tab until focus leaves the page)

| Page | Tab stops | First stop | Stops without a focus style | Stops not :focus-visible | End |
|---|---|---|---|---|---|
| home | 16 | Skip to content (outline solid 2px rgb(236, 232, 223)) | 0 | 0 | Tab left the page (focus to browser chrome) |
| leaderboard | 17 | Skip to content (outline solid 2px rgb(236, 232, 223)) | 0 | 0 | Tab left the page (focus to browser chrome) |
| rounds | 104 | Skip to content (outline solid 2px rgb(236, 232, 223)) | 0 | 0 | Tab left the page (focus to browser chrome) |
| round-89 | 12 | Skip to content (outline solid 2px rgb(236, 232, 223)) | 0 | 0 | Tab left the page (focus to browser chrome) |
| verify | 10 | Skip to content (outline solid 2px rgb(236, 232, 223)) | 0 | 0 | Tab left the page (focus to browser chrome) |
| try | 13 | Skip to content (outline solid 2px rgb(236, 232, 223)) | 0 | 0 | Tab left the page (focus to browser chrome) |
| 404 | 8 | Skip to content (outline solid 2px rgb(236, 232, 223)) | 0 | 0 | Tab left the page (focus to browser chrome) |

Skip link: first Tab stop on every page, visible when focused (`home-1440-dark-skiplink.png`, it covers the mark while focused). Enter then Tab moved focus to "Round 89 in full" with `location.hash` = `#main`. No trap: on every page Tab ran off the end of the document. The table wrapper (`role=region`, `aria-label="Scrollable table"`) and every `pre` are tab stops.

#### Reduced motion (computed style of the stamp, 1440)

```
reduce /:          animationName "none", animationDuration "0s", getAnimations().length 0
reduce /rounds/89: animationName "none", animationDuration "0s", getAnimations().length 0
no-preference /:          animationName "Iwxmpa_press", 0.2s, 1 animation
no-preference /rounds/89: animationName "Iwxmpa_press", 0.2s, 1 animation
```

Transitions are cut by `globals.css` line 193–198 (`transition: none !important` under reduce).

#### Copy result (role=status)

```
{"w": 375, "mode": "granted", "button": "Copied", "status": [{"text": "the commands for round 89 copied", "cls": "visually-hidden", "visible": false}], "clip_first_line": "U=http://77.216.230.5:8100\r", "status_before": ["<span role=\"status\" class=\"visually-hidden\"></span>"]}
  after 2.95s: Copy [""]
{"w": 375, "mode": "nogrant", "button": "Copy", "status": [{"text": "Could not copy: select the text and copy it", "cls": "iWLseW_failed", "visible": true}], "clip_first_line": null, "status_before": ["<span role=\"status\" class=\"visually-hidden\"></span>"]}
  after 2.95s: Copy [""]
{"w": 375, "mode": "denied", "button": "Copy", "status": [{"text": "Could not copy: select the text and copy it", "cls": "iWLseW_failed", "visible": true}], "clip_first_line": null, "status_before": ["<span role=\"status\" class=\"visually-hidden\"></span>"]}
  after 2.95s: Copy [""]
{"w": 1440, "mode": "granted", "button": "Copied", "status": [{"text": "the commands for round 89 copied", "cls": "visually-hidden", "visible": false}], "clip_first_line": "U=http://77.216.230.5:8100\r", "status_before": ["<span role=\"status\" class=\"visually-hidden\"></span>"]}
  after 2.95s: Copy [""]
{"w": 1440, "mode": "nogrant", "button": "Copy", "status": [{"text": "Could not copy: select the text and copy it", "cls": "iWLseW_failed", "visible": true}], "clip_first_line": null, "status_before": ["<span role=\"status\" class=\"visually-hidden\"></span>"]}
  after 2.95s: Copy [""]
{"w": 1440, "mode": "denied", "button": "Copy", "status": [{"text": "Could not copy: select the text and copy it", "cls": "iWLseW_failed", "visible": true}], "clip_first_line": null, "status_before": ["<span role=\"status\" class=\"visually-hidden\"></span>"]}
  after 2.95s: Copy [""]
```

Before a click the region is `<span role="status" class="visually-hidden"></span>`. The clipboard held the full command (first line `U=http://77.216.230.5:8100`; the `\r` is Windows clipboard CRLF conversion, the served HTML has LF only). The "copied" message is screen-reader only; the button label changes to "Copied".

#### Table semantics and aria-current

- /leaderboard: 1 table, caption "Published round 89, from …", 10 `th`, all `scope`. /rounds: 1 table, caption = source line, 5 `th`, all `scope`. /try: 1 table, caption "Errors: the HTTP status and the error code in the JSON answer", 3 `th`, all `scope`. Home: caption "The 5 highest skills in published round 89.", 5 `th scope=col`. /rounds/89 uses a `dl`.
- `aria-current="page"` on Leaderboard, Rounds (also on /rounds/89), Try it, Verify; on / the wordmark link carries it (`SiteHeader.tsx:23`); Verify checked in the prerendered `verify.html` of the last (mock) build.
- Hotkeys on /leaderboard carry the full ss58 in `title` (9 of 9) and a per-row Copy.

### Design lens measurements

#### Horizontal overflow and CLS, every captured shot

CLS = sum of `layout-shift` entries (PerformanceObserver, buffered) 0.8 s after networkidle. Pages were loaded in one browser context per width and theme, home first: home is a cold-cache load, the rest are warm-cache loads (JS and fonts cached).

| Shot | HTTP | document scrollWidth | viewport | CLS (warm cache, 0.8 s after networkidle) |
|---|---|---|---|---|
| home-375-dark | 200 | 375 | 375 | 0.0000 |
| leaderboard-375-dark | 200 | 375 | 375 | 0.0092 |
| rounds-375-dark | 200 | 375 | 375 | 0.0811 |
| round-89-375-dark | 200 | 375 | 375 | 0.0015 |
| verify-375-dark | 200 | 375 | 375 | 0.0206 |
| try-375-dark | 200 | 375 | 375 | 0.0006 |
| 404-375-dark | 404 | 375 | 375 | 0.0000 |
| home-768-dark | 200 | 768 | 768 | 0.0032 |
| leaderboard-768-dark | 200 | 768 | 768 | 0.0511 |
| rounds-768-dark | 200 | 768 | 768 | 0.2352 |
| round-89-768-dark | 200 | 768 | 768 | 0.0053 |
| verify-768-dark | 200 | 768 | 768 | 0.0840 |
| try-768-dark | 200 | 768 | 768 | 0.0198 |
| 404-768-dark | 404 | 768 | 768 | 0.0000 |
| home-1440-dark | 200 | 1440 | 1440 | 0.1089 |
| leaderboard-1440-dark | 200 | 1440 | 1440 | 0.0306 |
| rounds-1440-dark | 200 | 1440 | 1440 | 0.0221 |
| round-89-1440-dark | 200 | 1440 | 1440 | 0.0094 |
| verify-1440-dark | 200 | 1440 | 1440 | 0.0384 |
| try-1440-dark | 200 | 1440 | 1440 | 0.0078 |
| 404-1440-dark | 404 | 1440 | 1440 | 0.0000 |
| home-375-light | 200 | 375 | 375 | 0.0000 |
| leaderboard-375-light | 200 | 375 | 375 | 0.0042 |
| rounds-375-light | 200 | 375 | 375 | 0.0811 |
| round-89-375-light | 200 | 375 | 375 | 0.0009 |
| verify-375-light | 200 | 375 | 375 | 0.0037 |
| try-375-light | 200 | 375 | 375 | 0.0074 |
| 404-375-light | 404 | 375 | 375 | 0.0000 |
| home-768-light | 200 | 768 | 768 | 0.0032 |
| leaderboard-768-light | 200 | 768 | 768 | 0.0511 |
| rounds-768-light | 200 | 768 | 768 | 0.2348 |
| round-89-768-light | 200 | 768 | 768 | 0.0024 |
| verify-768-light | 200 | 768 | 768 | 0.0838 |
| try-768-light | 200 | 768 | 768 | 0.0198 |
| 404-768-light | 404 | 768 | 768 | 0.0000 |
| home-1440-light | 200 | 1440 | 1440 | 0.1086 |
| leaderboard-1440-light | 200 | 1440 | 1440 | 0.0306 |
| rounds-1440-light | 200 | 1440 | 1440 | 0.0221 |
| round-89-1440-light | 200 | 1440 | 1440 | 0.0102 |
| verify-1440-light | 200 | 1440 | 1440 | 0.0383 |
| try-1440-light | 200 | 1440 | 1440 | 0.0078 |
| 404-1440-light | 404 | 1440 | 1440 | 0.0001 |
| home-1440-dark-js-ref | 200 | 1440 | 1440 | 0.0000 |
| round-89-1440-dark-js-ref | 200 | 1440 | 1440 | 0.0102 |
| home-375-dark-match | 200 | 375 | 375 | 0.0000 |
| rounds-375-dark-match | 200 | 375 | 375 | 0.0753 |
| round-1-375-dark-match | 200 | 375 | 375 | 0.0104 |
| verify-375-dark-match | 200 | 375 | 375 | 0.0206 |
| home-1440-dark-match | 200 | 1440 | 1440 | 0.0147 |
| rounds-1440-dark-match | 200 | 1440 | 1440 | 0.0203 |
| round-1-1440-dark-match | 200 | 1440 | 1440 | 0.0663 |
| verify-1440-dark-match | 200 | 1440 | 1440 | 0.0384 |
| home-375-dark-mismatch | 200 | 375 | 375 | 0.0000 |
| rounds-375-dark-mismatch | 200 | 375 | 375 | 0.0000 |
| round-1-375-dark-mismatch | 200 | 375 | 375 | 0.0104 |
| home-1440-dark-mismatch | 200 | 1440 | 1440 | 0.0147 |
| rounds-1440-dark-mismatch | 200 | 1440 | 1440 | 0.0203 |
| round-1-1440-dark-mismatch | 200 | 1440 | 1440 | 0.0663 |
| home-375-dark-notchecked | 200 | 375 | 375 | 0.0000 |
| rounds-375-dark-notchecked | 200 | 375 | 375 | 0.0278 |
| round-1-375-dark-notchecked | 200 | 375 | 375 | 0.0104 |
| home-1440-dark-notchecked | 200 | 1440 | 1440 | 0.0147 |
| rounds-1440-dark-notchecked | 200 | 1440 | 1440 | 0.0203 |
| round-1-1440-dark-notchecked | 200 | 1440 | 1440 | 0.0663 |
| home-375-dark-vpsdown | 200 | 406 | 375 | 0.0000 |
| leaderboard-375-dark-vpsdown | 200 | 375 | 375 | 0.0000 |
| rounds-375-dark-vpsdown | 200 | 375 | 375 | 0.0000 |
| round-1-375-dark-vpsdown | 200 | 375 | 375 | 0.0000 |
| verify-375-dark-vpsdown | 200 | 375 | 375 | 0.0000 |
| home-1440-dark-vpsdown | 200 | 1440 | 1440 | 0.0000 |
| leaderboard-1440-dark-vpsdown | 200 | 1440 | 1440 | 0.0000 |
| rounds-1440-dark-vpsdown | 200 | 1440 | 1440 | 0.0000 |
| round-1-1440-dark-vpsdown | 200 | 1440 | 1440 | 0.0000 |
| verify-1440-dark-vpsdown | 200 | 1440 | 1440 | 0.0000 |
| home-375-dark-gatewaydown | 200 | 375 | 375 | 0.0000 |
| try-375-dark-gatewaydown | 200 | 375 | 375 | 0.0000 |
| home-1440-dark-gatewaydown | 200 | 1440 | 1440 | 0.0177 |
| try-1440-dark-gatewaydown | 200 | 1440 | 1440 | 0.0000 |

Shift sources (layout-shift `sources`, warm cache): /rounds 768 0.2336 = the source line `#text ; self-check results from the check files under` re-wrapping, pushing `THEAD`/`TBODY` down 24 px; /leaderboard 768 0.0511 = every `TR` growing from 42.6 to 54.6 px (the hotkey Copy buttons un-hide after hydration); / 1440 (mock build) 0.0205 = the figure source spans (`SPAN.src Miners and skill …`) re-wrapping when AsOf appends the age. Cold-cache loads of /rounds at 768 measured 0 three times out of three (`cls.py`).

#### Scroll containers that overflow (scrollWidth vs clientWidth, px)

| Width | Page | Element | scrollWidth | clientWidth |
|---|---|---|---|---|
| 375 | home | table wrapper | 621 | 343 |
| 375 | home, round-89, verify | command `pre` | 1341 | 228 |
| 375 | leaderboard | table wrapper | 1573 | 343 |
| 375 | rounds | table wrapper | 569 | 343 |
| 375 | try | curl `pre` / example `pre` / error table | 563 / 571 / 1030 | 228 / 228 / 343 |
| 768 | home, round-89, verify | command `pre` | 1341 | 605 |
| 768 | leaderboard | table wrapper | 1573 | 720 |
| 768 | try | error table | 1030 | 720 |
| 1440 | home, round-89, verify | command `pre` | 1341 | 1037 |
| 1440 | leaderboard | table wrapper | 1573 | 1152 |

Document scrollWidth equals the viewport on every page and width in the live matrix; the one page overflow is `home-375-dark-vpsdown` (406 vs 375).

#### Type voices (computed, home 1440)

- h1 tagline: Instrument Serif 400, 64 px / 67.2 px. Figures: Instrument Serif 400, 32 px, `tabular-nums`.
- h2 (How a round works…): Inter 500, 32 px. h3: Inter 500, 22 px. Lead: Inter 400, 22 px / 33 px.
- Table figures: JetBrains Mono, `tabular-nums`, right-aligned. Stamp word: JetBrains Mono 500, 32 px.
- Inner pages set h1 in Inter 500 (spec §4: serif display on the landing page only).

### Spec lens (§3 criteria 1–4, 6–8; §4; §5)

| Item | Result | Evidence |
|---|---|---|
| Hero carries the round, the newest checked stamp and "as of" (§3.1) | Met at 1440 (all in the first 900 px). At 375 the stamp is in the first 812 px, the "fetched … UTC" line sits at about y=930. | `home-1440-dark.png`, `home-375-dark.png` |
| Command byte-identical (§3.2) | Not re-run here (vitest golden, Task 1/3). The served HTML holds LF-only text; the clipboard received the whole block. | copy result above |
| Example labelled (§3.3) | Labelled: "Example of the result format, not a recorded call". No recorded response on the page (finding 8). | `try-1440-dark.png` |
| Every live block has a source and an age (§3.4) | Met on every live block read (home 5 source lines + hero, leaderboard, rounds, round, verify, try). Down states name the URL and the reason. Stale turns `--pending` with "stale: N min ago". | text dumps, `*-stale.png`, `*-vpsdown.png` |
| Tables have captions and `scope` headers (§3.6) | Met on all four tables. | table semantics above |
| `aria-current` marks the page (§5) | Met. | above |
| Keyboard, focus, reduced motion (§3.6) | Met (no trap, 2 px outline on every stop, stamp animation off under reduce). | above |
| Colour never the only signal (§3.6) | Words always printed. But the inline tags carry the wrong colour (finding 1). | `rounds-1440-dark-mismatch.png` |
| Works without JS (§3.7) | Met on / and /rounds/89. | `*-nojs.png`, diff above |
| Responsive, tables scroll inside their container (§3.8) | The page never scrolls in the live matrix. The containers do scroll, but captions and commands are clipped (findings 2–4); VPS-down home overflows at 375 (finding 6). | scrollWidth tables |
| OG image (§5) | Static card without a stamp, as D11 records. Not a finding. | `/opengraph-image` (1200×630, HTTP 200) |
| JS on / under 90 KB (§3.5) | 138.1 KB; D8 gate 145 KB passes, spec 90 KB fails (open question 1). | budget output |

### Reference sites (spec §3), visited 2026-12-11 19:14–19:17 UTC

Read-only GETs with Playwright, desktop Chrome user agent, `color_scheme="dark"` requested, no cookie banner touched. Screenshots in the scratchpad (`task8/ref/`), not in the repo. "Text length" is `document.body.innerText.length`. Third-party origins are request hosts outside the site's registrable domain during load + 4 s, without accepting cookies. Chutes and Gradients rendered a light theme despite the dark request. Gradients' 1440 full-page screenshot timed out (30 s); its 1440 viewport PNG and a separate text read worked.

| Criterion | Chutes (chutes.ai) | Targon (targon.com) | Macrocosmos (macrocosmos.ai) | Gradients (gradients.io) | Templar (tplr.ai) | bittensor.com | Ledgerline (local build, 2713adc) |
|---|---|---|---|---|---|---|---|
| 1. Proof on the first screen | Hero "Build on open intelligence", "Get API key"; no live figures | "Live GPU VMs" panel: 4 GPU types, $/h, AVAILABLE / OUT OF STOCK; no time or source shown | 1440: first screen rendered black after 4 s in headless Chromium; 375: "LIQUID INTELLIGENCE" hero; no live figures; link "Follow live training runs on the IOTA dashboard" further down | "INTELLIGENCE, SIMPLIFIED.", "Train with Us"; no live figures | Headline and graphic; 103 characters of text at 1440 | Nav and a network graphic; 369 characters of text | Round 89, MATCH stamp, check counts and "fetched 2026-12-11 18:54 UTC, less than a minute ago" in the first 1440×900 |
| 2. One command / copyable code | `https://llm.chutes.ai/v1` with Copy, "Copy agent instructions" (2 copy controls); "How to verify" only as a footer link | `brew install manifold-inc/tap/targon` with a copy icon (2 copy controls) | CLI sample (`lc auth login`, `lc run start train.py`, `lc run list`) and a code diff; no copy control found | Two `curl` samples against its API; no copy control found | None | None | Recompute script on / and /verify (and each round page) with Copy |
| 3. Real product sample | API base URL | Live price table | CLI and code | `curl` requests (no response shown on the page) | None | None | Real `curl` request; response shown only as a labelled example |
| 4. Honest states (source and age on live data) | No live data on the landing page | "Live" labels with no time or source | None seen | None seen | None seen | None seen | Source and age on every live block; stale, VPS-down and gateway-down states captured |
| 5. Performance | Not measured (Task 9). Third-party origins: 8 (incl. analytics.google.com, googletagmanager, doubleclick, redditstatic, zoho) | Not measured. 10 (incl. amplitude, doubleclick, googletagmanager, cloudflareinsights) | Not measured. 1 (posthog) | Not measured. 7 (incl. fonts.googleapis.com, cdn.jsdelivr.net, unicorn.studio, cloudflareinsights) | Not measured. 1 (posthog) | Not measured. 0 | Not measured. 0: all 24 requests same origin |
| 6. Accessibility (skip link; tables) | Skip link yes; no table | Skip link yes; no `table` (price panel is not a table) | No skip link; no table | No skip link; no table | No skip link; no table | No skip link; no table | Skip link, 2 px focus ring on every stop, captioned tables with `scope` |
| 7. Without JavaScript (text length off / on at 1440) | 3592 / 3600 | 3212 / 3854 | 3418 / 1908 | 5430 / 5381 (on: 375 read) | 98 / 103 | 369 / 369 | Same content minus Copy and relative ages |
| 8. Responsive at 375 | scrollWidth 375 | scrollWidth 375 | scrollWidth 375 | scrollWidth 375; hero headline clipped at both edges ("NTELLIGENCE") | scrollWidth 375 | scrollWidth 375 | scrollWidth 375 on every live page; 406 on VPS-down home |

### FINDINGS

Severity: **Blocking** = a judge notices in 10 seconds. Every value below was measured or read in this pass.

1. **Design / spec — Blocking.** /rounds (every state, every width) and the stamp legend on /verify: the inline stamp tags print MATCH and MISMATCH in the pending amber. Computed colour of the /rounds "MATCH" tag (`class="Iwxmpa_inline Iwxmpa_MATCH"`, light) is `rgb(138, 90, 0)` = `--pending` `#8a5a00`, not `--verified` `#1e7a4c`. In `rounds-1440-dark-mismatch.png` MISMATCH has the same amber as NOT CHECKED in `rounds-1440-dark-notchecked.png`; the live `rounds-1440-dark.png` shows 48 amber MATCH tags. Cause: `.inline { color: var(--pending) }` comes after `.MATCH` / `.MISMATCH` with equal specificity. Owner: `site/components/Stamp.module.css`.
   - **Re-shoot (3b3ae93):** fixed. Computed tag colours now follow the verdict: dark MATCH rgb(127, 214, 168) = --verified, MISMATCH rgb(255, 107, 107) = --mismatch, NOT CHECKED and NOT CONFIRMED rgb(232, 181, 91) = --pending; light rgb(30, 122, 76), rgb(180, 35, 24), rgb(138, 90, 0), rgb(138, 90, 0) (/verify legend and /rounds). Evidence `rounds-1440-dark.png` (green), `rounds-1440-dark-mismatch.png` (red).
2. **Design — Blocking.** /leaderboard at 1440 (also 768, 375): the table is cut at the container edge with a header cut mid-word, "Submitted wei"; Submitted weight, Valid docs and Reasons are off-screen. Wrapper scrollWidth 1573 vs clientWidth 1152 at 1440 (720 at 768, 343 at 375). No scroll cue in the PNG (headless hides scrollbars; macOS overlay scrollbars hide it too). Evidence `leaderboard-1440-dark.png`. Owner: `site/app/leaderboard/page.tsx`, `site/components/LedgerTable.module.css`.
   - **Re-shoot (3b3ae93):** fixed. At 1440 the whole table fits (no overflowing box; headers wrap onto up to three lines). At 768 and 375 it scrolls inside its box (1114/720, 1114/343) with a soft right edge; the cut-off cell is a data cell ("#2 (4 mer"), not a header word. Evidence `leaderboard-1440-dark.png`, `leaderboard-375-dark.png`.
3. **Design — Important.** The judge's command block is clipped on /, /verify and /rounds/89 at every width: the `for n in 40 41 … 89; do` line stops at "78" at 1440 with no cue; `pre` scrollWidth 1341 vs clientWidth 1037 (1440), 605 (768), 228 (375, about 25 characters per line). Copy still copies the whole text. Evidence `home-1440-dark.png`, `verify-375-dark.png`. Owner: `site/components/CommandBlock.module.css` (the text itself is pinned by the golden).
   - **Re-shoot (3b3ae93):** fixed. The line still scrolls inside the box at every width (the text is pinned by the golden): pre scrollWidth/clientWidth 1341/1116 at 1440, 1341/684 at 768, 1341/307 at 375. The box now has a soft right edge (radial-gradient layer present on every overflowing pre and table box) and the Copy button sits under the text, so the pre is 79 px wider at 375. Evidence `home-1440-dark.png`.
4. **Design / spec §3.4 — Important.** At 375 the table caption, which is the required source and age line, sits inside the scroll container and is clipped: /rounds "From http://77.216.230.5:8100/rounds/index.json" runs off the right edge, /leaderboard reads "Published round 89, from http://77.216.230.5:810". Evidence `rounds-375-dark.png`, `leaderboard-375-dark.png`. Owner: `site/components/LedgerTable.tsx` (+ `.module.css`).
   - **Re-shoot (3b3ae93):** fixed. The source line is a paragraph above the scroll box and wraps (`rounds-375-dark.png`, `leaderboard-375-dark.png`).
5. **Hardening / design — Important.** Layout shift after hydration on warm-cache loads: AsOf appends ", less than a minute ago" and re-wraps source lines; CopyButton un-hides and grows each leaderboard row from 42.6 to 54.6 px. Measured CLS: /rounds 768 0.2352, / 1440 0.1089, /verify 768 0.0840, /rounds 375 0.0811, /leaderboard 768 0.0511, /verify 1440 0.0384 (spec §3.5 target < 0.02). Cold-cache loads measured 0, so Lighthouse may not see it. Owner: `site/components/AsOf.tsx`, `site/components/CopyButton.tsx` (reserve the space).
   - **Re-shoot (3b3ae93):** fixed. Warm-cache CLS (second load of each route in a warmed context, live build): max 0.0050 (/rounds at 375); every other route and width 0.0000–0.0025. Full table under Re-shoot measurements.
6. **Design — Important.** VPS-down home at 375 scrolls the page sideways: document scrollWidth 406 vs 375. The mono URL `http://127.0.0.1:9/rounds/index.json` in the notice does not wrap; the real VPS URL is 6 characters longer. Evidence `home-375-dark-vpsdown.png`. Owner: `site/components/VpsDown.tsx` / `site/components/Notice.module.css`.
   - **Re-shoot (3b3ae93):** fixed. VPS-down home at 375: document scrollWidth 375 (`home-375-dark-vpsdown.png`).
7. **Design — Important.** Copy failed at 375: the message "Could not copy: select the text and copy it" takes the action column and squeezes the `pre` to zero width, so the text it tells you to select disappears. At 1440 it narrows the `pre` (a layout shift). Evidence `verify-375-dark-copyfailed.png`, `verify-1440-dark-copyfailed.png`. Owner: `site/components/CommandBlock.module.css`, `site/components/CopyButton.tsx`.
   - **Re-shoot (3b3ae93):** fixed. The message sits beside the Copy button under the text and the pre keeps its width (`verify-375-dark-copyfailed.png`).
8. **Spec §3.3 — Important.** /try shows a real `curl` request but no recorded response; the JSON is "Example of the result format, not a recorded call". Honest, but criterion 3 asks for a real request and response, and the gateway is now public (open, 196 calls left at 18:55 UTC). Owner: `site/app/try/page.tsx` (content).
   - **Re-shoot (3b3ae93):** fixed. /try now shows "A recorded call, the gateway's answer as it was sent" from site/content/recorded-call.json. Numbers checked; see new finding R3 for the label claims.
9. **Copy — Minor.** The self-check time is printed raw, "checked 2026-12-11T18:46:49Z" (home hero, /rounds/89 summary and "Checked at"), while every other time reads "2026-12-11 18:54 UTC". Owner: `site/lib/verdict.ts` / `site/app/rounds/[i]/page.tsx`.
   - **Re-shoot (3b3ae93):** fixed. "checked 2026-12-11 19:19 UTC" (home hero, round page, "Checked at").
10. **Copy — Minor.** /verify: "the published rounds in the 50 before it", but recompute reads (i − 50, i] (`ledgerline/selfcheck.py:44`, `:253-256`), i.e. 49 before it; round 89's loop starts at 40. Owner: `site/app/verify/page.tsx`.
   - **Re-shoot (3b3ae93):** fixed. "back to round i − 49 … For round 90 that is rounds 41 to 90 (those in the index), then 91 once it is published." matches (i − 50, i] and the loop `for n in 41 … 90`.
11. **Copy — Minor.** /verify lead: "recomputed from the published logs with one command"; the block is 8 lines and needs a checkout of a repository the same page says is not public yet. Owner: `site/app/verify/page.tsx`.
   - **Re-shoot (3b3ae93):** fixed. Lead: "…can be recomputed from the published logs. The validator runs the same commands … They need a checkout of the Ledgerline repository, which is not public yet."
12. **Copy — Minor.** /leaderboard: "Weights in round 89: not_due (not due; the weight column shows the vector last set)." prints the raw enum beside its words. Owner: `site/app/leaderboard/page.tsx` / `site/lib/words.ts`.
   - **Re-shoot (3b3ae93):** fixed. Live round 90 reads "Weights in round 90: submitted on chain." (weights_status `set`); `not_due` was not live, so its new wording was not seen in a shot.
13. **Copy — Minor.** NOT CHECKED hero repeats itself: "It has no self-check result yet (not checked yet: the validator's self-check has no result for this round)". The round page sentence starts lowercase, "not checked yet: …"; the copy status reads "the commands for round 89 copied". Evidence `home-375-dark-notchecked.png`, `round-1-1440-dark-notchecked.png`. Owner: `site/lib/verdict.ts`, `site/app/page.tsx`, `site/components/CopyButton.tsx`.
   - **Re-shoot (3b3ae93):** fixed. Hero: "The validator's self-check has no result for this round yet. The commands below check any round."; round page starts with a capital; copy status "Copied the commands for round 90".
14. **Copy — Minor.** NOT CHECKED (mock `none`, check file 404): "Self-check from http://127.0.0.1:8199/rounds/round-000001.check.json, fetched 2026-12-11 19:09 UTC" (round page and hero) reads as if a file was fetched. Owner: `site/app/rounds/[i]/page.tsx`, `site/app/page.tsx`.
   - **Re-shoot (3b3ae93):** fixed. "No self-check file at http://127.0.0.1:8199/rounds/round-000001.check.json, fetched …" (home and round page, mock `none`).
15. **Copy — Minor.** Gateway unreachable: home says "…/health did not answer: /health not found (404)", /try "The gateway did not answer"; it answered with a 404. Owner: `site/app/page.tsx`, `site/app/try/page.tsx`.
   - **Re-shoot (3b3ae93):** fixed. Home figure source "…/health could not be read (/health not found (404))."; /try "The gateway's health check failed". See R6 for the figure word.
16. **Copy — Minor.** /rounds/1: "Round 0 is not in the published index." Round 0 cannot exist. Owner: `site/components/HashChain.tsx`.
   - **Re-shoot (3b3ae93):** fixed. "Round 1 is the first round: there is no earlier log."
17. **Copy — Minor.** /verify with the VPS down: "Run it on Linux or macOS …" refers to a command that is not shown. Evidence `verify-1440-dark-vpsdown.png`. Owner: `site/app/verify/page.tsx`.
   - **Re-shoot (3b3ae93):** fixed. VPS down: "Once the files are reachable this page shows the commands for the newest round. They run on Linux or macOS …"
18. **Copy — Minor.** Home lead: "Miners turn photos of invoices and receipts into JSON", while "How a round works" says the validator generates the documents and every miner gets "the same 8 images". Photos reach miners only through the gateway. Owner: `site/app/page.tsx`.
   - **Re-shoot (3b3ae93):** fixed. Lead: "Miners read invoices and receipts and return their fields as JSON."
19. **Design — Minor.** Home top-5 table: the "UID" header is left-aligned over right-aligned figures (computed `th` left, `td` right); the headers mix Inter (UID, Hotkey, Cluster) and JetBrains Mono (Skill, Weight (u16)). Evidence `home-1440-dark.png`. Owner: `site/app/page.tsx` / `site/components/LedgerTable.module.css`.
   - **Re-shoot (3b3ae93):** fixed. Home top-5: UID header right-aligned over its figures; all headers in Inter (`home-1440-dark.png`).
20. **Design — Minor.** Instrument Serif's "1" reads as a lowercase "l" in the figures ("1", "1 MATCH"). It shows only for low counts. Evidence `home-1440-dark-match.png`. Owner: `site/components/Figures.module.css`.
   - **Re-shoot (3b3ae93):** not fixed (left by ruling).
21. **Design — Minor.** Home at 375: the five figures fill 2 + 2 + 1 cells, leaving Gateway alone beside an empty cell; the hero's "fetched" line falls below the first 812 px. Evidence `home-375-dark.png`. Owner: `site/components/Figures.module.css`, `site/app/home.module.css`.
   - **Re-shoot (3b3ae93):** not fixed (left by ruling). Still 2 + 2 + 1 at 375 (`home-375-dark.png`).
22. **Hardening (a11y) — Minor.** Every table wrapper is `role="region" aria-label="Scrollable table"` (the same name for every table) and a tab stop even when it does not overflow (/try at 1440). Each `pre` is a tab stop with no accessible name. Owner: `site/components/LedgerTable.tsx`, `site/components/CommandBlock.tsx`.
   - **Re-shoot (3b3ae93):** partly fixed. Regions are now named (table box `aria-labelledby` its source line; pre `aria-label` "Text of the commands for round 90", "Text of the curl command", "Text of the recorded call", "Text of the example"). Still tab stops when they do not overflow: home table box at 768 and 1440, leaderboard box at 1440, /try curl pre at 768 and 1440.
23. **Design — Minor.** Inline code on /verify wraps inside a flag: "--network test --" / "netuid 697" at 1440. Evidence `verify-1440-dark.png`. Owner: `site/app/verify/verify.module.css`.
   - **Re-shoot (3b3ae93):** not fixed. /verify at 1440 still breaks inside a flag: "--chain --" / "network test --netuid 697" (`verify-1440-dark.png`).
24. **Copy — Minor.** The home leaderboard source line uses a semicolon, "From …/leaderboard.json; fetched", where every other source line uses a comma. Owner: `site/app/page.tsx`.
   - **Re-shoot (3b3ae93):** fixed. "From http://77.216.230.5:8100/leaderboard.json, fetched …".
25. **Design — Minor.** The copy failure message clears after 2.5 s, taking the "select the text" instruction with it. Owner: `site/components/CopyButton.tsx`.
   - **Re-shoot (3b3ae93):** fixed. After 2.95 s the failure message is still shown (it stays until the next click).
26. **Design — Minor.** /rounds/89 at 1440: the rotated stamp's corner sits about 8 px left of the content column (stamp at x≈136, column at 144). Evidence `round-89-1440-dark.png`. Owner: `site/app/rounds/[i]/round.module.css`.
   - **Re-shoot (3b3ae93):** not fixed (left by ruling).
27. **Design — Minor.** The stale state is signalled only by amber small type in the source lines; the hero stamp and the figures carry no stale mark. This meets spec §6. Evidence `home-1440-dark-stale.png`. Owner: `site/app/page.tsx`.
   - **Re-shoot (3b3ae93):** not fixed (left by ruling).

Counts: Blocking 2, Important 6, Minor 19.

### Servers

Every `next start` and `mock-vps.mjs` process started for this pass was stopped. At the end, `netstat` showed no listener on 3100 or 8199.

## Image encoding

The PNGs were re-encoded as 8-bit palette PNGs (Pillow, median cut, 256 colours, no dither) before commit, 29,135 KB to 11,562 KB, to keep the repository small. Measurements above were taken on the original captures.
