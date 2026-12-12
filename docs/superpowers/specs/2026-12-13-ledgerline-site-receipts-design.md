# Ledgerline site, receipts upgrade (Plan 8): design

Status: the direction was decided in chat on 2026-12-12/13. The user chose:
- keep the audit-ledger brand and carry it through every page;
- scope: home, leaderboard, verify, and the shared header, PageHead and footer;
- a one-line verify now, with in-browser recompute later;
- a static specimen generated from one published round;
- approach A, "the receipt is the hero".

On the section-by-section design they said "Tùy bạn quyết nha" (the controller decides).

Parent specs:
- `docs/superpowers/specs/2026-12-11-ledgerline-site-design.md` (the brand, the pages and the data sources). This document changes it only where it says so.
- `docs/superpowers/specs/2026-12-09-ledgerline-design.md` (the subnet).

Input: the Impeccable critique of 2026-12-12, `.impeccable/critique/2026-12-12T16-46-50Z__site-app-page-tsx.md`. It scored 25/40 and listed findings F1 to F28. This design names the findings it closes.

## 1. Goal

A hackathon judge has about 3 minutes. On `https://ledgerline-subnet.vercel.app` they must see, in this order:
1. **The product.** A real invoice from a live round, the fields a miner extracted from it, which fields were right, and the document's score.
2. **The proof.** The round's MATCH stamp, the self-check history, and a one-line command that recomputes the round on their machine.
3. **The mechanism working.** Copies are grouped into one cluster that splits one share, and the live `noisy` copier was caught by the LLR link, with the share change it caused.
4. **Why it matters.** Who needs auditable extraction, the first targets, and the path to revenue.

Success criteria:
- A re-run of `/impeccable critique` on the same target scores at least 32/40, with no P0 finding.
- Every number on screen comes from a published log, the live VPS files, or a fact-checked repo document (`README.md`, `docs/pitch.md`, `docs/evidence/**`). Planned items are labelled "(planned)".
- The JS budget is unchanged (`node scripts/js-budget.mjs`, 90 KB gzip per page). Contrast passes AA (`npm run contrast`).
- Mobile at 375 px: the primary CTA is visible in the first viewport, and the header fits on one row.

## 2. Scope

**In scope**
- `site/app/page.tsx` and `home.module.css`, which are rebuilt.
- `site/app/leaderboard/page.tsx`.
- `site/app/verify/page.tsx` and `verify.module.css`.
- The shared components: `SiteHeader`, `SiteFooter`, `PageHead`, `CommandBlock`, `AsOf`, `Figures`, `LedgerTable`, `Hotkey`, `Stamp`, `globals.css`. Restyling these also changes `/rounds`, `/rounds/[i]` and `/try`. Those pages get no other work in this plan.
- A new CLI subcommand, `ledgerline verify` (section 5).
- A new script, `scripts/site_specimen.py`, and its committed output (section 6).
- One VPS-side addition: `weights_round` in `leaderboard.json` (section 4.3).

**Out of scope**
- In-browser recompute (WASM). It will be a later plan.
- `/try` redesign (F6, F7), `/rounds` and `/rounds/[i]` content (F16, F21), raw-IP naming beyond the shared components (F23).
- Any change to scoring, rounds, logs, the gateway, or the formulas.
- New JS dependencies, analytics, and third-party scripts.

## 3. Brand system, extended (closes F12, F19, F20, F26, F27, F28)

The colour tokens and the three typefaces stay as they are. What changes is how far the ledger language reaches:
- **Section heads.** Every page and section opens with a mono eyebrow numbered like a ledger entry ("01 / RECEIPT"), an Instrument Serif title (regular weight, not italic, per the brand spec), and a ruled hairline. `PageHead` gets this treatment plus a live status chip (section 3.1).
- **Numbers.** Key figures use the serif (display) or the mono (tables). Inter is for body text only.
- **Rules.** Hairline ruling, not cards. The ruled-paper texture is used only where text sits on the rule pitch: line-height equals the rule pitch (F20). Otherwise it is used behind non-text areas only.
- **Command blocks.** A full 1 px hairline frame with a mono label tab, with no coloured left border (F26).
- **Text measure.** `p`, `dd` and `li` text in content columns has `max-width: 68ch` (F27).
- **Copy.** No em-dash runs. Commas, colons and full stops are used instead (F28).
- **Stamp.** It is reserved for real verdicts (MATCH, MISMATCH, NOT CHECKED, NOT CONFIRMED). It is always a link to the round it speaks about (F24).
- **Motion.** One signature motion only, on the home hero: the recompute check lines tick in, then the stamp presses. With `prefers-reduced-motion` the final state is shown at once. There is no other decorative motion (F25).
- **`AsOf`.** It no longer renders a leading space or indent when the age wraps (F19).

