# A round against 16, 64 and 256 miners

In each round the Ledgerline validator makes 8 document images and sends all of them to every miner.
It scores the answers against the known truth and against a plain OCR program (the baseline), and it
links miners that look like copies of each other, using the last 50 rounds. Can one validator do that
for a full subnet? A Bittensor subnet normally has up to 256 slots, so we tried 256 miners.

**On one machine with simulated miners, yes: a round took about 5 minutes, and rounds are 30 minutes
apart.** We have not tested this many miners over the internet.

Measured on 2026-12-24 on GitHub's runners (4 CPUs) by
[`scripts/scale_bench.py`](../../../scripts/scale_bench.py), two rounds at each size
([run 51626556666](https://github.com/duongnq2798/ledgerline/actions/runs/51626556666)). One miner of
each size never answers in time; every other request was answered and scored.

| Second round of the run | 16 miners | 64 miners | 256 miners |
| --- | --- | --- | --- |
| Whole round | 93 s | 107 s | 310 s |
| Render the documents and run the baseline | 14 s | 15 s | 8.7 s |
| Query every miner | 78 s | 78 s | 78 s |
| Link copies and compute weights | 0.4 s | 11 s | 217 s |
| Build requests, score, write and publish the log | 0.7 s | 2.0 s | 6.1 s |
| Requests answered and scored | 120 of 128 | 504 of 512 | 2,040 of 2,048 |
| Answer time beyond the simulated wait, 99th percentile | 0.03 s | 0.20 s | 0.39 s |
| Documents sent | 16 MB | 52 MB | 186 MB |
| Round log | 0.10 MB | 0.31 MB | 1.33 MB |

Peak memory, the browser that renders the documents included: 955, 986 and 1,342 MB.

GitHub gives each job the machine it has: the 64-miner job got an AMD EPYC 7763, the other two a newer
AMD EPYC 9V45, so do not compare the columns too closely. An earlier run the same day had no silent
miner and fewer mistakes than live miners make. On the older EPYC 7763, its 256-miner round took
362 s, 295 s of it linking copies (`first-run-256.json`). We have not run the harder load on the
older machine.

## What limits it

- **Linking copies** is 70% of the round at 256 miners. It compares every pair of miners over 400
  documents, and each comparison also looks at what the other miners answered. In the earlier run, on
  one CPU model, 64 to 256 miners meant 16 times the pairs and 34 times the time. It uses one CPU
  core, so more cores do not help.
- **The time limit.** The validator stops itself if a round runs longer than 15 minutes (a setting,
  `LEDGERLINE_POLL_DEADLINE_S`). A machine much slower than these would hit that in every round, and
  set no weights until the limit is raised.
- **Checking a round** repeats the linking and needs the logs of 50 rounds, about 66 MB at 256 miners.
  We did not time a recompute at this size.
- **A slow miner** holds the query for up to 80 s: 8 documents, two at a time, 20 s each. That is the
  78 s in the table. When every miner answered, the query took 29 s.
- **Upload.** The first two documents go to all miners together, about 46 MB at 256 miners, and
  sending counts against each request's 20 s. A slow uplink would cause timeouts this test cannot show.

## What is real, and what is not

- Real: the validator code, the documents, the OCR baseline, an HTTP server and an sr25519 key per
  miner, signed requests and answers, scoring, the 50-round window, the weights and the round log.
- The chain is in memory. A live round also waits a block or two (12 s each) to send its commitment,
  and again for the weights.
- The network is one machine, with no distance and no bandwidth limit. The miners share its 4 CPUs.
- A miner's model is a wait of 2 to 8 seconds. Its answer has mistakes: 0.166 of the fields wrong
  at 256 miners, against 0.150 in live rounds 658 to 707, and mostly in the same fields.
- The earlier rounds of the window were made by the same scorer, without HTTP.
- No two miners share a coldkey or an address.

The live subnet had 11 queried miners on 2026-12-24, on a different, shared server that we did not test
at this size. This is a load test, not a record of the network.

Run it: `uv run python scripts/scale_bench.py --miners 64` on Linux, after
[the setup](../../DEVELOPMENT.md).
