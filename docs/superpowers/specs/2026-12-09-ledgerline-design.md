# Ledgerline — Design Spec

| | |
|---|---|
| Status | Approved design of 2026-12-09. The live deployment differs where listed in "Deviations in the deployment" just below; the deployed mechanism is documented in [`docs/mechanism.md`](../../mechanism.md) |
| Track | 2026 Bittensor Global Hackathon, Track 1 "Build a Subnet" |
| Builder | Solo |
| Deadlines | Checkpoint #2 (working prototype) 2026-12-22 · Final submission window 2027-01-10 16:00 to 2027-01-12 15:59 UTC+8 (from the organizers' Track 1 repo, 2026-12-14) |
| Stack | Python 3.12, `bittensor==11.3.8` (no Axon/Dendrite; HTTP + `btauth/1` signed headers), FastAPI, httpx |
| Evidence | `research/MECHANISM_THREAT_MODEL.md`, `REDTEAM_MECHANISM.md`, `PROTOCOL_ANTIGAMING_VERIFIED.md`, `DOC_AI_RESEARCH.md`, `GTM_MARKET_CHECK.md`, `SUBNET_ECONOMICS.md`, `PART4_GTM_ECONOMICS_DEMO.md` |


## Deviations in the deployment (as of 2026-12-14)

The design below is kept as written. The live subnet differs in these places:

| Spec | Deployed | Why |
|---|---|---|
| §4: one round every 50 blocks (~10 min) | One round every 600 drand rounds, about 150 blocks (~30 min) | Generation, 10 miners and the self-check fit in the slot with margin on one shared VPS |
| §4.2: K = 8 documents, 6 synthetic + 2 photo anchors | 8 synthetic documents (stratum `syn`); formula `v4-syn-llr` | The photo pool does not exist yet. `ledgerline/anchors/` builds the pool and print PDF; scheduling is not built |
| §5 item 7 and §10: ANLS\* and field-F1 on the leaderboard | Not built | The leaderboard shows doc_acc, skill, share and latency |
| §5 item 8: confidence (Brier) | Not built (V1) | `doc_score = doc_acc`, as the MVP line says |
| §3.1: organic requests signed with the validator's hotkey | The gateway signs with its own unregistered hotkey, trusted lane only | Keeps the validator key off the internet-facing host; organic traffic only reaches our own miners today |
| §3.4: a CPU budget overrun scores 0 | Logged as a flag, not a zero | Recompute must reproduce scores on other machines; CPU time is not reproducible |
| §8, §6 item 8, §10: CORD realism check, hidden templates, honeypots, canaries, collateral, gamma | Not built (all V1) | Time; listed as open limits in `docs/mechanism.md` |
| §6: identity / coldkey clusters | Built, plus a statistical (LLR) link, `v4-syn-llr`, live from round 133 | Added after red-teaming: blank-one-field copies escaped identity |

Tags used throughout:

- **[MVP]** shipped and demonstrated on testnet by the final submission. Most of it should be ready by Checkpoint #2.
- **[V1]** built if the MVP is stable; specified either way.
- **[ROADMAP]** documented only.
- **[C]** verified at source; **[I]** inferred.

---

## 0. Shared understanding

**What the user asked for:** a Track 1 subnet that can win. It must be honest, with no fabricated integrations, data or results, and it must be buildable by one person before 2027-01-12 with a live testnet NetUID.

**What we are building:** Ledgerline, a subnet whose commodity is **structured JSON extracted from document images that have no machine-readable source**, with accuracy that is measured on every round and can be recomputed by anyone.

**Success criteria:**
1. A live testnet subnet where one validator scores ≥ 2 honest miners and ≥ 4 adversarial miners. Weights are set on chain via commit-reveal, and the extrinsic IDs are recorded.
2. Adversarial miners visibly earn ~0, or their reward is split, for the reasons the mechanism predicts.
3. `ledgerline recompute` reproduces the on-chain u16 weights for any published round.
4. A public gateway lets a judge upload a photo and receive JSON with per-field scores and accuracy context.
5. An open-source repo, a README with an honest threat model, a ≤ 5 min demo + pitch video, and a GTM summary.

