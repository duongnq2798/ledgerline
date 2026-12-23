# Second split, before and after `receipt.v2` (2026-12-22)

100 other real receipts (the CORD v2 *validation* split, no image shared with the first run), read
by the two running miners: first as `receipt.v1` with the prompt they had, then as `receipt.v2` with
the new one. This is item 4 of section 6 in the
[`receipt.v2` design](../../../superpowers/specs/2026-12-22-receipt-v2-design.md). Item 3, on
generated receipts, [did not pass](../../service-charge/README.md) that day at the first attempt; the
second, with `vlm-b` turning pages upright, passed. The run below is from before that change.

## Before and after

| | `vlm` before | after | `vlm-b` before | after |
|---|---|---|---|---|
| **Score that counts** (`declared_scale`) | 0.810 | **0.884** | 0.870 | **0.938** |
| Change, with its 95% interval | | +0.074 (-0.012 to +0.159) | | +0.068 (+0.018 to +0.124) |
| Forgiving 100 times too large (`x100_allowed`) | 0.868 | 0.960 | 0.888 | 0.946 |
| tax_total right, of 46 | 33 | 43 | 33 | 39 |
| Wrong taxes that are the tax plus the service charge | 9 | 0 | 4 | 0 |
| `service_charge` right, of 13 labelled (counted apart) | not asked | 11 | not asked | 12 |
| Receipts 100 times too large | 8 | 10 | 0 | 0 |
| Not answered, scored 0 | 2 | 0 | 2 | 1 |

- **The mistake this field was made for is gone:** 13 wrong taxes that included the service charge
  before, none after.
- **For `vlm` the interval includes no change at all.** Its gain is likely, not shown.
- **Part of the gain is luck with time-outs.** On receipts answered both times the change is +0.055
  for `vlm` (98 receipts) and +0.061 for `vlm-b` (97).
- **How much is credited to the new field:** at most what `x100_allowed` shows, so all of `vlm`'s
  +0.074 and +0.058 of `vlm-b`'s +0.068.
- **The scale rule did not help `vlm`.** It wrote 10 receipts 100 times too large, against 8 before,
  4 of them while naming IDR, for which the rule says whole units.
- **A new mistake:** on 3 receipts (48, 92, 95) `vlm-b` put the tax in `service_charge` and left
  `tax_total` empty.

## The first half, as `receipt.v1`

| | `vlm` | `vlm-b` | OCR baseline |
|---|---|---|---|
| **Score that counts** (`declared_scale`) | **0.810** | **0.870** | 0.014 |
| 95% interval | 0.748 to 0.871 | 0.818 to 0.917 | 0.000 to 0.035 |
| Every amount as whole rupiah (the first run's measure) | 0.802 | 0.888 | 0.000 |
| Forgiving a document 100 times too large (`x100_allowed`) | 0.868 | 0.888 | 0.324 |
| Answered | 98 of 100 | 98 of 100 | 100 of 100 |
| total right | 87 of 98 | 94 of 98 | 2 of 98 |
| tax_total right | 33 of 46 | 33 of 46 | 0 of 46 |
| Receipts 100 times too large | 8 | 0 | 79 |
| Wrong taxes that are the tax plus the service charge | 9 | 4 | 0 |

Field counts are at the declared scale. The interval is a percentile bootstrap over the receipts
(4,000 resamples; not part of the script).

- **The gap in the first run is real.** On the same whole-rupiah measure the miners scored 0.869
  and 0.920 there, and 0.802 and 0.888 here.
- **Both miners made the same service-charge mistake on 4 receipts** (25, 45, 59, 70): the same
  wrong tax from two independent models. 13 receipts label a service charge.
- **Four answers were lost to time.** Each miner's model API ran out of time on 2 receipts sent
  together (10 and 11 for `vlm`, 16 and 17 for `vlm-b`), and those score 0 as in a live round.

## One correction, made after seeing the first half

The script measured the validator's row cap against 0 rows on receipts whose lines are not scored.
That refused two right answers from `vlm` (receipts 88 and 93). With the scoring as committed
before the run, `vlm` scores 0.790; the table has the corrected 0.810. `vlm-b` does not change, and
neither does any number of the first run. The same script, unchanged since, scored `receipt.v2`.

## How it was done

Rules committed in `41c81cb` and `3eaf0ef`, before the split was downloaded. Sent on 2026-12-22 from
13:10 to 13:13 UTC, between two rounds, to miners running `88917b7`, whose prompt knows neither
`service_charge` nor the scale rule. The limits listed in [the first run](../README.md) apply here
too.

The second half was sent the same day from 14:33 to 14:37 UTC, again between two rounds, to miners
running `66e75e4`. Nothing in the prompt or the schema changed between the halves because of these
receipts. Any later change to them may draw on what is written here, so this split cannot serve as
fresh evidence again.

```sh
uv run --with pyarrow python scripts/cord_check.py score --parquet validation.parquet \
  --answers docs/evidence/cord/validation/answers-v1.json \
  --answers docs/evidence/cord/validation/answers-baseline-v1.json --out report.json
# the second half: --schema receipt.v2, answers-v2.json and answers-baseline-v2.json
```
