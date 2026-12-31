<p align="center">
  <img src="site/app/icon.svg" alt="Ledgerline" width="64" height="64">
</p>

<h1 align="center">Ledgerline</h1>

<p align="center">
  <strong>Invoices and receipts in, exact JSON out, scored against a truth anyone can recompute.</strong>
</p>

<p align="center">
  <a href="https://github.com/duongnq2798/ledgerline/actions/workflows/ci.yml"><img src="https://github.com/duongnq2798/ledgerline/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/duongnq2798/ledgerline/actions/workflows/verify-live.yml"><img src="https://github.com/duongnq2798/ledgerline/actions/workflows/verify-live.yml/badge.svg?branch=main" alt="Newest live round recomputed on GitHub"></a>
  <img src="https://img.shields.io/badge/bittensor-testnet%20netuid%20697-14110F" alt="Bittensor testnet netuid 697">
  <img src="https://img.shields.io/badge/python-3.12-14110F" alt="Python 3.12">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-14110F" alt="MIT license"></a>
</p>

<p align="center">
  <a href="https://ledgerlinesubnet.com">Live site</a> ·
  <a href="https://ledgerlinesubnet.com/leaderboard">Leaderboard</a> ·
  <a href="https://youtu.be/52I2P5Yg2vo">Demo video (2:04)</a> ·
  <a href="https://ledgerlinesubnet.com/docs/mining">Mine on it</a> ·
  <a href="https://ledgerlinesubnet.com/verify">Verify a round</a> ·
  <a href="docs/JUDGING.md">For judges</a>
</p>

Ledgerline is a Bittensor subnet that turns an image of an invoice or receipt into JSON that matches a fixed schema. Miners compete to read documents accurately; the validator
scores them against the exact truth each document was generated from, with no human labels and
no model judge, and publishes every round so anyone can recompute the weights it set.

Built for the 2026 Bittensor Global Hackathon, Track 1 "Build a Subnet". Live on testnet as
**netuid 697**; the first live rounds were recorded on 2026-12-10.

## Results

