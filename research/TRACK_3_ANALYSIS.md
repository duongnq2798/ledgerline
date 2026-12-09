# Track 3 Analysis — Build with Bittensor Subnets

> Phase III deliverable. Date: 2026-12-09.
> Inputs: `COMPETITION_REQUIREMENTS.md`, `BITTENSOR_ECOSYSTEM_MAP.md` (~90 subnets), `SUBNET_INTEGRATION_MATRIX.md` (access verified by unauthenticated GET, 2026-12-09), `COMPETITOR_SNAPSHOT.md`.
> ✅ confirmed · ⚠️ inference · ❓ open

## 1. Prize & scoring (✅)
- 1st **$1,500**, 2nd $1,000, plus 5 × $100 community-vote prizes.
- Weights: utility 20 · **effective subnet use 20** · creativity 15 · execution & reliability 15 · UX 10 · competitive advantage 10 · growth 10. **Bonus up to +10** for 5 or more distinct functional subnets (max 110).

## 2. What can actually be integrated today (✅ from the integration matrix)
- **The SDK path to miners is closed for app builders.** v11 removed Axon/Dendrite, and querying miners directly needs a validator permit (~1,000 TAO-equivalent stake on mainnet). So Track 3 apps go through **subnet operators' public APIs**.
- **Distinct subnets with $0 or ≤$1 access today:** SN6 Numinous (forecasts, no key), SN18 Zeus (weather, free key), SN31 rec4ll (vector DB/RAG, free tier), SN28 SayGM / Fugal (LLM, $1 credit), SN85 Vidaio (video upscaling, free credits), blockmachine (free RPC). That is **6 distinct subnets at ~$0, enough for the full +10.**
- Low-cost paid options: SN64 Chutes (open-model LLM inference, pay per token), SN22 Desearch (web/X/Reddit search, ~$0.003 per call), SN13 Data Universe (social data, ~$5), SN117 EveryFrame (image/video, $5 minimum), SN75 Hippius (S3 storage, $10 minimum).
- ⚠️ **Meaningfulness caveat:** several subnet APIs (SayGM, Soren, EveryFrame, Attelier) **resell centralized models** (Claude, GPT, Veo, ElevenLabs) behind their miners. A judge probing "would this work just as well with centralized APIs?" will discount them. Prefer subnets whose commodity is native (Chutes and engy for open-model inference, Desearch, Numinous, Zeus, rec4ll, Hippius).
- ⚠️ **Ecosystem churn:** Targon's inference API returns 410, Apex no longer does inference, SN34 pivoted to an LLM router, and Covenant AI left Bittensor (SN3/39/81). Any product must be designed around **subnet volatility**, which makes a routing/fallback layer a genuine feature rather than decoration.
- ❓ New on-chain API marketplace: subnets publish APIs on-chain and customers pay in "gamma" (TAO-funded USD credit) via hotkey-signed requests. Untested, but potentially a strong "Bittensor-native" differentiator.

## 3. Competition (✅ from `COMPETITOR_SNAPSHOT.md`)
- 6 entries. **CADENCE** leads (claims 6 subnets, but **only 2 run live by default**: SN19 for block heads and SN6; the other four fall back to non-Bittensor stand-ins without judge-supplied keys). VeriTau is 1 of 4 live (README: "mock mode"), TaoLens has 1, NaCite and TailRisk have 0.
- **No Track 3 entry demonstrates 3 or more live subnets by default.** 4 of 6 are crypto or forecasting products.
- **Open space:** a **non-crypto** product (education, localization, legal, accessibility, dev tools) with **5 or more truly live, native subnets by default**, a clear evidence trail per integration, and real UX quality.

## 4. Feasibility for a solo builder
- High. Plain HTTP clients, no chain operations, runs on Windows, deploys on Vercel or Fly. Integration cost ~$0–30.
- Main risks: provider instability (mitigated by an orchestration/fallback layer), and the "is the subnet essential?" critique (mitigated by choosing native commodities and showing measured cost/quality versus a centralized baseline).

## 5. Win probability vs. payout (⚠️ judgment)
- The field is thin, and the bar ("3+ subnets genuinely live") is beatable. A polished non-crypto product with 5–6 live subnets would likely be a **top-2 contender**.
- But the payout is $1,500 / $1,000, against Track 1's $7,000 / $2,000 / $1,000 + incubation.

## 6. Verdict (preliminary)
**Strong backup track and the lowest-risk path.** Choose it over Track 1 if **either** of these holds:
- (a) testnet TAO cannot be obtained within ~3–4 days;
- (b) the user prefers a product and UX showcase over protocol and mechanism work.

A hybrid is **not** possible as one submission (one project per participant). However, a Track 1 subnet with a public API could later become a subnet that *other* Track 3 apps use.
