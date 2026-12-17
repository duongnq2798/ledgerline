# Subnet docs research: what official subnet sites document, and what Ledgerline's docs should be

Researched 2026-12-17. Every claim below comes from a page captured on that day. The screenshots, page lists and page text are kept in this folder.

## 1. Method

1. **Pick the sites.** I took the subnets near the top of the emission table (taonews.ai directory, updated 2026-12-09: Lium SN51, Chutes SN64, Targon SN4, Vanta SN8, Affine SN120, Templar SN3). I added well-known teams with public docs: Ridges SN62, Macrocosmos, BitMind SN34, Hippius SN75, Tensorplex Dojo SN52, Inference Labs SN2 and Gradients SN56. The official Bittensor docs are the reference. That makes 14 sites.
2. **Capture each site** (`capture.mjs`, Playwright at 1440×900). The script saves the home page and the docs entry page as `shots/<slug>-{home,docs}-{top,full}.jpg`. It also records the page title, h1/h2, header, sidebar and footer links, the docs framework, signals (search, edit on GitHub, last updated, changelog) and the word count in `data/<slug>.json`. Cookie banners were declined, never accepted.
3. **Map each docs set.** `ia.py` reads `llms.txt`, otherwise the sitemap, otherwise the captured sidebar. Each set's full page list is in `ia/<slug>.txt`.
4. **Read the pages for our readers**, who are miners, validators and judges who run subnets. These were the scoring, emission, mining, validating, FAQ, error, penalty, roadmap and security pages. The text is in `pages/*.md` and the screenshots are `shots/deep-*.jpg`.
5. **Contact sheets** for side-by-side review: `sheet-home.jpg`, `sheet-docs.jpg` and `sheet-deep.jpg`.
6. **Audit our own docs**: the site routes, `docs/*.md` and the README (section 4).

Re-run: `node capture.mjs [slug…]`, `python ia.py`, `node deep.mjs`.

## 2. The 14 sites

