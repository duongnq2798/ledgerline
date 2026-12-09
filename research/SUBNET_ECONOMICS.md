# Ledgerline: subnet economics under dTAO (researched 2026-12-09)

Scope: how outside revenue becomes value for a subnet today, and what follows for Ledgerline, a document→JSON extraction subnet that sells a per-page API through a validator gateway.

**Tags**
- **[C] CONFIRMED:** read in source code or docs, or measured live on chain today.
- **[S] SNIPPET:** a secondary source (press, analyst, search result) read but not independently verified.
- **[I] INFERRED:** my own reasoning or arithmetic.

**Short links**
- `GH:` = `https://github.com/RaoFoundation/subtensor/blob/main/`
- Live reads were made against mainnet (`finney`) at block ≈9,683,5xx, spec 499, and against testnet at block 8,622,019.
- They were run from `ledgerline-vps` (read-only `btcli` 11.3.8) and from read-only JSON-RPC (`scratchpad/scripts/q_gamma.py`, `q_gamma_test.py`).

Do not redo what is already covered elsewhere:
- Emission split, owner bounds and the `MinerBurned` penalty: see `PROTOCOL_ANTIGAMING_VERIFIED.md` §6.
- Pools, lock and registration numbers: see `BITTENSOR_ARCHITECTURE.md` §0–§1 and §4.

---

## 0. TL;DR

1. **Emission share is price-based again, not flow-based.**
   - Since **2026-06-22** (`c3841130c`, "Switch subnet emissions to price-based shares"), a subnet's share of TAO emission is its **EMA alpha price ÷ Σ EMA prices**. That share is then scaled by `(1 − MinerBurned)` and passed through a Hill emission gate. [C]
   - The Taoflow net-flow code (Nov 2025 → May 2026) is still in the repo, marked `#[allow(dead_code)]`. [C]
   - **Do not pitch "inflows/flow-based emissions".**
2. **Every buy of alpha raises spot price and, slowly, the EMA.** Buyback-and-burn, staking and gamma mints all count. Two limits apply:
   - A new subnet's EMA starts near zero and adapts over weeks.
   - The live gate (bar = 48th-largest share) passes only ~1% of a 0.1% share.
   - **For Ledgerline at hackathon or early-mainnet scale, the TAO emission share is ≈0. Participant alpha emission (≈1 α/block) is what pays miners. Its TAO value is held up only by buy pressure.** [C mechanics, I magnitude]
3. **There is now a protocol-native revenue rail: gamma.**
   - A customer burns the subnet's alpha (bought with TAO or taken from stake) and receives USD-valued credits. They spend these at the owner's or a validator's published service, signing each request with `btauth/1`.
   - Every gamma payment is **a 100% buyback-and-burn**. The service itself is paid nothing on chain. [C]
   - Gamma is live on mainnet: 28 subnets enabled it, 23 publish services, and about **$207k** has been spent in total, 78% of it on Lium. [C live]
   - **Gamma is enabled on testnet with a fresh TAO/USD oracle**, so Ledgerline can demo the payment loop on its testnet netuid. [C live; not yet exercised by us]
4. **Off-chain revenue claims are large and soft.**
   - SubConnect's index estimates ~$70M ARR and says "~14 subnets" fund buybacks. [S]
   - Chutes has been dropped from that index for not reporting revenue or executing buybacks. [S]
   - Independent estimates of Chutes' revenue differ from its own claims by 2–7×. [S]
   - Cite these as estimates or skip them.
5. **Honest Ledgerline loop:**
   - Price per page undercuts ~$0.01/page incumbents.
   - A fixed share of revenue is converted to TAO and stake-burned. Customers paying in gamma are 100% burn.
   - Organic traffic counts for a **bounded** share of miner weight, audited by re-running a sample on other miners.
   - The arithmetic below shows miners capture at most ≈0.7 × buyback dollars at steady state when only buybacks support the price. A 1M pages/month subnet is a small business, not a flywheel. Say so.

