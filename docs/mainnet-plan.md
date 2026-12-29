# Ledgerline: the road to mainnet (90 days) and the story we tell

Written 2026-12-15, the day after submission. Covers 2026-12-15 to 2027-03-15. Every number below
is from the live testnet subnet (netuid 697) or from `docs/pitch.md`; everything dated after
that day is a plan. Re-read and re-date it every two weeks. Last re-read 2026-12-29: the counts in
§1 and §2, items 1.3 and 1.4, and the scoreboard in §7.

## 1. The goal, stated so we can tell if we are failing

The ambition: **become the top subnet on mainnet, with the stakers, miners and users to match.**

What "top" means on chain: a subnet's TAO emission share follows its EMA alpha price, behind a
gate at the 48th-ranked share (`docs/pitch.md` §6). Rank is bought by demand for the alpha, and
demand comes from people who believe the subnet produces something worth paying for. Code
quality alone moves none of it. So the ambition breaks into stages we can measure:

| Stage | What it means | Target date |
|---|---|---|
| 1. Best-built in the hackathon | Win or place in Track 1 | 2027-01-23 (results) |
| 2. Best in its category | The reference subnet for document extraction: real documents, published accuracy, outside miners | 2027-03-15 (end of this plan) |
| 3. Paying its own way | Paid pages fund buybacks; the gateway serves real customers | Q2 2027 |
| 4. Top rank by emission | Alpha demand from revenue and believers, sustained | after mainnet, no date promised |

Stages 1 to 3 are in our hands. Stage 4 is earned from them; this plan does not promise it.

### Where we are honestly weak today

1. **Sim-to-real.** Every scored document is synthetic. Nobody has shown a high score here means
   good reading of a crumpled phone photo.
2. **No revenue.** No customer, interview or letter of intent yet.
3. **One outside miner** (uid 14, since round 277), failing since round 549 (read 2026-12-29). The
   other 10 queried miners are ours, on one shared VPS.
4. **Single validator** that knows future seeds.
5. **Solo team.** Uptime, miner support, sales and building compete for one person's day.

Each phase below closes part of this list. A phase that closes none of it failed, whatever else
it shipped.

## 2. The story

### One line

> **Every score has a receipt.**

### The problem every Bittensor participant already feels

Validator scoring is a black box. Miners get a 0 and never learn why. Validators copy each
other's weights. Stakers back a subnet on faith. Customers can't tell whether "decentralised AI"
is better than the API they already pay for.

### What Ledgerline does about it

- **The validator knows every answer before the miners do.** It renders each invoice and receipt
  from a seed, so ground truth is exact: no human labels, no LLM judge.
- **The validator can't pick the test.** Each round's seed mixes a hash chain committed on chain
  before the round with that round's drand pulse.
- **Copies share one paycheck.** Hotkeys that answer the same, or repeat each other's rare
  mistakes, are linked into one cluster and split one share. Live: 5 hotkeys, 1 share.
- **Anyone can check all of it.** Every round's documents, answers, scores and weights are
  published; one command recomputes them and compares against the chain. 905 of 905 checked
  rounds MATCH, 0 MISMATCH (2026-12-29).

### Three audiences, one story

| Audience | What they want | What we say | Proof we point to |
|---|---|---|---|
| **Miners** | A fair game they can win | The rules are public and exact. A 0 comes with its reason. You can test your miner against the real judge before you spend anything. | `ledgerline miner-check`, the per-field `reason` in every round log, the leaderboard |
| **Stakers** | A subnet whose emission goes to real work | Emission goes to measured skill, never to copies or to uid 0. You don't have to trust us: recompute any round. Paid use buys back alpha, on a public ledger. | `/verify`, the MATCH count, the buyback ledger (once revenue exists) |
| **Customers** | Cheaper extraction they can trust | Invoice and receipt pages to schema JSON at about $0.004 a page, with accuracy measured in public every 30 minutes. | `POST /v1/extract`, the leaderboard, a pilot report against their own manual entry |

