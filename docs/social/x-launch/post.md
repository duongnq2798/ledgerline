# X launch thread: Ledgerline on testnet (draft)

Platform: X. Goal: launch + invite readers to verify. Language: English.
Numbers read live on 2026-12-13 between 13:25 and 13:33 UTC: rounds 15–175 published (161, `https://ledgerline-subnet.vercel.app/data/rounds/index.json`), 147 rounds MATCH (29–175, the `round-NNNNNN.check.json` files under `http://77.216.230.5:8100/rounds/`), 0 MISMATCH. The stamp and terminal images show round 135, the site's specimen round: self-check 29 ok / 2 skip / 0 fail (`round-000135.check.json`); a published round's check does not change. **Refresh the round and MATCH counts right before posting**, and re-render the stamp image if they change (`render.py` steps below).

Brand voice applied: the site's "audit ledger" voice — plain, specific, no hype words; claims limited to what the logs show. Copy detection is described only for what runs live: identical copies, and the `noisy` copier linked by the statistical (LLR) rule from round 133 (`docs/evidence/plan7/replay.md`). Copies of a near-perfect miner that add small changes are a known gap (README, "For judges"), so the thread claims nothing about them.

## 1/6

```
We built a Bittensor subnet where you don't have to take the scores on trust.

Ledgerline, testnet netuid 697: miners turn invoice and receipt images into JSON, and anyone can recompute every score and weight from the public logs.

How it works, and how to check it 👇
```

Image: `stamp-1600x900.png` (1600×900). Alt text: Dark card. Headline: Don't take the scores on trust. Recompute them. A green stamp reads MATCH, round 135, 29 checks OK. Stats: 161 rounds published, 147 of 147 checked rounds MATCH, 0 mismatch. Link: ledgerline-subnet.vercel.app/verify.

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

Image: `flow-1600x900.png` (1600×900). Alt text: Five steps of a Ledgerline round: Seed (on-chain hash chain plus drand pulse), Generate (8 invoices and receipts with exact JSON truth), Extract (miners return signed JSON), Score (amounts exact; linked copies split one share), Recompute (anyone replays the public logs: MATCH).

## 4/6

```
Our copies share one paycheck.

Live test fleet: one miner, four copiers, each on its own coldkey. Three copy it, up to case and spacing: linked by identical answers. The fourth blanks a field at times: linked as it repeats the original's rare mistakes. 5 hotkeys, 1 share.
```

## 5/6

```
161 rounds published so far. After each recent one, the validator runs the same public recompute anyone can run.

Every checked round, 147 of them, came back MATCH. 0 MISMATCH.

The recipe is one copy-paste:
https://ledgerline-subnet.vercel.app/verify
```

Image: `terminal-1600x900.png` (1600×900). Alt text: Excerpt of the ledgerline recompute output for round 135 on testnet netuid 697 (29 checks ok, 2 skipped, 0 failed): chain_link ok, chain_log_hash skipped, chain_drand ok, signatures ok (80 responses), images skipped, rescore, payout and u16 ok, ending in MATCH.

## 6/6

```
Live leaderboard and round pages: https://ledgerline-subnet.vercel.app
Code (MIT): https://github.com/duongnq2798/ledgerline

Built solo for the 2026 Bittensor Global Hackathon, Track 1.

#Bittensor #TAO
```

## Posting notes
- X lengths (each URL counted as 23, the emoji as 2; limit 280): 1/6 268, 2/6 221, 3/6 252, 4/6 273, 5/6 231, 6/6 172. Recount after any edit.
- Post 1/6 carries the stamp image; 3/6 the flow; 5/6 the terminal. Alt text is above (X allows 1,000 characters).
- Hashtags: two only (#Bittensor #TAO) in the last post; X reach drops with hashtag blocks.
- Optional tags (check the handles first; none were verified here): the hackathon host and HackQuest accounts, in the last post.
- Pin the thread; reply to it later with the demo video once recorded.
- Re-render images: `uv run --offline python docs/social/x-launch/render.py docs/social/x-launch` with Playwright's Chromium (the script loads each `*-1600x900.html` at 1600×900 and screenshots it). Fonts load from `site/assets/fonts` (OFL).
