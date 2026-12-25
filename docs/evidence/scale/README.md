# A round against 16, 64 and 256 miners

In each round the Ledgerline validator makes 8 document images and sends all of them to every miner.
It scores the answers against the known truth and against a plain OCR program (the baseline), and it
links miners that look like copies of each other, using the last 50 rounds. Can one validator do that
for a full subnet? A Bittensor subnet normally has up to 256 slots, so we tried 256 miners.

**On one machine with simulated miners, yes: a round took about 6 minutes, and rounds are 30 minutes
apart.** We have not tested this many miners over the internet.

Measured on 2026-12-24 (UTC) on GitHub's runners, the machines that run our tests, by
[`scripts/scale_bench.py`](../../../scripts/scale_bench.py), two rounds at each size
([run 51635493757](https://github.com/duongnq2798/ledgerline/actions/runs/51635493757)). Every size got
the same documents and the same processor model (Intel Xeon 6975P-C, 4 CPUs). The scoring formula was
the one live that day, `v5-hard-docs`. One miner of each size never answers in time; every other
request was answered and scored.

| Second round of the run | 16 miners | 64 miners | 256 miners |
| --- | --- | --- | --- |
| Whole round | 95 s | 104 s | 356 s |
| Render the documents and run the baseline | 17 s | 16 s | 16 s |
| Query every miner | 78 s | 78 s | 78 s |
| Link copies and compute weights | 0.3 s | 8.1 s | 252 s |
| Build requests, score, write and publish the log | 0.5 s | 2.2 s | 8.8 s |
| Requests answered and scored | 120 of 128 | 504 of 512 | 2,040 of 2,048 |
| Answer time beyond the simulated wait, 99th percentile | 0.09 s | 0.10 s | 0.45 s |
| Documents sent | 16 MB | 66 MB | 262 MB |
| Round log, the public record of the round | 0.10 MB | 0.37 MB | 1.43 MB |

Peak memory, the browser that renders the documents included: 972, 1,022 and 1,349 MB (sampled once a
second). The first round at 256 miners was lighter: 343 s and 234 MB.

Two earlier runs the same day, on other processors and with other documents, took 362 s
([run 1](https://github.com/duongnq2798/ledgerline/actions/runs/51619600978), no silent miner and fewer
mistakes per answer) and 310 s
([run 2](https://github.com/duongnq2798/ledgerline/actions/runs/51626556666)) in the second round at 256
miners. Their files are in [`earlier/`](earlier/).

## What limits it

- **Linking copies** is 71% of the round at 256 miners. It compares every pair of miners over 400
  documents, and each comparison also looks at what the other miners answered: from 64 to 256 miners
  there are 16 times the pairs, and it took 31 times as long. It uses one CPU core, so more cores do
  not help.
- **The time limit.** The validator stops itself if a round runs longer than 15 minutes (a setting,
  `LEDGERLINE_POLL_DEADLINE_S`). A machine much slower than this one would hit that in every round,
  and set no weights until the limit is raised.
- **Checking a round.** Anyone can recompute a published round. That repeats the linking and needs the
  logs of 50 rounds, about 72 MB at 256 miners. Our own self-check gives up after 10 minutes. We did
  not time a recompute at this size.
- **Upload.** The first two documents go to all miners at once: 72 MB in this round at 256 miners. A
  miner refuses a request that arrives more than 10 s after it was signed, so that needs about
  57 Mbit/s. On a slower uplink good miners would score 0. This test cannot show that.
- **A slow miner** holds the query for up to 80 s: 8 documents, two at a time, 20 s each. That is the
  78 s in the table. In run 1, where every miner answered, the query took 29 s.

## What is real, and what is not

- Real: the validator code, the documents, the OCR baseline, an HTTP server and an sr25519 key per
  miner, signed requests and answers, scoring, the 50-round window, the weights and the round log.
- The chain is in memory. A live round also waits a block or two (12 s each) to put a fingerprint of
  its records on chain, and again in the rounds that set weights.
- The network is one machine, with no distance and no bandwidth limit. The miners share its 4 CPUs.
- A miner's model is a wait of 2 to 8 seconds. Its answer has mistakes: 0.166 of the fields wrong
  at 256 miners. In live rounds 658 to 707 the average was 0.150, most of it from our own test miner
  that answers at random; without that one it was 0.041. Some fields are harder than others, so the
  simulated miners tend to miss the same ones.
- No simulated miner copies another, and none share an owner's wallet (coldkey) or an address, so no
  pair was linked. This measures how long the search for copies takes, not whether it finds them.
- The earlier rounds of the window were made by the same scorer, without HTTP.

The live subnet had 11 queried miners on 2026-12-24, on a different, shared server that we did not test
at this size. This is a load test, not a record of the network.

Run it: `uv run python scripts/scale_bench.py --miners 64` on Linux, after
[the setup](../../DEVELOPMENT.md).
