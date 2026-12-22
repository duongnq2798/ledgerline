# Second split, before `receipt.v2` (2026-12-22)

100 other real receipts (the CORD v2 *validation* split, no image shared with the first run), read
by the two running miners as `receipt.v1` with their current prompt. This is the "before" half of
the comparison in the [`receipt.v2` design](../../../superpowers/specs/2026-12-22-receipt-v2-design.md),
section 6. The "after" half has not been run.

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

## One correction, made after seeing the answers

The script measured the validator's row cap against 0 rows on receipts whose lines are not scored.
That refused two right answers from `vlm` (receipts 88 and 93). With the scoring as committed
before the run, `vlm` scores 0.790; the table has the corrected 0.810. `vlm-b` does not change, and
neither does any number of the first run. The same script will score `receipt.v2`.

## How it was done

Rules committed in `41c81cb` and `3eaf0ef`, before the split was downloaded. Sent on 2026-12-22 from
13:10 to 13:13 UTC, between two rounds, to miners running `88917b7`, whose prompt knows neither
`service_charge` nor the scale rule. The limits listed in [the first run](../README.md) apply here
too. From here on neither the prompt nor the schema may be changed because of these receipts before
the second half is run.

```sh
uv run --with pyarrow python scripts/cord_check.py score --parquet validation.parquet \
  --answers docs/evidence/cord/validation/answers-v1.json \
  --answers docs/evidence/cord/validation/answers-baseline-v1.json --out report.json
```
