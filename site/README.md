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
npm run contrast    # WCAG contrast of every token pair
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

## Data and caching

Pages are static and regenerated at most once a minute (`revalidate = 60`); a round's page is
rendered on its first visit and then cached the same way. VPS reads go through `unstable_cache`
entries shared by every page (the newest 48 rounds' check files are one entry, read 4 at a
time), so the VPS sees about one request per file per minute however many people visit. A
failed refresh keeps the last good data, and every figure says when it was fetched; the
browser marks it "stale" after 10 minutes. With no good data ever, a page says the VPS is not
reachable and shows nothing in its place. The gateway's `/health` is the exception, because
it is a liveness claim: its latest read counts even when it failed, an answer older than 3
minutes is shown as "not answering", and only a fresh good answer links the upload page.
A round number that is not in `rounds/index.json`
is a 404 without any request for that round.

The stamp on a round is the validator's own self-check result (`round-NNNNNN.check.json`),
shown only when it is for the current bytes of the round's log: the site checks the log's
gzip sha256 against the check and its gunzipped sha256 against `rounds/index.json`. The site
never computes a verdict itself.

## The miner's one command

`public/miner.sh` is what `curl -fsSL https://ledgerlinesubnet.com/miner.sh | bash` runs: it hands
over to `ledgerline start` (`ledgerline/start/`). `next.config.ts` serves it as plain text, so a
browser shows it. `POST /api/reach {"port": 8091}` answers whether a miner is reachable at the
caller's own public IPv4 address, and connects nowhere else (`lib/reach.ts`). It trusts
`x-forwarded-for` because Vercel writes that header itself: check this before using another host.
The miner page quotes the command's own lines, and `test/start-page.test.ts` compares the two.

## Deploy

Vercel project `ledgerline-subnet`, root directory `site/`, the three variables above, Production
only. Roll back with `vercel rollback` (or `vercel remove ledgerline-subnet` to take it down).

## Fonts

Red Hat Display, Red Hat Text and Red Hat Mono (the 2026-12-17 redesign, `design/v2/c`):
self-hosted by `next/font` at build time. The Open Graph image uses the woff files in
`assets/fonts/` (SIL Open Font License 1.1, licence text beside them), from the @fontsource
packages.

Production: https://ledgerlinesubnet.com (deployed with `vercel deploy --prod` from
`site/`; evidence in `docs/evidence/site/production.md`).