**Assumptions (not user statements):**
- Testnet behaviour matches subtensor `main@3efc1d78`.
- The shared VPS (77.216.230.5) has enough CPU and RAM for 1 validator and ~6 miners when the VLM runs behind a remote API.
- A VLM API key will be provided by the user.

**Non-goals for the hackathon:**
- mainnet launch;
- confidentiality of customer documents on the open lane;
- training our own models;
- the hidden-template asset pack, collateral and gamma (all V1).

---

## 1. Commodity and document families

**Task:** the input is a document image plus a `schema_id`. The output is JSON valid against that schema. Per-field confidence is optional in the MVP and scored in V1.

| Family `schema_id` | Role | Tier |
|---|---|---|
| `commercial_invoice.v1` (English, cross-border trade) | Revenue family | MVP |
| `receipt.v1` (VN + EN retail receipts, foreign/SaaS vendor invoices) | Revenue family | MVP |
| `vn_einvoice.v1` (VAT e-invoice under Decree 254/2026/NĐ-CP + Circular 91/2026/TT-BTC) | **Benchmark** family: real ones ship with signed XML, so they carry exact ground truth. Not a revenue line | MVP (synthetic); real pairs [ROADMAP] |
| `packing_list.v1` | Revenue | V1 |
| `bank_statement.v1` | Revenue, **trusted lane only** (sensitive data) | V1 |

**Positioning rationale:** domestic VN e-invoices already exist as XML that MISA and Bizzi sync from the tax portal, so OCR on them is not the market. Trade documents and expense evidence have no XML and are still re-keyed by hand (`GTM_MARKET_CHECK.md` §1).

### 1.1 Field model (all schemas)

| Type | JSON representation | Example fields |
|---|---|---|
| `amount` | JSON **integer in minor units** (VND has no decimals; USD in cents). A string is invalid | `subtotal`, `tax_total`, `total`, line `unit_price`, line `amount` |
| `quantity` | JSON number, ≤ 3 decimals | line `quantity` |
| `date` | `"YYYY-MM-DD"` | `issue_date` |
| `id` | string; normalized by trim, uppercase and the confusable map | `invoice_number`, `seller.tax_id`, `buyer.tax_id`, `vn.ky_hieu`, `vn.ma_cqt`, `currency` (ISO 4217), `hs_code` |
| `enum` | string from a closed set | `vn.tax_rate` ∈ {`0`,`5`,`8`,`10`,`KCT`,`KKKNT`}, `incoterms`, `payment_method` |
| `text` | string | `seller.name`, `seller.address`, `buyer.name`, line `description` |
| `bool` | true/false | `arithmetic_consistent` (does line items ⇒ subtotal ⇒ total add up?) |

- **Every field is nullable.** Ground truth is `null` when the document does not show the field, for example the buyer on a "bán cho người tiêu dùng" invoice, or a honeypot (V1).
- **Critical fields** are `total`, `tax_total`, `seller.tax_id`, `invoice_number` and `issue_date`.
- Exact field lists per schema live in `ledgerline/schemas/*.json` (JSON Schema draft 2020-12). They are the single source of truth for the generator, the scorer and the miners.

---

## 2. Architecture

