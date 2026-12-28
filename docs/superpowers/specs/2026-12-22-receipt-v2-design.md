# receipt.v2 and the currency scale rule: design

Status: **approved by the owner on 2026-12-22 (approach A).** Built on `feat/receipt-v2`; live as `v6-service-charge` since round 898.

Parent: `docs/superpowers/specs/2026-12-09-ledgerline-design.md` (schemas, scoring, formulas).
Input: the check on 100 real receipts, `docs/evidence/cord/README.md`.

## 1. Why

On real receipts `vlm` scores 0.869 and `vlm-b` 0.920, against 0.975 and 0.970 on generated ones.
Two causes are ours, not the miners':

1. **A service charge has nowhere to go.** Miners add it to the tax: 8 of `vlm`'s 9 wrong taxes
   and 5 of `vlm-b`'s 8.
2. **Nothing says how to scale rupiah.** Some answers are 100 times too large (5 receipts for
   `vlm`, 1 for `vlm-b`).

The first one also threatens the copy detector. On 5 receipts both miners gave the *same* wrong
tax. Shared rare mistakes are what the statistical link looks for, so a gap in our schema can make
two honest miners look like copies.

For a buyer, a service charge booked as tax is a wrong tax claim. That is the error this product
exists to prevent.

## 2. Goals and non-goals

Goals:
- A receipt with a service charge can be answered correctly, and the validator pays for it.
- One written rule gives the scale of every amount.
- Every published round still recomputes to `MATCH`.
- The gain is measured on real receipts nobody has tuned on.

Non-goals (each is its own change if we want it):
- **Discounts.** On the 63 CORD receipts with a readable subtotal and total, 19 do not satisfy
  subtotal + tax = total. A service charge explains 11 of them, a discount 1, rounding 3.
- **Add-ons under a line** (17 of 100 receipts). A real gap, but it changes the row format.
- **Generated Indonesian receipts.** The first market is Vietnam.
- The typo-copy gap, photo anchors and the weight rule.

Must not happen: an edit to `receipt.v1`, or a switch during the judging days.

## 3. Approaches

| | What changes | For | Against |
|---|---|---|---|
| **A. New schema `receipt.v2`** (recommended) | v1 plus `service_charge`; a new formula draws v2 instead of v1 | Old rounds untouched; the buyer gets the charge as a number; the total can be checked from the JSON | Miners must update, or they fail every receipt |
| B. Add the field to `receipt.v1` | Field list depends on the round's formula | No new id for API users | The same id means two things; scoring, recompute, the gateway and every miner need to know the formula |
| C. A rule only: "tax means tax" | Generator prints a charge, no field | Smallest; old miners still answer | The buyer sees a total that does not add up and no reason why |

A is the only one that both keeps the old rounds exact and gives the buyer the number.

## 4. Part 1: the scale rule (no formula change)

Text for the schema description of every amount, the miners' prompt and the docs:

> (Full text in the miners' prompt and the docs; one line on each amount field, to keep prompts
> short.) Amounts are JSON integers. The scale comes from the document's currency: whole units for VND,
> IDR, JPY and KRW; hundredths for every other currency. A printed ",00" or ".00" on a whole-unit
> currency is dropped; other decimals are rounded half up. Give the currency as its three-letter
> code: Rp is IDR, đ is VND, € is EUR, a bare $ is USD unless the document names another dollar. If
> the document prints no currency, return `currency: null` and use hundredths when its amounts
> print two decimals, whole units otherwise.

- `CURRENCY_EXP` gains `IDR`, `JPY` and `KRW`, all 0.
- **IDR is a deliberate departure from ISO 4217**, which gives it 2. Rupiah is priced in whole
  units, and without any instruction the miners answered in whole rupiah on 95 (`vlm`) and 99
  (`vlm-b`) of 100 receipts. The docs must say we depart, since a buyer's software may follow ISO.
- The rule tells miners not to guess: `vlm` answered `VND` on 33 of the Indonesian receipts,
  and `vlm-b` answered `Rp`, not a code, on 8.
- With `currency: null` a buyer cannot verify the scale. The API docs say so.
- Generated documents print only currencies already in the table, so no document, truth or score
  changes. This part can ship first, on its own.

## 5. Part 2: `receipt.v2` and formula `v6-service-charge`

### 5.1 Schema

`receipt.v2` is `receipt.v1` plus one header field between `subtotal` and `tax_total`:

| Field | Type | Critical | Meaning |
|---|---|---|---|
| `service_charge` | amount | no | A charge for service the document adds to the bill, gratuity included when it is added by the seller. Null if none is printed. Never part of `tax_total`. A tip the customer writes in is not a service charge |

`arithmetic_consistent` is true when the lines sum to the subtotal and
subtotal + service_charge + tax_total = total, a missing part counting as 0.

Field weights, the 0.65/0.35 split and the penalties stay. `receipt.v1` stays defined, and stays
accepted by the miners and the gateway.

### 5.2 Which rounds use it

- `gen/round.py` gets `families_for(formula)`, next to `tiers_for`: `commercial_invoice.v1`,
  `receipt.v2`, `vn_einvoice.v1` for `v6-service-charge` and for None (local checks);
  the original three for every earlier formula.
- `plan_round` takes the families as an argument whose default is the original three.
  `validator/loop.py`, `recompute.py` and `cli.py` pass `families_for(...)`.
