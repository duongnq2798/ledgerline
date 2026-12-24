# The outside miner's record (uid 14)

Netuid 697 on testnet, read from the published logs on 2026-12-24, rounds 277 to 700. The
subnet's owner does not run this miner: it is served from its own host, and its hotkey
`5ERCDMWNsPvRKfmVk8Pk4xkuQ5EXmAynavpbmzHtakJw2Q1u` is in no list of ours.

**For 76 rounds in a row, 443 to 518, its share of the miner weight was larger than that of every
miner we run put together:** 55% to 61%, 60% on average. The validator computes weights every round
and sets them on chain every third one: 25 of those 76.

| Rounds | What happened |
|---|---|
| 277 | First round on the board: 8 of 8 documents answered, 21% of the miner weight |
| 277 to 442 | Among the best-paid miners, at 9% to 21%, with failures in rounds 315, 328, 329, 337 and 393 |
| **443 to 518** | **Best paid, at 55% to 61%** |
| 516 and 518 | 2 and 5 of its 8 answers were HTTP 500 |
| 519 to 537 | Every answer HTTP 500; its share fell to zero by round 527 |
| 538 to 547 | Answering all 8 again; its share grew back to 5% |
| 548 | 3 of 8 answers HTTP 500 |
| 549 to 700 | Every answer HTTP 500. We do not know why: its server's log is not public |

## Was it only that our miners were down?

No. In rounds 443 to 518 our two honest miners answered all 8 documents in all but 3 rounds (`vlm`
7 in round 471 and 4 in round 495; `vlm-b` 7 in round 483).

It was not far better either. In rounds 443 to 515, before it began to fail, the mean document
scores are nearly equal: 0.975 for uid 14, 0.976 for `vlm` and 0.972 for `vlm-b`. Pay follows rank
on the skill measured over a window of rounds, so do not read the share as "60% better".

## Limits

- One outside miner, on testnet, where the pay has no market value.
- It has answered nothing correctly since round 548.
- It was scored on generated documents.

## Check it

Recompute one of the rounds it won, with no wallet:

```bash
uv run ledgerline verify --round 496
```

It prints `MATCH`, with uid 14's hotkey alone in the cluster marked `winner pool`. We ran it on
2026-12-24.

[rounds.csv](rounds.csv) has every round: the share, the valid answers, the mean score and the
errors, beside our two miners' in the same round. To rebuild it, download the logs and read them:

```bash
uv run python scripts/site_record.py
uv run python scripts/outside_miner.py --hotkey 5ERCDMWNsPvRKfmVk8Pk4xkuQ5EXmAynavpbmzHtakJw2Q1u
```