```
ledgerline/            (one Python package, pure-Python cores, chain code isolated)
  schemas/             JSON Schemas + field metadata (type, critical, weight)
  gen/                 seed → (image, ground_truth, meta). Deterministic
    prng.py            SHAKE256 counter streams; NO stateful PRNG across fields
    families/          one module per schema: data model → template context
    templates/         Jinja2 HTML/CSS per family × layout variant
    render.py          HTML → PNG (headless Chromium via Playwright)
    augment.py         scan tier (blur/JPEG/rotate) + camera-sim tier (perspective, lighting, shadow, paper)
    anchors.py         photo-anchor pool: Merkle root, exposure counts, retirement
  score/               pure functions, no I/O
    normalize.py       NFC, VN tone-placement canonicalization, confusables, casefold
    fields.py          typed comparators → value in [-3, +1]
    lineitems.py       Hungarian matching, soft P/R/F1
    document.py        doc_acc
    aggregate.py       per-stratum EMA (warm-up), baseline-relative skill, geometric mean, latency mult
    clusters.py        hard links + rarity-weighted LLR → clusters
    weights.py         winner pool + skill^3 pool → float weights; u16 quantization mirror
    literature.py      ANLS* + field F1 (reporting only)
  protocol/
    models.py          pydantic request/response models
    caps.py            hard resource caps (pre-parse)
    signing.py         miner response signature (sr25519)
  miner/
    server.py          FastAPI app: POST /extract, GET /health
    backends/          baseline_ocr (RapidOCR + rules), vlm (OpenAI-compatible API), adversarial/*
  validator/
    loop.py            round scheduler
    randomness.py      hash chain + drand pulse → seed_i
    chain.py           metagraph sync, commitments, set_weights (bittensor 11 SDK only here)
    query.py           signed concurrent queries with caps/timeouts
    state.py           EMA state, snapshots, hashing
    logs.py            round log writer, delayed publication
  gateway/
    app.py             FastAPI: upload page, /v1/extract API, leaderboard, round logs, recompute page
  recompute/cli.py     `ledgerline recompute <round>`
  sim/                 Monte-Carlo mechanism simulator → charts for README/pitch
tests/                 unit, property, golden, integration
deploy/                VPS run scripts, supervisor config (user-level), env templates (no secrets)
```

**Boundaries:**
- `gen` and `score` never import `bittensor`, so they run and test anywhere, including Windows.
- All chain calls live in `validator/chain.py` and the miner's auth middleware.
- `score` is the same code the validator and `recompute` run. That is what makes the recompute guarantee hold.

---

## 3. Miner ↔ validator protocol

### 3.1 Request: `POST /extract`

```json
{
  "request_id": "hex32",
  "schema_id": "commercial_invoice.v1",
  "image": {"mime": "image/png", "b64": "..."},
  "deadline_ms": 20000
}
```

- Headers are `btauth/1`, signed by the validator hotkey with receiver binding to the miner's hotkey [C].
- Organic gateway requests use the **same** hotkey and shape (H6 mitigation, V1 canaries).

### 3.2 Response

```json
{"request_id": "hex32", "schema_id": "...", "result": { /* schema-valid */ }, "confidence": {"total": 0.97, "...": 0.8}}
```

- The header `X-Ledgerline-Sig` carries an sr25519 signature by the miner hotkey over `sha256("ledgerline-resp/1" ‖ request_id ‖ sha256(body))`.
- Unsigned or badly signed responses score 0. Signatures make responses non-repudiable and let anyone recompute from the logs.

### 3.3 Miner auth policy (fail-closed)

