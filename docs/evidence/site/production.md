# Production deploy evidence (Plan 6 Task 9)

Date: 2026-12-11 (checks re-run 2026-12-11T20:24:31Z; Lighthouse about 20:25 to 20:30Z).

- Site: https://ledgerline-subnet.vercel.app
- Deployment: https://ledgerline-subnet-9zemjohih-yuus-projects-b903e3db.vercel.app
- Vercel CLI: 66.6.0. Project: `ledgerline-subnet` (the plan's name `ledgerline` was replaced by ruling; `ledgerline.vercel.app` is taken). Not connected to a Git repository.
- Production env vars (not secrets): `LEDGERLINE_VPS_URL=http://77.216.230.5:8100`, `LEDGERLINE_REPO_PUBLIC=0`, `LEDGERLINE_GATEWAY_URL=http://77.216.230.5:8101` (gateway `/health` was ok).
- Deploy 1 failed ("No Output Directory named public": a project made by `vercel project create` has no framework preset). `site/vercel.json` `{"framework":"nextjs"}` was added and the redeploy succeeded and was aliased to the site URL.

## Headers (curl -sI https://ledgerline-subnet.vercel.app/)

```
HTTP/2 200
content-security-policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
permissions-policy: camera=(), microphone=(), geolocation=()
referrer-policy: no-referrer
x-content-type-options: nosniff
x-vercel-cache: HIT
```

No `x-powered-by`. (The controller's first read at deploy time, about 2026-12-11 20:25 UTC, showed `x-vercel-cache: PRERENDER`; the HIT above is from the re-run.)

`404 /rounds/999999`

## Live-data check (2026-12-11T20:24:31Z)

```
'in round 93': present
'Top skill 0.9780': present
the site shows live VPS data
```

## Lighthouse 13.8.0 (headless, sequential, same machine)

Mobile (default preset), three runs:

| Metric | Run 1 | Run 2 | Run 3 | Median | Gate |
|---|---|---|---|---|---|
| Performance | 99 | 99 | 99 | 99 | >= 95 |
| Accessibility | 100 | 100 | 100 | 100 | 100 |
| Best Practices | 100 | 100 | 100 | 100 | 100 |
| SEO | 100 | 100 | 100 | 100 | 100 |
| CLS | 0 | 0 | 0 | 0 | < 0.02 (0) |
| TBT (ms) | 118 | 97 | 95 | 97 | <= 150 |
| LCP (ms) | 1206 | 943 | 939 | 943 | (desktop gate) |
| FCP (ms) | 1206 | 943 | 939 | 943 | equals LCP: the LCP element is text (its breakdown has only TTFB and render delay, no resource load), so it paints with the first paint |
| Speed Index (ms) | 1945 | 1032 | 1585 | 1585 | |
| benchmarkIndex | 2520.5 | 2578.5 | 2541.5 | | |

Desktop preset (one run): Performance 100, Accessibility 100, Best Practices 100, SEO 100, LCP 279.6 ms (gate < 1.5 s), CLS 0.001, TBT 0, benchmarkIndex 2546.

All gates met. Performance audits scoring below 1, from the JSONs. Mobile, all runs: `render-blocking-insight` 0 (est. savings 140 ms), `network-dependency-tree-insight` 0, `legacy-javascript-insight` 0.5, `total-blocking-time` 0.97-0.98, `max-potential-fid` 0.84-0.85, `interactive` 0.98-0.99; also `unused-javascript` 0.5 in runs 1 and 3 and `first-contentful-paint` 0.99 in run 1. Desktop: `render-blocking-insight` 0.5, `network-dependency-tree-insight` 0, `legacy-javascript-insight` 0.5. Raw JSON: `lighthouse-mobile-{1,2,3}.json`, `lighthouse-desktop.json` (public page only, no secrets).

## JS budget on /

`node scripts/js-budget.mjs index 145`: external JS 138.3 KB gzip (budget 145 KB), inline 5.4 KB, OK.

## Screenshots (Playwright chromium, scale 1, full page, 8-bit palette PNG)

`screens/prod-{home,round-93,try}-{375,1440}-{dark,light}.png` (12 files; theme via prefers-color-scheme).

## Rollback

`vercel rollback <previous deployment URL> --yes`, or to take the site down `vercel remove ledgerline-subnet --yes`.

The three VPS pages (leaderboard, gateway, round pages) went live in the same brand on 2026-12-12: [vps-pages-deploy.md](vps-pages-deploy.md).