---

## 1. Revenue → alpha in production

### 1.1 The mechanisms that exist on chain

| # | Mechanism | How it works | Who can call it | Status |
|---|---|---|---|---|
| A | **Stake-burn buyback** (`add_stake_burn`, `btcli tx stake-burn`) | TAO buys the subnet's alpha from the pool and the alpha is burned in the same transaction. Price rises and supply falls. | **Any signed coldkey** with a registered hotkey on the subnet. The current code has no owner check and no rate limit: `GH:pallets/subtensor/src/staking/recycle_alpha.rs` L131-171. The error doc says `AddStakeBurnRateLimitExceeded` has "no active raise site in current code". | [C]. The "owner only, once per tempo" description at guides.learnbittensor.org/concepts/stake-burn is **legacy**. |
| B | **Plain buyback-and-hold** (`add_stake`) | Revenue buys alpha and keeps it staked, for example in a treasury or to support validators. Price rises; supply does not shrink. | Anyone | [C] |
| C | **Gamma payment** | The customer runs `mint-gamma` (buy alpha with TAO, then burn) or `mint-gamma-with-stake`. The burned alpha is valued at `min(gamma price, spot)` × the TAO/USD oracle, giving 1 gamma per USD. The customer's hotkey runs `spend-gamma` at a service hotkey; the service reads `gamma-spent` and credits the account. | Customer. Requires `gamma_enabled` on the subnet (owner sets it) and network-wide (root). | [C] `GH:docs/guides/gamma.mdx`, `GH:docs/guides/services.mdx`. Release 487 (2026-11-05). Mainnet activation reported around 2026-11-09 [S, 0xsammy]. |
| D | **Gamma emission shares** | A subnet pays up to 10% of its `alpha_out` per target (at most 16 targets) into another subnet's gamma. The chain sells its alpha, buys and burns the target's alpha, and credits the owner deposit. | Owner, only to root-whitelisted targets | [C] `GH:docs/concepts/emission-weights.mdx` §Gamma shares |
| E | **Chain buybacks (protocol, not revenue)** | TAO emission is injected only up to `root_proportion × alpha_emission`. The excess TAO buys alpha on the subnet's own pool. This matters for *older* subnets. | Automatic | [C] `GH:…/coinbase/run_coinbase.rs` L262-279 |
| F | **Fee-in-alpha accounts** (off chain) | The gateway accepts alpha (or TAO) deposits, then sweeps and burns or recycles them. Example: `CortexLM/buyback`, created 2026-09-25, 0 stars, "nothing has touched mainnet funds". | Subnet team | [C] repo README |

### 1.2 What named subnets actually do (skeptical read)