| Result | Evidence |
|---|---|
| 1,014 of 1,014 checked rounds recompute to the weights we logged (newest: round 1043, read 2026-12-31), and anyone can repeat the check | [See every round](https://ledgerlinesubnet.com/rounds), [verify one](https://ledgerlinesubnet.com/verify) |
| One command sets up a miner, scores it with the validator's own scorer and registers it. It is tested on clean Linux and macOS machines | [Miner guide](https://ledgerlinesubnet.com/docs/mining), [test runs](https://github.com/duongnq2798/ledgerline/actions/workflows/install.yml) |
| Two more miners that we do not run (uids 15 and 16) registered on 2026-12-31, the day that command went live. In its first round, 1043, uid 16 scored 1.000 on all 8 documents; our own two readers averaged 0.905 and 0.798 | [Round 1043](https://ledgerlinesubnet.com/rounds/1043), [on chain](docs/evidence/chain/metagraph-697-2026-12-31.txt) |
| A miner we do not run was the best paid for 76 rounds in a row, 443 to 518 | [Its record, round by round](docs/evidence/outside-miner/README.md) |
| Our miner `vlm-b` scored 0.920 on 100 photographs of real receipts | [Method and intervals](docs/evidence/cord/README.md) |
| A round with 256 simulated miners took about 6 minutes; rounds are 30 minutes apart | [Load test](docs/evidence/scale/README.md) |
| About 1,500 Python tests and more than 430 site tests run on every push | [CI runs](https://github.com/duongnq2798/ledgerline/actions/workflows/ci.yml) |

## Mine in one command

On Linux, macOS or WSL2, with an API key for any model that reads images:

```bash
curl -fsSL https://ledgerlinesubnet.com/miner.sh | bash
```

It tests your model, scores your miner before you register, checks your port from outside and asks
before anything goes on chain. More in [Run a miner](#run-a-miner).

## On chain

Bittensor testnet, **netuid 697**, as read on 2026-12-31
([metagraph](docs/evidence/chain/metagraph-697-2026-12-31.txt)).

| uid | Role | Run by | Hotkey |
|---|---|---|---|
| 0 | Validator and subnet owner | Ledgerline | `5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV` |
| 11 | Honest miner `vlm` | Ledgerline | `5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau` |
| 12 | Honest miner `vlm-b` | Ledgerline | `5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C` |
| 8 | Test copier of `vlm`, exact | Ledgerline | `5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD` |
| 9 | Test copier of `vlm`, exact | Ledgerline | `5H6vz2JZMG8Ap6wfQ8nSZBfGxqEsZA4x7944JrSmdVfzF3np` |
| 10 | Test copier of `vlm`, perturbed | Ledgerline | `5HVrRuvhBEwoV8HDUvs5KX2XhQBgu2nbLjinUVMn985zuGgo` |
| 13 | Test copier of `vlm`, noisy | Ledgerline | `5Cg6JVvyt7PgjHfjqZKSJzGaLaFSwDEWmpbvTN73kVKbNmiu` |
| 3 | Floor miner: OCR baseline | Ledgerline | `5Dc6CjMqpvZTdvFeLce8fhUYuubwNHcePjHfULodC9iWZzxq` |
| 4 | Floor miner: random answers | Ledgerline | `5Ey8Hz3NBS7zHLzA9h3VZXjgUp3mAXnpBqMgY5aXanSpzKef` |
| 5 | Floor miner: prior (one fixed answer per form) | Ledgerline | `5FgVxE617WGSNrCP6228BoD4JshnkpebeHEe37x828kyiZPJ` |
| 6 | Floor miner: oversize answers | Ledgerline | `5ChfdCuGECAytHfo7c8XePGrugxdeHf1wMgsJCJ75ekhRU9W` |
| 14 | Outside miner | Someone else, on their own host | `5ERCDMWNsPvRKfmVk8Pk4xkuQ5EXmAynavpbmzHtakJw2Q1u` |
| 15 | Outside miner | Someone else, on their own host | `5GRdz8ndkwbRZBFhBoqgypxgvPDjQYw4o21biLRaPFV8VdeZ` |
| 16 | Outside miner | Someone else, on their own host | `5G4PH9R5PN4FrHLiGL7VBVmBsbFK7gJy9sbm7cF3rqLVn8Vo` |

Uids 1, 2 and 7 are registered but not queried.

---

## What is Ledgerline?

A marketplace for one task: **document extraction**. A document goes in (a commercial invoice,
a retail receipt or a Vietnamese e-invoice); a JSON object comes out, with the seller, the buyer,
the dates, the line items and the totals, every amount exact to the minor unit.

| Who | What they do with it |
|---|---|
| **Miners** | Run a vision model behind `POST /extract` and earn emission for accurate, fast answers |
| **Customers** (planned) | Send documents through the gateway and get JSON back with the serving miner's measured accuracy. The first targets are accounting-service firms and freight forwarders in Vietnam |
| **Anyone** | Download a published round and recompute it to the same weights, with one command |

New to Bittensor? A subnet is a market on the Bittensor chain: **miners** do a task, a
**validator** scores them and sets **weights** on chain, and the chain pays each miner's
**hotkey** (its signing key; the **coldkey** owns it) a share of new tokens in proportion. A
**tempo** is 360 blocks, about 72 minutes. Every other term is in the
[glossary](https://ledgerlinesubnet.com/docs/glossary).

## The problem

Teams that receive invoices and receipts as images or scans re-key them by hand: no
machine-readable source, many layouts, two languages, totals that must be exact. Extraction
models help, but buying one means trusting a vendor's accuracy claim.

A subnet could make many models compete on that task, but only if it can **score honestly**:

- Human labels are slow and expensive, and a validator that holds them can be accused of bias.
- A model judging another model can be gamed and cannot be re-run to the same verdict.
- One operator can register many hotkeys that copy the best miner and collect several shares
  for one piece of work.

## Our solution

1. **Truth by construction.** Each round the validator generates its documents from a seed. It
   holds the exact JSON each document was rendered from, so scoring is a comparison: exact for
   amounts, IDs and dates, character error rate for text.
2. **A seed nobody picks.** The seed mixes the next value of a hash chain committed on chain
   with a drand pulse, so the validator cannot choose easy documents for a friend.
3. **Everything recomputable.** Every round log is published. `ledgerline recompute` runs the
   validator's own code on it and must reach the same scores, clusters and weights: `MATCH`.
4. **Copies are paid once.** Hotkeys that share a coldkey, give identical answers or repeat the
   same rare mistakes are one cluster and split one share.
5. **A product on top.** The gateway serves real uploads through trusted miners and returns, with
   each answer, the miner's measured accuracy from the published logs.

## How it works

<p align="center">
  <img src="docs/diagrams/system-architecture.svg" alt="System architecture: chain, validator, miners, round logs, public site, gateway, verifier and customer" width="100%">
</p>

*The validator is the only writer: it commits to the chain, queries the miners and publishes
round logs. The site, the gateway and any verifier only read. Green paths are public HTTP.*

Every round, about every 30 minutes:

1. **Seed.** The validator reads the drand pulse the chain stores and derives the round's seed
   from it and the next hash-chain value.
2. **Documents.** The seed generates 8 documents across 3 schemas and 4 image tiers (`clean`,
   `scan`, `camera`, `hard`), each with its exact JSON truth. The same seed gives the same
   bytes on any OS.
3. **Query.** Every miner gets the same 8 documents in signed requests and must return signed
   JSON within 20 s.
4. **Score.** Each answer is scored field by field against the truth; skill is a miner's lead
   over the validator's own OCR baseline.
5. **Pay.** Copies are clustered, 40% of the weight goes to the top cluster and 60% is split by
   skill cubed. Weights go on chain every third round (about 90 minutes) by commit-reveal: the
   first round that ends a full tempo after the last time.
6. **Publish and check.** The round log is published two tempos (about 2.4 hours) later. The validator's
   `selfcheck` recomputes it and stamps `MATCH` or `MISMATCH`; anyone can do the same.

<p align="center">
  <img src="docs/diagrams/round-sequence.svg" alt="Sequence of one round from the drand pulse to a verifier's MATCH" width="100%">
</p>

*One round in time order, from the drand pulse to a verifier's `MATCH`.*

## Architecture

<p align="center">
  <img src="docs/diagrams/scoring-flow.svg" alt="Data flow from seed to documents, answers, field scores, skill, clusters, payout and weights" width="100%">
</p>

*Scoring data flow. Every arrow is deterministic code that `recompute` runs again. Clustering is
where copies lose: a cluster is paid once, at its best member's skill.*

<p align="center">
  <img src="docs/diagrams/component-architecture.svg" alt="Module dependencies of the ledgerline Python package" width="100%">
</p>

*Inside the `ledgerline` package. The validator and `recompute` import the same generator and
scorer, so a verifier runs the validator's own code, not a re-implementation.*

<p align="center">
  <img src="docs/diagrams/gateway-flow.svg" alt="User flow through the gateway from upload to JSON with measured accuracy" width="100%">
</p>

*The gateway. No miner is called until the limits pass, only trusted miners are tried, and every
answer is checked for its signature and schema before the customer sees it.*

<p align="center">
  <img src="docs/diagrams/deployment.svg" alt="Deployment: one shared VPS, Vercel, GitHub and outside services" width="100%">
</p>

*Where it runs: one shared VPS under supervisord, the site on Vercel, the chain and model APIs
outside.*

The full walk-through, with every formula, threshold and live example, is in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Key features

- **Exact, label-free scoring.** Amounts are integers in minor units with no tolerance; text is
  scored by character error rate; line items are matched with the Hungarian algorithm; a wrong
  total, tax total, tax ID, invoice number or issue date costs −3. *Why it matters:* a score
  that means the same thing every round, with nothing for a validator to judge by taste.
- **One-command verification.** `ledgerline verify` downloads a published round, checks every
  file's sha256 and recomputes it; with `--chain` it also checks the seed commitment, the hash
  chain link and the drand pulse on testnet. *Why it matters:* miners and judges do not have to
  trust the validator.
- **Copy-resistant payout.** Three links put hotkeys in one cluster: a shared coldkey,
  identical answers on 90% of at least 20 shared documents, and a log-likelihood test on shared
  rare mistakes. Live since round 46. *Why it matters:* a cluster is paid once, whatever its
  size. The simulator numbers are in
  [docs/JUDGING.md](docs/JUDGING.md).
- **A harder document tier.** Since round 535 (2026-12-20) rounds include `hard` documents:
  longer, stamped, folded, often turned, with look-alike dates and numbers. *Why it matters:*
  it gives strong miners something to compete on.
- **One command to mine.** It connects your model, runs a scored test, keeps the miner running and
  registers it after your yes. *Why it matters:* a new miner needs a model key and one line, not a
  day of setup.
- **Test before you register.** `ledgerline miner-check` scores your running miner on generated
  documents exactly as a round would, with no registration and no stake.
- **A product surface.** The gateway returns JSON with the serving miner's measured accuracy,
  keeps uploads in memory only, strips EXIF and caps its own daily spend.

## Technology stack

| Layer | Technology | Why |
|---|---|---|
| Chain | Bittensor SDK 11.3.8, testnet subtensor, drand quicknet | Commitments, commit-reveal weights and a public randomness beacon the chain stores |
| Validator, miners, gateway | Python 3.12, FastAPI and Uvicorn, Pydantic, httpx | One language for the validator and `recompute`, so both run the same code |
| Document generation | Jinja templates, Playwright Chromium, Pillow, SHAKE256 streams | Real-looking pages with exact truth, byte-identical on any OS |
| Scoring | Hungarian matching, character error rate, EMA, log-likelihood ratio | Exact per-field scores and a statistical copy test with a calibrated threshold |
| OCR baseline | RapidOCR (ONNX Runtime) | A fixed floor: skill is measured above it |
| Miners' models | Claude Haiku 5.5 and DeepSeek through their APIs (our two honest miners) | Any vision model works; the guide shows OpenAI-compatible, Anthropic and local setups |
| Site | Next.js 16, React 19, TypeScript, CSS Modules, Vercel | Public pages that re-read the validator's files every 60 s, with no analytics and no third-party requests |
| Operations | supervisord, iptables, uv, GitHub Actions (ruff, pytest) | Small and inspectable on one shared host |

## Getting started

### Verify a live round (no checkout, no wallet)

You need git and [uv](https://docs.astral.sh/uv/getting-started/installation/):

```bash
uvx --python 3.12 --from "ledgerline[chain] @ git+https://github.com/duongnq2798/ledgerline" ledgerline verify --round 135
```

It downloads round 135 and the rounds its mechanism window needs from
`https://ledgerline-subnet.vercel.app/data` (the site's data mirror, the same deployment as
ledgerlinesubnet.com), checks each file against the published sha256,
recomputes the round and prints `MATCH` (exit 0). Add `--chain` on Linux or macOS to check it
against testnet netuid 697 as well. On Windows the signature check is skipped, with a note,
because bittensor has no Windows wheels.

### Run the code

```bash
git clone https://github.com/duongnq2798/ledgerline
cd ledgerline
make install            # uv sync, bundled fonts, Playwright Chromium
make test               # the full test suite, as CI runs it
uv run python scripts/demo_round.py --out out   # render one round into ./out
```

Without `make` (Windows): `uv sync --locked --all-extras`, `uv run python scripts/fetch_fonts.py`,
`uv run playwright install chromium`, `uv run pytest`.

### Run a miner

One command, on Linux, macOS or WSL2:

```bash
curl -fsSL https://ledgerlinesubnet.com/miner.sh | bash
```

It connects your vision model, scores your miner with the validator's own scorer, checks that your
port is open, and asks before it registers. The [miner guide](https://ledgerlinesubnet.com/docs/mining)
says what it does and what you need; the script is [`site/public/miner.sh`](site/public/miner.sh).
Add `-s -- --dry-run` after `bash` to see each step without changing anything.

To do it [by hand](https://ledgerlinesubnet.com/docs/mining-by-hand): make a wallet, put your
model settings in an env file (`LEDGERLINE_VLM_PROVIDER`, `LEDGERLINE_VLM_MODEL`,
`LEDGERLINE_VLM_API_KEY`, `LEDGERLINE_ALLOWLIST`), start `uv run ledgerline miner --backend vlm`,
score it with `uv run ledgerline miner-check`, then register on netuid 697. Every variable,
including the wallet settings and the validator hotkey for `LEDGERLINE_ALLOWLIST`, is in
[`deploy/env/miner.env.example`](deploy/env/miner.env.example); the Anthropic provider needs
`uv sync --extra claude`.

Configuration for every process, the manual download-and-recompute path and the repository map
are in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Project structure

```text
ledgerline/            the Python package (one CLI: `ledgerline`)
├── gen/               seed → documents + exact truth (templates, rendering, image tiers)
├── score/             field scores, skill, clusters, payout, u16 weights, formula registry
├── protocol/          signed request and answer, wire models, caps
├── schemas/           the output schemas
├── validator/         the round loop, chain access, query, logs
├── miner/             the miner app and its backends
├── gateway/           upload page and /v1/extract
├── recompute.py       replay a published round; verify.py and selfcheck.py build on it
└── sim/, anchors/     mechanism simulator; photo-anchor pool (next step)
tests/                 unit, property, golden, render and end-to-end tests
site/                  the public site (Next.js, deployed on Vercel)
deploy/                VPS runbook, supervisord template, env templates (no secrets)
docs/                  architecture, API, development, evidence from the live subnet
research/              the research behind the design: SDK notes, threat model, market
scripts/               fonts, demo round, golden builder, deploy push
```

## API

Miners implement one endpoint, `POST /extract`: signed request in, signed JSON out. Customers
call the gateway:

```bash
curl -s -X POST "http://77.216.230.5:8101/v1/extract?schema_id=receipt.v2" \
  -H "Authorization: Bearer $KEY" \
  --data-binary @receipt.jpg
```

The answer holds `result` (the schema's JSON), `served_by` and `accuracy`, the serving miner's
measured record from the published logs. Request and response formats, signatures, limits and
error codes: [docs/API.md](docs/API.md). Keys are issued by the operator on request; the site's
[Try an invoice](https://ledgerlinesubnet.com/try) page shows three recorded readings and a recorded call.

## Security and reliability

What is implemented:

- Every request to a miner is signed by the validator's hotkey (`btauth/1`) and every answer by
  the miner's hotkey (sr25519); an unsigned or badly signed answer scores 0.
- Answers are size-, depth-, row- and string-capped, and must match the request's id and schema.
- The validator journals each round before its first side effect, so a restart never sends a
  commitment or weights twice and never rewrites a published log.
- The gateway checks size, rate, key quota and a global daily cap before any paid miner call,
  decodes images in an isolated process, keeps uploads in memory only (the image is still sent
  to the serving miner's model provider) and signs with an
  unregistered hotkey of its own, never the validator's.
- Miner ports answer only the host; the public ports are rate-limited per address.

The attacks, the defenses and the test for each are in the threat model in
[docs/mechanism.md](docs/mechanism.md); the operator's side is on the
[security page](https://ledgerlinesubnet.com/docs/security).

## Roadmap

| Status | Work |
|---|---|
| **Done** | Subnet live on testnet, a round every 30 minutes, every published round recomputable |
| **Done** | Copy defenses: coldkey, identity and rare-mistake links (`v4-syn-llr`, round 46) |
| **Done** | Public gateway and API (trusted lane); public site with leaderboard and verify recipe |
| **Done** | Harder document tier (`v5-hard-docs`, round 535) |
| **Done** | Service charge on receipts (`receipt.v2`, `v6-service-charge`, round 898) |
| **Done** | One command to set up a miner (2026-12-31) |
| **In progress** | Outside miners: uid 14 joined in round 277 and was the best paid in rounds 443 to 518 ([its record](docs/evidence/outside-miner/README.md)); uids 15 and 16 registered on 2026-12-31. The goal is 3 or more that each beat the OCR baseline |
| **Planned** | Customer interviews and a pilot; paying for pages; self-serve keys |
| **Planned** | After the submission: about 120 phone photos of printed documents in the scored pool (code built), and a second validator |
| **Planned** | Mainnet, only when the [mainnet gate](https://ledgerlinesubnet.com/docs/roadmap) holds |

Dates and "done when" for each: [ledgerlinesubnet.com/docs/roadmap](https://ledgerlinesubnet.com/docs/roadmap).

## For judges

The facts table, a dated live snapshot and the evidence for each Track 1 criterion are in
[docs/JUDGING.md](docs/JUDGING.md). The attacks, the defenses and the
test for each are in [docs/mechanism.md](docs/mechanism.md); how the payout moved on chain from
`v1-syn` to `v4-syn-llr` is in [docs/mechanism-deploy.md](docs/mechanism-deploy.md).

## Contributing

Issues and pull requests are welcome. `make lint && make test` must pass, and a change to
scoring or payout ships as a new formula id so every published round still recomputes. The
workflow is in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#contributing). Report security problems
privately, as described on the [security page](https://ledgerlinesubnet.com/docs/security).

## License and credits

MIT, see [LICENSE](LICENSE).

## Hackathon disclosure

The repository starts with commit `778f9db` on 2026-12-09 16:11 UTC+7 (09:11 UTC), during the
hackathon (Phase 3, the core building sprint, ran Dec 7 to 18). That first commit holds the
design spec and research notes; the code starts with `0f40479` the same day. All code in this
repository was written during the hackathon, with one exception: `clip_to_max_weight` in
`ledgerline/score/weights.py` is a port of the bittensor 11.3.8 SDK function of the same name,
which is licensed under the Apache License 2.0 (see that function's docstring). The only change
is that it raises `ValueError` where the SDK raises `BittensorError`. The u16 quantization there
mirrors the SDK, so the recomputed weights match the chain (cross-checked against bittensor
11.3.8 in CI). Other third-party code is used as dependencies, not copied in: the Bittensor
SDK, RapidOCR, Playwright/Chromium, Next.js and the other packages in `pyproject.toml` and
`site/package.json`. Third-party files kept in the tree are fonts: the OFL fonts the generator
renders with, with their licence files (`ledgerline/gen/assets/fonts/`, fetched from
google/fonts by `scripts/fetch_fonts.py`), and the site's web fonts (`site/assets/fonts/`, also
embedded in `docs/diagrams/*.svg`). The two honest miners call hosted vision models (Claude
Haiku 5.5 and DeepSeek) through their APIs.
