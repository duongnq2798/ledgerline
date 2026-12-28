# Development

How to install Ledgerline, run its tests, render a round, recompute a published round and find
your way around the code. For running a miner on testnet, follow the
[miner guide](https://ledgerlinesubnet.com/docs/mining); for the operator's VPS, the
[deploy runbook](../deploy/README.md).

## Prerequisites

- [uv](https://docs.astral.sh/uv/getting-started/installation/). It fetches Python 3.12 if you
  do not have it (`requires-python = ">=3.12,<3.13"`).
- Chromium through Playwright, for rendering documents (`uv run playwright install chromium`).
- Linux or macOS for anything that touches the chain: the `chain` extra is bittensor 11.3.8,
  which has no Windows wheels. Everything else, including `recompute --skip-signatures`, runs
  on Windows.
- Node 24 or newer, only for the site (`site/`).

## Install and test

```bash
git clone https://github.com/duongnq2798/ledgerline
cd ledgerline
make install        # uv sync (all extras, as CI), bundled fonts, Playwright Chromium
make test           # the full pytest suite, as CI runs it
make lint           # ruff
make e2e            # copiers and spam against honest miners on a fake chain; prints each share
make verify ROUND=135   # download a published round and recompute it
```

Without `make` (Windows):

```bash
uv sync --locked --all-extras
uv run python scripts/fetch_fonts.py
uv run playwright install chromium
uv run pytest
```

CI runs `ruff check .` and `pytest` on Ubuntu for every push and pull request
([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)).

### Core library

Deterministic document generator + scorer, no chain dependency. Installed and tested by the
commands above.

- `ledgerline.gen`: 32-byte seed → 8 documents (3 families × clean/scan/camera, plus `hard` under `v5-hard-docs` and `v6-service-charge`) with exact ground truth. The same seed gives byte-identical ground truth on any OS (`tests/golden/truth_v1.json`).
- `ledgerline.score`: typed field comparators (amounts exact, in minor units), Hungarian line-item F1, `doc_acc = 0.65·H + 0.35·F1_rows`, EMA with warm-up, baseline-relative skill, skill³ pool and a mirror of the SDK's u16 quantization (cross-checked against bittensor 11.3.8 in CI: tests/score/test_weights_sdk.py).
- `ledgerline.protocol.caps`: response size/depth/NaN/string/row caps: the size and depth caps run before parsing, the string and row caps run after `json.loads`.

`uv run python scripts/demo_round.py --out out` renders round documents into `./out` (an image
and its truth JSON per document) for a person to look at.

## Configuration

Every process reads its settings from `LEDGERLINE_*` environment variables. The templates hold
every variable with a comment and no secrets:

| Process | Template | Main variables |
|---|---|---|
| Miner | [`deploy/env/miner.env.example`](../deploy/env/miner.env.example) | `LEDGERLINE_WALLET_NAME`, `LEDGERLINE_WALLET_HOTKEY`, `LEDGERLINE_WALLET_PATH`, `LEDGERLINE_ALLOWLIST` (the validator's hotkey), `LEDGERLINE_VLM_PROVIDER`, `LEDGERLINE_VLM_MODEL`, `LEDGERLINE_VLM_API_KEY`, `LEDGERLINE_VLM_BASE_URL` |
| Validator | [`deploy/env/validator.env.example`](../deploy/env/validator.env.example) | `LEDGERLINE_NETWORK`, `LEDGERLINE_NETUID`, `LEDGERLINE_FORMULA`, `LEDGERLINE_DATA_DIR`, `LEDGERLINE_PUBLIC_DIR`, `LEDGERLINE_EXCLUDE_HOTKEYS`, wallet variables |
| Gateway | [`deploy/env/gateway.env.example`](../deploy/env/gateway.env.example) | `LEDGERLINE_GATEWAY_TRUSTED`, `LEDGERLINE_GATEWAY_DAILY_CALLS`, `LEDGERLINE_GATEWAY_IP_PER_HOUR`, `LEDGERLINE_PUBLIC_DIR`, wallet variables |

Keep env files `chmod 600`: a miner's holds its model API key. Never commit one.

## Verify a published round

### One command

You need [uv](https://docs.astral.sh/uv/getting-started/installation/); `--python 3.12` makes
uv fetch Python 3.12 if you do not have it. No checkout and no wallet:

```bash
uvx --python 3.12 --from "ledgerline[chain] @ git+https://github.com/duongnq2798/ledgerline" ledgerline verify --round 135
```

This is the quick check on https://ledgerlinesubnet.com/verify. Round 135 is the site's
specimen round: weights set, `noisy` linked by `llr`, self-check `MATCH`. The site's "Full chain
check (Linux/macOS)" tab is the same command with `--chain` at the end. Both tabs show a
recorded run that ends in `MATCH`, exit 0.

`ledgerline verify` downloads the round's log, the published rounds recompute reads for it and
`rounds/index.json` from https://ledgerline-subnet.vercel.app/data, checks each file against the
sha256 in the index (a mismatch or a missing file stops with exit 2), then runs
`ledgerline recompute` on them. Leave out `--round` for the newest published round.

- On Linux/macOS the `chain` extra installs bittensor 11.3.8, so the miners' signatures are
  checked. Add `--chain` to also check the round against testnet netuid 697: the validator's
  identity, the seed's hash-chain commitment and the drand pulse the chain stores.
- On Windows the extra installs nothing (bittensor has no Windows wheels). `verify` then sets
  `--skip-signatures` itself and prints a note: signature outcomes are taken from the log, and
  `--chain` is not available.

### Download and recompute by hand

The manual path below does the same steps from a checkout. You need Python 3.12 and
[uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/duongnq2798/ledgerline
cd ledgerline
uv sync --extra chain          # Linux/macOS; the chain extra is bittensor 11.3.8
```

Then run the recipe from a round's page on the site, for example
https://ledgerlinesubnet.com/rounds/135 ("Check it yourself"; `/verify` shows the same
recipe for the newest round, refreshed about once a minute). This is its exact text for round
135. The loop fetches the round, the published rounds before it back to round i − 49 (the
mechanism window) and round i + 1 once that is published:

```bash
U=https://ledgerline-subnet.vercel.app/data
mkdir -p public/rounds
curl -fsS -o public/rounds/index.json "$U/rounds/index.json"
for n in 86 87 88 89 90 91 92 93 94 95 96 97 98 99 100 101 102 103 104 105 106 107 108 109 110 111 112 113 114 115 116 117 118 119 120 121 122 123 124 125 126 127 128 129 130 131 132 133 134 135 136; do
  f=$(printf "round-%06d.json.gz" "$n")
  curl -fsS -o "public/rounds/$f" "$U/rounds/$f"
done
ledgerline recompute --chain --network test --netuid 697 --public public --round 135
```

- Run it from the checkout. If the virtualenv is not active, run the last line as
  `uv run ledgerline recompute ...`.
- `--chain` is read-only and needs no wallet. It also checks the log against the chain: the
  committed anchor `s_0` and schedule, the hash chain link `H^i(s_i) = s_0`, and the drand pulse
  the chain stores for the round. With `--round` the weights are compared with the vector in
  the log; without it, recompute finds the published round whose vector is the weight row the
  chain holds now and recomputes that round. Not checked: `chain_log_hash` (the log hash in the
  commitment) is skipped for published rounds, because the chain keeps only the latest
  commitment and a round is published two tempos later; the document images are not re-rendered.
- The last line is the verdict: exit 0 `MATCH`, 1 `MISMATCH`, 2 input or setup error, 3
  inconclusive. A `skip` line names a check that could not run; it never counts as a pass. The
  validator's own run of round 135 gave `MATCH` with 29 checks ok and 2 skipped
  (`chain_log_hash`, `images`) in 17.9 s (`round-000135.check.json`).
- **Windows** (bittensor has no Windows wheels): run `uv sync`, use Git Bash for the download
  loop, then drop `--chain --network test --netuid 697` and add `--skip-signatures`:
  `uv run ledgerline recompute --public public --round 135 --skip-signatures`. Signature
  outcomes are then taken from the log. A run of this form on round 20 (rounds 15 to 21
  downloaded through the site's CDN) gave `MATCH`, exit 0, on Windows 10 on 2026-12-12. On
  2026-12-13, `uv run ledgerline verify --round 135` from a Windows 10 checkout at 375c6c7
  printed the note, `skip signatures` and `MATCH`, exit 0.

The same files are on the validator at `http://77.216.230.5:8100/rounds/` (set
`U=http://77.216.230.5:8100`). That port is rate-limited per address.

### Recompute: check the validator from its published logs

`ledgerline recompute` replays the published round logs into the same scores, clusters and
weights (spec §7). Copy the published `rounds/` directory (`index.json` and
`round-NNNNNN.json.gz`, as `ledgerline serve-public` serves them) to `<dir>/rounds/`, then:

```bash
uv sync --extra chain                                               # Linux/macOS
uv run ledgerline recompute --public <dir>                          # the latest round
uv run ledgerline recompute --public <dir> --round 27               # one round
uv run ledgerline recompute --public <dir> --chain --netuid 697     # and against the chain
```

- Exit 0 `MATCH`, 1 `MISMATCH`, 2 input or config error, 3 inconclusive. Every check prints
  one line; a `skip` line says why it was not checked and is never a pass.
- `--chain` is read-only and needs no wallet and no validator settings: only the network
  (`--network`, else `$LEDGERLINE_NETWORK`, else `test`) and the subnet (`--netuid`, else
  `$LEDGERLINE_NETUID`; Ledgerline is netuid 697 on testnet). It checks the round against the
  validator's on-chain commitment (`chain_*`) and the drand pulse the chain stores
  (`chain_drand`); without `--round` it also finds the published round whose weight vector the
  chain holds now and recomputes it (exit 3 while that round is not published yet, or when the
  vector is a fallback re-submission no published `set` round produced). `chain_log_hash` is a
  `skip` for published rounds: the chain keeps only the latest commitment, which by then speaks
  about a newer round. The document images are not re-rendered (`images` is a `skip`).
- `--what-if FORMULA` computes another formula's clusters and weights from the logged inputs.
  Nothing that depends on the formula is compared, so the verdict is `WHAT-IF`, never `MATCH`;
  the checks it prints are checks of the log itself (hash chain, drand, rescore, ...) and a
  `FAIL` among them is exit 1. With `--chain` it needs `--round`.
- `--skip-signatures` takes the signature outcomes from the log (no bittensor; Windows).

## Repository map

| Path | What it holds |
|---|---|
| `ledgerline/` | The Python package: generator (`gen`), scorer and mechanism (`score`), protocol, miner, validator, gateway, `recompute`, `selfcheck`, simulator (`sim`), photo-anchor pool (`anchors`) |
| `tests/` | Unit, property, golden, render and end-to-end tests |
| `scripts/` | Font fetch, demo round, golden builder, `check_ordering.py`, deploy push |
| `deploy/` | VPS runbook, supervisord template, env templates (no secrets), locked requirements |
| `site/` | The public site (Next.js), deployed to Vercel |
| `docs/` | Evidence from the live subnet, simulator results, design specs and plans |
| `research/` | Research behind the design: Bittensor and SDK notes, threat model, red team, market, economics |
| `drafts/` | The Checkpoint #1 proposal text and the testnet TAO request message |
| `.github/` | CI: ruff and pytest on Ubuntu |

Deeper docs:

- Design: [superpowers/specs/2026-12-09-ledgerline-design.md](superpowers/specs/2026-12-09-ledgerline-design.md); site: [superpowers/specs/2026-12-11-ledgerline-site-design.md](superpowers/specs/2026-12-11-ledgerline-site-design.md)
- Mine on the subnet (outside miners; `ledgerline miner-check` scores your miner before you register): [mining.md](mining.md)
- Customer discovery kit (interview script, outreach, letter-of-intent template, evidence log): [gtm/customer-discovery/](gtm/customer-discovery/README.md)
- Go-to-market pitch: [pitch.md](pitch.md); form texts: [pitch-form.md](pitch-form.md); demo and pitch video: https://youtu.be/90gdTK1DvFQ (plan: [demo-video.md](demo-video.md))
- Checkpoint #2 state and first testnet evidence: [checkpoint2.md](checkpoint2.md)
- Mechanism switch on the live subnet: [mechanism-deploy.md](mechanism-deploy.md)
- Gateway: [gateway.md](gateway.md)
- Simulator: [sim/results.md](sim/results.md)
- Deploy runbook: [deploy/README.md](../deploy/README.md)
- Raw evidence: [evidence/](evidence/)

### Public site

https://ledgerlinesubnet.com is the public face of the subnet: the live leaderboard,
every published round with the validator's self-check stamp, how to recompute a round yourself,
and the extraction API. It reads only the files the validator already publishes on port 8100, about once a minute, and
sends nothing to third parties. Code: `site/` (see `site/README.md`); evidence:
`docs/evidence/site/`.

To work on the site: `cd site && npm ci && npm test && npm run build` (see
[site/README.md](../site/README.md)).

## Architecture diagrams

`uv run python docs/diagrams/src/build.py` rebuilds every diagram in `docs/diagrams/` from code
([ARCHITECTURE.md](ARCHITECTURE.md#regenerating-the-diagrams)).

## Contributing

1. Open an issue first for anything bigger than a fix, so the design can be agreed.
2. Branch from `main`, keep the change small, and add or update tests with it.
3. `make lint && make test` must pass; CI runs the same.
4. A change to scoring or payout ships as a **new formula id** (`ledgerline/score/mechanism.py`
   and `aggregate.py`), never as an edit to an existing one: every published round must keep
   recomputing to `MATCH` under its own formula.
5. Security problems: report them privately as described in the
   [security page](https://ledgerlinesubnet.com/docs/security), not in a public issue.

