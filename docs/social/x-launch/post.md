# X launch thread: Ledgerline on testnet (draft)

Platform: X. Goal: launch + invite readers to verify. Language: English.
Numbers read live on 2026-12-12 09:48 UTC: rounds 15–120 published (106), 92 rounds MATCH (29–120), 0 MISMATCH, round 120 self-check 29 ok / 2 skip / 0 fail. **Refresh them right before posting** (`http://77.216.230.5:8100/rounds/index.html`, the newest `round-NNNNNN.check.json`), and re-render the stamp image if they change (`render.py` steps below).

Brand voice applied: the site's "audit ledger" voice — plain, specific, no hype words; claims limited to what the logs show. Copy detection is described only for identical copies (perturbed copies of a near-perfect miner are a known gap; see `.superpowers/sdd/2026-12-12-submission/mechanism-review.md`).

## 1/6

```
We built a Bittensor subnet where you don't have to take the scores on trust.

Ledgerline, testnet netuid 697: miners turn invoice and receipt images into JSON, and anyone can recompute every score and weight from the public logs.

How it works, and how to check it 👇
```

Image: `stamp-1600x900.png` (1600×900). Alt text: Dark card. Headline: Don't take the scores on trust. Recompute them. A green stamp reads MATCH, round 120, 29 checks OK. Stats: 106 rounds published, 92 of 92 checked rounds MATCH, 0 mismatch. Link: ledgerline-subnet.vercel.app/verify.

## 2/6

```
The validator generates each document from a seed, so it holds the exact answer before any miner sees it.

No human labels. No LLM judge. Amounts must match exactly, and line items are paired with the Hungarian algorithm.
```

## 3/6

```
The seed is not the validator's choice. It mixes a hash chain committed on chain before the round with that round's drand pulse.

Two tempos later the full log goes public: seed inputs, every signed answer, every field score, the clusters, the weights.
```

Image: `flow-1600x900.png` (1600×900). Alt text: Five steps of a Ledgerline round: Seed (on-chain hash chain plus drand pulse), Generate (8 invoices and receipts with exact JSON truth), Extract (miners return signed JSON), Score (amounts exact; identical copies split one share), Recompute (anyone replays the public logs: MATCH).

## 4/6

```
Identical copies share one paycheck.

In our live test fleet, one miner and three copiers, each on its own coldkey, are linked because their answers are identical once whitespace and case are normalized. The four hotkeys split one share and earn what one hotkey would.
```

## 5/6

```
106 rounds published so far. After each one, the validator runs the same public recompute anyone can run.

Every checked round, 92 of them, came back MATCH. 0 MISMATCH.

The recipe is one copy-paste:
https://ledgerline-subnet.vercel.app/verify
```

Image: `terminal-1600x900.png` (1600×900). Alt text: Excerpt of the ledgerline recompute output for round 120 on testnet netuid 697 (29 checks ok, 2 skipped, 0 failed): chain_link ok, chain_log_hash skipped, chain_drand ok, signatures ok (72 responses), images skipped, rescore, payout and u16 ok, ending in MATCH.

## 6/6

```
Live leaderboard and round pages: https://ledgerline-subnet.vercel.app
Code (MIT): https://github.com/duongnq2798/ledgerline

Built solo for the 2026 Bittensor Global Hackathon, Track 1.

#Bittensor #TAO
```

## Posting notes
- Post 1/6 carries the stamp image; 3/6 the flow; 5/6 the terminal. Alt text is above (X allows 1,000 characters).
- Hashtags: two only (#Bittensor #TAO) in the last post; X reach drops with hashtag blocks.
- Optional tags (check the handles first; none were verified here): the hackathon host and HackQuest accounts, in the last post.
- Pin the thread; reply to it later with the demo video once recorded.
- Re-render images: `uv run --offline python docs/social/x-launch/render.py docs/social/x-launch` with Playwright's Chromium (the script loads each `*-1600x900.html` at 1600×900 and screenshots it). Fonts load from `site/assets/fonts` (OFL).
