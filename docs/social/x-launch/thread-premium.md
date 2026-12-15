# X thread, Premium version (long posts, bold/italic)

Numbers read 2026-12-14 ~18:30 UTC: rounds 15–251 published (237), 223 checked rounds MATCH (29–251), 0 MISMATCH.
`**bold**` and `_italic_` mark where X Premium formatting is applied in the composer. Images: 1 stamp, 3 flow, 5 terminal.
@opentensor is tagged in 1/6 and 6/6 only, as the hackathon host (no endorsement implied).

## 1/6 (stamp-1600x900.png)

**We built a Bittensor subnet where you don't have to take the scores on trust.**

Ledgerline, testnet netuid 697: miners turn invoice and receipt images into JSON, and anyone can recompute every score and weight from the public logs.

Built for the @opentensor 2026 Bittensor Global Hackathon, Track 1. How it works, and how to check it:

## 2/6

**Exact ground truth. No judges.**

The validator generates each invoice or receipt from a seed, so it holds the exact JSON before any miner sees the image.

No human labels. No LLM judge. Amounts, IDs and dates must match exactly, text is scored by character error rate, and line items are paired with the Hungarian algorithm.

## 3/6 (flow-1600x900.png)

**A seed the validator can't pick.**

Each round's seed mixes a hash chain committed on chain before the round with that round's drand pulse.

Two tempos later the full log goes public: seed inputs, every signed answer, every field score, the clusters, the weights.

## 4/6

**Copies share one paycheck.**

Our live test fleet runs one miner and four copiers, each on its own coldkey.

Three copy it, up to case and spacing: linked by identical answers.
The fourth blanks a field at times: linked because it repeats the original's rare mistakes (a likelihood-ratio test).

_5 hotkeys, 1 share._

## 5/6 (terminal-1600x900.png)

**237 rounds published. 223 checked. 223 MATCH.**

After each recent round, the validator runs the same public recompute anyone can run. 0 MISMATCH so far.

The recipe is one copy-paste:
https://ledgerlinesubnet.com/verify

## 6/6

**Try it, break it, mine it.**

Leaderboard and round pages: https://ledgerlinesubnet.com
Code (MIT): https://github.com/duongnq2798/ledgerline
Demo (5 min): https://youtu.be/Be1WdSiw2XY
Miner guide (about 30 min, no GPU): https://github.com/duongnq2798/ledgerline/blob/main/docs/mining.md

Built solo for the @opentensor 2026 Bittensor Global Hackathon, Track 1. Testnet only.

#Bittensor #TAO
