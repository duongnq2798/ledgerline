# Checkpoint #1: Project Proposal (draft)

> Status: **draft, pending the user's concept approval.** The working name "Ledgerline" can change.
> Character counts are measured for HackQuest's 300-character fields.

## Project name
Ledgerline

## Track
Build a Subnet (Track 1)

## One-line description (≤300 chars)
A Bittensor subnet for document intelligence: miners turn invoices, receipts and forms into structured JSON, and validators score them against documents they generated themselves, so the ground truth is exact and every score can be recomputed.

## Proposal (long form, for the project page / README)

**Problem.** Businesses pay billions each year to turn documents (invoices, receipts, statements, KYC forms) into structured data. Accuracy on messy, multilingual documents, such as Vietnamese e-invoices with diacritics, is uneven, vendors are closed, and buyers cannot independently verify quality.

**Commodity.** Field-level-accurate structured extraction: document in, schema-valid JSON out, priced per page.

**Incentive mechanism (core idea).**
- **Ground truth by construction.** Each round, validators procedurally generate fresh documents from a seed: random schema, layout, locale data and scan artifacts. They keep the exact JSON the document was rendered from. There is nothing to memorize and no LLM judge is needed.
- **Recomputable scores.** Seeds are hash-committed before the round and revealed after it. Anyone can regenerate the documents and recompute every miner's score and the resulting weights.
- **Scoring.** Per-field accuracy (exact for amounts, IDs and dates; normalized for text), plus arithmetic-consistency credit and a latency factor, smoothed with an exponential moving average.
- **Anti-gaming.** Fresh tasks every round; commit-reveal weights against weight copying; duplicate-output detection so Sybil hotkeys running one model split a single reward; hold-out template families and real "anchor" documents against overfitting to the generator.

**Why Bittensor.** Open competition among OCR and vision-language models, measured continuously on the same objective, produces a better and cheaper extractor than any single vendor. Buyers get *verifiable* accuracy instead of marketing claims.

**Milestones.**
- Dec 22, Checkpoint #2: generator, scorer, miner and validator on a local chain; first testnet deployment.
- Jan 12, final: testnet subnet with honest and adversarial miners, on-chain evidence, extraction API demo, GTM plan.

**Go-to-market.** Per-page extraction API for accounting/fintech SaaS and SME back-offices in Southeast Asia first (Vietnamese e-invoices), served through a validator gateway, so revenue does not depend on emissions alone.

**Built during the hackathon:** 100% new code (repository created Dec 2026).