| Subnet | Claimed revenue | Route to alpha | Evidence quality |
|---|---|---|---|
| **SN51 Lium** (GPU rental) | $8–10M annualized (Aug 2026) [S, SubConnect via Crypto Briefing 2026-09-21] | Card, stablecoin, TAO or alpha billing. **Gamma service live: $161.3k cumulative gamma spent**, by far the largest [C live]. Self-reported growth percentages without baselines [S]. | The gamma figure is hard on-chain data. The ARR is an unaudited estimate. |
| **SN4 Targon** | $5.5–6M annualized [S, same source] | No published buyback found. Tokenomist shows an empty buyback field [S]. **No gamma service** [C live]. | Weak |
| **SN64 Chutes** | $4–5M annualized [S] vs Pine Analytics' $1.3–2.4M (Mar 2026) [S]. A Wayback rebuild averages ~$15.6k/day [S, ownyourmind.ai]. | Historically "all revenue → auto-stake buys SN64 alpha" [S, Oak Research]. Ridges paid ~$42k in TAO for about 10 days of inference, "auto-staked to SN64 alpha" [S, Ridges X post]. **As of 2026-12-06 Chutes is dropped from SubConnect's index: "not currently reporting revenue or executing buybacks"** [S, TAO Daily]. Gamma service live: $13.9k spent [C]. | Contested. Pine estimates the emission subsidy at 22–40× customer revenue (Mar 2026) [S]. Critics call the auto-stake loop circular [S, hoge.gg]. DefiLlama "holders revenue" shows $0 per month [S]. |
| **SN62 Ridges** | — | Sells credits at $1.09 via TAO or x402 (`BITTENSOR_ECOSYSTEM_MAP.md`). It is also a *customer* of Chutes. | [S] |
| **SN34 Yugos** (formerly BitMind) | — | Pivoted from deepfake detection to an LLM router. Publishes a gamma service; ~$1 spent. | [C live] |
| **SN28 SayGM, SN24 ms.computer, SN80 OpenRoboto, SN117 EveryFrame, SN53 engy, SN75 Hippius** | — | Gamma services. Spend so far: $7.3k, $5.8k, $11.4k (a suspiciously round number), $2.7k, $2.3k and $2.3k respectively. | [C live]. Spend counts are on chain, but they **cannot distinguish customers from insiders**. |
| SN56 Gradients, SN11 Dippy, SN44 Score, Templar, SN19 | — | No verifiable buyback disclosure found. Gradients bills in TAO deposits; SN19 publishes a gamma service, with $4.62 spent [C live]. SN44 appears in SubConnect's Nov contributor list [S]. | **Unverified. Do not cite figures.** |

**Live gamma census** (mainnet, `GammaSpent` storage summed per netuid) [C]:
- Total ≈ **$207k** since launch, across 21 subnets with any spend.
- SN51 accounts for 78%. Seven subnets have spent more than $2k.
- `SubnetGammaEnabled` = true on 28 netuids.
- Services are published on 23: 19, 22, 24, 25, 28, 34, 51, 53, 58, 64, 75, 76, 80, 81, 90, 91, 94, 103, 105, 110, 117, 118, 127.
- Compare: ~$46k one week after launch (2026-11-17) [S, 0xsammy].
- **Reading:** on-chain, verifiable revenue is about $2–3M/yr annualized, against the ~$70M "ARR" claimed off chain. Most subnet revenue is still fiat and unverifiable.

**Aggregate claims** [S, all SubConnect]:
- $28–35M ARR from 24 subnets, of which 14 do revenue buybacks (Aug 2026).
- ~$70M ARR (Oct and Nov 2026).
- Compute is about 80% of the total.
- External revenue covers 9–23% of emissions (>$300M/yr).
- All unaudited. A "comprehensive report" is promised for early January 2027.

---

## 2. dTAO emission flow today

### 2.1 Rule and timeline [C: `GH:pallets/subtensor/src/coinbase/subnet_emissions.rs`, commit history]

