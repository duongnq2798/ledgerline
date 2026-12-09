# Ledgerline — design draft (sections 1–3, pre-review)

> Status: draft as presented to the user on 2026-12-09. The user approved sections 1–2. Section 3 is under deeper review.
> Context: Track 1 (Build a Subnet) of the 2026 Bittensor Global Hackathon. Solo builder, deadline 2027-01-12, Bittensor 11.3.8 SDK (Axon/Dendrite removed, plain HTTP with `btauth/1` hotkey-signed headers, `bt.set_weights` handles commit-reveal). Testnet subnet to be registered soon.

## 1. Architecture
1. **`ledgerline-gen`** (pure Python, chain-agnostic): seed → JSON schema (VN VAT e-invoice, retail receipt, EN commercial invoice) → locale fake data (vi_VN, en_US…) → HTML/CSS template → rendered PNG → scan augmentations (rotation, blur, JPEG, hard fonts). Output: `(image, schema, ground_truth_json)`. Deterministic for a given seed.
2. **`ledgerline-score`** (pure Python): ground truth + miner output → per-field scores, consistency checks, duplicate/error-fingerprint detection.
3. **Miner** (FastAPI): `/extract` takes an image + schema and returns JSON. Requests are verified with the `btauth/1` hotkey signature. Reference miners: OCR+rules baseline, VLM (local or API). Adversarial demo miners: copier, random, sybil-pair.
4. **Validator**: per round, commit hash(seed) → generate docs → query miners in parallel (timeout) → score → EMA → `bt.set_weights` (auto commit-reveal) → reveal seed and publish the round log. Also an organic **gateway API** and a public **"recompute"** tool/page.

Dev on Docker localnet (0.25 s blocks), then testnet on a shared VPS.

## 2. Scoring
- Each round: K = 4 docs, **the same set for all miners**. 3 families. Difficulty tiers: clean / light scan / heavy noise.
- Per-document score:
  1. Schema/JSON validity gate (invalid → 0).
  2. Field accuracy:
     - amounts: normalized exact match (tolerance 0.005);
     - dates: ISO exact;
     - IDs (tax code, invoice no.): exact after whitespace strip;
     - text: `max(0, 1 − 2·CER)` after NFC, diacritics count;
     - line items: Hungarian matching + row F1;
     - critical fields (total, tax, tax code, date, invoice no.) weighted ×2.
  3. Consistency credit: `0.1 × field_acc × [line items sum = subtotal and subtotal + tax = total]`.
  4. Latency: timeout T = 20 s (beyond it → 0); multiplier `1 − 0.2·(t/T)`.
  - `doc_score = (0.9·field_acc + consistency) × latency_mult`
- Round score = mean over the K docs. EMA α = 0.1. New miners start at 0.
- Weights ∝ S^p with p = 4.
- Recompute: a public round log (revealed seed, response hashes, measured latencies, per-field scores, weights). `ledgerline-score recompute <round>` reproduces the on-chain weights.

## 3. Anti-gaming (draft — to be challenged)
1. Memorization: a fresh 256-bit seed per round, revealed only after responses are collected; image metadata stripped.
2. Generator overfitting: (a) hidden template families (hash committed, revealed after ~1 week); (b) ~20% real labelled "anchor" documents; (c) organic spot checks.
3. Validator weight copying: commit-reveal by default; fresh tasks + EMA make stale copied weights diverge; Yuma clipping.
4. Sybil (same model on many hotkeys): **error fingerprinting** (identical *wrong* values on the same fields across docs → cluster → split one reward). Correct identical answers are not penalized. UID burn rises ×1.26 per registration. The heavy-noise tier keeps errors present.
5. Miner-to-miner copying: private signed channels; only possible via collusion → caught by #4.
6. Lazy/random miners: schema gate + field scores → ~0; p = 4 sharpening.
7. Validator favoritism: the seed hash is committed before the round; public recompute logs; Yuma clipping with multiple validators.
8. Miners using centralized APIs: allowed. The commodity is accuracy per cost.

Known residual risks: #4 is weak if a model is 100% correct everywhere; anchors are finite and can leak; it is unverified whether v11 has an on-chain commitments pallet for seed hashes.
