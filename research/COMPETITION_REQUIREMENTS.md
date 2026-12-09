# Competition Requirements — 2026 Bittensor Global Hackathon

> Phase I deliverable. Researched **2026-12-09 14:30 (UTC+7)** directly from the official HackQuest page while signed in as a registered participant.
> Primary source: <https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon> (tabs: Overview, Prizes & Judging, Schedule, Resource, Project Gallery) and the live submission form.
>
> Legend: ✅ **Confirmed** (read on the official page/form) · ⚠️ **Assumption / inference** (not stated, reasoned from evidence) · ❓ **Open question** (needs verification)

---

## 1. Status of our team

| Item | Value | Status |
|---|---|---|
| Registration | Completed 2026-12-09. The page now shows "Start Submit" | ✅ |
| Registrant | Duong Nguyen, Vietnam, solo | ✅ |
| GitHub | `duongnq2798` | ✅ |
| Contact email on file | HackQuest account email | ✅ |
| Telegram | **Not provided yet. The submission form requires it** | ❗ TODO |
| Payout wallet | **Not provided yet. The submission form requires it** | ❗ TODO |

---

## 2. Overview (✅ confirmed)

| Field | Value |
|---|---|
| Host | Federation (logos: Opentensor Foundation · Federation · HackQuest) |
| Platform | HackQuest |
| Mode | Online |
| Dates | 27 Nov 2026 – 12 Jan 2027. "All schedules and deadlines are in UTC+8" |
| Total prize pool | 17,000 USD |
| Registered participants (at time of reading) | 291+ |
| Submitted projects in gallery (at time of reading) | 51 |

---

## 3. Eligibility & rules (✅ confirmed)

| Rule | Text (paraphrased from the official page) |
|---|---|
| Eligibility | Open worldwide to builders **aged 18+**, subject to local laws and sanctions. Organizers, judges and host staff cannot win prizes. |
| Team size | 1–5 members. **Each participant may join only one team and submit one project.** Rosters lock at the submission deadline. |
| Pre-existing projects | Allowed only if clearly disclosed in the README and the submission form. **Judges evaluate only the new code, features or subnet/testnet work built during the hackathon.** Projects that already won a previous hackathon are not eligible without substantial new development. |
| Payouts | On-chain **USDC** transfer within 30 days of the winner announcement, subject to **KYC/sanctions checks**. The winner must provide a valid wallet address. |
| Disclaimer | HackQuest does not judge and does not pay out rewards. **If no submissions, or too few, meet the host's quality bar, prizes may change.** |

Implications:
- ⚠️ We are starting from an empty repository, so everything we build counts as new work. Record dates through git history from day one.
- ⚠️ Only one project per participant, so we pick **one** track. The submission form allows selecting multiple prize tracks ("select all that apply"), but there is a single "Selected Track" field (see §7).

---

## 4. Schedule

The Schedule tab renders times in the browser's local zone (UTC+7, Vietnam). We confirmed this: the tab shows the final deadline as "Jan 12, 22:59", while the Overview gives it as "Jan 12, 11:59 PM UTC+8". Both columns below are derived from that.

| Phase | Official (UTC+8) | Vietnam (UTC+7) | Status on 2026-12-09 |
|---|---|---|---|
| Registration | Nov 27 00:00 → **Jan 12 23:59** | Nov 26 23:00 → Jan 12 22:59 | ✅ Live (we are registered) |
| Phase 1 – Registrations Open | Nov 27 → Nov 27 23:59 | — | Past |
| Phase 2 – Ideation & Technical Exploration | Nov 30 → Dec 4 | — | Past |
| **Checkpoint #1: Project Proposal** | Dec 1 00:00 → **Dec 9 23:59** | → **Dec 9 22:59** | ⚠️ **Closes today, ~8 h left** |
| Phase 3 – Core Building Sprint | Dec 7 → Dec 18 | — | Live |
| **Checkpoint #2: Working Prototype** | Dec 14 00:00 → **Dec 22 23:59** | → Dec 22 22:59 | Upcoming, **13 days** |
| Holiday Break | Dec 23 → Jan 3 | — | Upcoming |
| Phase 4 – Testing, Iteration & Finalization | Jan 4 → Jan 11 | — | Upcoming |
| **Final Submission** | Jan 11 00:00 → **Jan 12 23:59** | → **Jan 12 22:59** | Upcoming, **~34 days** |
| Submission window (form open) | Nov 27 → Jan 12 23:59 | — | ✅ Live now |
| Reward Announcement | **Jan 16 23:59** | Jan 16 22:59 | Upcoming |

❗ **Discrepancy:** the mission brief says the reward announcement is **Jan 19, 2027**. The live official schedule says **Jan 16, 2027**. Use the official date.

❓ **How checkpoints are submitted:** the page has **no separate checkpoint form**. The only form is the project submission form, which is open for the whole window. ⚠️ Inference: the checkpoints are progress milestones. They are probably checked by saving or updating the HackQuest project entry (and its gallery card) before each checkpoint ends. Nothing on the page says that missing a checkpoint disqualifies a team.
**Recommendation:** treat Checkpoint #1 as a "nice to have, cheap to do". If a project direction is chosen today, create the HackQuest project entry with a short proposal before 22:59 (UTC+7). Treat **Checkpoint #2 (Dec 22) as a real internal deadline** for a working prototype, because the holiday break follows it.

