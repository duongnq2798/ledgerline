# Ledgerline — Part 4: GTM, economics, demo plan (draft for approval)

> Date: 2026-12-09.
> Evidence: `GTM_MARKET_CHECK.md` (market, competitors, privacy law, Tatsu post-mortem §7), `SUBNET_ECONOMICS.md` (dTAO emission rule, gamma, scenario, "must NOT claim" list §5), `DOC_AI_RESEARCH.md` (pricing, models), `COMPETITION_REQUIREMENTS.md` (deliverables).
> Tags: [C] confirmed at source · [S] snippet only · [I] inferred / assumption.

## 4.1 Positioning (changed by the market check)

**One line:** Ledgerline is a Bittensor subnet that turns trade and expense documents *without machine-readable data* into audited JSON. Its accuracy is re-measured every round and can be recomputed by anyone.

**What we no longer pitch:** "OCR for Vietnam's 8B e-invoices/year". Those already exist as XML, and MISA and Bizzi sync them from the tax portal [C].

**Document families**

| Role | Family | Why |
|---|---|---|
| Revenue, MVP | **Cross-border trade docs** (English commercial invoice; packing list in V1) | No XML exists; >45k VN logistics firms [S]; low privacy risk |
| Revenue, MVP | **Non-XML expense evidence** (retail receipts; foreign and SaaS vendor invoices) | Accounting-service firms re-key these by hand |
| Benchmark, MVP | **VN VAT e-invoice** (Decree 254/2026 + Circular 91/2026) | Every real PDF has a matching signed XML, which is exact real-world ground truth. It is our public accuracy yardstick, not a revenue line |
| V1, trusted lane only | Bank statements (sao kê) | Real demand and no VN vendor publishes this [S], but the data is sensitive under Decree 356/2025 |
| Dropped | ID / eKYC, household-business receipts | ID/eKYC is commoditised (~$0.03/request); household businesses lose demand once the lump-sum tax ends |

**Differentiation vs prior art**

| Prior art | What it was | How Ledgerline differs |
|---|---|---|
| Tatsu SN84 | Archived in practice: 70% then **100% of miner emission burned**, then a pivot [C, repo commit "100% burn"] | Business schemas you can sell, not capability tasks |
| DocuNet | Ideathon pitch, not built | Paid rail from day 1 (gamma + gateway) |
| Chutes docuextract | Raw inference, no measured accuracy | Confident-wrong answers penalised; Sybil-resistant cluster rewards; recomputable accuracy, which no VN vendor publishes |

## 4.2 Customers & go-to-market

- **Beachhead (first 90 days after the hackathon):** 1–2 accounting-service firms plus 1 freight forwarder in VN as design partners. Offer free pilot pages in exchange for consented sample documents. These become photo-anchor material and later private anchors.
- **The one number that decides the lead family:** the share of a firm's monthly pages that have no XML. We ask it in every discovery interview (open item).
- **Distribution:**
  1. REST API + Python/JS SDK;
  2. an MCP tool and x402 pay-per-call, so AI agents can buy extraction directly;
  3. integrations with accounting tools (MISA/Bizzi export formats) in V1.
- **Pricing:**

  | Tier | Price | What you get |
  |---|---|---|
  | Standard | **$0.004/page** | Single best miner |
  | Verified | $0.008/page | Two-miner agreement on critical fields, refund on audit failure |
  | Free | 500 pages/month | — |

  Reference points: global APIs ~$0.01/page [C]; Bizzi 250–1,000 VND/invoice and MISA ~$0.02 [S]; miner cost on a self-hosted 7B VLM ~$0.0002–0.001/page [I].
- **Privacy, as two lanes** (answers the expected judge objection):
  - The **open lane**: permissionless miners compete on synthetic and benchmark documents only. That is where the incentive mechanism runs.
  - The **trusted lane**: customer pages go only to vetted, in-region miners under a data-processing agreement, or on-prem as the *published winning model*. Law 91/2025 + Decree 356/2025 treat sending documents to unknown foreign miners as a cross-border transfer, so the open lane never sees customer data [C].
  - We do **not** claim customer documents are private on the open lane.

## 4.3 Economics (honest version)

**How value reaches miners today** [C]
- Miners are paid only in alpha emission: ~1 α/block, split 18% owner / 41% miners / 41% validators.
- Since 2026-06-22 a subnet's TAO emission share is price-based: EMA alpha price share × (1 − MinerBurned), behind a top-48 gate. It is not flow-based.
- So revenue helps miners only by buying alpha.

**Two revenue rails**
1. **Gamma** (protocol-native, live on mainnet and enabled on testnet [C]). The customer mints gamma, which buys and burns Ledgerline alpha (1 gamma ≈ $1), then spends it at our service hotkey. 100% of it becomes buy pressure. It pays the service nothing directly.
2. **Card / USDC / x402 at the gateway.** 50% goes to TAO → `stake-burn` on Ledgerline, batched daily, with **public receipts** (extrinsic hashes plus revenue reconciliation). 30% goes to infrastructure and audit compute, 20% to operations.

