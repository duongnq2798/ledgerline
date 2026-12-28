# Recompute a round

Every score, cluster and weight the validator publishes can be recomputed from the round logs.
`ledgerline recompute` imports the same scoring code the validator runs, replays the log and
prints one line per check, then a verdict.

## One command

You need git and [uv](https://docs.astral.sh/uv/getting-started/installation/). No checkout and no
wallet; `--python 3.12` makes uv fetch Python 3.12 if you do not have it:

```bash
uvx --python 3.12 --from "ledgerline[chain] @ git+https://github.com/duongnq2798/ledgerline" ledgerline verify --round 135
```

`ledgerline verify` downloads the round's log, the earlier rounds the mechanism window needs and
`rounds/index.json` from this site's copy (`/data/rounds`), checks each file against the sha256
in the index, then runs `recompute` on them. A missing file or a hash mismatch stops it with exit
2. Leave out `--round` for the newest published round.

From your own clone, pull `main` first: code older than a round's formula stops with exit 2 and
`no weight mechanism for formula ...`.

Add `--chain` to also check the round against testnet netuid 697: the validator's identity, the
seed's hash-chain commitment and the drand pulse the chain stores. It is read-only.

| Your system | What runs |
|---|---|
| Linux or macOS | Everything. The `chain` extra installs bittensor 11.3.8, so the miners' signatures are checked; `--chain` works |
| Windows | bittensor has no Windows wheels. `verify` sets `--skip-signatures` itself and prints a note: signature outcomes are taken from the log, and `--chain` is not available |

Round 135 is the site's specimen round. The [Verify](/verify) page shows recorded runs of this
exact command, with and without `--chain`, both ending in `MATCH`, exit 0.

## The verdict

| Exit | Verdict | Meaning |
|---|---|---|
| 0 | `MATCH` | Every check passed: the log recomputes to the same scores, clusters and weights |
| 1 | `MISMATCH` | A check failed. The line marked `FAIL` names it |
| 2 | error | Input or setup error: a missing file, a bad hash, a wrong path |
| 3 | inconclusive | Not decidable yet: without `--round`, the round whose weights the chain holds now is not published yet |

A `skip` line names a check that could not run and why. It never counts as a pass.

## What is checked

- **The seed:** the hash chain link `H^i(s_i) = s_0`, and that the seed mixes `s_i` with the
  round's drand pulse. With `--chain`, also the anchor `s_0` and schedule the validator committed
  on chain, and the drand pulse the chain stores.
- **Skipped rounds:** they are logged in `missed`, never replayed.
- **Every answer:** the miner's signature (unless skipped), then every field score against the
  logged truth.
- **The state:** the pre-state hash, the post-state, the clusters, the payout and the weights,
  down to the u16 quantization the chain uses.

Not checked, and printed as `skip`:

- `chain_log_hash`: the chain keeps only the latest commitment, which speaks about a newer round
  by the time a round is published.
- `images`: the document images are not re-rendered.

Two logged inputs cannot be verified at all: that a miner gave no answer, and the measured
latency. Both are taken from the log ([Attacks and limits](/docs/mechanism)).

## By hand, from a checkout

```bash
git clone https://github.com/duongnq2798/ledgerline
cd ledgerline
uv sync --extra chain          # Linux/macOS; the chain extra is bittensor 11.3.8
```

Each round's page on this site has a "Check it yourself" recipe that downloads that round, the
published rounds before it back to round i − 49 (the mechanism window) and round i + 1 once it is
published. For round 135 it ends with:

```bash
ledgerline recompute --chain --network test --netuid 697 --public public --round 135
```

On Windows, use Git Bash for the download loop, drop `--chain --network test --netuid 697` and
add `--skip-signatures`.

The same files are on the validator at `http://77.216.230.5:8100/rounds/`. That port is
rate-limited per address.

## Try another formula

`--what-if FORMULA` computes another formula's clusters and weights from a round's logged inputs,
for example how round 213 would have paid under `v1-syn`, before clusters existed:

```bash
uv run ledgerline recompute --public public --round 213 --what-if v1-syn
```

The verdict is then `WHAT-IF`, never `MATCH`: nothing that depends on the formula is compared.
The checks it prints are checks of the log itself, and a `FAIL` among them is exit 1. With
`--chain` it needs `--round`.

## The validator's own check

The validator runs the same `recompute` on each newly published round and stamps its page on
this site `MATCH` or `MISMATCH`. That stamp is self-attestation: the validator checking itself
with its own code. The point of the command above is that you do not have to trust it.