- **Trap:** `plan_round` and `anchors/pool.py` shuffle `SCHEMA_IDS`. Adding an id to that tuple
  would re-plan every old round and the photo pool already built. Both must use a frozen tuple of the
  original three. `SCHEMA_IDS` then means only "ids accepted on the wire".
- `v6-service-charge` copies v5's weight rule and every constant, τ included, and keeps the four
  tiers. It is added to `FORMULAS`, `MECHANISMS` and `HARD_TIER_FORMULAS`.

### 5.3 Documents

On `receipt.v2` only, with new random streams (`rc/service...`), so v1 pages stay the same byte for
byte:

| Receipt kind | Printed | Rate | Label |
|---|---|---|---|
| Vietnamese shop | 40% | 5 or 10% | `Phí phục vụ (5%)` |
| US shop | 40% | 10, 15, 18 or 20% | `Service charge (18%)` |
| Online subscription | never | | |

The line sits between subtotal and tax. Tax is charged on subtotal + service charge, as on 9 of the
11 CORD receipts where both are printed and add up. That gives about 0.85 such documents a round
(8 x 1/3 x 0.8 x 0.4), so roughly 43 in the 50-round window. (Corrected while building: this said
0.64 and 32.)

### 5.4 Everything that reads a schema

- **Baseline:** reads the charge line, on `receipt.v2` only. Without this its own check
  (subtotal + tax = total) would blank all three amounts and lower the bar every miner is paid
  against.
- **`prior` miner:** needs a `receipt.v2` entry or it crashes on the new id.
- **Miner prompt:** the arithmetic rule and the scale rule.
- **Gateway:** accepts both ids. The upload form lists `receipt.v2` before `receipt.v1`.
  An API call with `receipt.v1` keeps working, but once v1 leaves the last 20 published rounds the
  answer carries no measured accuracy for that schema. The API docs say so.
- **Docs and site:** changelog, mining, scoring, glossary, validating, API, README examples.
  Recorded calls keep `receipt.v1`: they are dated records.

## 6. How we know it works

Before the switch, all of these:

1. `truth_v1.json` and `truth_v5.json` pass unchanged; a new `truth_v6.json` pins the new documents.
2. **Every** round the validator's self-check covers (from round 29; 574 rounds up to round 602 on
   2026-12-22) recomputes to `MATCH` with the new code.
3. On 24 generated receipts with a service charge, sent to both miners: `service_charge` and
   `tax_total` exact on at least 22 each, and at most 1 receipt where both give the same wrong tax.
4. **Fresh real receipts:** the CORD *validation* split (100 receipts, not looked at so far). Both
   miners answer it as `receipt.v1` with today's prompt, then as `receipt.v2`. The scoring rules
   (the mapping follows section 4) are committed before the first call, and the result is published whichever way it goes. The
   test split shaped this design, so its score can no longer count as evidence.

Item 4 is 400 miner calls, about $0.40 at the $0.00093 to $0.00104 a call noted in the gateway's
settings; item 3 adds about $0.05.

After the switch: 50 rounds without `MISMATCH`, and `vlm` and `vlm-b` still in separate clusters.

## 7. Rollout

Each step marked **[yes]** needs the owner's explicit yes at that moment.

1. Build on `feat/receipt-v2`; PR and merge **[yes]**. Merge comes before any switch: judges run
   `ledgerline verify` from `main`, and older code does not know the new formula.
2. Measure `receipt.v1` on the validation split with the current miners **[yes: API spend]**.
3. Deploy the code and restart our miners and the gateway **[yes]**. The validator keeps paying
   under `v5-hard-docs`: new code alone switches nothing.
4. Checks 3 and 4 of section 6 **[yes: API spend]**.
5. Announce the switch round at least 48 hours ahead on GitHub and X **[yes]**. The Discord channel
   is gone, so uid 14's operator may not see it.
6. Set `LEDGERLINE_FORMULA='v6-service-charge'` and restart the validator **[yes]**.

**Miners that do not update** reject `receipt.v2` as an unknown schema and score 0 on receipts,
on average 2.7 documents in 8. Updating is a pull and a restart. The only outside miner, uid 14, has
returned errors since round 549.

**Date limit:** switch by 2027-01-08 or wait until after the results on 2027-01-23. A new formula
in the last days before the deadline risks more than it gains. Part 1 and the merged code can stand
on their own if the switch waits.

**Rollback:** set the formula back to `v5-hard-docs`, let one round finish, and only then roll back
the code (`deploy/README.md`, section 12).

## 8. Risks

| Risk | Answer |
|---|---|
| Miners still fold the charge into the tax, and look like copies of each other | Check 3 blocks the switch |
| The new field changes the score scale: null = null is a free point on receipts without a charge | It is one of 17 header weight units on receipts, and the baseline gets it too |
| Fewer points on real receipts than hoped | We publish the result; the validation split was chosen to be honest, not flattering |
| CORD is public and may be in the models' training data | Stated with every number, as now |

## 9. Decisions taken here, open to change

- A mandatory gratuity counts as a service charge.
- `service_charge` is not a critical field: a wrong tax already takes the heavier penalty.
- IDR in whole units, against ISO 4217.
- 40% of shop receipts print a charge, more than the 12% in CORD, to get enough of them to score.
- Discounts and add-ons wait.
