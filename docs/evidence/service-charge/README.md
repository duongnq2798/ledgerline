# Can miners keep a service charge out of the tax? First attempt: no (2026-12-22)

24 generated receipts that all print a service charge, sent to the two running miners as
`receipt.v2`. The bar was committed before any miner was asked (`41c81cb`): each miner has
`service_charge` and `tax_total` exact on at least 22, and at most 1 receipt has the same wrong tax
from both.

| | `vlm` | `vlm-b` | Bar |
|---|---|---|---|
| Answered | 23 of 24 | 24 of 24 | |
| `service_charge` exact | 23 | **19** | 22 |
| `tax_total` exact | 23 | **21** | 22 |
| Same wrong tax from both | 0 | 0 | at most 1 |

**Result: not passed**, because of `vlm-b`. By the design's own rule `v6-service-charge` is not
switched on. The bar stays as it is.

- **All of `vlm-b`'s mistakes are on the `hard` tier**, 5 of its 6 receipts. The other 18 are all
  right for both miners.
- **It is not only that `hard` is hard.** In live rounds 535 to 614 `vlm-b` read the tax right on 51
  of 52 `hard` receipts, none of which has a service charge. Here, with one more line in the totals,
  it was 3 of 6: on receipts 3, 11 and 23 the values moved one line up or down.
- **The two miners made no mistake in common**, which is what the copy detector would react to.
- `vlm`'s one miss is a time-out of its model API (receipt 11).

Six `hard` receipts are a small sample. A second attempt needs new receipts (`--attempt 2` in
`scripts/service_check.py`) and the same bar, and it will be recorded here next to this one.

## Why `vlm-b` missed them

**First idea, wrong: the prompt.** We named the labels that mean a tax and a service charge and
said how to pair labels with amounts on a tilted photo. On 24 new `hard` receipts (not the ones
above, and not those of attempt 2) `vlm-b`'s model had both `service_charge` and `tax_total` right
on 9 with the old prompt and on 9 with the new one. The rule for going forward, set before the
calls, was "more than with the old prompt", so the change was dropped
([answers](trial-1-prompt.json), 48 calls, 2026-12-22 15:52 UTC).

**What the same answers show: the page was turned.** The `hard` tier turns some pages sideways or
upside down, 13 of these 24.

| Page | Both right, with either prompt |
|---|---|
| Upright | 8 of 11 |
| Turned | 1 of 13 |

On a turned page the model still reads most figures but not the labels beside them, and takes the
line under the subtotal for the tax. With no service charge that guess is right, which is why live
rounds hid it. This was a pattern found after the fact in 24 receipts; the trial below tests it.

**The change made:** `ledgerline/miner/upright.py` turns such a page upright before the model sees
it (`LEDGERLINE_VLM_UPRIGHT`, off by default). Checked without any model call on 72 generated pages
and 33 real receipts: 105 of 105 upright pages were left alone, and 98 of the same 105 were put
right after being turned. Of the 13 turned pages above it puts 12 right.

**Trial 2, the same 24 receipts turned upright first** ([answers](trial-2-upright.json), 24 calls,
2026-12-22 16:23 UTC, the old prompt, the same rule for going forward):

| Exact, of 24 | As they came | Upright first |
|---|---|---|
| `service_charge` and `tax_total` both | 9 | **17** |
| `service_charge` | 9 | 17 |
| `tax_total` | 13 | 20 |
| `subtotal` and `total` both | 17 | 22 |

Eight receipts were put right and none was made worse. On all 7 that are still wrong the model
leaves `service_charge` empty, and on 4 of those it gives the charge as the tax. These are `hard`
receipts only, and the ones the cause was found on, so this is not a pass: that takes attempt 2.

## How attempt 1 was sent

Sent on 2026-12-22 from 14:31 to 14:33 UTC, between two rounds, to miners running `66e75e4`.

```sh
uv run python scripts/service_check.py score --attempt 1 --answers docs/evidence/service-charge/answers-1.json --out report.json
```
