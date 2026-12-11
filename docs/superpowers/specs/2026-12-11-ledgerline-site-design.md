# Ledgerline public site and brand: design

Status: approved in chat on 2026-12-11: the "audit ledger" direction, the page list, and the scope "full site + matching VPS pages". The user added one requirement: the design must be better than the official Bittensor subnets' sites.

Parent spec: `docs/superpowers/specs/2026-12-09-ledgerline-design.md` (section 10, "Gateway & product surface"). This document adds the brand and a public site. It does not change the network, the scoring or the gateway's behaviour.

## 1. Goal and audience

A judge opens one `https://` link. Within 30 seconds they understand three things:
1. **What it is.** Ledgerline is a Bittensor subnet where miners turn financial documents (invoices, receipts, Vietnamese e-invoices) into JSON, and validators score that work.
2. **That it is live.** Testnet netuid 697: the latest round, the miners and the scores are real.
3. **That they can check it.** Every score can be recomputed from published logs with one command, and the validator's own self-check stamps each round MATCH or MISMATCH.

Audiences, in order:
1. Hackathon judges (Track 1, Bitstarter incubation).
2. Bittensor builders, who may mine or validate.
3. Teams who would call the extraction API.

Success means three things:
- the brand reads as one product across every surface;
- every number on screen comes from live data or is labelled as an example;
- the measurable bar in section 3 is met.

## 2. Scope

**In scope**
- A Next.js site deployed to Vercel (project `ledgerline`, URL `https://ledgerline.vercel.app` if the name is free, otherwise the URL Vercel assigns). Its source is in `site/` in this repo.
- A brand kit: wordmark, mark, favicon set, Open Graph image, colour and type tokens, and the stamp and ledger-rule components.
- The same brand applied to the three Python-rendered pages on the VPS:
  - the public leaderboard `index.html`, written by the validator and served on port 8100;
  - the gateway upload page and its error pages (port 8101);
  - the self-check round pages (`rounds/round-NNNNNN.html` on 8100).

**Out of scope**
- Analytics, tracking pixels, cookies and third-party scripts. The upload page promises privacy, and the site keeps the same posture.
- Proxying uploads or API calls through Vercel. The per-IP limits and the no-storage promise live in the gateway, and a proxy would hide client addresses.
- HTTPS or a domain for the VPS itself.
- Accounts, payments or API-key self-service.
- New data on the VPS. The site reads only what is already published.
- Any change to scoring, rounds or the gateway's request handling.

## 3. The bar: better than the official subnets' sites