| Date | Change |
|---|---|
| Feb 2025 | dTAO. Shares based on alpha price. |
| 2025-11-05 | "Re-enable tao flow": **Taoflow**, shares from the EMA of net TAO staking flow. |
| 2026-05-03 / 05-19 | Net TAO flow minus protocol cost (`NetTaoFlowEnabled`). |
| **2026-06-22** | **Switched back to price-based shares** (`SubnetMovingPrice` EMA). Injection is capped at `root_proportion × alpha_emission`. `MinerBurned` scaling added. |
| 2026-07-27 | v440 emission gate (Hill function, h = 3). |
| 2026-08-06 / 08-12 | Miner-burn scaling removed, then **restored** (#3071). |

Current rule (`get_shares`):

```
share_i = gate( price_ema_i/Σ × (1 − MinerBurned_i), renormalized )
```

Details:
- **EMA smoothing:** `ema_alpha = base × age/(age + 201,600)`, so a new subnet starts near zero. The spot price feeding the EMA is capped at **1.0 TAO**.
- **Gate:** `gate(s) = 1/(1+(θ/s)^3)`.
  - Live mainnet `EmissionBarRank` = **48**, so θ = the 48th-largest share = **0.00454** [C live]. The docs still say 32.
  - The gate passes 1.3% of a share at 0.05%, 7.9% at 0.2%, 57% at 0.5% and 91% at 1% [I, computed].
- **Flow storage:** `SubnetTaoFlow` / `SubnetEmaTaoFlow` are still updated and readable (`btcli query subnet-tao-flows`). They **do not drive shares**. `NetTaoFlowEnabled` is unset on mainnet [C live].

### 2.2 What the share buys, and what it does not [C `run_coinbase.rs` L243-286]

- **Participants** get `alpha_out = alpha_emission` per block (1 α at the subnet's own halving rate), **independent of the TAO share**. It is split owner 18 / miners 41 / validators 41 by default. Root's baseline comes off the validator slot first.
- **The TAO share** only sets `tao_in`, the pool injection (price-neutral liquidity), plus chain buys once the injection cap binds.
- **So** miners' income in TAO = (alpha emitted) × (alpha price). **Price is everything**, and price is set by buy versus sell flow in the pool.

### 2.3 Effect of buybacks and customer staking [I, from the code above]

- **Stake-burn, gamma mint and `add_stake` all buy alpha.** Each raises spot price immediately and the EMA share over weeks.
- **Burn vs hold:**
  - Burn: removes supply permanently.
  - Stake/hold: the alpha can be sold later.
  - Neither one counts toward "flow" any more for emission purposes.
- **Customer staking:** a customer who stakes TAO instead of paying is simply a staker. It supports price but is not revenue.
- **Owner burn lever:** the owner can still burn miner emission by weighting owner hotkeys. That now **costs TAO share** via `(1 − MinerBurned)` (`PROTOCOL_ANTIGAMING_VERIFIED.md` §6).
  - Live: **~15 mainnet subnets have `MinerBurned` = 1.0**, for example 10, 23, 27, 46, 47, 52, 57, 69, 71, 72, 74, 78, 87, 95, 100. They forfeit their TAO share entirely. [C live]
  - The sanctioned alternative is the explicit `burn`/`recycle` slots (≤33% combined).

---

## 3. Sustainable economics for judges

### 3.1 What Track 1 rewards (`COMPETITION_REQUIREMENTS.md` §5) [C]

| Criterion | Weight | What it implies for the economics section |
|---|---|---|
| Market relevance & commercial potential | 15% | Name the commodity (verified invoice JSON), the buyer and the price gap |
| Incentive mechanism | 30% | Organic-traffic weighting must be *gaming-resistant*, including wash-trading |
| Scalability & economic sustainability | 10% | "Sustainability **beyond emissions**": show revenue → alpha, with numbers |
| Go-to-market | 10% | Customers, channels, monetization, **roadmap to mainnet** |

The competitor bar (`COMPETITOR_SNAPSHOT.md`) asks for "a real buyer story: gateway or API, with a named customer segment and revenue that is not emissions".

### 3.2 Proposed loop [I]

1. **Price.**
   - Standard: **$0.004/page**, 60% below ~$0.01/page (Textract AnalyzeExpense, Azure prebuilt, Google invoice parser; `DOC_AI_RESEARCH.md` §0 #7).
   - Verified: **$0.008/page**. Two miners plus agreement on the critical fields, with a credit refund on audit failure.
   - Free: 500 pages/month.
   - Miner cost on a self-hosted 7B VLM is ~$0.0002–0.001/page [C prices, I throughput].
2. **Payment rails.**
   - (a) **Gamma** on the Ledgerline netuid: the owner hotkey publishes a `set-service` document (OpenAPI + `btauth/1`). This rail is 100% burn by construction.
   - (b) **Card or USDC via x402** at the gateway.
3. **Allocation of fiat/x402 revenue.**
   - **50% → TAO → `stake-burn`** on Ledgerline, batched (for example daily) with a limit price, and each receipt published.
   - 30% → gateway, infrastructure, audit compute.
   - 20% → owner operations.
   - The gamma rail funds no opex, so owner opex there comes from the 18% owner cut.
   - Publish a public buyback ledger: extrinsic hashes plus the revenue reconciliation.
4. **Organic demand feeds miners.**
   - Miner weight = **0.7 × synthetic-benchmark score** (seeded generator, as designed) **+ 0.3 × organic score**.
   - Organic score = pages served × audited quality.
   - A random 5–10% of organic pages are re-run on two other miners. Disagreement on a critical field triggers a penalty.
   - The gateway routes paid jobs to the top-k miners by EMA score.
5. **Wash-trading bound.**
   - A miner that buys its own pages pays $W. At most `0.5 (buyback) × 0.695 (miner capture, §3.3) × 0.3 (organic slice) ≈ 0.10·W` of value comes back to the miner pool.
   - **Self-dealing therefore loses about 90%**, ignoring speculative staker inflows. Keep that product < 1 whenever parameters change.
6. **Pre-revenue (emission only).**
   - Keep the miner share ≥ 33% and pay only for measured quality.
   - Do **not** burn by weighting UID 0 (the `MinerBurned` penalty).
   - Optionally use the explicit `recycle` slot (≤ 33%) to cut sell pressure until buybacks start, then step it down.
   - Expect the alpha price to fall from the registration price (median ≈ 0.0041 TAO) while sell pressure goes unmatched.
7. **Privacy caveat.**
   - The docs state requests carry **no confidentiality guarantee**.
   - The organic tier therefore targets non-sensitive documents (receipts, public filings, research datasets) or customers who opt in.
   - TEE miners (the Chutes/SayGM TDX pattern) are on the roadmap, not claimed.

### 3.3 Numeric scenario [I; every input labeled]

**Assumptions**
- TAO = **$148.77**: the on-chain oracle's accepted price, 2026-12-09 [C].
- New subnet, alpha emission **7,200 α/day** to participants (1 α/block).
- Default split: miners 2,952 α/day, owner 1,296 α/day.
- **Miners and owner sell 100%** of emission (4,248 α/day); validators hold.
- No speculative stakers.
- TAO emission share ≈ 0 (gate and EMA ramp).
- Buyback = 50% of revenue.
- Pool fees and slippage are ignored.

**Steady state:** buy TAO/day = sold α/day × price. So:

```
price ≈ buyback_TAO_per_day / 4,248
miner income ≈ (2,952/4,248) = 69.5% of buyback value
```

| Pages/month | Price/page | Revenue/mo | Buyback/mo | Buyback TAO/day | Implied α price (TAO) | Miner pool value/mo | Miner compute cost/mo |
|---|---|---|---|---|---|---|---|
| 1M | $0.004 | $4,000 | $2,000 | 0.448 | 0.000105 | **≈ $1,390** | $200–1,000 |
| 10M | $0.003 | $30,000 | $15,000 | 3.36 | 0.00079 | ≈ $10,400 | $2k–10k |
| 100M | $0.0025 | $250,000 | $125,000 | 28.0 | 0.0066 | ≈ $86,900 | $20k–100k |

**Reading**
- **1M pages/month** ($48k/yr):
  - Miners roughly break even.
  - The owner's alpha is worth ~$610/mo, and opex comes from the $2,000/mo non-buyback revenue.
  - TAO emission share ≈ 0: price 0.000105 gives a ~0.009% pre-gate share.
- **To earn a meaningful TAO share**, the price must reach roughly the 48th-ranked subnet's level, about 0.006 TAO.
  - That needs ≈ **25 TAO/day** (~$114k/month) of *net* buy pressure: the 100M-pages row.
  - Even then the share is only ~0.4% (~14 TAO/day of injection) after the multi-week EMA ramp.
- **Message for judges:** emission value is tied to paid usage by construction, and a 1M-page pilot is self-funding at the miner level. Do **not** claim a flywheel or a large emission share.

---

## 4. Mainnet path and funding

### 4.1 Registration and lock

- **Live cost:** 220.65 TAO (`btcli subnets create-cost`, mainnet, 2026-12-09). That is **≈ $32.8k at $148.77** [C live].
- **Pricing dynamics:**
  - The price doubles on each registration and decays over 28,800 blocks (~4 days) toward `NetworkMinLockCost` = 1 TAO.
  - At most one registration per 10,800 blocks (~36 h), network-wide.
  - 136 of 160 slots are used (`BITTENSOR_ARCHITECTURE.md` §0) [C].
  - The docs' 1,000 TAO floor and 7,200-block rate limit are stale defaults [C].
- **The lock is not refundable.** It becomes the pool's protocol-owned TAO reserve, and the alpha reserve is sized to the median subnet price (`GH:docs/guides/subnets.mdx` L23-31) [C].
  - What happens to pool TAO on deregistration under the current code was **not verified**. Do not promise any return.
- **Immunity and pruning:**
  - Immunity is 432,000 blocks (~60 days).
  - After that, the non-immune subnet with the **lowest EMA price** is pruned once the limit is full.
  - Pruning or dissolving **destroys all gamma** on the subnet.
  - A pre-revenue subnet at a falling price is the natural pruning candidate. [C rules, I risk]
- **Validators:**
  - `StakeThreshold` is 1,000 TAO.
  - Bootstrap by having a root validator set your hotkey as a child (`set-children`) [C].

### 4.2 Funding paths (realism for a solo builder) [I unless tagged]

| Path | What it is | Fit |
|---|---|---|
| **Hackathon 1st prize** | $7,000 (≈ 47 TAO) plus a **Bitstarter incubation slot**, "subject to program terms, due diligence, launch readiness; does not guarantee mainnet" [C] | Covers about 21% of today's lock. The slot is the most direct route. |
| **Bitstarter crowdloan/launchpad** | On-chain crowdloan; backers get discounted alpha. Reported raises: Quasar 400 TAO, Djinn 600, Handshake58 220 [S, unverified] | **Most realistic.** Target ~250–300 TAO including buffer. Needs traction: testnet uptime, design partners. |
| Bitstarter ML incubator (Const-backed, Jun 2026) | Subnet slot, alpha from day one, Targon compute, Const review. Favors novel training or evaluation methods **over narrow task-specific apps** [S, TAO Daily] | Weak fit for a document-extraction product. Apply only if it is framed as a benchmark or evaluation network. |
| **Native crowdloan + lease** | `create-crowdloan` → `register-leased-network`. Contributors get X% of the 18% owner cut; runs 7–60 days; any surplus above the lock is refunded pro-rata [C `subnets.mdx` L302-330] | Do it yourself, but it needs a community of TAO holders. Leased subnets cannot set gamma shares [C]. |
| **Yuma accelerator (DCG)** | Can cover the registration fee plus go-to-market; ~15–20 subnets accelerated [S]. No public terms or application page found. | Plausible with traction. Apply after testnet, with design-partner letters. |
| Opentensor Foundation grants | **No current public grant program found.** | Do not list it as a path. |
| **Stay off mainnet** | Run the gateway against testnet miners or an existing subnet (Bittensor-adjacent) until demand justifies the lock | A legitimate fallback. Say so in the roadmap. |

**Suggested roadmap**
1. Jan 2027: testnet plus gamma demo, and 2–3 design partners.
2. Q1 2027: Bitstarter slot or crowdloan (~250 TAO), and a Yuma application.
3. Mainnet launch with recycle ≥ 20%, stepped down as buybacks begin.
4. Gamma service on day 1.

---

## 5. Claims we must NOT make

1. "Buybacks/staking raise our emissions via **TAO flow**". Flow-based shares ended 2026-06-22; the rule is price-EMA now.
2. "Buybacks quickly earn us a big TAO emission share". The EMA ramp is about 4 weeks or more and the gate is at rank 48, so a small subnet gets ≈ 0.
3. "Revenue is paid to miners". Miners receive only alpha emission; revenue reaches them only through price.
4. "Gamma pays Ledgerline". Spent gamma pays the service nothing on chain; the burned alpha benefits alpha holders.
5. Chutes / Targon / Lium ARR or "14 subnets buy back" stated as fact. These are unaudited SubConnect estimates, and Chutes is currently delisted. If cited, label them "estimate".
6. "The subnet lock is refundable" or "Bitstarter guarantees mainnet".
7. "Customer documents are private on the network".
8. "The owner can burn miner emission for free" (`MinerBurned` penalty), or "stake-burn is owner-only, once per tempo" (that description is legacy).
9. Any registration cost from the docs (1,000 TAO). Quote the live figure with its date, and note that it moves.

---

## Sources

**Code and docs (RaoFoundation/subtensor, main, read 2026-12-09)**
- `pallets/subtensor/src/coinbase/subnet_emissions.rs` (get_shares, get_shares_flow dead_code) and its commit log (c3841130c, 5c1b38081, 791e9999d, d3f40e44b)
- `pallets/subtensor/src/coinbase/run_coinbase.rs` L243-286
- `pallets/subtensor/src/staking/recycle_alpha.rs` L131-216
- `pallets/subtensor/src/lib.rs` L4234-4334 (gamma storage)
- `docs/concepts/emissions.mdx`, `docs/concepts/emission-weights.mdx`
- `docs/guides/gamma.mdx`, `docs/guides/services.mdx`, `docs/guides/subnets.mdx`
- `docs/tx/stake-burn.mdx`, `docs/hyperparameters/gamma-enabled.mdx`, `docs/errors/chain/AddStakeBurnRateLimitExceeded.mdx`
- Gamma release: "Release 487 — Gamma + Quantum-Resistant Wallets (#3294)", 2026-11-05

**Live chain reads (mainnet and testnet)**
- `subnets create-cost`, `tao-usd-price`, `alpha-prices`, `subnet-tao-flows`, `services`
- `GammaSpent`, `SubnetGammaEnabled`, `MinerBurned`, `EmissionBarRank`, `EmissionGateBar`, `GammaEnabled`, `TaoUsdPrice`

**Press and analysis [S]**
- https://cryptobriefing.com/bittensor-subnets-annualized-revenue/
- https://cryptobriefing.com/bittensor-revenue-run-rate-70m/
- https://taodaily.io/how-bittensor-absorbed-a-7-5m-hit-to-keep-revenue-at-70-million/
- https://ownyourmind.ai/tokenomics/chutes-bittensor-revenue-machine/
- https://oakresearch.io/en/analyses/innovations/rayon-labs-subnet-leader-bittensor-tao
- https://hoge.gg/rayon-labs-chutes-bittensor-subnet-emissions-2026/
- https://x.com/ridges_ai/status/1961219001171710430
- https://www.0xsammy.com/p/bittensors-tao-burn-engine-gamma
- https://www.rootdata.com/projects/detail/chutes?k=MTgyNzI%3D
- https://defillama.com/protocol/chutes
- https://tokenomist.ai/targon/burn
- https://github.com/CortexLM/buyback
- https://guides.learnbittensor.org/concepts/stake-burn (legacy)

**Funding [S]**
- https://www.theblock.co/post/379945/bitstarter-kicks-off-first-crowdfunding-platform-for-bittensor-with-livestream-investment-round
- https://taodaily.io/bitstarter-opens-const-backed-ml-incubator-first-cohort-closes-in-june/
- https://thegrid.id/profiles/bitstarter
- https://pulse2.com/yuma-reaches-200-million-in-staked-assets-as-accelerator-portfolio-grows-134/
- https://www.businesswire.com/news/home/20241120332472/en/DCG-Launches-Yuma-A-New-Subsidiary-Focused-on-Accelerating-Decentralized-Intelligence
