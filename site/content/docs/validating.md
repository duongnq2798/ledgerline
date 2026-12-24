# Run a validator

> **Today there is one validator on netuid 697: ours.** It runs on the subnet owner's hotkey
> `5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV` (uid 0). A second validator is on the
> [roadmap](/docs/roadmap), not live. This page explains what the validator does and how it is
> run, so you can check it, and so a second operator knows what running one takes.

## What the validator does each round

A round starts every 600 drand rounds (about 30 minutes; the interval is committed on chain in
the anchor).

1. **Seed.** It takes the next value `s_i` of its hash chain, whose anchor `s_0` it committed on
   chain before round 1, and mixes it with the drand pulse the chain stores for the round:
   `seed_i = SHAKE256(s_i, pulse)`.
2. **Documents.** The seed generates 8 documents with their exact JSON truth, rendered by
   headless Chromium in three tiers (four under `v5-hard-docs`, live since round 535).
3. **Query.** It sends the same 8 documents to every miner, signed with its hotkey (`btauth/1`),
   with a 20 s timeout and at most 2 requests in flight per miner.
4. **Score.** It scores each signed answer against the truth, updates each miner's moving
   average and skill, and computes clusters and the payout ([Scoring and pay](/docs/scoring)).
5. **Commit.** It commits three fields on chain: the anchor `s_0`, the schedule, and
   `sha256(prev_log_hash ‖ state_hash)`.
6. **Weights.** In the first round that ends a full tempo (360 blocks) after the last time, it sets
   weights by commit-reveal. At 30 minutes a round, that is every third round.
7. **Publish.** It writes the round log and publishes it two tempos later, so published scores
   cannot undo commit-reveal.
8. **Self-check.** A separate `selfcheck` process runs `recompute` on each newly published round
   and writes its `MATCH` or `MISMATCH` page.

## What it needs

- Linux, Python 3.12, and Chromium through Playwright (`uv run playwright install chromium`).
- A hotkey with a **validator permit** on the subnet. Ours is the owner hotkey, which held a
  permit from the subnet's creation. A new hotkey needs enough stake to get one.
- The `chain` and `ocr` extras: `uv sync --extra chain --extra ocr` (bittensor, and RapidOCR
  for the baseline it scores every round).
- A public address for the log server (port 8100 on ours), so anyone can download the logs.

## Configuration

The validator reads its settings from an env file: [deploy/env/validator.env.example](https://github.com/duongnq2798/ledgerline/blob/main/deploy/env/validator.env.example)
documents every setting, with its limits. The main ones:

| Setting | What it is |
|---|---|
| `LEDGERLINE_WALLET_NAME`, `LEDGERLINE_WALLET_HOTKEY`, `LEDGERLINE_WALLET_PATH` | The validator's wallet |
| `LEDGERLINE_NETWORK`, `LEDGERLINE_NETUID` | `test` and `697` |
| `LEDGERLINE_DATA_DIR`, `LEDGERLINE_PUBLIC_DIR` | Private state, and the published logs. Keep them apart |
| `LEDGERLINE_ROUND_DELTA` | drand rounds per round, 100 to 7200. Read only by `validator init`, which commits it in the anchor. Ours is 600 (30 minutes) |
| `LEDGERLINE_FORMULA` | The formula id. A change takes effect on the next round after a restart and is logged as `formula_change` |
| `LEDGERLINE_EXCLUDE_HOTKEYS` | Hotkeys never queried and never weighted, such as the validator's own other hotkeys |

## Start it

```bash
set -a; . ./validator.env; set +a
uv run ledgerline validator init    # creates the hash chain and commits the anchor s_0 on chain
uv run ledgerline validator run     # runs rounds until stopped
```

`validator init` writes a private `secret.bin`: whoever holds it knows every future seed. Ours
runs under supervisord with `serve-public` (the log server) and `selfcheck`; the template is
[deploy/supervisord.conf.template](https://github.com/duongnq2798/ledgerline/blob/main/deploy/supervisord.conf.template)
and the full runbook is [deploy/README.md](https://github.com/duongnq2798/ledgerline/blob/main/deploy/README.md).

## Is it running?

`data/heartbeat.json` is rewritten on every poll, with `last_round`, `last_ok_poll`,
`consecutive_failures` and `last_error`. A process that is running is not enough: `last_round`
must advance once per round.

| Exit | Cause | What happens |
|---|---|---|
| 1 | An RPC outage, a chain failure, a poll over the watchdog limit (15 minutes by default), any crash | supervisord restarts it; the round journal resumes the round |
| 2 | Bad config, a wallet that does not load, or another validator process holding `data/.lock` | It stays stopped until fixed |
| 3 | A data problem: a corrupt round journal, no committed anchor, or state from another anchor | It stays stopped until fixed |

## What a second validator would change

- **Its own seeds.** A second validator would commit its own anchor and generate its own
  documents, so no single party would know every round's truth in advance. That removes the
  single trust root ([Attacks and limits](/docs/mechanism), row 15).
- **Consensus.** With one validator, Yuma consensus has one input and clipping never acts. With
  two, a validator whose weights disagree with the stake-weighted majority is clipped.
- **Liquid alpha** is off today, and the plan is to turn it on when a second validator registers.

Want to run the second validator? Open a [GitHub issue](https://github.com/duongnq2798/ledgerline/issues).