### 3.1 Live status chip

A compact chip reads "Live on testnet · netuid 697 · round N · MATCH". It uses the latest self-check row, with its age on hover and focus. When the data is stale or missing it reads "round N · not checked", in the same chip.

### 3.2 Provenance, one line (closes F9)

Live blocks show one line, "Live · fetched HH:MM UTC · 4 sources", with a `<details>` disclosure that lists each source and URL. The full age text appears inline only when a source is stale.

## 4. Pages

### 4.1 Home (approach A; closes F2, F4, F8, F11, F13, F14, F18, F22)

Sections, top to bottom:

1. **Hero, "the receipt".**
   - **Title:** "Every score has a receipt."
   - **Lede:** "Invoice and receipt extraction, scored against known answers that anyone can recompute." Two lines at most.
   - **Status chip:** section 3.1. Netuid and testnet move here, out of the lede.
   - **CTAs:** "Recompute a round" goes to `/verify`; "GitHub" goes to the repo.
   - **Specimen (section 6):** the document image, pinned like a sheet on the ledger. Next to it is the field table: field, the `vlm` miner's value, ✓ or ✗ against ground truth, and the field score. A footer line gives the document score and "from round N, document k of 8". The round's stamp sits in the corner and links to `/rounds/N`.
   - **Mobile:** title, lede, CTAs, chip, then the specimen (stamp plus the first 6 fields; the rest sit behind "all fields").
2. **MATCH strip.**
   - One cell per round, from the self-check rows the site already fetches, for the newest 48 published rounds.
   - Each cell carries its verdict as a word or glyph plus colour, never colour alone, and links to its round.
   - It is followed by the one-line provenance (section 3.2).
3. **How a round works.**
   - A flow diagram, built as inline SVG or HTML/CSS with no library: hash chain + drand → seed → 8 generated documents → miners → scoring → commit-reveal → published log → recompute → stamp.
   - Each step is annotated with the specimen round's real values: seed prefix, drand round, number of miners, log sha prefix.
   - This replaces the two 3-column text grids (F11).
4. **What stops gaming.**
   - A table of attack → defence → live evidence:
     - exact copy → identity rule → `vlm`'s cluster;
     - noisy copy → LLR link → `noisy` caught from round 133;
     - shared coldkey → hard link;
     - spam or floor answers → skill 0.
   - A before/after bar from the published logs of rounds 132 and 135 (section 6.2): the operator's total share falls from 80.7% to 71%, and `vlm-b` rises from 19.4% to 29.1%.
   - One line states the limit: copies of a near-perfect miner are often not linked. It links to `docs/sim/results.md`.
5. **Why it matters (market).**
   - Taken from `docs/pitch.md` without new claims:
     - who re-keys documents today;
     - the first targets (Vietnamese accounting-service firms and freight forwarders);
     - why a buyer wants an auditable accuracy figure;
     - the path gateway → API keys → mainnet.
   - Anything not built is marked "(planned)".
6. **Verify in one line.** The `uvx` command (section 5) with a copy button. Under it, an expected-output excerpt captured from a real run (section 5.3).
7. **Closing band.**
   - "Recompute round N yourself" with buttons for GitHub and README, plus the demo video when its URL exists.
   - The hackathon credit line.
   - The footer is reduced to a compact two-row block (F14).

Live data the home page needs is already fetched (`getRoundIndex`, `getRecentStamps`, `getLeaderboard`, `getGateway`), plus the committed specimen JSON.

