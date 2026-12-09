# Track 2 Analysis — Developer Tools & Infrastructure

> Phase III deliverable. Date: 2026-12-09. Sources: the official judging page (see `COMPETITION_REQUIREMENTS.md` §5) and the HackQuest Project Gallery filtered to this track.
> ✅ confirmed · ⚠️ inference · ❓ open

## 1. Prize & scoring (✅)
- Pool $3,000. 1st **$1,500**, 2nd $1,000, plus 5 × $100 community-vote prizes.
- Weights: problem relevance 10 · **practical utility 25** · **technical execution & reliability 25** · originality 10 · developer experience & adoption 15 · interoperability & extensibility 15.
- No bonus points and no testnet requirement.

## 2. Competition density (✅ gallery, 2026-12-09)
**34 of 51 submissions** selected this track, by far the most crowded. They cluster tightly:

| Cluster | Projects (gallery slugs) | Count |
|---|---|---:|
| Subnet health / emissions / monitoring dashboards | SubnetScope ×4, SubnetPulse ×3 (incl. Subnet-Pulse), TaoPulse ×2, SubnetLens, SubnetScout, TaoScope-Studio, Subnet-Lighthouse, Subnet-Sentinel, Bittensor-Subnet-Operator-Monitor, TaoLens-Audit, TaoTrace | ~16 |
| Yuma consensus replay / incentive simulators / red-team | YumaSim, yumalab, YumaLab, yumabench, Yuma-Replay, YumaGuard, TensorSim, TaoBlueprint, Subnet-Red-Team-Kit, simnet, Score-Nest | ~11 |
| Chain safety / diffing / diagnostics | SubtensorGuard, SubtensorDiff, subnet-doctor, TaoChaos, BESKAR | ~5 |
| Other | TRACEWARDEN (multi-track) | 1 |

⚠️ Two idea spaces, "monitoring dashboard" and "Yuma simulator", are each occupied 10–16 times. A new entry there competes on execution alone, and the judges' "originality & differentiation" score (10%) will be low for all of them.

## 3. Expected value (⚠️ rough, for comparison only)
- First place pays $1,500, which is 21% of Track 1's $7,000 + incubation.
- With 34+ entrants (and more arriving before Jan 12), even a strong entry faces many near-equivalent tools. The judges' attention per project shrinks with density.
- Upside beyond the prize: a widely adopted tool builds reputation. But the hackathon window is too short to show real adoption numbers.

## 4. Genuine unmet developer pains (hypotheses for Phase V)
These are **not** covered by the current gallery clusters. Each needs validation before it becomes an idea.

| Pain | Why it is real | Evidence status |
|---|---|---|
| **v10 → Bittensor 11 migration**: the SDK, btcli and wallet moved into the `subtensor` monorepo, and the old repos and `bittensor-subnet-template` were archived | Every existing subnet and tutorial targets the old layout | ✅ The repo move and archiving are verified (Phase I §8). ❓ How many breaking API changes, and whether subnet teams struggle with them, is unverified (Phase II architecture notes will tell) |
| **No maintained subnet template** after the template repo was archived | New subnet builders lack an official v11 starting point | ✅ Archived. ❓ Whether the monorepo or docs now ship a replacement is being checked |
| Mechanism ↔ implementation consistency (does the deployed validator code actually implement the documented incentive?) | Track 1 judging names this explicitly; nobody tests it | ⚠️ Hypothesis |
| Miner/validator **contract testing** (the synapse schema drifts between miners and validators) | A common production failure mode | ⚠️ Hypothesis |

## 5. Fit with our constraints
- Solo builder, ~34 days, ~13 days to the prototype checkpoint. ✅ Feasible: Track 2 tools are mostly Python packages or CLIs with tests.
- Design and UX skill matters less here (no UX criterion), so our differentiation would have to come from technical depth.

## 6. Verdict (preliminary)
**Not recommended as the primary track.** It is saturated (34 entries in two dominant clusters), has the smallest prize, and offers no bonus mechanics. It stays a **backup option only** if Phase II shows that the Bittensor 11 migration or template gap is a sharp, verifiable pain that nobody in the gallery addresses. Even then, it is worth considering mainly as a component we would build anyway for a Track 1 subnet (for example a v11 subnet scaffold we use ourselves).
