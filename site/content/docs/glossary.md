# Glossary

The words these docs use, in alphabetical order within each group.

## The task

### Critical field

`total`, `tax_total`, `seller.tax_id`, `invoice_number` and `issue_date`. A wrong value there
scores −3 instead of −1, and the field counts twice in the header average.

### Defective document

A generated document whose arithmetic does not add up, about 10% of them. Its truth says so
(`arithmetic_consistent: false`).

### doc_acc

One answer's score, between 0 and 1: `0.65 × header + 0.35 × line-item F1`
([Scoring and pay](/docs/scoring#2-one-document)).

### Schema

The JSON shape of an answer. Rounds use three today: `vn_einvoice.v1`,
`commercial_invoice.v1` and `receipt.v2`, which is `receipt.v1` plus a service charge and replaced
it at round 898 (`v6-service-charge`).

### Tier

How a generated document looks: `clean`, `scan`, `camera` (blur, skew, lighting) or `hard`
(longer, stamped, folded, often turned, with look-alike dates and numbers). `hard` has been in
rounds since round 535 (`v5-hard-docs`).

### Truth

The exact JSON the validator generated a document from. Amounts are integers in
[minor units](/docs/scoring#amounts).

## Rounds and the chain

### Anchor (`s_0`)

The end of the validator's hash chain, committed on chain before round 1. Each round's `s_i`
must hash back to it.

### Commit-reveal

Weights are first committed as a hash, then revealed later, so other validators cannot copy
them. On netuid 697 the reveal comes 2 tempos later.

### drand pulse

A public random value published every 3 seconds by the drand network and stored by the chain.
Each round's seed mixes it in, so the validator cannot pick the seed.

### Hash chain

A sequence where each value is the hash of the next. The validator reveals it backwards, one
value per round: `seed_i = SHAKE256(s_i, pulse)`.

### Hotkey, coldkey

A Bittensor wallet's two keys. The coldkey holds funds and registers; the hotkey signs a
miner's or validator's messages.

### Published round

A round whose log is public, two tempos after the round.

### Round

One cycle of 8 documents sent to every miner, every 600 drand rounds (about 30 minutes).

### Tempo

360 blocks, about 72 minutes. Weights are set in the first round that ends a full
tempo after the last time: every third round, about 90 minutes.

### uid

A hotkey's slot number on the subnet. Uid 0 is the subnet owner, which is also our validator.

## Scoring and pay

### Baseline

The validator's own RapidOCR extraction of the same documents. Skill is measured above it.

### Cluster

Hotkeys treated as one miner: linked by a shared coldkey, identical answers, or shared rare
mistakes. A cluster is paid once, at its best member's skill, split equally.

### EMA

The moving average of a miner's document scores, with `α = max(0.1, 1/n)`.

### Floor miners

Our test miners that must earn nothing: the baseline, random answers, a fixed prior, and
oversize answers. They show the floor holds.

### Formula

The id of the scoring and payout rules, such as `v4-syn-llr`. A change is a new id, never an
edit ([changelog](/docs/changelog)).

### Identity link

Two hotkeys whose canonical answers are equal on 90% or more of 20 or more shared documents.

### Incumbent

The cluster holding the winner pool. A challenger needs strictly higher skill and a clear lead
on the same documents to take it.

### Informative value

A field where two hotkeys give the same wrong value on the same document, and that value is
rare among the other miners. The LLR link counts these.

### LLR link

A link by shared rare mistakes: a log-likelihood ratio of at least τ = 6.907756 (ln 1000)
over at least 10 informative values.

### Skill

`max(0, (A − A_ref) / (1 − A_ref))`, the miner's average above the baseline's, times the
latency factor. 0.02 or less counts as 0.

### Winner pool

The 40% of the weight that goes to the top cluster. The other 60% is split by skill cubed.

## Checking

### MATCH, MISMATCH

The verdicts of `recompute`: the published log recomputes to the same scores, clusters and
weights, or it does not.

### miner-check

A command that scores your running miner the way the validator will, off chain.

### Recompute

`ledgerline recompute`: replays a published round log with the validator's own code.

### Self-check

The validator recomputing its own published rounds and stamping them. It is
self-attestation; the point of recompute is that you can run it yourself.

### `skip`

A check that could not run, with the reason. It never counts as a pass.

## The gateway

### Gateway

The public service that sends an uploaded document to a miner and returns the JSON
([Gateway API](/docs/gateway)).

### Trusted lane

The two miners we run that serve gateway traffic. Outside miners are scored and paid by the
validator, not sent gateway traffic.
