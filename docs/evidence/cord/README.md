# Real receipts: how the two honest miners read CORD v2 (2026-12-22)

A second run on 100 other receipts, before and after `receipt.v2`, is in [validation/](validation/README.md).

Every document the validator scores is generated. This check asks how the same miners do on
photographs of real receipts, scored with the production comparators.

**Result: worse than on generated receipts.** `vlm` falls from 0.975 to 0.869 and `vlm-b` from
0.970 to 0.920.

| Miner | Real receipts (100) | 95% interval | Generated receipts, rounds 535 to 601 (173) | Of those, `hard` tier (44) |
|---|---|---|---|---|
| `vlm-b` (DeepSeek, uid 12) | **0.920** | 0.879 to 0.957 | 0.970 | 0.896 |
| `vlm` (Claude Haiku 5.5, uid 11) | **0.869** | 0.814 to 0.918 | 0.975 | 0.916 |
| OCR baseline (RapidOCR and rules) | **0.000** | n/a | not measured | not measured |

The interval is a percentile bootstrap over the 100 receipts (4,000 resamples; not part of the script). Both columns use the same reduced set of fields
(below), so these numbers are **not** the `doc_acc` of the leaderboard.

Fields read exactly right on the real receipts, out of the receipts that carry the label:

| Field | `vlm-b` | `vlm` | Baseline |
|---|---|---|---|
| total | 93 of 95 | 88 of 95 | 0 of 95 |
| subtotal | 63 of 64 | 61 of 64 | 0 of 64 |
| tax_total | 32 of 40 | 31 of 40 | 0 of 40 |
| payment_method | 80 of 82 | 79 of 82 | 0 of 82 |
| line items, mean F1 (81 receipts) | 0.944 | 0.909 | 0.000 |

Both miners answered 100 of 100, signed, in at most 8.1 s (`vlm`) and 3.4 s (`vlm-b`).

## Where the points go

1. **Service charge counted as tax.** 8 of `vlm`'s 9 wrong taxes and 5 of `vlm-b`'s 8 are exactly
   the printed tax plus the printed service charge. `receipt.v1` has no field for a service
   charge, and the miners' prompt says subtotal + tax = total. The generator never prints one.
   This is a gap in our schema.
2. **Amounts 100 times too large.** On 4 receipts for `vlm` and 1 for `vlm-b`, every amount is
   scaled by 100 (one more `vlm` receipt is too, but prints a fraction of a rupiah, so the check
   for whole multiples leaves it out). The schema names no minor unit for
   rupiah. This is also why the baseline scores 0: it assumes two decimals. Taking its amounts
   divided by 100 where that helps, it scores 0.287, with the total right on 69 of 95 and no
   line items.
3. **A total "corrected" instead of read.** Receipt 59 prints 680,500, rounded up from
   subtotal + tax. `vlm` answered 680,339, a number that is not on the paper.
4. **Label limits.** On receipt 71 the label gives a total that the paper prints only as a
   subtotal; `vlm` left it blank and lost the point.

If the first two were settled in the miners' favour, the scores would be 0.959 (`vlm`) and 0.962
(`vlm-b`). That figure was computed **after** seeing the answers and picks the better reading of
each receipt, so it is an upper bound that explains the gap, not the result.

## What this does not show

- **One country, one document type.** Indonesian receipts, in rupiah. Nothing here is about
  invoices, VN e-invoices or Vietnamese receipts.
- **Only part of the schema.** CORD does not label the invoice number, date, seller or
  tax id (the images blur many of them), so those fields are not scored.
- **CORD is public since 2019.** The models behind the miners may have seen it in training, which
  would make these numbers too high. We cannot tell.
- **100 receipts, one pass.** The two miners' intervals overlap: this does not rank them.
- 19 receipts are not scored on line items: 17 have add-ons under a line, 2 lack a line price.
- Nothing here changes a live score. The photos of our own printed documents, with every field
  known, are still planned.

## How it was done

The mapping and the scoring rules were committed in `9e5899b`, before any miner was asked. Later
edits to the script add the diagnostics of points 1 and 2 and the generated-receipt comparison.
Images went through the gateway's own normalisation (long side at most 2048 px, PNG or JPEG), then
to the two running miners as signed requests with the 20 s limit, on 2026-12-22 from 10:40 to
10:44 UTC, between two rounds. No answer key was on the miners' host.

Data: CORD v2, test split, 100 receipts, by Park et al. (NAVER CLOVA, 2019), licence CC BY 4.0,
[naver-clova-ix/cord-v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2) at revision
`7f0115a4b758a71d6473b8d085751692da2fef98`; the parquet file has sha256
`51c65f1788faff392abe2a0b55b023eb23e9be551c509138eaa3a832514224e7`. The images are not in this
repository; the miners' answers, which transcribe parts of them, are.

Recompute the table from the saved answers (no miner and no API key needed):

```bash
uv run --with pyarrow python scripts/cord_check.py score --parquet test.parquet \
  --answers docs/evidence/cord/answers-miners.json \
  --answers docs/evidence/cord/answers-baseline.json --out report.json
uv run python scripts/cord_check.py synthetic --first 535 --last 601 \
  --miner vlm,5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau \
  --miner vlm-b,5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C --out synthetic.json
```

Signatures were checked when the answers arrived (`sig_ok`); the signatures are not saved.
