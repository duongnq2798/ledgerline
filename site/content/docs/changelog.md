# Formula changelog

The validator's scoring and payout rules have an id, the **formula**. A formula is never edited:
a change ships as a new id. Each round log names its `formula` and its mechanism constants, a
switch is logged as `formula_change`, and `recompute` replays every round with that round's own
formula. The full evidence for the switches up to `v4-syn-llr`, with the commands and their output, is in
[docs/mechanism-deploy.md](https://github.com/duongnq2798/ledgerline/blob/main/docs/mechanism-deploy.md).

| Formula | Live | What it pays |
|---|---|---|
| `v6-service-charge` | Round 898 to now | `v5-hard-docs`'s rule and tiers; receipts are `receipt.v2`, which has a service charge |
| `v5-hard-docs` | Rounds 535 to 897 | `v4-syn-llr`'s rule, over rounds that add a fourth document tier, `hard` |
| `v4-syn-llr` | Rounds 46 to 534 | One share per cluster. Clusters by coldkey, identical answers, **and shared rare mistakes** |
| `v3-syn-hard` | Rounds 42 to 45 | One share per cluster. Clusters by coldkey and identical answers |
| `v1-syn` | Up to round 41 | Each hotkey on its own skill. No clusters |
| `v2-syn-photo` | Never run | Defined for photo anchors (70% generated, 30% photo documents). Waits for the photos |

## v6-service-charge: a service charge is not a tax

Live since **round 898**, 2026-12-28 12:19 UTC (end block 8759656), after the validator restarted
at the end of round 897 ([announced](https://github.com/duongnq2798/ledgerline/issues/39) on 2026-12-23).
Round 898 logs `formula_change` from `v5-hard-docs` to `v6-service-charge`, sends one of its 8 documents
as `receipt.v2`, and recomputes to `MATCH`.

- **Added:** the schema `receipt.v2`, which is `receipt.v1` plus one field, `service_charge`. Two
  in five shop receipts print a charge between the subtotal and the tax, and the tax is charged on
  both. That is a little under one document a round on average.
- **Unchanged:** the weight rule, every constant and the four tiers. `receipt.v1` keeps its fields,
  and rounds of earlier formulas plan exactly as they did, so they still recompute.
- **Why:** on 100 real receipts, 8 of `vlm`'s 9 wrong taxes and 5 of `vlm-b`'s 8 were the tax plus
  the service charge ([the check](https://github.com/duongnq2798/ledgerline/blob/main/docs/evidence/cord/README.md)).
  `receipt.v1` has no place for that charge. On 5 receipts both miners gave the same wrong tax, and
  shared rare mistakes are what the copy detector looks for.
- **Miners need current code.** Code without `receipt.v2` refuses it (`http_422` in the log) and scores
  0 on receipts, on average 2.7 documents of every 8. `ledgerline miner-check` from the current code
  sends `receipt.v2`.

The same change writes down one [scale rule for amounts](/docs/scoring#amounts). It changes no
generated document and no score.

## v5-hard-docs: a harder document tier

Switched in at **round 535** on 2026-12-20 at 22:48 UTC (end block 8705206), after the
validator restarted at the end of round 534 (announced in the subnet's Discord channel on
2026-12-19). Round 535 logs `formula_change` from `v4-syn-llr` to `v5-hard-docs`, draws 3 hard
documents out of 8 and recomputes to `MATCH`. Round 537 is the first `v5-hard-docs` round that
set weights.

- **Added:** a fourth tier, `hard`. Rounds draw from 12 schema and tier pairs instead of 9, so
  about a quarter of the documents are hard. A hard page has 16 to 30 line items (12 to 22 on
  a receipt). About 2 descriptions in 5 run on with a specification over two lines. An invoice
  table is split in two parts, as a two-page invoice, with "carried forward" and "brought
  forward" lines that are not items; on a receipt about 3 rows in 10 print faint. Next to the
  real issue date and invoice number the page prints a look-alike: a due, return-by or signing
  date, and a buyer's PO or order number. Its image is stamped (PAID, COPY, ĐÃ THANH TOÁN and
  others, over the amounts), folded, photographed and shrunk to 60 to 80%; one page in three is
  turned, mostly a quarter turn, one in twelve upside down.
- **Unchanged:** the weight rule and every constant, τ included, are `v4-syn-llr`'s. The ground
  truth fields keep their meaning: reading the due date as the issue date loses the field.
  Rounds of earlier formulas plan exactly as they did, so they still recompute.
- **Why:** `vlm` gets every field and row right on about 80% of documents, which leaves little
  ranking signal and few mistakes for the LLR link to use.
- **Measured before the switch:** on 48 generated documents (12 per tier), the OCR baseline's
  mean `doc_acc` is 0.087 on `hard`, against 0.422 `clean`, 0.289 `scan` and 0.334 `camera`.
  Our `vlm` miner (uid 11) averages about 0.97 on the other tiers. On 2026-12-19 it answered
  24 hard documents through `miner-check`, twice:
  - first draft (3 pages in 5 turned, no split tables or long descriptions): mean 0.504. The 3
    unturned pages scored 1.000 each, so turning was almost all of the difficulty.
  - this version, same seed: mean **0.712**. The 16 unturned pages average 0.878 (one long
    invoice ran out of time in the miner, `http_500` after 18 s; the other 15 average 0.937),
    the 8 turned pages 0.380. With hard documents a quarter of a round, a miner like `vlm`
    would average about 0.91 per round.
  Turned pages still cost the most. A miner that straightens its pages before reading them
  gains most of that back.
- **First live round (535):** `vlm` and its three copies average 0.933 over the round and
  0.834 on its 3 hard documents (`noisy` 0.928 and 0.834); the slowest of them answered in
  16.9 s, under the 20 s timeout. `vlm-b` averages 0.797, 0.460 on hard documents.
  One round is a small sample.
- **Try it:** `ledgerline miner-check --tier hard` sends your miner hard documents only.

## v4-syn-llr: rare shared mistakes link copies

Switched in at **round 46** on 2026-12-10 (end block 8632003), after the validator restarted at
the end of round 45.

- **Added:** the statistical link. Two hotkeys link when they repeat the same rare wrong values:
  a log-likelihood ratio of at least τ = 6.907756 over at least 10 informative values. τ is the
  ln 1000 floor; the simulator's 99.9th-percentile honest-pair LLR is below it.
- **Why:** a copier could blank one header field on about 20% of documents and stay under the
  90% identity bar. A blank is an abstention, never a wrong value, so it does not hide the copy.
- **In the switch round:** `vlm-b` 0.213173, each of the four members of the `vlm` cluster
  0.196707, the floor miners 0.
- **First live link:** from round 133, the `noisy` miner is in `vlm`'s cluster by an `llr` link
  and no identity link (LLR 11.87 on 11 informative values). Round 133 recomputes to `MATCH`.

## v3-syn-hard: one share per cluster

Switched in at **round 42** on 2026-12-10 (end block 8631403).

- **Added:** clusters over the last 50 rounds, by two hard links: a shared coldkey, and
  canonically identical answers on 90% or more of 20 or more shared documents. A cluster's
  members split one share.
- **Why:** under `v1-syn` a copy was paid like the original.
- **In the switch round:** the four-member cluster {`vlm`, copy, copy, perturbed copy} split one
  share, 0.204080 each; `vlm-b`, alone, got 0.183681.
- **Before it:** the honest miners `vlm` and `vlm-b` shared the owner's coldkey with the floor
  miners, which would have linked them all into one cluster. They were registered again under
  their own coldkeys, and their old hotkeys are excluded from weights.

## v1-syn: each hotkey on its own

The launch formula. Skill above the OCR baseline, with no clusters. In round 36, every hotkey
healthy, the original `vlm` and its two copies and one perturbed copy each got u16 65535: the
operator of three copies earned three times the original's share. That is the problem
`v3-syn-hard` fixed.

## Planned, not built

Each of these would ship as a new formula id:

- **A near-identity rule that tolerates typos,** to link a copy that changes one character in
  every text field, which no rule links today.
- **`weights_version` tied to the formula id,** so the chain would refuse a validator still
  running an old formula. Today `weights_version` is 0 and the version lives in the logs.
