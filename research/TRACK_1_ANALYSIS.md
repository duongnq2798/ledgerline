# Track 1 Analysis — Build a Subnet

> Phase III deliverable. Date: 2026-12-09.
> Inputs: `COMPETITION_REQUIREMENTS.md` (official rules), `BITTENSOR_ARCHITECTURE.md` (live chain queries and v11 SDK), `COMPETITOR_SNAPSHOT.md` (12 Track 1 entries audited, NetUIDs checked on testnet).
> ✅ confirmed · ⚠️ inference · ❓ open

## 1. Prize & scoring (✅)
- 1st **$7,000 + Bitstarter incubation slot** (no mainnet guarantee), 2nd $2,000, 3rd $1,000, plus 10 × $100 community-vote prizes.
- Weights: market 15 · **incentive mechanism 30** · Bittensor suitability 10 · **technical execution 25** (a working testnet deployment, *consistent with the proposed mechanism*) · scalability & sustainability beyond emissions 10 · GTM & roadmap to mainnet 10.
- Hard requirement: a live subnet on testnet plus its NetUID.

## 2. Feasibility for a solo builder (✅ unless marked)

| Factor | Finding | Risk |
|---|---|---|
| Subnet creation cost (testnet) | **1.0 tTAO**. Neuron registration ~0.0005–0.1 tTAO. No validator stake threshold on testnet | Low |
| Rate limit | One subnet per 720 blocks (~2.4 h) network-wide, at most a few hours' wait | Low |
| Activation | `start_call` delay = 0 | Low |
| **Testnet TAO** | **No public faucet.** The only route is asking on the Bittensor Discord. We need about 10–20 tTAO, and the real spend is about 3–5 | **Medium–High: depends on a human, hours to days. Request today.** |
| SDK | Bittensor 11.3.8. **Axon, Dendrite and Synapse were removed**: transport is our own HTTP (FastAPI + httpx) with hotkey-signed `btauth/1` headers. `set_weights` handles commit-reveal automatically | Medium (fewer tutorials), and also an advantage: most competitors are built on older patterns |
| Template | No maintained official template (the old one is archived, built on v10) | Medium: we write the scaffold ourselves |
| **Platform** | Mining and validating are **not supported on Windows**. This machine has WSL2 enabled but **no Linux distro installed**, and **no Docker** | **Medium: install Ubuntu on WSL2 (needs the user's OK) or use a Linux VPS** |
| Uptime during judging | Judges may inspect the metagraph and weights at any time until results (Jan 16) | ⚠️ Needs an always-on host (small VPS) for at least 1 validator + several miners |
| Local iteration | Docker localnet `ghcr.io/raofoundation/subtensor-localnet` (0.25 s blocks, pre-funded) is the documented dev loop | Needs Docker in WSL2 |

**Conclusion:** technically feasible within the schedule. The critical-path external dependency is **testnet TAO**, so start the Discord request immediately, in parallel with building on localnet.

## 3. Competitive bar (from `COMPETITOR_SNAPSHOT.md`)
- Strongest entries: **Vantage** (NetUID 682, wallet-drainer detection, largest codebase, 2 validators, but the multi-region network is largely simulated), **TaoTell** (674, Bittensor-fact forecasting, the most polished and reproducible, small market), **Sabi** (683, grounded legal answers, clean live run) and **CycleTithe** (673, strongest anti-Sybil design).
- Quality bar to beat (⚠️ synthesized):
  1. 5 or more neurons live on testnet with identity set;
  2. **on-chain evidence** that honest miners earn and cheaters get 0 (extrinsic IDs, metagraph snapshots);
  3. defenses beyond the default commit-reveal (anti-copy, anti-collusion, Sybil cost);
  4. **scores anyone can recompute** from published inputs;
  5. a second validator;
  6. a buyer for the commodity who is not paid from emissions.
- **Occupied idea space:** forecasting / predictions (4 entries), security / supply chain (5), legal (Sabi), DeFi stress-testing (Tensile).
- **Open idea space:** commodities **verified by execution**, where the validator can check the output objectively and cheaply instead of judging it. Examples: text-to-SQL against hidden databases, formal proofs (checked by a proof assistant), routing and scheduling optimization (checked by objective score), program repair or fuzzing, low-resource speech or translation (scored against held-out references). ❓ Check mainnet for overlapping subnets before committing.

## 4. Why "verified by execution" fits this track's scoring
- **Incentive mechanism (30%)**: objective checks remove judgment noise and make weight-copying worthless when combined with per-epoch secret tasks and commit-reveal. Sybil miners gain nothing because reward follows quality, not count, and duplicate answers can be detected and split.
- **Technical execution (25%)**: deterministic scoring lets judges **recompute** the weights. That directly evidences the "mechanism ↔ prototype consistency" criterion.
- **Sustainability (10%) and GTM (10%)**: these commodities have external buyers (data teams, logistics, compliance), so the economics need not rely on emissions alone.

## 5. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Testnet TAO arrives late | Build everything on localnet. Post the Discord request today with a clear write-up. Fallback: ask the HackQuest/Federation organizers |
| Mechanism looks good on paper but miners are simulated | Run real miner strategies, honest and adversarial (copier, Sybil, lazy), as separate hotkeys on testnet, and log outcomes |
| Scope creep | One commodity, one task family, one scoring function, done well |
| Windows host | Ubuntu on WSL2 for dev plus a small Linux VPS for 24/7 testnet neurons |
| Duplicate of an existing mainnet subnet | Check Phase II's ecosystem map before selecting |

## 6. Expected value vs. Track 3 (⚠️ rough judgment, not data)

| | Track 1 | Track 3 |
|---|---|---|
| 1st prize | $7,000 + incubation | $1,500 |
| Entrants now | 12 (several strong) | 6 (none with 3+ live subnets by default) |
| Main differentiator needed | Mechanism rigor + recomputable on-chain evidence | Many *truly live* distinct subnets in a non-crypto product with good UX |
| External dependency | Testnet TAO (Discord) + Linux host | Subnet API access (keys / credits), see the integration matrix |

Even if our odds of a top-3 placement are only a third of Track 3's, Track 1's payout structure ($7k/$2k/$1k) gives it the higher expected value. It also matches the brief's instruction to build something that *contributes to* Bittensor rather than just using it.

## 7. Verdict (preliminary)
**Track 1 is the leading candidate**, conditional on:
1. the user starting the testnet TAO request on Discord today;
2. a Linux environment (Ubuntu on WSL2 now, and a small VPS before judging);
3. picking a commodity in the open "verified by execution" space that does not duplicate an existing mainnet subnet.

The final call waits for the Track 3 integration matrix.
