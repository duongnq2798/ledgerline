# Idea Comparison (Phase V)

> Date: 2026-12-09. The track is decided: **Track 1, Build a Subnet** (see `TRACK_1_ANALYSIS.md`). Ideas 11–12 are scored only as cross-track references.
> Every concept was checked against the ~90 mainnet subnets in `BITTENSOR_ECOSYSTEM_MAP.md` and the 51 gallery entries in `COMPETITOR_SNAPSHOT.md`.
> Design principle from Phase III: **the commodity must be verifiable by execution or by construction**. The validator holds exact ground truth, so scores are objective, cheap and recomputable. Several Track 1 competitors rely on LLM judges; we avoid that.

## Scoring weights (from the brief)
Judging alignment 20 · Market need 15 · Solo feasibility 15 · Innovation 15 · Ecosystem contribution 15 · Differentiation 10 · Demo 5 · Commercialization 5. Scores are 1–10 and deliberately conservative.

---

## Concepts

### 1. Document → structured data, with ground truth by construction (working name **"Ledgerline"**)
- **One-liner:** miners turn invoices, receipts, forms and statements (images or PDFs) into schema-valid JSON. Validators score them against documents *they generated themselves*, so the ground truth is exact.
- **Problem:** intelligent document processing (IDP) is a large, recurring spend (accounts payable, KYC, expense, logistics). Accuracy on messy, multilingual documents (e.g. Vietnamese diacritics, e-invoices) is uneven, and vendors are closed.
- **Users:** accounting and fintech SaaS, SME back-offices, BPO firms, developers needing an extraction API.
- **Commodity:** extraction accuracy per page, priced per page.
- **How validators score it:** a seeded procedural generator (random schema + layout + locale values + scan augmentations) renders the document, and the generator keeps the exact JSON. Miners are scored per field: exact match for amounts, IDs and dates; normalized match for text. They also get credit for arithmetic consistency (line items summing to the total) and lose credit for latency.
- **Anti-gaming:** fresh, unbounded tasks each round, so there is nothing to memorize. Validator seeds are hash-committed and revealed later, so anyone can regenerate the documents and recompute every score. Commit-reveal weights. Identical outputs from multiple hotkeys trigger duplicate detection and a split reward, which deters Sybils. Hold-out template families and real "anchor" documents guard against generator overfitting.
- **Overlap:** none on mainnet. The nearest are ReadyAI SN33 (conversation tagging) and Claims SN111 (paper claim graphs). None in the gallery.
- **Complexity / cost:** medium. Generator + scorer are pure Python. Miners can be an OCR baseline or a VLM (open model locally, or via SN64 Chutes). Validator compute is low.
- **Risks:** a gap between synthetic and real documents (mitigated by anchors, augmentation and template rotation); VLM cost for strong miners.
- **Demo:** upload a real invoice and get JSON back; a live leaderboard; adversarial miners (copier, Sybil, random) visibly earning about zero on testnet.

### 2. Text-to-SQL, verified by execution
- Miners answer natural-language questions over procedurally generated databases. Validators compare *result sets* on hidden perturbed copies of the database, so hardcoding fails.
- No mainnet overlap. The market is real (BI, analytics), but frontier LLMs already do it well, so the subnet's advantage over centralized APIs is harder to argue. The natural language is generated from SQL templates and paraphrases, which is a narrow distribution.

### 3. Entity resolution & data cleaning
- The validator corrupts clean synthetic datasets with typos, transliteration, format drift and duplicates. Miners return clusters or clean records, scored by pairwise F1 against the known truth.
- No overlap, and a real data-engineering pain. The demo is less visual, and the buyers' willingness to pay per job is harder to prove.

### 4. Unit-test generation, scored by mutation
- Miners write tests for given code, and the score is the share of injected mutants the tests kill.
- Partial overlap with Hone SN5, Ridges SN62 and Gittensor. Sandboxing untrusted code is a real security and ops burden for a solo builder.