---

## 5. Tracks, prizes & judging (✅ confirmed)

### Track 1 — Build a Subnet · 11,000 USD
- 1st **$7,000 + Bitstarter Incubation Slot**\*, 2nd $2,000, 3rd $1,000. Community prizes: 10 × $100, decided by **community voting on the platform**.
- \*The incubation slot is subject to Bitstarter's program terms, due diligence and launch readiness. It does not guarantee a mainnet launch.

| Criterion | Weight | What judges look for (official wording, condensed) |
|---|---:|---|
| Market relevance & commercial potential | 15% | Usefulness of the commodity, market need, addressable market, differentiation |
| **Incentive mechanism design** | **30%** | Soundness, economic efficiency, robustness against gaming, collusion and adversarial behaviour |
| Suitability for Bittensor | 10% | Why distributed competition and incentives give a better or cheaper commodity |
| **Technical execution** | **25%** | Functionality, quality and completeness of the **working testnet implementation**; **consistency between the proposed mechanism and the deployed prototype** |
| Scalability & economic sustainability | 10% | Scale production, keep miners, sustainability **beyond emissions** |
| Go-to-market | 10% | Customers, acquisition channels, monetization, **roadmap to mainnet** |

Hard requirement: a **live subnet on Bittensor Testnet + Testnet NetUID**.

### Track 2 — Developer Tools & Infrastructure · 3,000 USD
- 1st $1,500, 2nd $1,000. Community prizes: 5 × $100 (voting).

| Criterion | Weight |
|---|---:|
| Problem relevance & significance | 10% |
| **Practical utility & impact** | **25%** |
| **Technical execution & reliability** (incl. testing, security, error handling) | **25%** |
| Originality & differentiation | 10% |
| Developer experience & ease of adoption (docs, install, learning curve) | 15% |
| Interoperability & extensibility (compatible with existing tooling, modular, maintainable) | 15% |

### Track 3 — Build with Bittensor Subnets · 3,000 USD
- 1st $1,500, 2nd $1,000. Community prizes: 5 × $100 (voting).

| Criterion | Weight |
|---|---:|
| Product relevance & utility | 20% |
| **Effective use of Bittensor subnets** (subnet commodity central to the core value) | **20%** |
| Creativity & innovation | 15% |
| Technical execution & reliability (incl. reliability and performance of the subnet integrations) | 15% |
| Product design & UX | 10% |
| Competitive advantage (cost, performance, quality or access versus conventional alternatives) | 10% |
| Growth & commercialization potential | 10% |

**Bonus for multiple distinct subnets:** 1 → 0 · 2 → +3 · 3 → +6 · 4 → +8 · 5+ → +10. Maximum score 110.
Each integration must be **functional, demonstrable and meaningful**. Superficial, redundant or decorative integrations do not qualify. **Several models or endpoints of the same subnet count as one integration.**

---

## 6. Required deliverables (✅ confirmed, "Submission Requirements")

| # | Deliverable | Applies to |
|---|---|---|
| 1 | Project overview & track selection: name, concise description, selected track | All |
| 2 | **Open-source** GitHub repo with clear setup instructions and technical docs | All |
| 3 | Functional prototype or proof of concept | All |
| 4 | Demo video or live product walkthrough of the core functionality | All |
| 5 | **Testnet deployment + Testnet NetUID** | **Track 1 only** |
| 6 | Short pitch: brief deck or written summary of the **go-to-market strategy** | All |

---

## 7. Submission form fields (✅ observed live; nothing was submitted)

Form URL: reached via the **Start Submit** button on the hackathon page.

| Field | Required | Notes / what we must prepare |
|---|:-:|---|
| Select the Project to Submit | ✅ | Dropdown. The only option is **"Create new project"**, so the project must first be created as a HackQuest project entry |
| Which Prize Track Do You Belong To (select all that apply) | ✅ | Multi-select of the 3 tracks |
| Your Name | ✅ | ≤300 chars |
| Project Name | ✅ | ≤300 chars |
| **Telegram Account** | ✅ | **Must create or provide one** |
| E-mail Address | ✅ | |
| GitHub Repository Link | ✅ | Public repo |
| Selected Track | ✅ | Single choice |
| Project Description | ✅ | **≤300 chars**, so we need a tight one-paragraph pitch |
| **Project URL** | ✅ | ⚠️ A deployed URL is expected, so plan for hosting |
| **Wallet Address** | ✅ | ⚠️ Payout in USDC on-chain. ❓ Which chain is not stated, so confirm before submitting |
| Anything else (optional) | — | Use for disclosures and links to the integration evidence |
| Testnet NetUID | — (Track 1 needs it) | |
| **Demo & Pitch Video Link** | ✅ | One link covering **both** the demo and the pitch |
| Custom Track | — | Same 3 options |

All text fields are capped at **300 characters**, so long material has to live in the repo or the linked video.

