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

Sent on 2026-12-22 from 14:31 to 14:33 UTC, between two rounds, to miners running `66e75e4`.

```sh
uv run python scripts/service_check.py score --attempt 1 --answers docs/evidence/service-charge/answers-1.json --out report.json
```
