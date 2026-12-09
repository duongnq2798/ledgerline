# Competitor Snapshot: 2026 Bittensor Global Hackathon (Track 1 and Track 3)

Snapshot taken 2026-12-09, the last day of Checkpoint #1. Checkpoint #2 (working prototype) runs Dec 13 to Dec 22, and final submission closes Jan 12, 2027 (UTC+8). Everything below is a mid-race picture: competitors will improve.

## Sources and method

- HackQuest project pages (`https://www.hackquest.io/projects/<slug>`).
- GitHub repos read through `gh api`: metadata, languages, commit counts, file trees, READMEs and key source files.
- **Independent on-chain check.** I queried the Bittensor testnet RPC (`https://test.finney.opentensor.ai`) directly:
  - `SubnetInfoRuntimeApi_get_dynamic_info` returns the subnet's existence and its identity strings.
  - `NeuronInfoRuntimeApi_get_neurons_lite` gives the neuron count.
  - I also scanned NetUIDs 640 to 695 for other hackathon subnets.
- **Live probe of CADENCE.** I called `/api/subnets/status` and ran one full `/api/dispatch/stream` against the deployed site to see which subnet hops actually run live.

### Prize context (from the hackathon page)

| Track | First prize | Second | Third | Community prizes |
|---|---|---|---|---|
| T1 Build a Subnet | $7,000 plus a Bitstarter incubation slot | $2,000 | $1,000 | 10 × $100 |
| T3 Build with Subnets | $1,500 | $1,000 | none | 5 × $100 |

Community prizes are decided by platform voting. The T3 multi-subnet bonus is 1 subnet = +0, 2 = +3, 3 = +6, 4 = +8, 5 or more = +10. Several endpoints of the same subnet count as one integration.

Each HackQuest page shows an unlabeled number after the "Back" link. It is probably a vote or like count, but the page does not say so. It does not track quality at all: Mona shows 2 and GridBand 0, while TailRisk shows 3,207.

---

## Track 1: Build a Subnet

### On-chain verification summary (testnet, queried 2026-12-09)

| Project | Claimed NetUID | Exists on chain | Neurons | On-chain identity set | Verdict |
|---|---|---|---|---|---|
| Tensile | 680 | yes | 3 | "Tensile …DeFi Stress-Testing…" | Real, but thin (3 UIDs) |
| Sabi | 683 | yes | 6 | none | Real; matches the claimed 5 miners and 1 validator |
| TaoTell | 674 | yes | 7 | none | Real; matches validator plus 6 miners |
| Vantage | 682 | yes | 6 | "Vantage …geo-cloaked Web3 wallet drainers… Track 1" | Real |
| Mona | 677 | yes | 8 | "Release verification for Bittensor operators" | Real; largest neuron count |
| CycleTithe | 673 | yes | 5 | "CycleTithe" plus the HackQuest URL | Real |
| GridBand | 669 | yes | 1 | none | Registered only; no miners |
| herdcast | 670 (in its README; not on the HackQuest page) | yes | 3 | none | Real but small |
| Specwright | none | — | — | — | Local subtensor only, waiting on test TAO |
| VeriSignal | none | — | — | — | Docker localnet (`netuid=2`) only |
| Ribosome | none | — | — | — | Mock and simulation only |
| TRACEWARDEN | none | — | — | — | Repo returns 404; no chain evidence |

**Other hackathon-looking subnets found on testnet** (not in the assigned list; HackQuest slugs unknown):