### 4.2 Leaderboard (closes F1, F10, F15)

- **Grouped by cluster.** Each cluster gets a subtotal row with its total share of emission. Member rows follow, in skill order. Singletons are clusters of one.
- **Share.** `share = weight_u16 / Σ weight_u16` over the rows that have a weight, shown as a percentage with one decimal. Raw u16 values appear only in a hover/focus title.
- **Roles.** A chip from a committed, reviewed mapping of the team's demo hotkeys to roles: honest VLM, honest VLM-b, exact copy, perturbed copy, noisy copy, floor (baseline, random, prior, oversize). The table caption says "Demo fleet run by the Ledgerline team; roles from the deploy record." Unknown hotkeys get no chip.
- **Zero rows.** Rows with skill 0 and weight 0 are muted. They are not hidden.
- **Sorting.** The headers sort by share, skill or uid. This is progressive enhancement: the server renders the cluster grouping, and a small client island re-sorts within the page's JS budget.
- **The `noisy` story box** at the top, with the same before/after bar as the home page.
- **Weights round.** The caption reads "weights set at round R; clusters from round N". When R ≠ N it adds a visible note that clusters may have changed since the vector was set. `weights_round` comes from `leaderboard.json` (section 4.3). When the field is absent the caption falls back to today's wording.
- **Glossary.** `<abbr>` or `<dfn>` with short definitions for u16, tempo, EMA, winner pool and drand.
- **Copy controls.** The hotkey copy control is an icon button with its existing `aria-label`.

### 4.3 `weights_round` in `leaderboard.json` (VPS)

`ledgerline/validator/logs.py` `write_leaderboard` adds `"weights_round": R | null`:
- R is the newest published round, at or before the leaderboard's round, whose `weights.status` is on chain with a receipt and whose `u16` equals the vector the leaderboard shows.
- It scans back at most 64 published logs; if none matches, R is `null`.
- No round-log field is added or changed, so recompute and state hashes are untouched.

The site's `parseLeaderboard` accepts the field as optional (int or null). Shipping it needs `deploy_push.sh` and a restart of the process that writes the leaderboard. Both are user gates. The site works without the field.

### 4.4 Verify (closes F3, F5 partly, F10, F17)

The order is:
1. **Requirements.** Python 3.12, uv. The `--chain` signature checks need Linux or macOS. On Windows the command uses `--skip-signatures` and says so.
2. **Command.** `uvx --from git+https://github.com/duongnq2798/ledgerline ledgerline verify --round N`, with tabs for "with chain" (`--chain`) and "without chain".
3. **Expected output.** An excerpt of a real run (section 5.3), ending in MATCH.
4. **What it does.** Download, check sha256 against `index.json`, recompute, compare.
5. **What each stamp means.**
6. **Why logs are published late.**

The manual download script stays, inside a `<details>` "Download the files yourself". Content columns are capped at 68ch.

## 5. `ledgerline verify` (CLI)

### 5.1 Behaviour

```
ledgerline verify [--round N] [--public-url URL] [--chain] [--network NET] [--netuid ID]
                  [--skip-signatures] [--keep DIR]
```

- `--public-url` defaults to `https://ledgerline-subnet.vercel.app/data`.
- It fetches `rounds/index.json`. The round defaults to the newest round in the index.
- It downloads the mechanism window: rounds `max(first, N−49)..N`, plus N+1 when it is published, the same set the selfcheck and the site's recipe use.
- Every file is checked against the sha256 in `index.json` when the index carries one. A mismatch aborts with exit 2.
- Downloads go to a temporary directory, deleted afterwards unless `--keep DIR` is given.
- It then runs the existing recompute code path, the same function `cmd_recompute` uses, with `--public` set to that directory, `--round N`, and `--chain`, `--network` and `--netuid` passed through.
- On Windows, or when bittensor is not importable, it sets `--skip-signatures` and prints one line saying signatures were taken from the log.
- Exit codes and output are recompute's.

### 5.2 Constraints