**Organic demand → miners** [V1, trusted lane]
- Paid jobs route to the top-k miners by score.
- A small organic-quality term enters the weights, audited by re-running a 5–10% sample on other miners.
- Wash trading returns ≤ ~10% of what a miner spends on fake traffic [I, SUBNET_ECONOMICS §3.2].

**Pre-revenue**
- Emission-only, paid strictly for measured skill above the baseline.
- **No UID-0 burn.** That is the Tatsu failure mode, and it also triggers the MinerBurned penalty.

**Scenario** [I; TAO = $148.77 oracle, 2026-12-09; miners and owner sell all emission]

| Pages/month | Revenue/month | Miner pool value/month | Miner compute/month |
|---|---|---|---|
| 1M | $4k | ~$1.4k | $0.2–1k |
| 10M | $30k | ~$10k | $2–10k |

At 1M pages/month, miners roughly break even and the subnet is self-funding at the miner level. A meaningful TAO emission share needs ~100M pages/month of net buy pressure. **We say so and do not claim a flywheel.**

**Mainnet path** [C live]
- Creating a subnet costs **220.65 TAO (~$32.8k)**, non-refundable.
- Path: testnet + gamma demo + design partners (Jan 2027) → Bitstarter slot or native crowdloan → Yuma accelerator. None of these steps is guaranteed.

**Must-not-claim list** (SUBNET_ECONOMICS §5) is adopted verbatim in the pitch review checklist.

## 4.4 Demo & pitch video (one link, target ≤ 5 min)

| t | Segment | What is on screen (all real, nothing mocked) |
|---|---|---|
| 0:00–0:30 | Problem | Re-keying a foreign commercial invoice and a receipt into accounting software. The cost per page; why XML already solved VN e-invoices but not these |
| 0:30–1:15 | Product | Upload a **real** phone photo of a commercial invoice to the gateway → JSON with per-field confidence → copy into a spreadsheet. Show latency and price |
| 1:15–2:15 | Subnet live | Testnet NetUID on taostats/btcli; validator log of one round: drand-mixed seed commitment (extrinsic), 8 docs, miner responses, scores; `set_weights` extrinsic |
| 2:15–3:15 | Anti-gaming proof | Metagraph after N rounds: honest VLM miner on top; baseline-level miner ~0; random ~0; exact-copy Sybil pair clustered and split; oversized-response miner rejected while the round survives. Simulator chart: operator share vs k copies |
| 3:15–3:45 | Verifiability | `ledgerline recompute <round>` reproduces the on-chain u16 weights byte-for-byte; the public round-log page |
| 3:45–4:15 | Benchmark | VN e-invoice benchmark (PDF ↔ signed XML) plus CORD offline ranking agreement (Kendall τ). Accuracy table: miners vs baseline, ANLS\* |
| 4:15–4:45 | Business | Gamma payment on testnet *if exercised successfully* (else shown as a spec, labelled); pricing; two-lane privacy; design-partner pipeline (only real conversations are named) |
| 4:45–5:00 | Ask | Roadmap and mainnet path |

**Supporting deliverables**
- Public GitHub repo (README with the threat model and honest limits).
- `docs/` with the mechanism spec.
- A deployed gateway URL (the Project URL field) with the leaderboard and recompute page.
- A one-page GTM summary.
- HackQuest fields filled (≤ 300 chars each).

## 4.5 Timeline (solo, today 2026-12-09)

| Dates | Milestone |
|---|---|
| Dec 9–11 | Spec + plan; testnet subnet registered (needs user go-ahead); repo skeleton; localnet up |
| Dec 12–18 | Generator (3 families) + scorer + baseline miner + VLM miner + validator loop on localnet; caps; drand/commitments |
| Dec 19–22 | **Checkpoint #2:** testnet deployment with 1 validator and 2 honest + 3 adversarial miners; first public round logs |
| Dec 23–Jan 2 | Clusters + winner pool; recompute tool; photo anchors (print + phone, ~100); simulator; gateway + leaderboard page |
| Jan 3–8 | Gamma service demo attempt; VN e-invoice benchmark; CORD offline check; design-partner conversations |
| Jan 9–12 | Video, README polish, submission (deadline Jan 12, 22:59 UTC+7) |

## 4.6 Open items before freezing
1. Exercise gamma on testnet end-to-end (enabled [C], not yet run by us).
2. Discovery interviews: the share of non-XML pages per firm.
3. Bizzi/MISA price tables at source (SNIPPET only today).
4. Verify the Circular 91/2026 XML tag set for the benchmark family.
5. Photo-anchor logistics: printer + phone, ~2 hours for 100 shots.