### Rules for anything we publish

- Numbers come from the live logs on the day of posting, with the date.
- Plans are called plans. Nothing unbuilt is described as live.
- No price talk about the alpha, no "number go up", no promised returns. We describe what the
  subnet does and how to check it; the reader decides.
- No claims about other subnets we have not checked. Never "the only"; say what we do.
- No emoji in posts under the founder's name. Casual, short, human.
- Bittensor Discord (moderator rules, 2026-12-14): post only in our own channel #t・ledgerline・697,
  never in other channels; keep it to mining and validating. No staking, buyback, revenue-share or
  price talk there, never @everyone or @here (ping the subnet role), and nothing that implies OTF
  endorsement. Staker-facing posts go on X or the dTAO community Discord. **Update 2026-12-21:** the
  channel was removed from the server, so until there is a new one, nothing is posted there.
- Opentensor ran the hackathon; we never imply it endorses Ledgerline.

## 3. The 90 days

### Phase 1: win the hackathon (2026-12-15 to 2027-01-19)

Closes: weakness 3, and starts 2. Weaknesses 1 and 4 wait for items 1.3 and 1.4, which moved on
2026-12-29 to after the submission.

| # | Work | Done when |
|---|---|---|
| 1.1 | Keep 697 up through 2027-01-23 (the Track 1 repo requires it) | No gap in published rounds; weights set every third round |
| 1.2 | Outside miners | 3 or more hotkeys we don't run, each scoring above baseline in at least one round. Posts ready in `docs/social/outside-miners/posts.md` |
| 1.3 | Photo anchors live (moved after the submission; date to be set then) | About 120 phone photos of printed documents in the scored pool; the leaderboard shows synthetic and photo accuracy side by side |
| 1.4 | Second validator (moved after the submission; date to be set then) | A second hotkey sets weights; both MATCH on recompute |
| 1.5 | Customer discovery | 5 interviews logged in `docs/gtm/customer-discovery/evidence.md`, the "pages without XML" number from each |
| 1.6 | Final submission refresh | README, pitch and HackQuest numbers re-read on 2027-01-16; submitted by 2027-01-17 |

### Phase 2: real documents, first money (2027-01-20 to 2027-02-12)

Closes: weaknesses 1 and 2.

| # | Work | Done when |
|---|---|---|
| 2.1 | Pilot with 1 accounting firm or forwarder | One month of their non-XML pages through the trusted lane; an accuracy report against their own entry; a MISA/Fast import sheet |
| 2.2 | Paid rail | Card or USDC payment for pages works end to end; 50% to `stake-burn` on a public ledger page (testnet first) |
| 2.3 | Self-serve API keys | Sign-up without a hand-issued key; 500 free pages a month |
| 2.4 | Weekly public report | Every Monday: rounds, MATCH count, outside miners, synthetic accuracy (and photo accuracy once photos are scored), pages served. Posted to X and the site |
| 2.5 | Miner retention | Each outside miner asked once what would make them stay; answers logged |

### Phase 3: mainnet readiness (2027-02-13 to 2027-03-15)

Closes: weakness 5 (partly) and decides the mainnet go/no-go.

| # | Work | Done when |
|---|---|---|
| 3.1 | Funding route for the mainnet lock | One route committed: Track 1 Bitstarter slot (if we place), a Bitstarter crowdloan, or Yuma. The lock was 220.65 TAO on 2026-12-09 and moves; re-read it the week we decide |
| 3.2 | Help | One part-time person for miner support and community, or a written reason we don't need one yet |
| 3.3 | Mainnet runbook | Validator, gateway and publishing move to mainnet with a dry run on testnet; recycle starts at 20% or more and steps down as buybacks start (`docs/pitch.md` §8) |
| 3.4 | Go/no-go | The gate in §4, checked in writing |

## 4. The mainnet gate

We register on mainnet only when all of these hold on the same day. If one fails, the gateway
stays on testnet and we say so publicly.