| Subnet | Docs | Tool | Pages | llms.txt | What the docs are for |
|---|---|---|---|---|---|
| Chutes SN64 | [chutes.ai/docs](https://chutes.ai/docs/) | custom (Next) | 206 | yes | Mostly for buyers: API, SDK, 40+ how-tos. A smaller miner section covers joining, scoring and maintenance. |
| Lium SN51 | [docs.lium.io](https://docs.lium.io/intro) | Docusaurus | 204 | yes | Split by role: renters, providers, developers, validators. Strong on rewards and penalties. |
| Targon SN4 | [docs.targon.com](https://docs.targon.com/) | Docusaurus | 39 | no | Guides, API, CLI and SDK, with a short Providers section (miner, validator). |
| Ridges SN62 | [docs.ridges.ai](https://docs.ridges.ai/) | Mintlify | 48 | yes | Three tabs: Ridges, Subnet, Ridgeline. The best miner guide in the set. |
| Templar SN3 | [docs.tplr.ai](https://docs.tplr.ai/) | Astro | 60 sidebar links | no | Architecture wiki generated from the code, with "Relevant source files" links. |
| Hippius SN75 | [docs.hippius.com](https://docs.hippius.com/) | Docusaurus | 195 | yes | Sections for Learn, Use, Earn and Develop. Earn covers miners and validators. |
| Macrocosmos | [docs.macrocosmos.ai](https://docs.macrocosmos.ai/) | Next | 37 | yes | Now documents one product (an IOTA post-training SDK). No miner docs at the root. |
| BitMind SN34 | [docs.bitmind.ai](https://docs.bitmind.ai/) | GitBook | 17 | yes | Product API only. Opens with an API retirement notice. |
| Tensorplex SN52 | [docs.tensorplex.ai](https://docs.tensorplex.ai/tensorplex-docs) | GitBook | 39 | yes | Several products in one book. Dojo has a mechanism page plus miner and validator guides. |
| Inference Labs SN2 | [docs.inferencelabs.com](https://docs.inferencelabs.com/) | GitBook | 11 | yes | Litepaper and manifesto. No miner guide in the index. |
| Vanta SN8 (Taoshi) | [docs.taoshi.io](https://docs.taoshi.io/) | Astro | – | no | A landing page of cards, with the content under them. |
| Affine SN120 | [docs.affine.io](https://docs.affine.io/) | – | 0 | no | The docs URL showed an agent sign-up page ("Give your agent a home"), not docs. |
| Gradients SN56 | – | – | – | – | docs.gradients.io did not answer. |
| Bittensor (reference) | [bittensor.com/docs](https://www.bittensor.com/docs) | Next | 97 | yes | Concepts, guides (mining, validating), the SDK, errors, hyperparameters and releases. |

On capture day the Ridges home page (ridges.ai) returned 503 "deployment paused" while its docs stayed up. That is a good argument for keeping docs on their own route, so they survive when the app is down.

## 3. Strengths and weaknesses

### Strong, worth copying

- **Ridges: incentive page with real rules** ([incentive-mechanism](https://docs.ridges.ai/incentive-mechanism), `shots/deep-ridges-incentive.jpg`).
  - States the exact bar to earn: beat the leader by 3% on score, or be 6% cheaper at an equal score.
  - Gives the formula, a parameters table and a warning box: "Passing evaluation is not enough".
  - A miner can predict their reward from it.
- **Ridges: Miner FAQ in the miner's own words.** It has 29 questions, such as "My agent passed evaluation but earns nothing. Why?", "Can other miners copy my agent?" and "I think my agent was judged incorrectly".
- **Ridges: error codes by range.** 1xxx are agent errors and count against the miner. 2xxx and 3xxx are validator and platform errors and do not count. Each code has its meaning and "What to change".
- **Ridges: a public roadmap by quarter**, from Q4 2024 to "In progress".
- **Lium: start-here table by role.** It is "I want to… → Start here", for renting a GPU, earning from a GPU, using the API, or as an AI agent.
- **Lium: penalties page with worked examples.** Example: "8× H100 at $2.00, 2 hours → $364.80". It also has "If you think a penalty is wrong" and a rewards calculator.
- **Lium: Official Support and Scam Prevention page.** It covers the only support path, what never to share, and how scams look.
- **Chutes: "Read your score"** ([scoring](https://chutes.ai/docs/miner-resources/scoring/)). One `curl` with your hotkey returns the raw and final values the validator used.
- **Templar: wiki generated from the code.** Each section links to the source lines it describes.
- **Bittensor docs** ([mining](https://www.bittensor.com/docs/guides/mining)):
  - numbered steps (scope the subnet, register, keep the UID, publish the endpoint, watch standing), with "Copy markdown" and "View as markdown" on every page;
  - its "Mining" page is the pattern we can link to instead of repeating.
- **Machine-readable docs.** 9 of 13 docs sets publish `llms.txt`. Ridges also offers an agent search endpoint, and Lium a "For AI agents" section. Agents are now a docs audience.
- **Common furniture:** search (Ctrl K), "On this page", copy as Markdown, a dark mode, and a version or "last updated".

### Weak, avoid

- **The docs link leads somewhere else.** Affine's docs URL is a sign-up page. Gradients' docs host did not answer.
- **Docs that are a litepaper** (Inference Labs) or a product that replaced the subnet (Macrocosmos, BitMind). A miner arriving from the subnet page finds nothing to run.
- **Several products in one book** (Tensorplex). The subnet is one entry among bridges and LSTs, and a deprecation notice sits on top.
- **Mechanism without numbers.** Templar's incentive page explains the flow in diagrams, but a reader cannot work out a reward from it.
- **No miner FAQ or troubleshooting** on most sites. Only Ridges, Lium and Chutes have them.
- **Tables full of marketing figures** on home pages. The docs pages are more trusted than the home pages.

## 4. Ledgerline today

- **Site routes:** `/`, `/verify`, `/try`, `/leaderboard`, `/rounds`, `/rounds/[i]`, `/data/rounds`. There is no `/docs`.
- **"Run a miner"**, the main call to action, sends people to GitHub: `docs/mining.md`.
- **Repo docs:** about 22k words of real material.
  - `mining.md` (1.4k words, 8 steps plus known limits)
  - `mechanism.md` (4k words: attacks, defenses, chain parameters)
  - `mechanism-deploy.md` (8.8k words: evidence for each formula switch)
  - `gateway.md`
  - `mainnet-plan.md` (internal: "the story we tell")
  - the README with "Verify it yourself in 5 minutes"
- **Missing everywhere:**
  - a scoring page a miner can predict their reward from;
  - a miner FAQ;
  - troubleshooting and the `miner-check` error list;
  - a validator guide;
  - a changelog of formula versions;
  - a public roadmap;
  - a security and official-channels page;
  - a glossary;
  - `llms.txt`.

The gap is mostly presentation, not content. The facts exist, but on GitHub, written as evidence logs and not as answers to a miner's questions.

## 5. Proposal: `/docs` on ledgerlinesubnet.com

Keep one source: the pages live as Markdown in the repo and the site renders them. GitHub and the site then never disagree. Build it inside the existing working-paper design system, with the same tokens and type. It is a new section of a shipped design, so it does not need a new concept round.

**P1, before the judges read it (deadline 2027-01-12):**

| Page | Role | Pattern | Source |
|---|---|---|---|
| `/docs` | Start here, by role: run a miner, check the validator, use the gateway, judges | Lium "I want to…" | new |
| `/docs/mining` | Quickstart: wallet, config, `miner-check`, register, see your score | Bittensor numbered steps | `mining.md` |
| `/docs/scoring` | How a document is scored, how the score turns into weight and emission, the current formula with real round numbers, and "read your score" | Ridges incentive + Chutes read-your-score | `mechanism.md` §5, score code, round files |
| `/docs/verify` | Recompute any round from its published logs, by one command or by hand | (ours) | README |
| `/docs/mechanism` | Attacks, defenses, known limits | Ridges "Participation Rules" | `mechanism.md` |
| `/docs/faq` | Miner questions: cost, models allowed, why a score is 0, copying, appeals | Ridges Miner FAQ | new, from the Discord questions we already answered |
| `/docs/changelog` | Formula versions (v3-syn-hard, v4-syn-llr…), with the switch round and recompute links | Bittensor releases | `mechanism-deploy.md` |

**P2, after:**
- `/docs/validating`: how our validator runs, and how to run your own. It has to be written from the code, and must say plainly that there is one validator today.
- `/docs/troubleshooting`: the `miner-check` failures and what to change.
- `/docs/gateway`: an API reference.
- `/docs/roadmap`: only the public phases from `mainnet-plan.md`.
- `/docs/security`: official channels and what never to share.
- `/docs/glossary`.
- `llms.txt`, plus "copy as Markdown", "edit on GitHub" and "last updated" on each page.

Rules carried over from the brief: real numbers only, testnet said plainly, no invented miners or figures.

## Files

- `sites.json`: the list of sites
- `capture.mjs`, `ia.py`, `deep.mjs`: the capture and mapping scripts
- `data/`: what each page offers, as JSON
- `ia/`: the full page list of each docs set
- `pages/`: the text of the pages that were read (kept locally, not committed: it is other teams' text)
- `shots/`: the viewport and deep-page screenshots (the full-height captures are kept locally, not committed)
- `ledgerline/`: the docs this research led to, at 1440 and 390 px
- `sheet-*.jpg`: the contact sheets