---

## 8. Official technical resources (✅ links from the Resource tab, checked 2026-12-09)

| Resource | URL | Verified state |
|---|---|---|
| Official docs | https://docs.learnbittensor.org/ | Linked by organizers |
| Creating a Subnet | https://docs.learnbittensor.org/subnets/create-a-subnet | Linked |
| Mining | https://docs.learnbittensor.org/miners | Linked |
| Validating | https://docs.learnbittensor.org/validators | Linked |
| Staking & delegation | https://docs.learnbittensor.org/staking-and-delegation/delegation | Linked |
| Website | https://bittensor.com/ | Linked |
| "Bittensor GitHub" | https://github.com/raofoundation | Linked. **Note: not `opentensor`** |

**Critical ecosystem finding (✅ verified through the GitHub API and PyPI):**
- `opentensor/bittensor` now resolves to **`RaoFoundation/bittensor`**, which is **archived** (last push 2026-07-10). Its README says SDK development **moved into the subtensor monorepo (`sdk/python`) and ships as "Bittensor 11"**: one package with the SDK, `btcli` and the wallet. v10 remains installable but gets no further releases.
- **PyPI `bittensor` latest = 11.3.8.** Its repository URL is `github.com/RaoFoundation/subtensor`.
- These are also **archived**: `bittensor-subnet-template`, `btcli`, `btwallet`, `async-substrate-interface`, `bittensor-drand`.
- Actively maintained: `RaoFoundation/subtensor` and `RaoFoundation/polkadot-sdk` (both pushed 2026-12-09).
- ⚠️ Implication: **most tutorials, templates and many competitor projects target the v9/v10 layout** (separate `btcli`, the old subnet template). Any code we write must target **Bittensor 11** APIs, checked against the monorepo source. This also makes v10→v11 migration a real developer pain point (a possible Track 2 angle; Phase III will evaluate it).

---

## 9. Competitive snapshot (✅ counts from the gallery's Prize Track filter, 2026-12-09)

| Track | Projects | Notes |
|---|---:|---|
| Track 1 — Build a Subnet | 12 | e.g. Tensile (claims a live NetUID), Sabi, TRACEWARDEN, VeriSignal, GridBand, herdcast, CycleTithe, Specwright, Mona, Ribosome, TaoTell, Vantage |
| Track 2 — Dev Tools & Infra | **34** | Heavily saturated with **subnet monitors and health dashboards** (SubnetScope ×4, SubnetPulse ×3, TaoPulse ×2, SubnetLens, SubnetScout, TaoScope, Subnet Lighthouse/Sentinel…) and **Yuma/incentive simulators** (YumaSim, yumalab, YumaLab, yumabench, Yuma-Replay, YumaGuard, TensorSim, TaoBlueprint, Subnet Red Team Kit…) |
| Track 3 — Build with Subnets | **6** | CADENCE (claims 6 subnets: SN19, 22, 91, 6, 64, 117), TailRisk, TaoLens, NaCite, VeriTau, TRACEWARDEN (also in T1) |

(Projects can select several tracks, so the counts overlap. TRACEWARDEN is in T1 and T3.)

⚠️ Early read, to be challenged in Phases III–IV:
- **Track 2 is crowded** with near-duplicate monitors and simulators, against the smallest per-project prize odds. Only a clearly different workflow tool could stand out.
- **Track 3 has the fewest entries** and offers +10 bonus points. CADENCE is the main multi-subnet benchmark to beat.
- **Track 1 has the largest prize**, but 30% + 25% of the score depends on mechanism quality and a working testnet deployment. Its feasibility depends on obtaining testnet TAO to register a subnet (❓ cost and faucet availability are verified in Phase III).
- Heart counts on gallery cards (e.g. 3,208 for TailRisk) feed **community-vote prizes**, so social distribution matters for the $100 prizes.

---

## 10. Open questions (to verify later)

1. ❓ Checkpoint mechanics: is the proposal or prototype checked through the HackQuest project entry, or is it informal? Ask in the HackQuest or Federation community channel.
2. ❓ Wallet chain for the USDC payout (EVM? Solana? Bittensor EVM?).
3. ❓ Testnet subnet registration cost (burn) and how to get testnet TAO (faucet or Discord request). Phase III.
4. ❓ Do the judges weigh community votes at all, beyond the community prizes? Nothing on the page says so.
5. ❓ Any announcements posted in the HackQuest notifications or Discord after launch. None are shown on the hackathon page.

---

## 11. Actionable next steps

| When | Action |
|---|---|
| Today (before 22:59 UTC+7) | Optional: if a direction is chosen, create the HackQuest project entry with a short proposal (Checkpoint #1) |
| Next | Phase II: ecosystem and SDK research on Bittensor 11 + subnet access map |
| Next | Phase III: track analysis, especially Track 3 (low competition + bonus) versus Track 1 (prize size, testnet feasibility) |
| By Dec 22 | Working prototype (Checkpoint #2), before the holiday break |
| Before submitting | Telegram account, wallet address (chain confirmed), deployed Project URL, demo+pitch video |
