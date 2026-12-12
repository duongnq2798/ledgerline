# Ledgerline: submission form text

Three ready-to-paste variants of the HackQuest "Project Description" field (300 characters at
most). Counts are Python `len` of the exact text in each block. Live figures (rounds 15 to 119,
91 rounds self-checked `MATCH`, 0 `MISMATCH`) were read on 2026-12-12 at 09:33 UTC from
https://ledgerline-subnet.vercel.app/data/rounds/index.json and
http://77.216.230.5:8100/rounds/index.html. Refresh the round and MATCH counts from those two
files before submitting, and recount.

## A. Mechanism first

Leads with ground truth by construction and the live record; names the beachhead.

```text
Ledgerline (testnet netuid 697) turns invoice and receipt images into JSON. The validator generates each document from known JSON, so scores are exact and anyone can recompute them. Live: rounds 15-119, 91 self-checked MATCH. Targets: VN accounting firms, forwarders. ledgerline-subnet.vercel.app
```

296 characters.

## B. Bittensor and economics first

For readers who run subnets: why it fits Bittensor and how revenue reaches alpha. The buybacks are labelled as designed, not built.

```text
Bittensor subnet for invoice/receipt extraction, testnet netuid 697. Ground truth by construction: no labels, no LLM judge; identical copies split one share. Planned $0.004/page vs $0.010 at Textract/Azure; gamma and stake-burn buybacks designed. Recompute live rounds: ledgerline-subnet.vercel.app
```

298 characters.

## C. Go-to-market first

Leads with the buyer and the price. "0 MISMATCH" covers the 91 checked rounds (29 to 119); rounds 15 to 28 were never checked.

```text
Ledgerline, netuid 697: invoice/receipt image in, schema JSON out, scored against exact generated truth every 30 min. 91 rounds self-checked MATCH, 0 MISMATCH; demo API live. GTM: VN accounting firms and forwarders re-keying non-XML documents, $0.004/page planned. ledgerline-subnet.vercel.app/verify
```

300 characters.