We read the live sites of Chutes (SN64), Targon (SN4), Macrocosmos (SN1/SN9/SN13), Gradients (SN56) and Templar (SN3), and bittensor.com, on 2026-12-11. Their strengths:
- product-first heroes with one clear verb ("Deploy a GPU", "Explore models", "Train with us");
- a copyable code sample on the landing page (Chutes, Gradients, Macrocosmos);
- live inventory or pricing on the page (Targon's GPU table);
- confident dark themes.

What none of them puts on the landing page:
- proof that the incentive mechanism is honest;
- a way for a visitor to check a score;
- an honest state when their own data is stale.

Ledgerline wins on what is unique to it, and matches them on the basics. Each criterion below is checked before deploy:

1. **Proof on the first screen.** The hero carries the latest round number, the self-check stamp for the newest checked round, and an "as of" time. All of them are live.
2. **One command to verify.** The judge's exact recompute command is on the landing page and on `/verify`, copyable in one click. It is byte-identical to what `ledgerline.selfcheck.display_command` produces.
3. **Real product sample.** A real request and response for `/v1/extract` (`curl`), plus a field-level JSON preview labelled as an example of the format.
4. **Honest states everywhere.** Every live block shows its source and its age. When the VPS is unreachable, the page says so and shows the last good data with its time, never a blank or a made-up number.
5. **Performance.** On the production URL, on mobile emulation:
   - Lighthouse Performance ≥ 95, Accessibility 100, Best Practices 100, SEO 100;
   - LCP < 1.5 s on desktop, CLS < 0.02;
   - shipped JS on `/` under 90 KB gzipped.
6. **Accessibility.**
   - WCAG 2.2 AA contrast for all text: 4.5:1 for body, 3:1 for large text and UI.
   - Full keyboard use with visible focus.
   - `prefers-reduced-motion` honoured, and no information carried by colour alone (stamps carry words).
   - Semantic tables with headers and captions.
7. **Works without JavaScript.** Every page renders on the server. JS only adds copy buttons and small enhancements.
8. **Responsive.** Reviewed by screenshot at 375, 768 and 1440 px. Wide tables scroll inside their own container, never the page.

## 4. Brand system: "audit ledger"

**Metaphor.** An auditor's ledger: every number has a receipt, and every round gets a stamp. Ruled lines, ink and paper, tabular figures and one verified-green.

**Name and mark**
- The name is written "Ledgerline": one word, capital L.
- The mark is three horizontal rules of a ledger page. The middle rule is shorter and verified-green. It is an SVG, legible at 16 px (favicon) and as a 512 px app icon.
- The wordmark sets "Ledgerline" in the UI sans at weight 500, beside the mark.

**Colour tokens** (dark is the primary theme; a light "paper" theme is provided for `prefers-color-scheme: light`):

| Token | Dark | Light | Use |
|---|---|---|---|
| `--ink` | `#0E100F` | `#F6F3EC` | page background |
| `--ink-raised` | `#151816` | `#FFFFFF` | raised surfaces |
| `--paper` | `#ECE8DF` | `#151816` | primary text |
| `--paper-2` | `rgba(236,232,223,.68)` | `rgba(21,24,22,.70)` | secondary text |
| `--paper-3` | `rgba(236,232,223,.50)` | `rgba(21,24,22,.55)` | captions and labels; large text only if it fails 4.5:1 |
| `--rule` | `rgba(236,232,223,.09)` | `rgba(21,24,22,.10)` | ledger hairlines |
| `--verified` | `#7FD6A8` | `#1E7A4C` | MATCH, the live dot, the one accent |
| `--mismatch` | `#FF6B6B` | `#B42318` | MISMATCH stamp |
| `--pending` | `#E8B55B` | `#8A5A00` | not checked yet, stale data |

Contrast is checked with a script before deploy. A token that fails its use is changed, not excused.

**Type**
- Display: Instrument Serif, regular. Headlines and big numbers on the landing page only.
- UI: Inter, weights 400 and 500.
- Data: JetBrains Mono, weights 400 and 500, with `font-variant-numeric: tabular-nums` for every number, hotkey and hash.
- On Vercel the fonts are self-hosted through `next/font`, so no request goes to Google at runtime.
- The VPS pages use system stacks (`ui-serif`, `system-ui`, `ui-monospace`). Their CSP allows no font loads, and this keeps them dependency-free.
- Scale: 13 / 15 / 17 / 22 / 32 / 48 / 64 px, with line height 1.6 for body and 1.05 for display.

**Components**
- **Stamp.** A bordered, slightly rotated (−6°) mono badge: `ROUND n`, a verdict word, and a short sha. Its states:

  | State | Colour | Word |
  |---|---|---|
  | MATCH | verified | `MATCH` |
  | MISMATCH | mismatch | `MISMATCH` |
  | No verdict yet | pending | `NOT CHECKED` |

  It never shows MATCH unless the published `check.json` for that round says MATCH for the current log bytes. That is the self-check's own rule, read, not recomputed.
- **Ledger table.** Rows separated by hairline rules, mono figures, right-aligned numbers, and a sticky header inside its scroll container.
- **Live strip.** Four or five labelled figures between two rules, with a source line ("from leaderboard.json, round N, fetched HH:MM UTC").
- **Command block.** A mono block with a copy button, and the "copied" state announced through `aria-live`.
- **Hash chain.** On a round page, the sha256 of round i and the link to round i−1, shown as a short vertical rule with the two hashes.

**Motion.** Only:
- a 150 ms fade/raise on hover and focus;
- a one-time stamp "press" (scale 1.04 → 1, 200 ms) when a stamp first enters the viewport.

Both are disabled under `prefers-reduced-motion`. No scroll-jacking, parallax or autoplay.

**Voice.** Plain, exact and unhyped:
- sentence case;
- numbers with their units and sources;
- no "revolutionary", "seamless" or "unlock";
- every claim one a judge can check.

## 5. Pages (Vercel)

Every number is live, unless it is marked "example" or comes from a fixed fact of the deployment (netuid 697, testnet). "VPS" means the configured base URL (default `http://77.216.230.5:8100`), and "gateway" means `http://77.216.230.5:8101`.

| Route | Content | Data |
|---|---|---|
| `/` | Described below the table. | `leaderboard.json`, `rounds/index.json`, the newest `round-NNNNNN.check.json` that exists, gateway `/health` |
| `/leaderboard` | Full table: uid, hotkey (shortened, full value on hover and copy), coldkey cluster, cluster size and winner pool, skill, EMA, rounds, median latency, submitted weight, valid docs, reasons. `weights_status` is explained in words. | `leaderboard.json` |
| `/rounds` | The newest 48 rounds: number, end block, sha256 (short), stamp state, and a link to the detail page and to the raw log on the VPS. | `rounds/index.json`, the per-round `check.json` files (missing means "not checked") |
| `/rounds/[i]` | Stamp, hash chain (sha of i and of i−1), end block, check counts (ok, fail, skip with names), duration, attempts, the judge's download recipe and command, and links to the raw `.json.gz` and the VPS round page. | `rounds/index.json`, `round-NNNNNN.check.json` |
| `/verify` | What recompute does, step by step (download → recompute → compare); what MATCH, MISMATCH and "not checked" mean; why scores are published two tempos late (commit-reveal); the copyable recipe for the newest round. | `rounds/index.json` |
| `/try` | The API: `POST /v1/extract`, the fields, the caps (10 MiB, the image limits, one-page PDF), the anonymous and keyed quotas, the error codes, a `curl` example, and the privacy notice word for word. A link to the gateway upload page. Gateway status comes from `/health`; when it is not reachable, the page says "the public endpoint is not open yet" and does not link a dead page. | gateway `/health` |
| `/opengraph-image` | A 1200×630 card: wordmark, tagline, and the newest round's stamp. | same as the hero |

The landing page `/` has these parts, in order:
1. **Hero:** the tagline "Every extraction has a receipt.", one line on what it is, two CTAs ("Try an extraction" → `/try`, "Verify a round" → `/verify`), and the newest stamp.
2. **Live strip:** latest published round, miners scored, top skill, self-checked rounds and their verdicts, and gateway status.
3. **How it works,** in 3 steps.
4. **Why it can't be gamed:** commit-reveal publishing, coldkey/answer clustering, generated documents with ground truth, and photo anchors as a later item, named only once live.
5. **Top 5 of the leaderboard.**
6. **Command block.**
7. **Footer:** GitHub (shown only when the repo is public; a config flag), the hackathon credit, and the data sources.

Navigation: Leaderboard, Rounds, Verify, Try it, plus GitHub when public. The current page is marked with `aria-current`.

## 6. Data layer and honest states

- **Server-side fetch only.** Every fetch runs in server components or route handlers with `next: { revalidate: 60 }` and a 5 s timeout (AbortController). The browser never calls the VPS. That avoids mixed content and keeps the client small.
- **Validated input.** Every JSON response is checked by a small hand-written parser in `site/lib/data.ts`. It checks types, ranges, finite numbers, ss58 and hex shapes, and string lengths, and returns `{ ok: true, data, fetchedAt } | { ok: false, reason }`. Unknown fields are ignored, and malformed rows are dropped and counted.
- **Rendered as text.** React escapes all text. No `dangerouslySetInnerHTML` anywhere.
- **Last good data.** ISR keeps serving the last successful render when a revalidation fails. When there is no cached render yet, the page renders an explicit "VPS not reachable" state with the URL it tried.
- **"As of" lines.** Every live block shows "as of round N, fetched HH:MM UTC". When `fetchedAt` is older than 10 minutes, the line turns `--pending` and says "stale".
- **Missing check.json.** It is normal until the self-check runs on the VPS. Those rounds show NOT CHECKED, with a one-line explanation.
- **Gateway status.** It is "open", "not open yet" or "unreachable", decided by `/health` with a 3 s timeout. Its budget is shown only from `budget_left_today`.

## 7. VPS pages: the same brand, within their constraints

- **One brand module.** A new Python module, `ledgerline/brand.py`, holds:
  - the CSS as a string (tokens, the ledger table, the stamp, typography with system font stacks);
  - the mark as an inline SVG string;
  - a `page(title, body_html)` helper.
- **Same constraints as today.**
  - The CSP stays exactly as it is: `default-src 'none'; style-src 'unsafe-inline'; …` on the gateway. Inline `<style>` and inline SVG need nothing more.
  - No scripts, fonts or images from anywhere.
- **Pages that use it:**
  - `ledgerline/gateway/pages.py`: the upload page, the result and error pages;
  - `ledgerline/selfcheck.py`: `round_page` and `index_page`;
  - `ledgerline/validator/logs.py`: the leaderboard `index.html`.
- **Content is unchanged.**
  - Every string that is interpolated today is still escaped by the same `esc`.
  - The privacy notice, the badge rule and the command text stay identical.
  - The existing tests for these pages keep passing unchanged, or are adapted only where they pinned markup that does not affect behaviour. Escaping and CSP tests are never weakened.
- **Cross-links.** The VPS pages link to the Vercel site ("ledgerline.vercel.app"), and the site links back to the raw files. The configured site URL is a constant in `brand.py`.
- **Deploy.** The gateway and self-check pages ship with Plan 4 Gate 3 if they are reviewed by then, otherwise with a later gated deploy. The leaderboard page is written by the validator, so it changes only after a validator restart. It ships with the next gated validator restart (Plan 5 Task 8), never with a restart of its own.

## 8. Tech

- **Framework.** Next.js 16 (App Router), React 19 and TypeScript, strict.
- **Styling.** Plain CSS with custom properties in `site/app/globals.css`, plus CSS Modules per component. No UI kit and no Tailwind: a small, exact token set is easier to keep identical to the Python module.
- **Fonts.** `next/font/google` for the three families. They are self-hosted at build time.
- **Social image.** `next/og` (`ImageResponse`) renders the OG image at the edge from the same data helpers.
- **Security headers** from `next.config.ts`:
  - CSP `default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`. Scripts stay `'unsafe-inline'` and are not nonce-based: a nonce forces every page to render dynamically and defeats the 60 s cache. The site injects no user content and loads no third-party script, so inline scripts can only be Next.js's own;
  - `Referrer-Policy: no-referrer`;
  - `X-Content-Type-Options: nosniff`;
  - `Permissions-Policy` denying camera, microphone and geolocation.
- **Config.** `LEDGERLINE_VPS_URL`, `LEDGERLINE_GATEWAY_URL` and `LEDGERLINE_REPO_PUBLIC` (`"0"`/`"1"`) are set as Vercel environment variables, with the defaults above.
- **Deploy.** `vercel deploy --prod` from `site/`, under the user's logged-in account. The project is not linked to the private GitHub repo. `site/.vercel/` is gitignored.
- **Tests.**
  - Vitest for `site/lib/data.ts`: the valid, malformed, missing-field, NaN and oversized cases.
  - pytest for `brand.py` and the restyled pages: escaping is kept, the CSP is unchanged, and no external URL appears in VPS pages except the site link.
- **Review.**
  - Screenshot review at 375, 768 and 1440 px in both themes.
  - Lighthouse (mobile) on the production URL, with scores recorded in `docs/evidence/site/`.
  - A contrast script over the token table.
  - The premium-product-ui standard's three-lens review.

## 9. Risks and decisions

- **Vercel cannot reach the VPS** (a firewall or provider block on outbound HTTP to port 8100). Check this with the first deploy. If it is blocked, the site still deploys and shows its honest "VPS not reachable" state, and we decide on a fix together. Bypassing the block is not an option.
- **The name `ledgerline` is taken on Vercel.** Accept the assigned URL, and record it in `brand.py` and the README.
- **Public site, private repo.** The site shows only data that is already public on port 8100. The GitHub link is hidden until the user makes the repo public.
- **Stamp honesty.** The site never derives a verdict. It shows exactly the verdict in `check.json`, and only when it is present and well-formed.
- **Shared VPS load.** ISR at 60 s means at most about 1 request a minute per page path to the VPS, plus OG renders.