1. Call `bt.http_auth.configure_verifier` with the allowed validator hotkeys.
2. `verify(...)` checks the signature, receiver, freshness (10 s) and nonce. Unknown or invalid requests get 401.
3. The sender must be in the allowlist (default: the subnet owner's validator hotkey from config) **or** hold a validator permit with stake ≥ `MIN_VALIDATOR_STAKE`. Otherwise 403. On testnet, permits are cheap, so the allowlist is the default.

### 3.4 Caps enforced by the validator before parsing [MVP]

| Cap | Limit |
|---|---|
| Body size | ≤ 256 KB |
| JSON depth | ≤ 8 |
| Line-item rows | ≤ min(200, 2·n_gt + 10) |
| Text field length | ≤ 1 KB |
| Scoring CPU per document | 2 s budget |
| Redirects | none |
| Axon address | private, loopback and link-local refused, except when `LEDGERLINE_ALLOW_LOCAL=1` (localnet / same-host testnet) |
| Concurrency | ≤ 2 requests in flight per miner |

A violation scores 0 for that document, and the round continues.

---

## 4. Round protocol (validator)

**Cadence:**
- One round every **50 blocks** (~10 min).
- `set_weights` once per tempo (360 blocks). This respects `weights_rate_limit` = 100 [C]. Commit-reveal is handled by the SDK.
- Commit-reveal is enabled with `commit_reveal_period` = 2. `immunity_period` stays 5000 > 2 × 360 [C].

### 4.1 Verifiable randomness [MVP]

1. **Chain start.**
   - Draw a secret `x` and compute the hash chain `s_j = H^{N−j}(x)`, j = 0..N, with H = SHA-256 and N = 10,000.
   - Pick `r_start`, a drand quicknet round at least 10 minutes in the future, and `Δ` = 200 drand rounds (≈ 10 min).
   - The anchor `s_0` and the schedule `(r_start, Δ, N, version)` go into every commitment (§4.3).
2. **Round i** has the seed `seed_i = SHAKE256("ledgerline-seed/1" ‖ s_i ‖ drand_randomness(r_start + i·Δ))`.
   - The drand randomness is read from chain storage `Drand.Pulses` [C exists; query helper to verify].
   - The validator waits until the pulse is stored.
3. **What this guarantees:**
   - **No grinding:** `s_i` is fixed by `s_0` before the drand value exists.
   - **No silent skipping:** round indices are dense, and a gap is visible.
   - **Checkable:** anyone verifies `H(s_i) = s_{i−1}`.
4. A chain is re-anchored only on exhaustion or a published incident. Re-anchors are logged and visible on chain.
5. [V1] Additionally commit `s_i` as `TimelockEncrypted` so the chain reveals it, removing the validator's discretion over publication.

### 4.2 Round steps

1. **Generate documents.**
   - Derive `seed_i` and generate **K = 8** documents: 6 synthetic (stratum `syn`, families and difficulty tiers stratified over a window) and 2 photo anchors (stratum `photo`).
   - Anchors are selected by `seed_i` from the active pool, excluding retired anchors.
2. **Query miners.** Every serving miner gets the same 8 documents, in parallel within the caps, with a per-document timeout of 20 s.
3. **Run the baseline.** The validator runs the **reference baseline backend** (RapidOCR + rules) on the same 8 documents.
4. **Score** each document (§5).
5. **Update state** (§6): EMAs, clusters, weights. Write the state snapshot hash.
6. **Log the round** (§7). Commit hashes on chain (§4.3).
7. **Set weights** if this is the first round after a tempo boundary.

**If no miner has positive skill**, skip `set_weights` and log the reason. We never assign weight to UID 0 (no burn) and never fall back to unearned weights.

### 4.3 On-chain commitments [MVP]

- Each round, the validator hotkey calls `Commitments.set_commitment` through `bt.calls.Commitments.set_commitment` + `submit_call(signer="hotkey")`. It is free [C], and the budget is 3,100 bytes per tempo, so 7 rounds × 100 bytes fits.
- Fields (MaxFields = 3):
  1. `Sha256(s_0)`;
  2. `Raw(b"ll1;" + r_start + Δ + N)`;
  3. `Sha256(H(round_log_{i−1}) ‖ H(state_i))`.
- **Storage is overwrite-only** [C]. The round log records each extrinsic hash and block number, so the history can be verified against an archive node or events.

---

## 5. Per-document scoring [MVP]

1. **Gate.** The response must be signed, within the caps, JSON-valid and schema-valid, and correctly typed (amounts are integers). Otherwise `doc_acc` = 0.
2. **Field value** `v_f`:

   | Case | v_f |
   |---|---|
   | GT null, prediction null | +1 (correct abstention) |
   | GT null, prediction non-null | −1 |
   | GT non-null, prediction null | 0 |
   | amount / quantity / date / id / enum / bool exact match after normalization | +1 |
   | Wrong value | −1, or **−3** on a critical field |
   | text | `2·s − 1` with `s = max(0, 1 − 2·CER)`. CER is computed after normalization: NFC, one VN tone-placement convention ("hoà"→"hòa"), confusable map (Đ U+0110 / Ð U+00D0), casefold on names. Null prediction → 0 |

   **Amounts are exact.** There is no tolerance, because ground truth is already an integer in minor units. This removes the tolerance-perturbation evasion.
3. **Header score** `H = max(0, Σ_f w_f·v_f / Σ_f w_f)`, with `w_f` = 2 for critical fields and 1 otherwise.
4. **Line items.**
   - `row_sim` = mean over row fields of `max(0, v_f)`.
   - Hungarian matching maximizes the total `row_sim`. Pairs below 0.5 are unmatched.
   - `P = Σsim/n_pred`, `R = Σsim/n_gt`, `F1_rows = 2PR/(P+R)`. Both empty → 1.0.
   - One row is one printed line number. Wrapped descriptions belong to their row.
5. `doc_acc = 0.65·H + 0.35·F1_rows`.
6. **Latency.** Record the response time per document. The timeout (20 s) makes that document 0. The latency multiplier is applied at aggregation time (§6).
7. **Reporting only:** ANLS\* (arXiv 2402.03848, `anls_star`) and field-F1 are computed per miner per round and shown on the leaderboard and in the README. They never affect weights.
8. **[V1] Confidence:** `doc_score = doc_acc − 0.1·mean_f (conf_f − correct_f)²` (Brier). In the MVP, `doc_score = doc_acc`.

The consistency credit from the draft has been **removed**: generated documents always add up, so it rewarded fabrication.

---

## 6. Scores → weights [MVP unless tagged]

1. **Per-stratum EMA.**
   - For each hotkey and stratum s ∈ {syn, photo}, `A_s ← (1−α_n)·A_s + α_n·mean(doc_score in s this round)` with `α_n = max(0.1, 1/n)`, where n is the number of rounds this hotkey has been scored.
   - History is keyed by hotkey and reset on deregistration. A non-response counts as 0 for that round.
2. **Baseline-relative skill.**
   - `A_ref,s` is the EMA of the validator's baseline on the same documents.
   - `skill_s = max(0, (A_s − A_ref,s)/(1 − A_ref,s))`. A value ≤ 0.02 becomes 0.
3. **Combine strata:** `skill = skill_syn^0.7 · skill_photo^0.3`. In V1 a hidden-template stratum is added: `syn^0.4 · hidden^0.3 · photo^0.3`.
   - **Bootstrap phase:** until the photo-anchor pool is activated (planned for Dec 23–Jan 2), K = 8 synthetic documents are scored and `skill = skill_syn`.
   - The switch to the two-stratum formula is a logged, versioned config change, and recompute reads the version from the round log.
4. **Latency multiplier:** take the median response time over the last 20 rounds. ≤ 8 s → 1.00, linear down to 0.95 at 20 s. `skill ← skill × mult`.
5. **Clusters.**
   - **Hard links** union two hotkeys when they:
     - share a coldkey (`MetagraphNeuron.coldkey` [C]); or
     - return canonically identical responses on ≥ 90% of shared documents over the last 50 rounds, with ≥ 20 documents.
   - **Statistical links** use `LLR_ij = Σ_f 1[ô_i,f = ô_j,f ≠ gt_f]·(−log p̂_f(ô))` over canonical values in the last 50 rounds. `p̂_f(v)` is the Laplace-smoothed share of all miners that output v for field f on that document. Two hotkeys link when `LLR_ij ≥ τ` and they share ≥ 10 informative errors. τ is set from the simulator's honest-pair null distribution at the 99.9th percentile. [V1] replaces this with a permutation test.
   - **IP is evidence, not proof.** Exact-IP equality adds `+log 10` to the LLR. Many honest miners share cloud /24 ranges, and our own demo miners share one VPS.
   - Clusters are the connected components. A cluster's skill is `max` over its members, and members split the cluster's weight equally.
6. **Payout.**
   - **40%** of miner weight goes to the **top cluster**. A challenger replaces the incumbent only when its paired mean difference over shared documents (last 50 rounds) exceeds `δ = max(0.01, 2·SE_paired)`.
   - **60%** is shared ∝ `skill³` across all clusters, including the top one.
   - Validators get weight 0, and **UID 0 gets no burn**.
7. **Quantization mirror.** `weights.py` reproduces the SDK's normalization and u16 quantization exactly, so recompute matches the chain [C: `bt.set_weights` normalizes + quantizes]. Before enabling the 40% pool, check `max_weight_limit` / `min_allowed_weights` on our subnet.
8. **[V1] Collateral.** Enable `collateral_lock_share` [C, owner hyperparameter], blacklist detected clusters, and set `max_allowed_uids` = 64.

**Honest limit (stated in the README):** no output-based rule can stop k *genuinely different* pipelines. The goal is to make Sybils about as expensive as k honest miners.

---

## 7. Logs, publication and recompute [MVP]

**Round log contents** (JSON, canonical serialization, gzip):
- round index i, `s_i`, drand round and randomness, `seed_i`;
- for each document: id, family, tier, stratum, GT hash, image hash, plus renderer version and font-pack hash;
- for each miner: uid, hotkey, coldkey, the signed response body and signature, latency, per-field `v_f`, `doc_acc`, cap violations;
- baseline results;
- pre-state hash, post-state snapshot (EMAs, clusters), float weights and u16 weights when set;
- extrinsic hashes and blocks for commitments and `set_weights`.

**Publication:**
- `H(round_log_i)` is committed on chain in round i+1.
- The full log is published on the gateway ≥ **2 tempos** after the round. The delay keeps scores from undoing commit-reveal.
- **Photo-anchor ground truth is replaced by its hash** until the anchor retires, then published. Retired-anchor rounds become fully recomputable after that.

**`ledgerline recompute <round>`:**
1. Verify the hash chain against the committed anchor and the drand pulse.
2. Regenerate the synthetic ground truth from `seed_i`.
3. Verify the response signatures.
4. Re-score.
5. Apply the state transition from the logged pre-state.
6. Compare the u16 weights with the chain's revealed weights.

It exits non-zero on any mismatch. Miner strings are HTML-escaped on every page.

---

## 8. Data generation [MVP]

- **Randomness.** Every draw comes from `SHAKE256(seed ‖ doc_idx ‖ field_path ‖ counter)`. Faker is allowed only through a fresh instance per field path, seeded from that stream. This closes PRNG state recovery.
- **Content.** Locale-aware fake entities: vi_VN, en_US, plus en_SG and zh-pinyin names for trade documents. Line items have consistent arithmetic, except in a "defective documents" share (~10%), where `arithmetic_consistent` = false is the ground truth.
- **Rendering.**
  - Jinja2 HTML/CSS templates: ≥ 3 layout variants per family in the MVP.
  - Rendered to PNG by Playwright Chromium, with `PLAYWRIGHT_BROWSERS_PATH` inside `~/ledgerline`.
  - Bundled OFL fonts with Vietnamese coverage (Noto, Be Vietnam Pro, Roboto Mono).
  - [V1] A Docker image pins the renderer and publishes its digest.
- **Difficulty tiers:**
  - `clean`;
  - `scan` (blur, JPEG q 40–80, ±3° rotation, salt noise);
  - `camera` (perspective warp, lighting gradient, shadow, paper texture, motion blur).

  Tiers are stratified over a window so every miner sees all of them.
- **Photo anchors.**
  - Generate a private pool of ~100 documents and print them. Take 3 phone photos each (angles, lighting, folds), giving ~300 images.
  - Ground truth is the generator's JSON.
  - The pool's Merkle root is committed when the pool is activated.
  - Each image retires after **20 exposures**. With 2 anchors per round, 300 images last ~10 days, so the pool is refreshed in batches during the hackathon.
  - Every exposure applies fresh light augmentation.
  - **Residual risk:** a team could hand-label anchors. This is bounded by the 0.3 exponent and by retirement, and it is stated in the README.
- **Offline realism check** [V1]: Kendall τ between miner rankings on the CORD receipts (CC BY 4.0) and on our receipt family. CORD is never used for scoring.
- **Benchmark family:** the synthetic `vn_einvoice` generator emits both the rendered PDF/PNG and the matching XML (Circular 91 tag set, to be verified). Real PDF+XML pairs are [ROADMAP], with consent.
- [V1] Hidden template pack, honeypot fields (~5%) and prompt-injection canaries.

---

## 9. Miners

| Miner | Backend | Purpose | Tier |
|---|---|---|---|
| `vlm` | OpenAI-compatible VLM API (Qwen2.5-VL / Qwen3-VL class); JSON-mode prompt per schema; post-validation and repair | Honest, strong | MVP |
| `vlm-b` | The same, with a different model or prompt | Second honest miner, so the 60% pool split is visible | MVP |
| `baseline` | RapidOCR (ONNX, pip-only, CPU) + regex/layout rules | Reference miner; also the validator's floor | MVP |
| `random` | Schema-valid random values | Shows the floor gives ~0 | MVP |
| `prior` | Most frequent value per field from public templates, zero compute | Shows the floor gives 0 | MVP |
| `copy` ×2 | Proxy to `vlm`, verbatim | Exact-copy Sybil pair: clustered and split | MVP |
| `perturb` | Proxy to `vlm`; varies whitespace/case/NFD | Canonical fingerprint still clusters | MVP |
| `oversize` | 50 MB / deeply nested / 10k rows | Rejected; round survives | MVP |
| `partition`, `inverter`, `leak` | — | Partition Sybil, generator-inverter specialist, leaked-seed | V1 |

- Demo miners that must **not** be hard-linked run under **separate coldkeys**. The copies deliberately do too, so detection is shown to come from behaviour, not the coldkey.
- The VLM backend and its API key are chosen by the user (open decision D2). Chutes (SN64) is a candidate because it shows Bittensor composability.

---

## 10. Gateway & product surface [MVP]

FastAPI service on the VPS, public, on a port chosen after `ss -tlnp` and outside 11000–22999.

| Route | What it does |
|---|---|
| `/` | Upload a photo or PDF page, pick a `schema_id`, get JSON with per-field confidence (if provided) and the serving miner's current accuracy |
| `/v1/extract` | The same as an API (API key; free quota) |
| `/leaderboard` | Per-hotkey skill, strata, cluster membership, ANLS\*, field-F1, latency |
| `/rounds/<i>` | Published round logs with recompute instructions; a recompute badge from the validator's own self-check |

- **Lanes:** the gateway routes uploads only to the **trusted lane** (an allowlist of miner hotkeys, in the MVP our own honest miners). The open lane only ever sees generated documents and anchors.
- The upload page states: "demo, do not upload sensitive documents".
- **[V1]:** a gamma `set-service` document on the testnet netuid and an attempt at an end-to-end gamma payment; x402 / MCP tool; canaries mixed into gateway traffic.

---

## 11. Economics & GTM (summary of approved Part 4)

- **Beachhead:** VN accounting-service firms and freight forwarders. Documents: trade docs and non-XML expense evidence.
- **Pricing:** $0.004/page standard; $0.008 verified (two-miner agreement, refund on audit failure); 500 free pages/month.
- **Revenue rails:**
  - (a) gamma, which is 100% buy-and-burn of Ledgerline alpha [C];
  - (b) card / USDC / x402: 50% → TAO → stake-burn on Ledgerline with public receipts, 30% infrastructure, 20% operations.
- **Privacy:** two lanes. The open lane is synthetic only. The trusted lane uses vetted in-region miners or on-prem, as required by Law 91/2025 + Decree 356/2025.
- **Pre-revenue:** emission-only, paid for skill above baseline, with no UID-0 burn. Tatsu SN84 is the lesson: its last commit was "100% burn".
- **Scenario** [I]: 1M pages/month → ~$1.4k/month miner pool value ≈ miner break-even. No flywheel claim.
- **Mainnet:** 220.65 TAO (2026-12-09, non-refundable) via Bitstarter or a crowdloan. Not guaranteed.

**Pitch must NOT claim:**
- flow-based emissions, or a quick or large TAO share;
- "revenue paid to miners", or "gamma pays Ledgerline";
- third-party ARR or buyback figures stated as fact;
- a refundable lock or guaranteed incubation;
- private documents on the open lane;
- a free owner burn;
- a 1,000 TAO registration cost.

---

## 12. Deployment

- **Testnet subnet:** created by the `ledgerline` coldkey (create cost τ1 on 2026-12-09) **after the user's explicit go-ahead**. Then:
  - `btcli hparams start`;
  - hyperparameters `commit_reveal_period` = 2, keep `immunity_period` = 5000, Yuma (default; Yuma3 is on for new subnets [C]);
  - register the validator plus 9 miner hotkeys.

  Registration burn starts at 0.1 τ and grows ×1.26 per registration, with a decay half-life of 360 blocks, so registrations are spaced out. Extra coldkeys are funded from the main coldkey with small testnet transfers.
- **VPS** (shared; the rules in `ops/VPS.md` apply):
  - everything lives under `~/ledgerline`;
  - processes are supervised by `supervisord` installed in the venv (user level, no system units);
  - no apt and no global installs without asking;
  - Playwright system libraries: check first, and ask before installing any.
- **Development:**
  - `gen` and `score` are developed and tested locally (pure Python).
  - Chain integration runs on a localnet container **only if the user approves** running a container on the VPS. Otherwise it goes straight to testnet with low-risk iterations.
- **Secrets:** `.env` files are gitignored. API keys are entered by the user. Wallet mnemonics never leave `~/ledgerline/secrets`.

---

## 13. Testing strategy

| Level | What |
|---|---|
| Unit | Comparators per type; normalization (VN tone placement, confusables); Hungarian/F1 edge cases (empty, spam rows, merged rows); caps; hash chain; EMA warm-up; skill floor; weight rule; u16 mirror |
| Property (hypothesis) | Generator determinism (same seed → identical GT bytes); GT schema-valid; arithmetic consistency except defective docs; score monotonicity (fixing a wrong field never lowers `doc_acc`) |
| Golden | Fixed seeds → frozen GT and scores; recompute of a recorded round matches stored u16 weights |
| Simulator | Operator share vs k for exact / perturb / partition Sybils under the full rule; honest-pair LLR null → τ; rank-swap rate vs δ |
| Integration | Validator + all MVP miners on testnet (or localnet if approved): assert the expected weight ordering (honest > 0; random/prior = 0; copies clustered; oversize round survives) |
| Manual | Gateway upload of real phone photos; recompute from a clean checkout on another machine |

---

## 14. Delivery plan (high level; detailed plan comes from writing-plans)

| Dates | Milestone |
|---|---|
| Dec 9–11 | Spec approved; repo + CI skeleton; schemas; testnet subnet (with user go-ahead) |
| Dec 12–18 | gen (3 families, 3 tiers) + score + baseline + vlm miner + validator loop + caps + commitments/drand |
| **Dec 19–22** | **Checkpoint #2**: testnet with 2 honest + adversarial miners; first round logs; leaderboard v0 |
| Dec 23–Jan 2 | Clusters + winner pool; recompute; photo anchors; simulator; gateway |
| Jan 3–8 | V1 items as time allows (gamma, confidence/Brier, CORD check); design-partner conversations |
| Jan 9–12 | Video, README, GTM summary, submission |

---

## 15. Open decisions & verifications

| # | Item | Owner |
|---|---|---|
| D1 | Go-ahead to create the testnet subnet (locks τ1 tTAO) | User |
| D2 | VLM backend + API key (Chutes / OpenRouter / other); budget | User |
| D3 | May we run a localnet Docker container on the shared VPS? | User |
| D4 | Public Project URL: bare IP:port, or a domain/HTTPS (Cloudflare tunnel)? | User |
| V1 | `Drand.Pulses` query from SDK 11.3.8; `Sha256` field encoding for `set_commitment` (test on testnet/localnet) | Build |
| V2 | `max_weight_limit` / `min_allowed_weights` on our subnet vs the 40% winner pool | Build |
| V3 | Circular 91/2026 XML tag set | Build |
| V4 | Playwright Chromium system dependencies on the VPS | Build (ask before any install) |
| V5 | Gamma end-to-end on testnet | Build (V1) |
