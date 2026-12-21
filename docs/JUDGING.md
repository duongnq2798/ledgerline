# For judges

Everything a Track 1 judge needs to check Ledgerline, in one place: the facts, the live state
at a dated read, and the evidence for each judging criterion with its gaps stated plainly.
How the system works is in [ARCHITECTURE.md](ARCHITECTURE.md); the one-command check of a round
is in the [README](../README.md#getting-started).

Numbers below are dated reads. The site shows the current state:
https://ledgerlinesubnet.com/rounds. Since round 535 (2026-12-20 22:48 UTC) the live formula is
`v5-hard-docs`, which keeps `v4-syn-llr`'s weight rule and adds the `hard` document tier
([changelog](https://ledgerlinesubnet.com/docs/changelog)); reads dated before that are
`v4-syn-llr` rounds.

## The facts in one place

| | |
|---|---|
| Network, netuid | Bittensor **testnet**, **netuid 697** (Yuma 3, commit-reveal on, tempo 360) |
| Owner and validator hotkey (uid 0) | `5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV` (owner coldkey `5GCFE4A9mqrXCxinwGTrWrtppUCjaWkNoorKSTnQUR8J8J28`) |
| Miner hotkeys queried each round | uid 3 `5Dc6CjMq…` baseline, uid 4 `5Ey8Hz3N…` random, uid 5 `5FgVxE61…` prior, uid 6 `5ChfdCuG…` oversize, uid 8 `5H3sCUWo…` exact copy, uid 9 `5H6vz2JZ…` exact copy, uid 10 `5HVrRuvh…` perturbed copy, uid 11 `5Fc21cpq…` `vlm`, uid 12 `5HEKPcmb…` `vlm-b`, uid 13 `5Cg6JVvy…` `noisy` copy (full keys in [evidence/chain/metagraph-697.txt](evidence/chain/metagraph-697.txt)), and from round 277 uid 14 `5ERCDMWNsPvRKfmVk8Pk4xkuQ5EXmAynavpbmzHtakJw2Q1u`, an outside miner that is not ours |
| Incentive on chain | Under `v5-hard-docs`: uid 12 0.280; uids 8, 9, 10, 11, 13 0.144 each; uid 14 0.000; uid 0 dividends 1.0 ([metagraph read 2026-12-21 12:18 UTC](evidence/chain/metagraph-697-2026-12-21.txt)). Under `v4-syn-llr`: uid 12 0.289; uids 8, 9, 10, 11, 13 0.142 each ([metagraph read 2026-12-14 08:33 UTC](evidence/chain/metagraph-697.txt), [hyperparameters](evidence/chain/hyperparameters-697.txt)) |
| Attacks, defences and the test for each | [mechanism.md](mechanism.md) |
| Run it | `make install && make test`; `make e2e` plays honest miners against copiers and spam; `make verify` recomputes a live round |
| Live state | https://ledgerlinesubnet.com/rounds (always current; the table below is a dated snapshot) |

### Live

Read on 2026-12-21 between 12:17 and 12:20 UTC (formula `v5-hard-docs`).

| What | Where | State at that time |
|---|---|---|
| Subnet | Bittensor testnet, **netuid 697** | 15 registered hotkeys: 1 validator (uid 0), 11 miners queried each round (10 ours, 1 outside: uid 14), 3 excluded (a spare validator hotkey and two retired miner hotkeys) |
| Public site | https://ledgerlinesubnet.com (`/`, `/leaderboard`, `/rounds`, `/verify`, `/try`, `/docs`) | 200 on every page |
| Validator public files | http://77.216.230.5:8100 ([`leaderboard.json`](http://77.216.230.5:8100/leaderboard.json), [`rounds/index.json`](http://77.216.230.5:8100/rounds/index.json), [round pages](http://77.216.230.5:8100/rounds/index.html)) | rounds 15 to 557 published (543 rounds, no gap); newest round 557; weights set in round 555 |
| Round files through the site's CDN | https://ledgerline-subnet.vercel.app/data/rounds/index.json | byte-identical to the validator's `rounds/index.json` (same SHA-256) |
| Gateway | http://77.216.230.5:8101 (upload page; `POST /v1/extract` with an API key; PNG or JPEG) | `/health`: `{"ok":true,"trusted_miners":2,"published_round":557,"budget_left_today":200}` |
| Validator self-check | the stamp on each round page (`round-NNNNNN.check.json`) | rounds 29 to 557 all `MATCH` (529 rounds), each for the log's current bytes (SHA-256 compared on the VPS); rounds 15 to 28 not checked; no `MISMATCH` |

The miners are our own demo fleet on one VPS: two honest vision-model miners (`vlm` uid 11,
`vlm-b` uid 12), four floor miners (OCR baseline, random, prior, oversize) and four copiers of
`vlm`: two exact copies, one that perturbs whitespace and case, and `noisy` (uid 13, live since
round 129), which blanks one header field on about 20% of documents. One outside miner has
joined: uid 14, on its own coldkey and server, on the board since round 277 (at round 374: skill
0.963, 8/8 valid, its own cluster, 19.7% of the miner weight). Its server has since answered
`http_500` to every query in rounds 519 to 537 and 549 to 557, and answered normally in rounds
538 to 547 (mean score 0.91 per document, `hard` tier included); at round 557 its skill is 0 and
its incentive on chain 0.000. The server is not ours, so we cannot fix it from our side. The guide for more is [ledgerlinesubnet.com/docs/mining](https://ledgerlinesubnet.com/docs/mining) (source: [site/content/docs/mining.md](../site/content/docs/mining.md)). Raw evidence: [checkpoint2.md](checkpoint2.md).

## Evidence by criterion

Track 1 criteria and weights are from the hackathon page (`research/COMPETITION_REQUIREMENTS.md`
§5). "Not yet" means not done as of 2026-12-13. Live counts are from the reads under "Live"
above.

| Criterion (weight) | Evidence | Gaps, stated plainly |
|---|---|---|
| Market relevance and commercial potential (15%) | Commodity, families and positioning: [spec §1](superpowers/specs/2026-12-09-ledgerline-design.md), `research/GTM_MARKET_CHECK.md`, `research/PART4_GTM_ECONOMICS_DEMO.md` §4.1. A working product surface: the gateway returns JSON plus the serving miner's measured accuracy; three API answers on generated documents scored `doc_acc` 1.0 against truth ([gateway.md](gateway.md)) | No paying customer, no design partner and no recorded customer interview yet. Planned pricing ($0.004 per page) is a plan, not a price anyone has paid. No real phone photo has been sent through the gateway yet |
| Incentive mechanism design (30%) | Design: [spec §4 to §7](superpowers/specs/2026-12-09-ledgerline-design.md), `research/MECHANISM_THREAT_MODEL.md`, `research/REDTEAM_MECHANISM.md`. Code: `ledgerline/score/` (`mechanism.py`, `clusters.py`, `llr.py`, `payout.py`). Live: round 213 above (one cluster of five hotkeys gets 71.1% of the weight, the independent `vlm-b` 28.9%). The round 213 log's `mechanism` block holds the parameters in `ledgerline/score/mechanism.py`: window 50 rounds, identity at 0.9 of ≥ 20 shared documents, τ 6.907756 with ≥ 10 informative values, winner share 0.4, power 3. On chain: the switch from `v1-syn` (copies paid like the original) to `v3-syn-hard` and `v4-syn-llr` (one share per cluster), [mechanism-deploy.md](mechanism-deploy.md). Simulator: one operator running 8 hotkeys as exact copies takes 0.735 of the weight under `v1-syn` and 0.421 (the same as with 1 hotkey) under `v4-syn-llr`; 8 hotkeys as perturbed copies take 0.680 under `v3-syn-hard` and 0.421 under `v4-syn-llr`, with the simulator operator's per-field error at 0.03 ([sim/results.md](sim/results.md)). That does not hold for a near-perfect operator, whose copies share too few wrong values to be linked reliably: at per-field error 0.005, 8 hotkeys (the operator and 7 perturbed copies) take 0.794 under `v4-syn-llr` against 0.572 for 1 hotkey; at 0.002, 8 hotkeys (the operator and 7 copies that blank one field) take 0.841 against 0.575, with no link (same file, "Limit: copies of a near-perfect miner") | Photo anchors (real phone photos with exact truth) are not live: the code that builds the private pool, the print PDF and the photo guide exists (`ledgerline/anchors/`), the photos do not, so every scored document is synthetic and a miner tuned to the generator is not yet checked against real photos. The statistical link fires live: from round 133 the `noisy` miner is in `vlm`'s cluster by an `llr` link only, in every published round since (133 to 213 at the 2026-12-14 read), and round 133 recomputes to MATCH ([evidence/plan7/replay.md](evidence/plan7/replay.md)). Only one statistical copier runs live, and it is ours. On the published logs a copy that changes one character in every text field is linked by neither rule (LLR 0.52, same file). Two independent near-perfect miners (per-field error ≤ 0.005) are identity-linked in every simulated window, a known limit of the identity rule. No output-based rule can tell apart k genuinely different pipelines run by one operator (spec §6). One validator, which knows every future `s_i` and could leak a seed undetected (step 1 above); "no answer" and latency are logged inputs recompute cannot verify |
| Suitability for Bittensor (10%) | Open competition on a task with exact truth, paid only for skill above a fixed OCR baseline, with every score recomputable from the published logs, apart from the logged "no answer" and latency inputs ([spec §0](superpowers/specs/2026-12-09-ledgerline-design.md), `research/PART4_GTM_ECONOMICS_DEMO.md` §4.1) | One outside miner so far (uid 14, from round 277), and its server has failed most queries since round 519 (see "Live"); the other 10 queried miners are ours |
| Technical execution (25%) | Live testnet subnet, 543 published rounds (15 to 557, no gap, read 2026-12-21), 529 self-checked `MATCH` (rounds 29 to 557; self-attestation: the validator's own `selfcheck`), none `MISMATCH`. Judge-style runs, all made by us: rounds 46 and 48 in an empty environment with no wallet ([mechanism-deploy.md](mechanism-deploy.md)), round 86 from its page in a fresh directory ([gateway.md](gateway.md)), round 20 on Windows from the site's CDN without `--chain` ([checkpoint2.md](checkpoint2.md)), round 133 with `--chain` ([evidence/plan7/replay.md](evidence/plan7/replay.md)), round 135 with the one-line `uvx ... ledgerline verify` command on Linux, with `--chain` (2026-12-12 19:44 UTC) and without (2026-12-13 03:40 UTC), recorded in `site/content/verify-transcript*.json` and shown on `/verify`. Consistency of design and deployment: the validator and `recompute` import the same `ledgerline.score` and `ledgerline.gen` code, and `--chain` checks the seed commitment and hash chain link, the drand pulse and (without `--round`) the weight row the chain holds now; `chain_log_hash` is skipped for published rounds (the chain keeps only the latest commitment) and images are not re-checked. Tests: 1190 collected, exit 0, in a local Windows run at 57baf22 on 2026-12-14 (some tests skip without packages this setup lacks, such as bittensor), and the site's 204 tests passed (`npm test` in `site/`); CI runs ruff and pytest on Ubuntu (`.github/workflows/ci.yml`). Public site: Lighthouse mobile median Performance 99, Accessibility, Best Practices and SEO 100 ([evidence/site/production.md](evidence/site/production.md)) | One validator, on one shared VPS. Supervisord and the firewall rules are started by hand after a reboot. Ports 8100 and 8101 are plain HTTP. A patient slow-reading client can still hold gateway connections ([gateway.md](gateway.md)) |
| Scalability and economic sustainability (10%) | Measured miner cost per call: $0.00093 (Claude Haiku 5.5) and $0.00104 at peak (DeepSeek), with mean document accuracy 1.000 and 0.989 on 12 generated documents each, measured 2026-12-10 ([deploy/README.md](../deploy/README.md) §8). Planned revenue rails (customers paying through gamma, or by card or USDC, with part of the revenue returned to the subnet and public receipts) and a labelled scenario: `research/SUBNET_ECONOMICS.md` §3, `research/PART4_GTM_ECONOMICS_DEMO.md` §4.3 | The scenario is an assumption, not data. Neither rail is built; gamma has not been exercised on testnet |
| Go-to-market (10%) | GTM pitch: [pitch.md](pitch.md) (customers, channels, planned pricing, unit economics, sustainability, roadmap; every figure cites a repo file or a dated live read), form texts in [pitch-form.md](pitch-form.md). Beachhead, distribution, pricing, two privacy lanes and the mainnet path (220.65 TAO to register as of 2026-12-09, not guaranteed): `research/PART4_GTM_ECONOMICS_DEMO.md` §4.2 to §4.5. Demo and pitch video (4:42, recorded 2026-12-17 on round 135): https://youtu.be/90gdTK1DvFQ; its plan: [demo-video.md](demo-video.md) | No customer conversations recorded. The pitch's customers, channels and prices are plans and assumptions, labelled as such |