- 60 days of testnet uptime with no MISMATCH.
- 5 or more outside miners active in the last 7 days.
- Photo accuracy published for at least 30 days.
- At least 1 customer paying for pages, or a signed pilot that converts on a stated date.
- The lock funded without selling anything we can't afford to lose.
- Two validators, or a written reason one is safe for the first month.

## 5. Story kit: what to post, when

Posts go out only with the founder's OK, one by one. Numbers are refreshed on the day.

| When | Channel | Post | Source |
|---|---|---|---|
| Now | X (pinned) | Launch thread | posted 2026-12-15, `docs/social/x-launch/thread-premium.md` |
| This week | #t・ledgerline・697 (posted 2026-12-15), hackathon Telegram, Vietnamese groups | Call for outside miners | `docs/social/outside-miners/posts.md` |
| Each Monday | X | Weekly report (template below) | live logs |
| First outside miner scores | X | "First outside miner" post (below) | round log |
| Photo anchors live | X thread | "Synthetic vs real" post (below) | leaderboard |
| First paid page | X only, never the Bittensor Discord | "First receipt" post (below) | buyback ledger |

### Weekly report (template)

> Ledgerline week N (testnet 697)
>
> rounds published: A (total B), checked: C, MATCH: C, MISMATCH: 0
> miners: D active, E of them outside ours
> best miner this week: F% document accuracy (synthetic), G% (phone photos)
> pages served through the API: H
>
> every number above is recomputable: https://ledgerlinesubnet.com/verify

### First outside miner

> First outside miner on Ledgerline just scored: uid N, X% document accuracy in round R, its own
> cluster, its own share. Round log and the command to recompute it:
> https://ledgerlinesubnet.com/rounds/R
>
> If you want in, the guide takes about 30 minutes and `ledgerline miner-check` tells you your
> score before you register: https://github.com/duongnq2798/ledgerline/blob/main/docs/mining.md

### Synthetic vs real

> Fair question we kept getting: does a high score on generated invoices mean anything on a
> crumpled receipt photo?
>
> So we printed N documents, photographed them on phones, and put them in the scored pool. This
> week the best miner reads generated pages at X% and phone photos at Y%. Both numbers are on
> the leaderboard and both are recomputable.

### First receipt

> First paid page went through Ledgerline today. Half of what was paid goes to buying back the
> subnet's alpha; the ledger with every transaction is public: <link>.
>
> Small number, real loop: a customer pays, a miner does the work, the score is public, the
> buyback is public.

## 6. What kills this plan

| Risk | Early sign | Response |
|---|---|---|
| No outside miner by 2027-01-05 | Zero replies to the miner posts | Personal asks to 10 named Bittensor miners; consider a small tTAO bounty for the first three |
| Photo accuracy far below synthetic | Gap over 20 points | Publish it anyway; tune the generator toward real noise; that gap is the story of Phase 2 |
| No firm agrees to a pilot | 5 interviews, no sample pages | Lead with developers and agents (self-serve API), keep accounting as the second segment |
| Founder bandwidth | Missed weekly reports | Cut scope before cutting uptime: uptime and the weekly report come first |
| Lock price rises out of reach | Lock over the committed route's size | Stay on testnet, keep the weekly report, revisit monthly |

## 7. The scoreboard we check every Monday

| Metric | 2026-12-14 | 2026-12-29 | 2027-01-19 target | 2027-03-15 target |
|---|---|---|---|---|
| Rounds checked, MATCH | 223 / 223 | 905 / 905 | all | all |
| Outside miners active (7 days) | 0 | 1 queried (uid 14), skill 0 | 3 | 5 |
| Validators setting weights | 1 | 1 | 1 (was 2) | 2 |
| Photo documents in the pool | 0 | 0 | 0 (was about 120) | 300 or more |
| Customer interviews logged | 0 | 0 | 5 | 10 |
| Paying customers | 0 | 0 | 0 | 1 |
| Pages served through the API (cumulative) | small, own tests | not re-read | 1,000 | 50,000 |
