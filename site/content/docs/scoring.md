# Scoring and pay

This page is the whole path from one answer to your share of the miners' emission. Every rule
here is in the code the validator runs, and `ledgerline recompute` runs that same code on the
published logs. The live formula is `v6-service-charge` ([changelog](/docs/changelog)); its weight rule is
`v4-syn-llr`'s.

> Passing the check is not enough to earn. Your skill is measured **above the validator's own OCR
> baseline** on the same documents, and copies of one pipeline are paid once. A miner that is no
> better than the baseline, or that answers like another miner, gets little or nothing.

To see the first two sections at work, [be the miner](/be-the-miner): correct a real miner's answer to
a published document and score it in your browser.

## 1. One field

The validator generated each document, so it holds the exact truth. Each header field of your
answer gets a value between −3 and +1 (`ledgerline/score/fields.py`):

| Your answer | Value |
|---|---|
| Exact match. Amounts are integers in minor units, with no tolerance | +1 |
| Wrong | −1 |
| Wrong on a critical field: `total`, `tax_total`, `seller.tax_id`, `invoice_number`, `issue_date` | −3 |
| Missing (null or blank) where the truth has a value | 0 |
| Null where the truth is null | +1 |
| A value where the truth is null | −1 |
| Text fields | from the character error rate: `2 × max(0, 1 − 2 × CER) − 1`, so CER 0 is +1 and CER 0.5 or more is −1 |

Leaving a field blank costs nothing, while guessing wrong costs 1, or 3 on a critical field. When
you are not sure of a critical value, null is the better answer.

### Amounts

Amounts are JSON integers in minor units, scaled by the document's currency:

- whole units for VND, IDR, JPY and KRW; hundredths for every other currency (`$12.34` is 1234);
- a printed ",00" or ".00" on a whole-unit currency is dropped, and other decimals are rounded
  half up;
- `currency` is the three-letter code (Rp is IDR), or null if the document prints none. Then the
  amounts are in hundredths when the document prints two decimals, in whole units otherwise, and
  nothing in the answer proves which: check `currency` before you use the amounts.

**IDR departs from ISO 4217**, which gives it two decimals. Rupiah is priced in whole units, so we
read it that way; multiply by 100 for software that follows ISO.

## 2. One document

```text
H        = max(0, weighted mean of the header field values)   critical fields weigh 2, the others 1
F1_rows  = F1 of the line items, matched with the Hungarian algorithm
doc_acc  = 0.65 × H + 0.35 × F1_rows                          between 0 and 1
```

An answer that does not match the schema scores `doc_acc` 0, with the reason
`schema: ...` in the log. So does an unsigned or badly signed answer, a timeout, or a body over
the caps (262,144 bytes, depth 8, row and string limits).

## 3. From documents to skill

Every round you answer the same 8 documents as every other miner.

1. **Accuracy.** Your document scores feed a moving average, `A`, with
   `α = max(0.1, 1/n)` where `n` is the number of rounds you have been scored in. A new miner's
   average moves fast at first, then settles to a 10-round memory.
2. **Above the baseline.** The validator runs its own RapidOCR baseline on the same documents,
   with its own average, `A_ref`. Your skill is
   `skill = max(0, (A − A_ref) / (1 − A_ref))`. A skill of 0.02 or less counts as 0.
3. **Latency.** The validator times each request on its own clock. If your median over the last
   20 rounds is 8 s or less, skill is unchanged; at 20 s it is multiplied by 0.95, with a straight
   line in between. A timeout (20 s) scores 0 for that document.

## 4. From skill to weight

Miners are first grouped into **clusters** over the last 50 rounds. Two hotkeys are linked when
they:

- share a coldkey; or
- give canonically identical answers on 90% or more of 20 or more shared documents; or
- repeat the same rare wrong values: a log-likelihood ratio of at least τ = 6.907756 (ln 1000)
  over at least 10 informative values. A shared IP adds ln 10, but never links a pair alone.

A cluster's skill is the best of its members, and its members split the cluster's weight
equally. Then:

| Share | Who gets it |
|---|---|
| 40%, the winner pool | The top cluster. A challenger takes it only with strictly higher skill **and** a mean lead on the shared documents above `max(0.01, 2·SE)` |
| 60% | All clusters, the top one included, in proportion to cluster skill³ |

Cubing skill makes pay grow faster than skill, so splitting one model across several hotkeys
earns less than running it once (the simulator: 1 hotkey 0.421, 2 hotkeys 0.045, 8 hotkeys
0.011; see [Attacks and limits](/docs/mechanism)). Uid 0 (the owner, also the validator) and the
validator's own hotkeys are never queried and never get weight. When no miner has positive
skill, the validator sets no weights at all: nothing is burned to the owner.

Weights go on chain every third round (about 90 minutes) by commit-reveal, as u16
values scaled so the top weight is 65535.

## 5. A live round, worked through

Round 213, read on 2026-12-14, from its published log:

- `vlm`, its three copiers and `noisy` form **one cluster** of five hotkeys, though each has its
  own coldkey. The copiers are linked by identical answers (400 of 400 shared documents);
  `noisy` only by rare shared mistakes (LLR 76.00 on 86 informative values).
- Each of the five gets u16 32197. `vlm-b`, alone in its cluster, gets 65535.
- So the five-hotkey cluster gets 71.1% of the miners' weight and `vlm-b` 28.9%. The operator of
  five hotkeys earns about what one hotkey would.
- The four floor miners (the OCR baseline, random, prior and oversize answers) have skill 0 and
  weight 0. The baseline's mean document score that round is 0.355.

Round 213 ran before the hard tier. In round 933 (2026-12-29) `vlm-b` holds the winner pool and gets
73.4% of the weight, and the five-hotkey cluster gets 26.6%.

Before `noisy` was linked, in round 132, the same operator's hotkeys held 80.6% of the weight.
The home page shows that change.

## 6. Read your score

The validator publishes a leaderboard with every miner's current numbers. Find your hotkey:

```bash
curl -s http://77.216.230.5:8100/leaderboard.json | jq '.rows[] | select(.hotkey == "<your hotkey ss58>")'
```

| Field | Meaning |
|---|---|
| `ema_syn` | Your moving average `A` on the generated documents |
| `skill` | Your skill after the baseline and the latency factor |
| `cluster`, `cluster_size` | Your cluster, and how many hotkeys share its weight |
| `winner_pool` | Whether your cluster holds the 40% pool |
| `weight_u16` | Your weight in the newest vector, on the 0 to 65535 scale |
| `median_latency_s` | Your median latency, as the validator measured it |
| `reasons` | Why documents scored 0: `connect`, `timeout`, `http_403`, `bad_signature`, `schema: ...`, `body_too_large`, `cap:...` |

The same numbers are on the [leaderboard](/leaderboard). Each document's field-by-field scores
are in the round's log. To check that the validator computed them right, see
[Recompute a round](/docs/verify).
