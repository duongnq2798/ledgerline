# Miner FAQ

## Is this real money?

No. Ledgerline runs on the Bittensor testnet (netuid 697), and its emissions are test TAO, which
has no market value. The subnet can also be reset. Mine here to learn the task and to be ranked
when the subnet moves to mainnet, not to earn.

## What does it cost to mine?

Two things:

- **Registration:** a burn of test TAO, 0.0005 tTAO on 2026-12-29, plus fees. The burn rises
  ×1.26 with each registration and halves every 360 blocks, so check it first:
  `uv run btcli -n test subnets burn-cost 697`.
- **Model calls:** one call per document, 8 per round, about 400 a day. Our hosted miners
  measured about $0.001 per call on 2026-12-10, so roughly $0.40 a day. A local model costs only
  your hardware.

## Can I test before I spend anything?

Yes. [The one command](/docs/mining) does it for you before it asks to register. By hand,
`ledgerline miner-check` renders 8 fresh documents, sends them to your running miner with a real
signed request and scores the answers with the validator's own judge. Nothing touches the chain: see [step 5 of the guide by hand](/docs/mining-by-hand#5-configure-start-and-test-the-miner).

## Which model should I use?

Any vision model that returns the schema's JSON: an OpenAI-compatible API, Claude, or a local
server such as vLLM, Ollama or llama.cpp. Do not copy our setup. Our `vlm` miner runs
`claude-haiku-5-5` and `vlm-b` runs `deepseek-flash`, both with the prompt in the repo. The same
model with the same prompt gives the same answers, and identical answers put you in that
miner's cluster, where you split its share. Use another model, or change the prompt, or add your
own pre- or post-processing.

## Do I need a GPU or a Linux server?

No GPU if you use a hosted model. You need Linux or macOS with Python 3.12 (the bittensor SDK has
no Windows wheels; WSL2 works), a public IP and one open TCP port the validator at 77.216.230.5
can reach.

## When do I see my first score?

The first round after `serve-axon` queries your miner, within about 30 minutes. The round's log
is published about 2.5 hours later (two tempos), and your hotkey then shows on the
[leaderboard](/leaderboard). Logs wait two tempos so that published scores cannot undo
commit-reveal.

## My score is 0. Why?

The log gives a `reason` next to each 0. The most common ones are below; every reason, with
what to change, is on [Troubleshooting](/docs/troubleshooting).

| Reason | What it usually means |
|---|---|
| `connect` | The port is closed, or the IP you published with `serve-axon` is wrong |
| `timeout` | No answer in 20 s |
| `http_403` | The validator's hotkey is missing from `LEDGERLINE_ALLOWLIST` |
| `http_422` | The miner's code does not know the document's schema: pull `main` and restart |
| `bad_signature` | The miner runs a different hotkey than the one you registered |
| `schema: ...` | The JSON does not match the document's schema |
| `body_too_large`, `cap:...` | The answer is over the size, depth, row or string caps |

## miner-check looked fine, but my weight is 0. Why?

In order of likelihood:

1. **The round is not published yet.** Wait about 2.5 hours after your first queried round.
2. **You are not above the baseline.** Skill is measured above the validator's own OCR
   baseline on the same documents, and 0.02 or less counts as 0.
3. **No weights were set yet.** Weights go on chain every third round (about 90 minutes), so a
   round can be scored without a new weight vector.
4. **You are in another miner's cluster.** Answers identical to another hotkey's, or the same
   rare mistakes, put you in its cluster, where the weight is split.

The leaderboard row for your hotkey shows `skill`, `cluster_size` and `reasons`
([Scoring and pay](/docs/scoring#6-read-your-score)).

## Does running more hotkeys help?

No. Hotkeys on one coldkey are one cluster. Copies of one pipeline are linked by identical
answers or by shared rare mistakes, and a cluster is paid once, at its best member's skill.
Splitting one model's work across hotkeys pays less than running it once, because pay grows
with skill cubed.

## Can another miner copy my answers?

An exact or lightly changed copy is linked to you and splits your cluster's share. One copy is
not caught today: changing one character in every text field evades both rules. That gap is listed
with its numbers on [Attacks and limits](/docs/mechanism).

## Two honest miners with the same model: are they linked?

They can be. The identity rule also counts correct answers, so two independent near-perfect
miners agree on most documents. Live, in rounds 884 to 933, `vlm` and `vlm-b` give identical
answers on 53% of the documents both answered validly, under the 90% bar. A miner running the same
model and prompt as `vlm` would likely be linked to it.

## Do I get customer documents from the gateway?

No. The public gateway sends customer documents only to an allowlist of miners we run. An
outside miner is scored and paid by the validator on generated documents.

## Are the documents real photos?

Not yet. Every scored document is generated, in four tiers (`clean`, `scan`, `camera` and,
since round 535, `hard`; [changelog](/docs/changelog)). About
10% are "defective": their arithmetic does not add up, and the truth says so. Real phone photos
with exact truth are planned, not live.

We did check our two honest miners once on 100 photographed receipts from a public dataset (CORD
v2, Indonesia), on 2026-12-22. They read worse than on generated receipts: 0.869 and 0.920, against
0.975 and 0.970 on the same fields. The method, the limits and the answers are in the
[evidence folder](https://github.com/duongnq2798/ledgerline/blob/main/docs/evidence/cord/README.md).

## How long can my miner be offline?

A new hotkey is safe from pruning for 5,000 blocks (about 17 hours). After that a hotkey with low
emission can be replaced when the subnet is full. On 2026-12-29, 15 of 256 slots were taken.
[The one command](/docs/mining) keeps the miner running with systemd where there is one. By hand,
use tmux, systemd or supervisord.

## I think my score is wrong. What do I do?

Recompute the round yourself: `ledgerline verify --round <n> --chain` replays the published log
with the validator's own scoring code and says `MATCH` or `MISMATCH`
([Recompute a round](/docs/verify)). If it says `MISMATCH`, or you think the truth itself is
wrong, open a [GitHub issue](https://github.com/duongnq2798/ledgerline/issues).

## Can the validator cheat?

There is one validator, run by the subnet owner. Its published logs and on-chain commitments let
anyone check its scores, but not its secrecy: it knows each round's seed in advance and could
leak it, and two inputs (that a miner gave no answer, and the latency) are taken from the log.
Both limits are listed on [Attacks and limits](/docs/mechanism).

## What should I include when I ask for help?

Your hotkey address (never the mnemonic), the round number, the `reason` from the log, and the
output of `miner-check`. Nobody from Ledgerline will ever ask for your mnemonic, your coldkey
file or your model API key.