### 5. Time-series anomaly detection with injected anomalies
- The validator injects labelled anomalies into real or synthetic series. Miners return anomaly spans, scored by event-F1.
- Feasible. The market (observability) exists but is served well by cheap statistical tools, and it sits adjacent to the crowded forecasting space.

### 6. Low-resource (Vietnamese) speech recognition
- Strong local relevance. But fresh ground truth requires human-labelled audio. TTS-generated audio can be gamed, because miners can invert the TTS. Not cheaply verifiable.

### 7. Vehicle routing & scheduling optimization
- Objective scoring, but it overlaps Graphite SN43 / CliqueAI SN83 (dormant) and the Apex SN1 optimization competitions. Low novelty.

### 8. Program-by-example (regex/transform synthesis)
- Cleanly verifiable but niche. Hard to argue market size.

### 9. Live web page → structured API
- Overlaps Data Universe SN13 and Desearch SN22. Ground truth on live pages needs a judge.

### 10. Technical translation EN↔VI (round-trip scoring)
- Round-trip and back-translation metrics can be gamed, and it overlaps LLM inference subnets. Weak mechanism.

### 11. (Track 3 reference) Multi-subnet research assistant for Vietnamese SMEs
- 5–6 live subnets are possible (see `SUBNET_INTEGRATION_MATRIX.md`), but the prize ceiling is $1,500, and Track 1 is already chosen.

### 12. (Track 2 reference) Bittensor 11 subnet scaffold + mechanism-conformance tester
- A real gap (no official v11 template), but the track is crowded. **We will build this anyway as internal scaffolding for idea #1** and can open-source it as a by-product.

---

## Weighted scores

| # | Concept | Judg 20 | Mkt 15 | Feas 15 | Innov 15 | Eco 15 | Diff 10 | Demo 5 | Comm 5 | **Total /10** |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | **Ledgerline (document extraction)** | 9 | 9 | 7 | 7 | 8 | 9 | 9 | 9 | **8.25** |
| 3 | Entity resolution / data cleaning | 8 | 7 | 8 | 7 | 7 | 9 | 5 | 7 | **7.45** |
| 2 | Text-to-SQL | 8 | 7 | 7 | 6 | 7 | 8 | 7 | 7 | **7.15** |
| 11 | (T3) Multi-subnet SME assistant | 7 | 7 | 8 | 6 | 6 | 7 | 8 | 6 | 6.85 |
| 5 | Anomaly detection | 7 | 7 | 8 | 6 | 6 | 7 | 7 | 6 | 6.80 |
| 12 | (T2) v11 scaffold + conformance | 6 | 6 | 8 | 7 | 8 | 6 | 5 | 5 | 6.65 |
| 4 | Unit-test generation | 7 | 7 | 5 | 7 | 7 | 6 | 6 | 6 | 6.50 |
| 6 | Vietnamese ASR | 5 | 7 | 4 | 7 | 7 | 8 | 8 | 6 | 6.25 |
| 7 | Routing / scheduling | 6 | 7 | 8 | 4 | 6 | 4 | 6 | 6 | 5.95 |
| 8 | Program-by-example | 6 | 4 | 8 | 6 | 5 | 8 | 5 | 4 | 5.90 |
| 9 | Web → structured API | 6 | 7 | 6 | 5 | 6 | 4 | 7 | 7 | 5.90 |
| 10 | EN↔VI translation | 5 | 6 | 7 | 5 | 6 | 6 | 7 | 6 | 5.85 |

## Recommendation
- **Primary: #1 Ledgerline.** It has the best fit with the 30% incentive-mechanism criterion (exact ground truth, scores anyone can recompute), an evident paying market (good for the 15% market and 10% sustainability criteria), no mainnet or gallery overlap, and the strongest demo.
- **Backup: #3 Entity resolution.** It shares the same "ground truth by construction" architecture, so if the generator approach for documents proves too heavy, most of the validator, scoring and chain code carries over.
- The name "Ledgerline" is a working name. Final naming comes during the design phase.
