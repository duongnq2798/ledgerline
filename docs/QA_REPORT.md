# QA report: the site, 1 January 2027

What was checked on the redesigned site, how, and what came out. The design is described in
[DESIGN_SYSTEM.md](DESIGN_SYSTEM.md), the reasons in [DESIGN_INTELLIGENCE.md](DESIGN_INTELLIGENCE.md).

Everything below ran on one Windows 10 PC against the production build (`next build`, `next start`) in
Microsoft Edge driven by Playwright. The site was not deployed for it. Live data came from the public round
files of the running validator.

## Gates

| Check | Result |
|---|---|
| `npx vitest run` | 463 of 463 tests pass, 33 files |
| `npx tsc --noEmit` | No errors |
| `npm run build` | Succeeds |
| `npm run contrast` | Every pair passes. It now also covers the colours the new parts use |
| `node scripts/js-budget.mjs index 155` | 154.3 KB of external JavaScript, compressed, for the home page. The budget is 155 KB |
| Python suite (`pytest`) | Passes |
| `ruff check` | No findings |
| New dependencies | None |

The project has no ESLint configuration. Unused code is caught by TypeScript, the tests and the reviews.

## In the browser

| What | Where | Result |
|---|---|---|
| Sideways scroll | Home page at 12 window sizes, 320x640 to 2560x1300; 13 routes at 390x844 | None |
| Console errors and failed requests | The same | None, apart from the 404 that an unknown address must give |
| The six steps of the story | 12 window sizes, down and back up | The sheet follows the text at each |
| Keyboard | Home page at 12 sizes: focus is visible and never under the header | Pass |
| Largest paint, home page | 1440x900, three loads | 316 to 428 ms |
| Largest paint, home page | 390x844, processor slowed 4 times, slow network, three loads | 2.5 to 3.1 s |
| Layout shift | On load | 0 |
| Layout shift | Full scroll of the home page, processor slowed 4 times, four runs | 0 to 0.024. "Good" is below 0.1 |
| Frame time while scrolling | The same four runs | Median 7 ms, 95th percentile 21 to 42 ms, longest 75 to 208 ms |
| Reduced motion | Home page, `/verify` | The finished page, nothing moves, no Replay button |
| JavaScript off | Home page, `/verify`, `/try`, `/be-the-miner` | All content is there; the two tool pages say that their buttons need JavaScript |
| Print, A4 | Home page 9 pages, a round's page, `/docs`, `/verify` | Complete, with its stamps |

The largest paint is from this PC to itself: it shows the cost of the page, not of the internet.

## The facts on the page

- Each number about round 1043 on the home page and on `/rounds/1043` was compared with the public log of
  that round, by a reviewer who had not written the page. All agree.
- Tests tie the numbers to the committed data, so a typed-in number cannot drift.
- There are no logos, quotes or customer claims, because there are none to show.

## Three review cycles

Each cycle had three reviewers who had not built the page: creative direction, use and accessibility, and
engineering. In the third, a further reader tried to refute every finding.

| Cycle | The most important findings | What was done |
|---|---|---|
| 1 | On a phone the story could stop on the wrong picture; the answers table lost its third miner on common laptops; keyboard focus went under the picture; the last section was a template | The step follows the position on the page; the table fits its box; focus scrolls clear; the page ends on the stamped sheet |
| 2 | A round's page opened on hashes; buttons of the chart moved when pressed; a chart's reading was lost after a tap; orange had too many jobs | The round page opens on the marked sheet and the scores; fixed rows and heights; readings stay; red pencil, orange stamp |
| 3 | The leaderboard named the newest round beside a share set in an earlier one; the verdict chip was wider than a phone when a new round was waiting for its check | Both fixed, with 21 smaller findings. No blocker was found |

After the third cycle the fixes were checked again in the browser. Two findings were left as they are:

- When a round's log cannot be read, the page says so in its head and leaves the score table out. It does not
  name the missing table.
- `components/RoundFlow.tsx`, `components/Receipt.tsx` and ten helper functions are used by no page. They were
  unused before this work too.

## Limits

- Tested in Edge only. Safari and Firefox were not run, and no physical phone was used: touch was emulated.
- No screen reader was run. Names, roles, focus order and live regions were read from the page's own tree.
- The run shown on `/verify` is the recorded one of round 135, so that the command beside it prints the same.
- With JavaScript off, the live desk on the home page still shows its chart buttons, without a note that they
  need it. What the desk says is all there.
- On `/leaderboard` at 390 px with the browser's text size at 150%, the title is 3 px wider than the screen.
- Uploading your own document on `/try` stays off until the gateway opens. The page says so and offers two
  things that work today.