- No new runtime dependency: it uses `httpx`, which is already a dependency.
- Timeouts: 30 s per file, and 3 retries with backoff on transient errors.
- It refuses non-https URLs other than `http://localhost` and `http://127.0.0.1`, which the tests use.
- It writes nothing outside the temp or `--keep` directory.

### 5.3 Expected-output capture

The site's expected-output excerpt is captured from a real run on a fresh directory (Linux, `--chain`) at deploy time. It is committed as `site/content/verify-transcript.txt`, with its round, UTC time and command. The site prints it verbatim and labels it with the round and time.

## 6. Specimen (static)

### 6.1 `scripts/site_specimen.py --round N [--public-url URL] [--doc K]`

- It downloads round N's published log, and its window when needed.
- It regenerates the round's documents from the logged seed with `ledgerline.gen.round.render_round(seed, renderer)`, so the image is identical to what the miners received. It also checks that the regenerated `truth_sha256` values equal the log's.
- It picks document K, or else the first document where the `vlm` miner has at least one field below 1.0 and at least five fields at 1.0, so both a ✓ and a ✗ are visible. If there is none, it picks the document with the most fields.
- It writes:
  - `site/public/specimen/round-N-doc-K.webp`: the rendered image, width ≤ 1200 px, quality chosen so the file is ≤ 180 KB;
  - `site/content/specimen.json`:
    - round, doc index, doc id, truth sha256;
    - the miner's uid, hotkey and role;
    - for each scored field: name, miner value as displayed, truth value as displayed, and score from the logged `field_values`;
    - the document score;
    - the round's seed prefix, drand round, miner count and log sha256 prefix, for the flow diagram;
    - the generation time and the command.
- Values are displayed as the scorer canonicalises them. Long values are truncated in display only, never in the JSON.
- No API calls and no VPS access: only the public site and the local generator, which needs Playwright's Chromium, already a dependency.

### 6.2 Share story data

The script also writes `site/content/share-story.json` from the published logs of the round before and the round after the `noisy` link (132 and 135 by default, `--before`/`--after`). For each round it records:
- the cluster membership;
- each miner's share from `payout.weights`;
- the operator total, meaning the `vlm` cluster plus `noisy` when separate.

The home and leaderboard boxes render from it. The JSON keeps the round numbers so the text can cite them.

## 7. Data flow and errors

- Live data keeps the current fetch layer (`lib/vps.ts`, `lib/parse.ts`) and its stale and VPS-down states.
- New parse code (optional `weights_round`, specimen JSON, share-story JSON) validates shape and rejects bad input. A missing committed JSON is a build error, so it cannot fail silently.
- When live data is missing, the specimen and the share story still render, because they are committed and labelled with their rounds. The MATCH strip shows its existing VPS-down state.

## 8. Testing

- **Python:**
  - `tests/test_cli_verify.py`: a local HTTP fixture server serving a small published-rounds tree. It covers download, sha mismatch → exit 2, the window set, temp cleanup and `--keep`, the non-https refusal, the skip-signatures fallback, and that it calls the same recompute function.
  - `tests/test_site_specimen.py`: on a fixture round, the doc choice rule, `truth_sha256` agreement, the JSON shape and values from `field_values`, and the share-story totals.
  - `tests/validator/...`: `weights_round` for set, not-due, unconfirmed and none.
- **Site:**
  - vitest for the share and cluster-grouping functions, the role mapping, the specimen, share-story and leaderboard parse functions, and the `AsOf` wrap fix.
  - `npm run typecheck`, `npm run contrast`, the JS budget, and `npm run build`.
- **Visual:**
  - screenshots at 1440 and 375 of `/`, `/leaderboard` and `/verify` (the Impeccable shot or a Playwright script);
  - then `/impeccable critique` on the same target, which must reach at least 32/40 with no P0.

## 9. Deploy and gates

- The site deploys to Vercel on merge (pre-approved).
- The VPS `weights_round` change needs `deploy_push.sh` and a restart of the leaderboard writer. These are user gates, asked for separately.
- `git push` and the PR are user gates as before.
- The verify transcript (section 5.3) is captured on the VPS in a fresh directory under `/root/ledgerline/home/`, which is removed afterwards. It is read-only and needs no wallet.