| NetUID | Name | Concept from on-chain identity | Neurons |
|---|---|---|---|
| 661 | Pecunia | Fine-tuned invoice and document extraction ([repo](https://github.com/ykatyhoney/pecunia-subnet)) | 3 |
| 676 | gustus | "Paid for spotting poisoned PyPI releases early" | 3 |
| 679 | NetPulse | Evidence-grounded DNS incident diagnosis | 3 |
| 686 | OpenChem | Chemical formulation and property prediction | 2 |
| 691 | Kober | "C source that compiles to a target's exact bytes", i.e. decompilation | 2 |
| 692 | Quench | Unknown | 8 |

### Per-project records

#### Vantage ([page](https://www.hackquest.io/projects/Vantage-iK0y4w) · [repo](https://github.com/wakhidpangestu/vantage-subnet) · [site](https://vantage-subnet.vercel.app))
- **Concept:** Residential miners in 8 regions use Playwright to compare what a URL serves them against a datacenter baseline, catching geo-cloaked wallet drainers. A Rust pre-sign RPC firewall and a Chrome MV3 extension consume the output.
- **Commodity:** Geo-diverse phishing and drainer verdicts.
- **NetUID 682:** Verified on chain, 6 neurons, identity set. The README claims two validators with permits and CRv3 plus Yuma3.
- **Code depth:** Very high. 119 commits, roughly 12 MB, about 1.8 MB of Python and 1 MB of Rust (miner, validator, relay, gateway, reward.rs), a Solidity threat registry on Subtensor EVM, and 443 claimed tests with a CI matrix.
- **Anti-gaming:**
  - Hard gate, then /24-prefix Sybil decay (1/k).
  - ASN/CIDR datacenter override at 0.25×.
  - RTT-physics bounds against location spoofing.
  - Canary traps.
  - Commit-reveal v3.
- **Demo:** Demo script and screenshots. The site returns 200.
- **Weaknesses:**
  - Heavy over-engineering and buzzword density (post-quantum ML-DSA-65, zkVM and TLSNotary on the roadmap).
  - By its own account, 2 of 4 "Phase 3 gates" are pending (independent multi-region egress hosts, public gateway).
  - Most geo-diversity is still simulated.
  - The hackquest page shows no vote count.
- **Assessment:** The strongest technical-execution entry by volume.

#### TaoTell ([page](https://www.hackquest.io/projects/TaoTell-F3lVtF) · [repo](https://github.com/yu7dan/taotell) · [site](https://taotell-site.vercel.app))
- **Concept:** A calibration-scored forecast subnet on Bittensor network facts (emissions, UID counts) and TAO/USD.
- **NetUID 674:** Verified, 7 neurons. G1 and G2 evidence docs cite extrinsics, and daily rounds were scheduled from Dec 9.
- **Code depth:** Very high. 149 commits (the most of anyone), about 1 MB of Python covering mechanism, attacks, verify and runtime, plus a polished Next.js static site, a browser signing console using Polkadot.js, and a series of design-review docs.
- **Anti-gaming:**
  - Commit-reveal.
  - Pinned-block resolution.
  - Attack module (`mechanism/attacks.py`).
  - Signed, hash-journaled records.
  - One-command reproducibility.
- **Weaknesses:** The market is introspective: forecasting Bittensor itself has a small paying audience. Forecasting is also the most crowded commodity in this field.
- **Assessment:** The strongest on polish and reproducibility.

#### Sabi ([page](https://www.hackquest.io/projects/Sabi) · [repo](https://github.com/G-ojies/sabi-subnet) · [video](https://youtu.be/Vh2kxdebq58))
- **Concept:** Grounded legal retrieval over Nigerian statutes, with questions in English or Pidgin. Miners return the section plus a verbatim quote.
- **NetUID 683:** Verified, 6 neurons. The README reports a 6-hour run: 597 questions, 11 weight sets, and an honest miner paid more than a weak one, with liar, paraphrase and random miners paid 0.
- **Code depth:** Medium and very clean. About 96 KB of Python; 18 commits.
- **Anti-gaming:**
  - Relevance gate and proof gate.
  - Hallucination zeroing.
  - Validator commits to hidden targets.
  - Hotkey-signed answers.
  - `sabi.rescore` audits validator logs.
  - Fixed flaws are documented (title leakage, "paid for nothing").
- **Weaknesses:**
  - Pre-hackathon v1 (repo created Nov 18; the team discloses it).
  - Niche market.
  - Miners are only reachable over LAN.
  - Retrieval answers can be cached once the corpus is public, although LLM-generated questions mitigate this.
- **Assessment:** The most honest and best-evidenced mechanism-to-deployment consistency.

#### CycleTithe ([page](https://www.hackquest.io/projects/CycleTithe) · [repo](https://github.com/mevlanayalcin/cycletithe) · [site](https://cycletithe.94-237-97-125.sslip.io))
- **Concept:** Miners submit Rust kernel patches. Validators compile them to WASM and meter fuel deterministically on Drand-seeded inputs, and only marginal gains over a standing champion are paid.
- **NetUID 673:** Verified, 5 neurons, identity set. The README claims bit-exact weight agreement between two validators.
- **Code depth:** Medium-high. About 235 KB of Python and 65 KB of Rust, 5 tasks each with honest and adversarial kernels, but only 6 commits (bulk drops).
- **Anti-gaming:**
  - Telescoping champion deltas, which defeat whitespace-clone Sybils.
  - Hotkey-bound decayed credit.
  - Dual tail gate.
  - Non-reveal cooldown.
  - Emission burned to UID 0 when the network stagnates.
- **Weaknesses:**
  - Fuel is only a proxy for native speed (Pearson about 0.90).
  - The buyer side (sponsor bounties) is only planned.
- **Assessment:** Strong mechanism design.

#### Tensile ([page](https://www.hackquest.io/projects/Tensile) · [repo](https://github.com/Faiz-abdurrachman/tensile) · [site](https://tensile.faizzz.web.id))
- **Concept:** Red-team miners search for DeFi insolvency attacks while blue-team miners optimize lending risk parameters, with deterministic execution on Rust REVM.
- **Mechanism setup:** Dual mechanism (mechid 0 and 1, split 50/50) and an EVM audit-job contract that burns alpha.
- **NetUID 680:** Verified, but only 3 neurons (owner plus one red and one blue miner).
- **Code depth:** Medium. Python neurons are about 70 KB, plus Rust REVM, Solidity pools and a TypeScript dashboard. The repo has 18 commits made within about 12 hours, between Dec 6 and Dec 7.
- **Anti-gaming:** Drand-timelocked on-chain commitments, so miners run no HTTP server, and a 10-attack adversarial test suite.
- **Weaknesses:**
  - Same author as CADENCE (Track 3).
  - Very high buzzword density.
  - Tiny live network.
  - Pools are simulated, not real protocol state.
- **Assessment:** An ambitious design.

#### Mona ([page](https://www.hackquest.io/projects/Mona) · [repo](https://github.com/dotmantissa/mona) · [video](https://youtu.be/GhTcZHUXeG8))
- **Concept:** Witness groups reproduce Python wheel builds, which gates validator software updates (a supply-chain defense).
- **NetUID 677:** Verified, 8 neurons. Two project-run validators applied identical weights.
- **Code depth:** High. About 570 KB of Python, 46 commits, and an extensive test suite.
- **Anti-gaming:** Commit-before-reveal of rebuild fingerprints. Its own model admits collusion can be profitable under stress, which is unusually candid.
- **Weaknesses:**
  - Very narrow market (Bittensor operators).
  - Dense, hard-to-read pitch.
  - Shows 2 votes.

#### Specwright ([page](https://www.hackquest.io/projects/Specwright) · [repo](https://github.com/VladimirRadev/specwright) · [video](https://youtu.be/AZyTythr4Qw))
- **Concept:** Miners write Foundry test suites that pass every hidden correct implementation and kill hidden mutants.
- **Testnet:** No NetUID yet; there are local-chain e2e evidence files.
- **Code depth:** Medium. About 113 KB of Python and 15 commits.
- **Anti-gaming:**
  - Hotkey- and round-bound commit hashes, so copied commitments never verify.
  - Hidden set sealed with a Drand timelock.
  - The shown implementation is buggy with probability 0.3.
  - Private answer suite pinned by hash.
- **Assessment:** One of the cleanest mechanisms. If it reaches testnet, it is a contender.

#### herdcast ([page](https://www.hackquest.io/projects/herdcast) · [repo](https://github.com/PrafullJ0shi/herdcast) · [site](https://prafullj0shi.github.io/herdcast/))
- **Concept:** Hourly direction forecasts for BTC, ETH, SOL and HYPE, sealed with a Drand timelock and Brier-scored against Hyperliquid prices.
- **Testnet:** Netuid 670, 3 neurons.
- **Code depth:** Small, about 87 KB of Python, but 60 commits and pre-registration docs.
- **Weaknesses:** Commodity price-direction forecasting is a red ocean, with existing mainnet price-prediction subnets, and the page claims no NetUID.

#### GridBand ([page](https://www.hackquest.io/projects/GridBand) · [repo](https://github.com/changer-changer/gridband) · [demo](https://changer-changer.github.io/gridband/demo/))
- **Concept:** Hourly electricity-demand quantile forecasts scored with a proper scoring rule.
- **Testnet:** Netuid 669 holds 1 neuron only.
- **Code depth:** Small, about 118 KB of Python.
- **Weaknesses:** Its own README says the legacy reward can favor misreported quantiles. Shows 0 votes.

#### VeriSignal ([page](https://www.hackquest.io/projects/VeriSignal) · [repo](https://github.com/boscotizzy/verisignal))
- **Concept:** 5-minute DeFi risk probabilities scored with Brier and log loss.
- **Testnet:** Localnet only.
- **Code depth:** Thin: 2 commits and about 65 KB.
- **Weaknesses:** Mostly a proposal so far.

#### Ribosome ([page](https://www.hackquest.io/projects/Ribosome-qcULCy) · [repo](https://github.com/AqilaTheBuilder/ribosome-subnet) · [site](https://ribosome.network/))
- **Concept:** Miners design RNA sequences and are scored by a folding oracle.
- **Mechanism:** Commit-reveal, duplicate gate, diversity bonus.
- **Testnet:** No NetUID.
- **Weaknesses:**
  - Both commits are dated Sept 2026, before the hackathon opened on Nov 26. That is an eligibility and originality risk.
  - The page lists Rust and Web3 in the stack, but the code is pure Python.

#### TRACEWARDEN ([page](https://www.hackquest.io/projects/TRACEWARDEN) · [site](https://tracewarden.aiazimara.com))
- **Concept:** Decentralized security findings from AI-agent execution traces (prompt injection, tool misuse). It selected both T1 and T3.
- **Repo:** [github.com/BROCKUGANDA/tracewarden](https://github.com/BROCKUGANDA/tracewarden) returns 404 (private or deleted).
- **Evidence:** No NetUID and no subnet integrations named.
- **Assessment:** Currently unverifiable. Its 2,297 page count probably reflects marketing.

### Track 1 quality bar

To finish in the top three you need all of the following:

1. **Live testnet subnet:** at least 5 neurons and an on-chain identity set.
2. **Multiple honest and adversarial miners**, with documented emission outcomes (honest paid, cheaters at 0) and the extrinsic IDs to prove it.
3. **Weight-copying defense:** commit-reveal (on by default on new testnet subnets) plus a mechanism-level defense, such as hotkey-bound commitments, timelocked hidden targets, champion deltas or proof gates.
4. **Reproducible audit:** someone else can recompute scores and weights (the Sabi rescore and TaoTell verify pattern).
5. **Second validator**, ideally showing weight agreement (Vantage, CycleTithe and Mona already have this).
6. **A real buyer story:** gateway or API, with a named customer segment and revenue that is not emissions.

**Strongest now:**

1. **Vantage.** Breadth of execution plus a real buyer story (wallet users and wallets).
2. **TaoTell.** Polish, 149 commits, reproducibility and a live daily cadence.
3. **Sabi or CycleTithe.** Sabi has the cleanest mechanism-to-deployment consistency; CycleTithe has the most rigorous anti-Sybil economics.

Specwright is a dark horse if it gets onto testnet.

The common weaknesses across the leaders are introspective or niche markets (TaoTell, Mona), speculative geo infrastructure (Vantage), and tiny live networks run entirely by the team (all of them).

---

## Track 3: Build with Bittensor Subnets

### Per-project records

#### CADENCE ([page](https://www.hackquest.io/projects/CADENCE) · [repo](https://github.com/Faiz-abdurrachman/cadence) · [site](https://cadence.faizzz.web.id) · [video](https://youtu.be/A9oCFhvXVlM))
- **Concept:** Market and on-chain "broadcast studio". From a crypto asset, dTAO subnet or macro topic, it produces a cited brief, a quantile chart, narration audio and visuals. It streams progress over SSE and exposes an MCP server.
- **Code:** 20 commits and about 190 KB of TypeScript (Next.js), with one adapter file per subnet in `src/lib/subnets/`. It implements Bittensor v11 `btauth/1` Ed25519 request signing and discovers subnet services through `services.json` manifests.
- **Claimed subnets:** SN19, SN22, SN91, SN6, SN64 (with SN28 and SN53 failover) and SN117.
- **What actually runs** (measured on the deployed site, 2026-12-09):
  - `/api/subnets/status` reports server keys configured only for **sn19 and sn6**. sn22, sn91, sn64, sn117, sn28, sn53 and the Gamma hotkey all show `false`.
  - A full dispatch returned:
    - **SN19 blockmachine:** `LIVE_KEYLESS`. It fetched only Finney, ETH and Base block heads and gas, which is a thin use.
    - **SN6 Numinous:** `LIVE_KEYLESS`. It returned a DKG round, the top miner and 5 calls.
    - **SN22, SN91, SN64 and SN117:** all `OPEN_PROBE_FALLBACK`. The app only fetches each subnet's model list or `services.json`, then substitutes:
      - public Hacker News, Reddit and news feeds in place of Desearch;
      - a locally computed cone in place of Ephemeris;
      - a template in place of Chutes;
      - browser Web Speech in place of EveryFrame.
- **Integration verdict:** 2 subnets are functional on the public deployment, and only SN6 is used substantively. Real-call code exists for all six, so a judge who brings their own keys (BYOK modal) or uses the `CADENCE_JUDGE_TOKEN` path could see up to 6. To its credit, CADENCE labels every fallback honestly.
- **Quality signals:** The most polished T3 UI (pipeline graph, fan chart, provenance drawer, receipts), an MCP endpoint, and a security posture of CSP, HSTS and rate limits.
- **Weaknesses:**
  - The product is crypto-market content, a crowded category.
  - SN19 is used as a block-height ticker.
  - Live depth depends on keys the author has not funded on the server.

#### VeriTau ([page](https://www.hackquest.io/projects/VeriTau) · [repo](https://github.com/nguyenhuong74/veritau))
- **Concept:** An evidence agent for prediction-market questions. It finds the primary record, runs deterministic arithmetic, and returns a YES, NO or UNCLEAR verdict with citations.
- **Claimed subnets:** SN64 Chutes (planner, reasoner and verifier), SN22 Desearch, SN13 Data Universe and SN6 Numinous. That is 4 subnets, targeting +8.
- **Evidence:** Its own README says the prototype runs in "labelled mock mode" because there are no API keys. Only **SN6 is live**; SN64, SN22 and SN13 run as mocks or a DuckDuckGo fallback.
- **Code:** About 65 KB of JS and 33 commits.
- **Strengths:** Very good research docs, including which subnets have dead APIs (SN1 Apex chat retired, SN4 Targon now GPU rental, SN18 now Zeus).
- **Other gaps:** No deployed URL and no video link.
- **Integration verdict:** 1 functional subnet today, up to 4 once keys are added.

#### TaoLens ([page](https://www.hackquest.io/projects/TaoLens) · [repo](https://github.com/ketong112/taolens) · [site](https://taolens.vercel.app))
- **Concept:** A read-only terminal for SN6 Numinous showing DKG rounds, the miner leaderboard and judging, plus paper forecasting with virtual TAO.
- **Integration verdict:** 1 subnet, SN6, live and keyless.
- **Code:** About 64 KB of React and TypeScript, built in a single 45-minute session (3 commits).
- **Weaknesses:** It is a dashboard over one public API, which earns no bonus.

#### TailRisk on Bittensor ([page](https://www.hackquest.io/projects/TailRisk-on-Bittensor) · [repo](https://github.com/Samuelowoode/tailrisk-bittensor) · [site](https://tailrisk-bittensor.onrender.com/))
- **Concept:** Users pick a subnet as a "signal source" from metagraph.sh, make directional calls on BTC, SOL or TAO, and get scored against CoinGecko.
- **Integration verdict:** 0 functional subnet integrations. It calls only metagraph.sh, a chain explorer, and CoinGecko, never a subnet's service.
- **Code:** About 13 KB, essentially a single `server.js`, extending the author's earlier screener.
- **Quality signals:** Shows the highest count of any project (3,207), which suggests community-prize farming rather than judge-level quality.

#### NaCite ([page](https://www.hackquest.io/projects/NaCite-%E2%80%94-Sodium-Ion-Conductivity-Evidence-Checker) · [repo](https://github.com/xctengfeiwls-creator/NaCite))
- **Concept:** A curation tool for sodium-ion conductivity claims, checked against verbatim paper quotes.
- **Integration verdict:** SN64 Chutes adapter only, and it raises an error without a key. The page says live inference is "the next milestone", so 0 subnets are live.
- **Code:** About 11 KB of Python and 2 commits.
- **Strengths:** The idea is original: a scientific-evidence niche.

#### TRACEWARDEN (also selected T3)
- See the Track 1 entry: no named subnet integrations, and the repo is not public.

### Answer to question 3: how many truly functional distinct subnets the strongest T3 competitor integrates

CADENCE claims 6, and 2 actually run on the public deployment today:

| Subnet | Live on the deployed site? | What it is used for |
|---|---|---|
| SN19 blockmachine | Yes, keyless | Block heads and gas only (thin) |
| SN6 Numinous | Yes, keyless | DKG round, leaderboard and calls (substantive) |
| SN22, SN91, SN64, SN117 | No | Only reachability and model lists are probed; the outputs come from non-Bittensor fallbacks |

Code paths for real calls exist for all six and turn on with BYOK keys or a Gamma hotkey. A judge who adds keys could see 6, but the default judge experience is 2.

VeriTau is 1 of 4 live, TaoLens 1 of 1, NaCite 0 of 1, and TailRisk 0. **No T3 entrant currently demonstrates 3 or more subnets live by default.**

### Track 3 quality bar

The bar is low today, and it is a moving target.

**Strongest now:**

1. **CADENCE.** Polish, MCP, six adapters, honest mode labels.
2. **VeriTau.** Clear product, a deterministic verdict, and strong subnet due diligence, but mock mode.
3. **TaoLens.** Works live, but it is shallow.

**To clearly beat them:**

- 5 or more distinct subnets that are funded and live on the public URL with no judge action needed.
- Each subnet has to do non-trivial work. A block-height ticker or a model-list probe is not enough.
- Per-call receipts showing which hotkey or subnet served each step.
- A product aimed at a non-crypto paying user.

**Prize economics:** T3 first prize is $1,500, against $7,000 plus incubation for T1, and T3 has fewer serious entrants.

---

## Unoccupied idea space (gaps, not recommendations of competitors' ideas)

### Track 1: commodities already taken

| Cluster | Projects |
|---|---|
| Forecasting | TaoTell, herdcast, GridBand, VeriSignal (four entries; the most crowded) |
| Security and supply chain | Vantage, Mona, gustus, NetPulse, TRACEWARDEN |
| DeFi and smart contracts | Tensile, Specwright, VeriSignal |
| Code optimization and compilation | CycleTithe, Kober |
| Science | Ribosome (RNA), OpenChem (chemistry) |
| Retrieval and extraction | Sabi (legal), Pecunia (invoices) |

### Track 1: commodities nobody in this field has taken

All of these have objective, cheaply verifiable scoring:

- **Execution-verified structured generation:**
  - text-to-SQL scored by running queries on hidden databases;
  - spreadsheet or formula synthesis;
  - regex and parser synthesis.
- **Formal proofs and certificates:** Lean or Coq proof terms, or SAT/SMT certificates. A checker is a perfect validator.
- **Combinatorial optimization:**
  - vehicle routing, scheduling, bin-packing and timetabling, with public instance generators;
  - champion-delta style is already used by CycleTithe, so a different payout structure would be needed.
- **Hardware and EDA:** Verilog or RTL that passes hidden testbenches and is scored on area and timing.
- **Speech and audio for low-resource languages:**
  - ASR or TTS scored against held-out recordings;
  - Sabi covers Pidgin only as text.
- **Geospatial and earth observation:** change detection or crop and flood mapping, scored against delayed ground truth.
- **Accessibility and document understanding beyond invoices:** tables, forms, scientific figures, alt-text with verifiable checks.
- **Fuzzing and bug-finding for general software:** crash or coverage proofs on non-Solidity targets. Specwright and Tensile are both Solidity or DeFi only.
- **Robotics and simulation control policies** scored in deterministic simulators.

Before committing to any of these, check the mainnet subnet list for duplicates, because "Bittensor suitability" (10%) penalizes copying a live subnet.

### Track 3: products and subnets already used

- Four of six entries are crypto, market or forecasting products: CADENCE, TailRisk, TaoLens, VeriTau.
- SN6 Numinous appears in three entries (CADENCE, TaoLens, VeriTau), and SN64 Chutes in three (CADENCE, VeriTau, NaCite).

### Track 3: product categories nobody has taken

- Education and tutoring.
- Media localization: transcribe, translate, then voice.
- Developer tooling (code review or PR agents).
- Healthcare and admin paperwork.
- Legal or contract review.
- E-commerce listing generation.
- Journalism and fact-check workflows outside prediction markets.
- Accessibility.
- Enterprise private-data processing using TEE inference.
- Creative production for non-crypto SMBs.

### Track 3: subnet modalities nobody uses live

- Image and video generation (SN117 is fallback-only in CADENCE).
- Social and data scraping at depth (SN13 is mock-only in VeriTau).
- Compute rental and GPU subnets.
- Storage.
- Deepfake and AI-content detection.
- Any 5-subnet chain where every hop is live by default.

### Notable technical enablers seen in competitors

- Bittensor v11 `btauth/1` Ed25519 signing.
- Per-subnet `services.json` manifests (Gamma).
- metagraph.sh as a keyless live registry.

These make multi-subnet integration cheaper than it was. Expect T3 competitors to fund keys before the finals, so the T3 bar will rise.
