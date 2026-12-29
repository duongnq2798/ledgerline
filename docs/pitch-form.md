# Ledgerline: submission form text

**This is the text of the first submission, in December 2026, kept as written.** Its figures are from
that time; the current ones are in [JUDGING.md](JUDGING.md).

Three variants of the HackQuest "Project Description" field (300 characters at
most). Counts are Python `len` of the exact text in each block. Live figures (rounds 15 to 184,
156 rounds self-checked `MATCH`, 0 `MISMATCH`) were read on 2026-12-13 between 17:54 and
18:02 UTC from https://ledgerline-subnet.vercel.app/data/rounds/index.json and the
`round-NNNNNN.check.json` files under http://77.216.230.5:8100/rounds/ (rounds 29 to 184 have
one, each `MATCH` for the log's current bytes; rounds 15 to 28 have none).

Demo & Pitch Video Link then: https://youtu.be/90gdTK1DvFQ

## A. Mechanism first

Leads with ground truth by construction and the live record; names the beachhead.

```text
Ledgerline (testnet netuid 697) turns invoice and receipt images into JSON. The validator generates each document from known JSON, so scores are exact and anyone can recompute them. Live: rounds 15-184, 156 self-checked MATCH. Targets: VN accounting firms, forwarders. ledgerline-subnet.vercel.app
```

297 characters.

## B. Bittensor and economics first

For readers who run subnets: why it fits Bittensor and how revenue reaches alpha. The buybacks are labelled as designed, not built.

```text
Bittensor subnet for invoice/receipt extraction, testnet netuid 697. Ground truth by construction: no labels, no LLM judge; identical copies split one share. Planned $0.004/page vs $0.010 at Textract/Azure; gamma and stake-burn buybacks designed. Recompute live rounds: ledgerline-subnet.vercel.app
```

298 characters.

## C. Go-to-market first

Leads with the buyer and the price. "0 MISMATCH" covers the 156 checked rounds (29 to 184); rounds 15 to 28 were never checked.

```text
Ledgerline, netuid 697: invoice/receipt image in, schema JSON out, scored against exact generated truth every 30 min. 156 rounds self-checked MATCH, 0 MISMATCH; demo API live. GTM: VN accounting firms and forwarders keying non-XML documents, $0.004/page planned. ledgerline-subnet.vercel.app/verify
```

298 characters.
