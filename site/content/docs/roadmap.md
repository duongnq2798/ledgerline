# Roadmap

Everything on this page is a plan, with the date it is due and how we will know it is done.
What is live is described on the other pages. Plans move; this page changes when they do.

## Where it stands (2026-12-29)

| | Status |
|---|---|
| Subnet on testnet, rounds every 30 minutes, every published round recomputable | Live |
| Copy defenses: coldkey, identity and rare-mistake links (`v4-syn-llr`) | Live since round 46 |
| Public gateway and API (trusted lane) | Live |
| Outside miners | Open to anyone; one (uid 14) on the board since round 277, failing since round 549 (read 2026-12-29); the [miner guide](/docs/mining) is ready |
| Real phone photos in scoring (photo anchors) | Code built; no photos in the scored pool yet |
| A harder document tier (`v5-hard-docs`) | Live since round 535 (2026-12-20 UTC) |
| Service charge on receipts (`receipt.v2`, `v6-service-charge`) | Live since round 898 (2026-12-28 UTC) |
| A second validator | Not live |
| Mainnet | Not registered |

## Phase 1: to the hackathon deadline (2026-12-15 to 2027-01-19)

| Work | Done when |
|---|---|
| Keep netuid 697 up through 2027-01-23 | No gap in published rounds; weights set every third round |
| Outside miners | 3 or more hotkeys we do not run, each scoring above the baseline in at least one round |
| Customer discovery | 5 customer interviews recorded |

## After the submission

Moved here from Phase 1 on 2026-12-29. The dates will be set after 2027-01-19.

| Work | Done when |
|---|---|
| Photo anchors live | About 120 phone photos of printed documents in the scored pool; the leaderboard shows generated and photo accuracy side by side |
| A second validator | A second hotkey sets weights, and both validators' rounds recompute to `MATCH` |

## Phase 2: real documents, first customer (2027-01-20 to 2027-02-12)

| Work | Done when |
|---|---|
| A pilot with one accounting firm or forwarder | A month of their pages through the trusted lane, with an accuracy report against their own entry |
| Paying for pages | Card or USDC payment for pages works end to end, on testnet first |
| Self-serve API keys | Sign-up without a hand-issued key, with a free monthly allowance |
| A weekly public report | Every Monday: rounds, `MATCH` count, outside miners, accuracy on generated documents (and on photos once they are scored), pages served |

## Phase 3: mainnet readiness (2027-02-13 to 2027-03-15)

| Work | Done when |
|---|---|
| Funding for the mainnet registration | One route committed. The registration cost was 220.65 TAO on 2026-12-09 and it moves |
| A mainnet runbook | Validator, gateway and publishing moved to mainnet after a dry run on testnet |
| Go or no-go | The gate below, checked in writing |

## The mainnet gate

Ledgerline registers on mainnet only when all of these hold on the same day. If one fails, it
stays on testnet, and we say so here.

- 60 days of testnet uptime with no `MISMATCH`.
- 5 or more outside miners active in the last 7 days.
- Photo accuracy published for at least 30 days.
- At least one customer paying for pages, or a signed pilot that converts on a stated date.
- The registration funded without selling anything we cannot afford to lose.
- Two validators, or a written reason one is safe for the first month.

## Mechanism work, in order

Each ships as a new formula id ([changelog](/docs/changelog)):

1. A harder document tier, to restore ranking signal. Live as `v5-hard-docs` since round 535.
2. A service charge field on receipts, so a charge is never read as tax. Live as
   `v6-service-charge` since round 898.
3. A near-identity rule that tolerates typos, to link the one copy no rule links today.
4. A second validator on its own host with its own anchor, then liquid alpha on.
5. `weights_version` tied to the formula id.
6. Photo anchors scored as their own stratum (`v2-syn-photo`).
