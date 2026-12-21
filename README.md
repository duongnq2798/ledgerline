# Ledgerline

Ledgerline is a Bittensor subnet (testnet **netuid 697**) for one task: turning a document image
or one-page PDF of an invoice or receipt into JSON that matches a fixed schema. The intended
buyers are teams that re-key documents with no machine-readable source, such as cross-border
commercial invoices and retail or vendor receipts. The first targets are accounting-service
firms and freight forwarders in Vietnam (`research/PART4_GTM_ECONOMICS_DEMO.md`). Nobody pays
for it yet. Each round the validator generates its documents from a seed, so it holds the exact
JSON each document was rendered from. Scoring is a comparison with that truth: exact for
amounts, IDs and dates, edit distance for text. No human labels, no model judge. Anyone can
download the published round logs, regenerate the same ground truth, rescore every answer and get
the same weights the validator logged. Against the chain, `ledgerline recompute --chain` checks
the seed commitment and hash chain link, the drand pulse and (without `--round`) the weight row
the chain holds now; what it cannot check is listed under "Verify it yourself" and in step 7.

Built for the 2026 Bittensor Global Hackathon, Track 1 "Build a Subnet".

Demo and pitch video (4:42): https://youtu.be/90gdTK1DvFQ

## For judges: the facts in one place

| | |
|---|---|
| Network, netuid | Bittensor **testnet**, **netuid 697** (Yuma 3, commit-reveal on, tempo 360) |
| Owner and validator hotkey (uid 0) | `5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV` (owner coldkey `5GCFE4A9mqrXCxinwGTrWrtppUCjaWkNoorKSTnQUR8J8J28`) |
| Miner hotkeys queried each round | uid 3 `5Dc6CjMq…` baseline, uid 4 `5Ey8Hz3N…` random, uid 5 `5FgVxE61…` prior, uid 6 `5ChfdCuG…` oversize, uid 8 `5H3sCUWo…` exact copy, uid 9 `5H6vz2JZ…` exact copy, uid 10 `5HVrRuvh…` perturbed copy, uid 11 `5Fc21cpq…` `vlm`, uid 12 `5HEKPcmb…` `vlm-b`, uid 13 `5Cg6JVvy…` `noisy` copy (full keys in [docs/evidence/chain/metagraph-697.txt](docs/evidence/chain/metagraph-697.txt)), and from round 277 uid 14 `5ERCDMWNsPvRKfmVk8Pk4xkuQ5EXmAynavpbmzHtakJw2Q1u`, an outside miner that is not ours |
| Incentive on chain | uid 12 0.289; uids 8, 9, 10, 11, 13 0.142 each; uid 0 dividends 1.0 ([metagraph read 2026-12-14 08:33 UTC](docs/evidence/chain/metagraph-697.txt), [hyperparameters](docs/evidence/chain/hyperparameters-697.txt)) |
| Attacks, defences and the test for each | [docs/mechanism.md](docs/mechanism.md) |
| Run it | `make install && make test`; `make e2e` plays honest miners against copiers and spam; `make verify` recomputes a live round |
| Live state | https://ledgerlinesubnet.com/rounds (always current; the table below is a dated snapshot) |

## Live

Read on 2026-12-17 between 17:26 and 17:35 UTC.

| What | Where | State at that time |
|---|---|---|
| Subnet | Bittensor testnet, **netuid 697** | 15 registered hotkeys: 1 validator (uid 0), 11 miners queried each round (10 ours, 1 outside: uid 14), 3 excluded (a spare validator hotkey and two retired miner hotkeys) |
| Public site | https://ledgerlinesubnet.com (`/leaderboard`, `/rounds`, `/verify`, `/try`) | 200 on every page |
| Validator public files | http://77.216.230.5:8100 ([`leaderboard.json`](http://77.216.230.5:8100/leaderboard.json), [`rounds/index.json`](http://77.216.230.5:8100/rounds/index.json), [round pages](http://77.216.230.5:8100/rounds/index.html)) | rounds 15 to 375 published (361 rounds, no gap); newest round 375; weights set in round 372 |
| Round files through the site's CDN | https://ledgerline-subnet.vercel.app/data/rounds/index.json | byte-identical to the validator's `rounds/index.json` |
| Gateway | http://77.216.230.5:8101 (upload page; `POST /v1/extract` with an API key) | `/health`: `{"ok":true,"trusted_miners":2,"published_round":375,"budget_left_today":200}` |
| Validator self-check | the stamp on each round page (`round-NNNNNN.check.json`) | rounds 29 to 375 all `MATCH` (347 rounds), each for the log's current bytes; rounds 15 to 28 not checked; no `MISMATCH` |

The miners are our own demo fleet on one VPS: two honest vision-model miners (`vlm` uid 11,
`vlm-b` uid 12), four floor miners (OCR baseline, random, prior, oversize) and four copiers of
`vlm`: two exact copies, one that perturbs whitespace and case, and `noisy` (uid 13, live since
round 129), which blanks one header field on about 20% of documents. One outside miner has
joined: uid 14, on its own coldkey and server, on the board since round 277 (at round 374: skill
0.963, 8/8 valid, its own cluster, 19.7% of the miner weight). The guide for more is [ledgerlinesubnet.com/docs/mining](https://ledgerlinesubnet.com/docs/mining) (source: [site/content/docs/mining.md](site/content/docs/mining.md)). Raw evidence: [docs/checkpoint2.md](docs/checkpoint2.md).

## How it works

```
  hash chain s_i (anchor committed on chain)   drand pulse stored by the chain
                         \                       /
                          seed_i = SHAKE256(s_i, pulse)
                                     |
             8 generated documents, each with its exact JSON truth
                                     |
         the same 8 documents to every miner: signed request, signed answer
                                     |
     score vs truth -> doc_acc -> EMA -> skill above the validator's OCR baseline
                                     |
   clusters (coldkey, identical answers, shared rare errors) -> 40% winner pool + 60% skill^3
                                     |
   on-chain commitment every round; weights by commit-reveal once per tempo (360 blocks)
                                     |
       round log published 2 tempos later -> anyone runs `ledgerline recompute`
                                     |
   the validator recomputes its own published rounds and stamps MATCH or MISMATCH
```

1. **Seed.** One round every 600 drand rounds (about 30 minutes; 150 blocks between round 174
   and round 175). The seed mixes the next value of a SHA-256 hash chain, whose anchor `s_0` is
   committed on chain before the round, with the drand quicknet pulse the chain stores for that
   round. The validator cannot pick a seed, and a skipped round shows as a gap. It does know
   every future `s_i`, because it holds the hash chain: once a round's drand pulse lands it could
   give that round's seed to a miner, which would regenerate the exact truth from the public
   code. Nothing detects such a leak until honeypot fields exist, and they are not built.
2. **Documents.** The seed generates 8 documents across three schemas (`commercial_invoice.v1`,
   `receipt.v1`, `vn_einvoice.v1`) and three tiers (`clean`, `scan`, `camera`; and, since round 535,
   `hard` with `v5-hard-docs`), rendered by
   headless Chromium. About 10% are "defective": their arithmetic does not add up, and the truth
   says so. Every random draw comes from a SHAKE256 stream keyed by the seed and field path, so
   the same seed gives byte-identical truth on any OS (`tests/golden/truth_v1.json`).
3. **Query.** Each miner gets the same 8 documents over HTTP. Requests are signed by the
   validator hotkey (`btauth/1`); answers are signed by the miner hotkey (sr25519). An unsigned
   or badly signed answer scores 0. Size, depth, row and string caps apply, with a 20 s timeout
   and at most 2 requests in flight per miner.
4. **Score.** Per field: +1 exact (amounts are integers in minor units, no tolerance), −1 wrong,
   −3 wrong on a critical field (`total`, `tax_total`, `seller.tax_id`, `invoice_number`,
   `issue_date`), 0 for a missing value, +1 for a correct null. Text fields score from the
   character error rate. Line items are matched with the Hungarian algorithm.
   `doc_acc = 0.65·H + 0.35·F1_rows`. Per miner: an EMA with `α = max(0.1, 1/n)`, then
   `skill = max(0, (A − A_ref)/(1 − A_ref))`, where `A_ref` is the EMA of the validator's own
   RapidOCR baseline on the same documents; a skill of 0.02 or less becomes 0. A latency factor
   goes from 1.00 (median ≤ 8 s over the last 20 rounds) down to 0.95 (20 s).
5. **Mechanism integrity** (weight rule of `v4-syn-llr`, live since round 46; formula
   `v5-hard-docs` since round 535 keeps it and adds the `hard` tier). Miners are grouped into
   clusters over the last 50 rounds by:
   - hard links: a shared coldkey, or canonically identical answers on ≥ 90% of ≥ 20 shared
     documents;
   - statistical links: the same rare wrong values, scored as a log-likelihood ratio. A pair
     links at LLR ≥ τ = 6.907756 with ≥ 10 informative values: fields where both give the same
     wrong value on the same document and that value is rare among the other miners (estimated
     share ≤ 0.5). They are counted per field, so one document can add several. τ is the
     ln 1000 floor: the simulator's 99.9th-percentile honest-pair LLR (q = −10.89 in
     `ledgerline/score/calibration.json`) is below it, so the floor applies. A shared IP adds
     ln 10 but can never link a pair on its own.

   A cluster's skill is the best of its members, and the members split the cluster's weight
   equally. 40% of the weight goes to the top cluster; a challenger takes it only when its skill
   is strictly higher than the incumbent's and its paired mean lead over shared documents exceeds
   `max(0.01, 2·SE)`. The other 60% is split across all clusters, the top one included, in
   proportion to cluster skill³. So a cluster is paid once, at its best member's skill. Uid 0
   (the owner, which is also the validator), the validator's own hotkey and a configured
   exclude list (the spare validator hotkey and two retired miner hotkeys) are never queried and
   never get weight. So no
   miner emission is "burned" to the owner's uid 0, a common practice the design rules out (spec
   §6.6); when no miner has positive skill, the validator sets no weights at all. The code
   mirrors the SDK's u16 quantization, so the recomputed vector equals the on-chain one.
6. **Commit.** Every round the validator commits three fields on chain: the anchor `s_0` itself
   (a `Sha256`-type field), the schedule, and `sha256(prev_log_hash ‖ state_hash)`. Weights go on
   chain once per tempo through commit-reveal (`commit_reveal_period` 2).
7. **Publish and check.** A round log is published two tempos after the round, so scores cannot
   undo commit-reveal. The log holds the seed inputs, every signed answer, every field score,
   the pre-state hash, the post-state, the clusters, the payout and the weights.
   `ledgerline recompute` replays it. Two logged inputs it cannot verify: that a miner gave no
   answer, and the measured latency; both are taken from the log. The validator's `selfcheck`
   process runs the same command on each newly published round and stamps the round page
   `MATCH` or `MISMATCH`. That stamp is self-attestation: the validator checking itself with its
   own code. The judge-style runs recorded in `docs/` were made by us, none by a third party,
   for example: rounds 46 and 48 in an empty environment with no wallet
   ([docs/mechanism-deploy.md](docs/mechanism-deploy.md)), round 86 from its page in a fresh
   directory on the VPS ([docs/gateway.md](docs/gateway.md)), round 20 on Windows from the
   site's CDN ([docs/checkpoint2.md](docs/checkpoint2.md)), round 133 from the site
   ([docs/evidence/plan7/replay.md](docs/evidence/plan7/replay.md)) and round 135 with the
   one-line `ledgerline verify` command on Linux, with and without `--chain` (the recorded output
   the site shows: `site/content/verify-transcript.json`,
   `site/content/verify-transcript-nochain.json`), all `MATCH`.

What round 213 (the newest round with weights set at the 2026-12-14 read) shows: `vlm`, its three copiers
and `noisy` form one cluster, even though each has its own coldkey. The three copiers are linked
to `vlm` by identical answers (400 of 400 shared documents). `noisy` is linked by the
statistical rule only: from round 133 it is in `vlm`'s cluster by an `llr` link and no identity
link (LLR 11.87 on 11 informative values in round 133, 15.94 on 16 in round 135, 91.77 on 106
in round 174 and 76.00 on 86 in round 213, from the `clusters.links` of each log; the window
slides, so the count of informative values moves). The five members split one share: u16 32197
each, while `vlm-b`, alone, gets 65535, so the cluster gets 71.1% of the miners' weight and
`vlm-b` 28.9% (round 213 `weights`). The operator of five hotkeys earns about what
one hotkey would. The four floor miners have skill 0 and weight 0. Before the link, in round 132,
`noisy` was its own cluster and the operator's hotkeys held 80.6% (round 132 log,
`weights.float`); the site's home page shows this change. Round 133 recomputes to MATCH from the
public site, with `--chain` and signatures checked. See
[docs/evidence/plan7/replay.md](docs/evidence/plan7/replay.md). Its effect, and its limit
(copies of a near-perfect miner are often not linked; at per-field error 0.002, never in the
simulator), are shown in the simulator ([docs/sim/results.md](docs/sim/results.md)). How the
payout moved on chain from `v1-syn` to `v3-syn-hard` to `v4-syn-llr`:
[docs/mechanism-deploy.md](docs/mechanism-deploy.md).

## Verify it yourself in 5 minutes

### One command

You need [uv](https://docs.astral.sh/uv/getting-started/installation/); `--python 3.12` makes
uv fetch Python 3.12 if you do not have it. No checkout and no wallet:

```bash
uvx --python 3.12 --from "ledgerline[chain] @ git+https://github.com/duongnq2798/ledgerline" ledgerline verify --round 135
```

This is the quick check on https://ledgerlinesubnet.com/verify. Round 135 is the site's
specimen round: weights set, `noisy` linked by `llr`, self-check `MATCH`. The site's "Full chain
check (Linux/macOS)" tab is the same command with `--chain` at the end. Both tabs show a
recorded run that ends in `MATCH`, exit 0.

`ledgerline verify` downloads the round's log, the published rounds recompute reads for it and
`rounds/index.json` from https://ledgerline-subnet.vercel.app/data, checks each file against the
sha256 in the index (a mismatch or a missing file stops with exit 2), then runs
`ledgerline recompute` on them. Leave out `--round` for the newest published round.

- On Linux/macOS the `chain` extra installs bittensor 11.3.8, so the miners' signatures are
  checked. Add `--chain` to also check the round against testnet netuid 697: the validator's
  identity, the seed's hash-chain commitment and the drand pulse the chain stores.
- On Windows the extra installs nothing (bittensor has no Windows wheels). `verify` then sets
  `--skip-signatures` itself and prints a note: signature outcomes are taken from the log, and
  `--chain` is not available.

### Download and recompute by hand

The manual path below does the same steps from a checkout. You need Python 3.12 and
[uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/duongnq2798/ledgerline
cd ledgerline
uv sync --extra chain          # Linux/macOS; the chain extra is bittensor 11.3.8
```

Then run the recipe from a round's page on the site, for example
https://ledgerlinesubnet.com/rounds/135 ("Check it yourself"; `/verify` shows the same
recipe for the newest round, refreshed about once a minute). This is its exact text for round
135. The loop fetches the round, the published rounds before it back to round i − 49 (the
mechanism window) and round i + 1 once that is published:

```bash
U=https://ledgerline-subnet.vercel.app/data
mkdir -p public/rounds
curl -fsS -o public/rounds/index.json "$U/rounds/index.json"
for n in 86 87 88 89 90 91 92 93 94 95 96 97 98 99 100 101 102 103 104 105 106 107 108 109 110 111 112 113 114 115 116 117 118 119 120 121 122 123 124 125 126 127 128 129 130 131 132 133 134 135 136; do
  f=$(printf "round-%06d.json.gz" "$n")
  curl -fsS -o "public/rounds/$f" "$U/rounds/$f"
done
ledgerline recompute --chain --network test --netuid 697 --public public --round 135
```

- Run it from the checkout. If the virtualenv is not active, run the last line as
  `uv run ledgerline recompute ...`.
- `--chain` is read-only and needs no wallet. It also checks the log against the chain: the
  committed anchor `s_0` and schedule, the hash chain link `H^i(s_i) = s_0`, and the drand pulse
  the chain stores for the round. With `--round` the weights are compared with the vector in
  the log; without it, recompute finds the published round whose vector is the weight row the
  chain holds now and recomputes that round. Not checked: `chain_log_hash` (the log hash in the
  commitment) is skipped for published rounds, because the chain keeps only the latest
  commitment and a round is published two tempos later; the document images are not re-rendered.
- The last line is the verdict: exit 0 `MATCH`, 1 `MISMATCH`, 2 input or setup error, 3
  inconclusive. A `skip` line names a check that could not run; it never counts as a pass. The
  validator's own run of round 135 gave `MATCH` with 29 checks ok and 2 skipped
  (`chain_log_hash`, `images`) in 17.9 s (`round-000135.check.json`).
- **Windows** (bittensor has no Windows wheels): run `uv sync`, use Git Bash for the download
  loop, then drop `--chain --network test --netuid 697` and add `--skip-signatures`:
  `uv run ledgerline recompute --public public --round 135 --skip-signatures`. Signature
  outcomes are then taken from the log. A run of this form on round 20 (rounds 15 to 21
  downloaded through the site's CDN) gave `MATCH`, exit 0, on Windows 10 on 2026-12-12. On
  2026-12-13, `uv run ledgerline verify --round 135` from a Windows 10 checkout at 375c6c7
  printed the note, `skip signatures` and `MATCH`, exit 0.

The same files are on the validator at `http://77.216.230.5:8100/rounds/` (set
`U=http://77.216.230.5:8100`). That port is rate-limited per address.

## For judges

Track 1 criteria and weights are from the hackathon page (`research/COMPETITION_REQUIREMENTS.md`
§5). "Not yet" means not done as of 2026-12-13. Live counts are from the reads under "Live"
above.

| Criterion (weight) | Evidence | Gaps, stated plainly |
|---|---|---|
| Market relevance and commercial potential (15%) | Commodity, families and positioning: [spec §1](docs/superpowers/specs/2026-12-09-ledgerline-design.md), `research/GTM_MARKET_CHECK.md`, `research/PART4_GTM_ECONOMICS_DEMO.md` §4.1. A working product surface: the gateway returns JSON plus the serving miner's measured accuracy; three API answers on generated documents scored `doc_acc` 1.0 against truth ([docs/gateway.md](docs/gateway.md)) | No paying customer, no design partner and no recorded customer interview yet. Planned pricing ($0.004 per page) is a plan, not a price anyone has paid. No real phone photo has been sent through the gateway yet |
| Incentive mechanism design (30%) | Design: [spec §4 to §7](docs/superpowers/specs/2026-12-09-ledgerline-design.md), `research/MECHANISM_THREAT_MODEL.md`, `research/REDTEAM_MECHANISM.md`. Code: `ledgerline/score/` (`mechanism.py`, `clusters.py`, `llr.py`, `payout.py`). Live: round 213 above (one cluster of five hotkeys gets 71.1% of the weight, the independent `vlm-b` 28.9%). The round 213 log's `mechanism` block holds the parameters in `ledgerline/score/mechanism.py`: window 50 rounds, identity at 0.9 of ≥ 20 shared documents, τ 6.907756 with ≥ 10 informative values, winner share 0.4, power 3. On chain: the switch from `v1-syn` (copies paid like the original) to `v3-syn-hard` and `v4-syn-llr` (one share per cluster), [docs/mechanism-deploy.md](docs/mechanism-deploy.md). Simulator: one operator running 8 hotkeys as exact copies takes 0.735 of the weight under `v1-syn` and 0.421 (the same as with 1 hotkey) under `v4-syn-llr`; 8 hotkeys as perturbed copies take 0.680 under `v3-syn-hard` and 0.421 under `v4-syn-llr`, with the simulator operator's per-field error at 0.03 ([docs/sim/results.md](docs/sim/results.md)). That does not hold for a near-perfect operator, whose copies share too few wrong values to be linked reliably: at per-field error 0.005, 4 hotkeys (the operator and 3 perturbed copies) take 0.685 under `v4-syn-llr` against 0.572 for 1 hotkey; at 0.002, 8 hotkeys (the operator and 7 copies that blank one field) take 0.841 against 0.575, with no link (same file, "Limit: copies of a near-perfect miner") | Photo anchors (real phone photos with exact truth) are not live: the code that builds the private pool, the print PDF and the photo guide exists (`ledgerline/anchors/`), the photos do not, so every scored document is synthetic and a miner tuned to the generator is not yet checked against real photos. The statistical link fires live: from round 133 the `noisy` miner is in `vlm`'s cluster by an `llr` link only, in every published round since (133 to 213 at the 2026-12-14 read), and round 133 recomputes to MATCH ([docs/evidence/plan7/replay.md](docs/evidence/plan7/replay.md)). Only one statistical copier runs live, and it is ours. On the published logs a copy that changes one character in every text field is linked by neither rule (LLR 0.52, same file). Two independent near-perfect miners (per-field error ≤ 0.005) are identity-linked in every simulated window, a known limit of the identity rule. No output-based rule can tell apart k genuinely different pipelines run by one operator (spec §6). One validator, which knows every future `s_i` and could leak a seed undetected (step 1 above); "no answer" and latency are logged inputs recompute cannot verify |
| Suitability for Bittensor (10%) | Open competition on a task with exact truth, paid only for skill above a fixed OCR baseline, with every score recomputable from the published logs, apart from the logged "no answer" and latency inputs ([spec §0](docs/superpowers/specs/2026-12-09-ledgerline-design.md), `research/PART4_GTM_ECONOMICS_DEMO.md` §4.1) | One outside miner so far (uid 14, from round 277); the other 10 queried miners are ours |
| Technical execution (25%) | Live testnet subnet, 361 published rounds (15 to 375, no gap, read 2026-12-17), 347 self-checked `MATCH` (rounds 29 to 375; self-attestation: the validator's own `selfcheck`), none `MISMATCH`. Judge-style runs, all made by us: rounds 46 and 48 in an empty environment with no wallet ([docs/mechanism-deploy.md](docs/mechanism-deploy.md)), round 86 from its page in a fresh directory ([docs/gateway.md](docs/gateway.md)), round 20 on Windows from the site's CDN without `--chain` ([docs/checkpoint2.md](docs/checkpoint2.md)), round 133 with `--chain` ([docs/evidence/plan7/replay.md](docs/evidence/plan7/replay.md)), round 135 with the one-line `uvx ... ledgerline verify` command on Linux, with `--chain` (2026-12-12 19:44 UTC) and without (2026-12-13 03:40 UTC), recorded in `site/content/verify-transcript*.json` and shown on `/verify`. Consistency of design and deployment: the validator and `recompute` import the same `ledgerline.score` and `ledgerline.gen` code, and `--chain` checks the seed commitment and hash chain link, the drand pulse and (without `--round`) the weight row the chain holds now; `chain_log_hash` is skipped for published rounds (the chain keeps only the latest commitment) and images are not re-checked. Tests: 1190 collected, exit 0, in a local Windows run at 57baf22 on 2026-12-14 (some tests skip without packages this setup lacks, such as bittensor), and the site's 204 tests passed (`npm test` in `site/`); CI runs ruff and pytest on Ubuntu (`.github/workflows/ci.yml`). Public site: Lighthouse mobile median Performance 99, Accessibility, Best Practices and SEO 100 ([docs/evidence/site/production.md](docs/evidence/site/production.md)) | One validator, on one shared VPS. Supervisord and the firewall rules are started by hand after a reboot. Ports 8100 and 8101 are plain HTTP. A patient slow-reading client can still hold gateway connections ([docs/gateway.md](docs/gateway.md)) |
| Scalability and economic sustainability (10%) | Measured miner cost per call: $0.00093 (Claude Haiku 5.5) and $0.00104 at peak (DeepSeek), with mean document accuracy 1.000 and 0.989 on 12 generated documents each, measured 2026-12-10 ([deploy/README.md](deploy/README.md) §8). Revenue rails (gamma buy-and-burn; card or USDC revenue partly staked and burned with public receipts) and a labelled scenario: `research/SUBNET_ECONOMICS.md` §3, `research/PART4_GTM_ECONOMICS_DEMO.md` §4.3 | The scenario is an assumption, not data. Neither rail is built; gamma has not been exercised on testnet |
| Go-to-market (10%) | GTM pitch: [docs/pitch.md](docs/pitch.md) (customers, channels, planned pricing, unit economics, sustainability, roadmap; every figure cites a repo file or a dated live read), form texts in [docs/pitch-form.md](docs/pitch-form.md). Beachhead, distribution, pricing, two privacy lanes and the mainnet path (220.65 TAO to register as of 2026-12-09, not guaranteed): `research/PART4_GTM_ECONOMICS_DEMO.md` §4.2 to §4.5. Demo and pitch video (4:42, recorded 2026-12-17 on round 135): https://youtu.be/90gdTK1DvFQ; its plan: [docs/demo-video.md](docs/demo-video.md) | No customer conversations recorded. The pitch's customers, channels and prices are plans and assumptions, labelled as such |

## Hackathon disclosure

The repository starts with commit `778f9db` on 2026-12-09 16:11 UTC+7 (09:11 UTC), during the
hackathon (Phase 3, the core building sprint, ran Dec 7 to 18). That first commit holds the
design spec and research notes; the code starts with `0f40479` the same day. All code in this
repository was written during the hackathon, with one exception: `clip_to_max_weight` in
`ledgerline/score/weights.py` is a port of the bittensor 11.3.8 SDK function of the same name,
which is licensed under the Apache License 2.0 (see that function's docstring). The only change
is that it raises `ValueError` where the SDK raises `BittensorError`. The u16 quantization there
mirrors the SDK, so the recomputed weights match the chain (cross-checked against bittensor
11.3.8 in CI). The project itself is MIT-licensed (see [LICENSE](LICENSE)). Other third-party
code is used as dependencies, not copied in: the Bittensor SDK, RapidOCR, Playwright/Chromium,
Next.js and the other packages in `pyproject.toml` and `site/package.json`. Third-party files
kept in the tree are fonts: the OFL fonts the generator renders with, with their licence files
(`ledgerline/gen/assets/fonts/`, fetched from google/fonts by `scripts/fetch_fonts.py`), and the
site's web fonts (`site/assets/fonts/`). The two honest miners call hosted vision models (Claude
Haiku 5.5 and DeepSeek) through their APIs.

## Repository map

| Path | What it holds |
|---|---|
| `ledgerline/` | The Python package: generator (`gen`), scorer and mechanism (`score`), protocol, miner, validator, gateway, `recompute`, `selfcheck`, simulator (`sim`), photo-anchor pool (`anchors`) |
| `tests/` | Unit, property, golden, render and end-to-end tests |
| `scripts/` | Font fetch, demo round, golden builder, `check_ordering.py`, deploy push |
| `deploy/` | VPS runbook, supervisord template, env templates (no secrets), locked requirements |
| `site/` | The public site (Next.js), deployed to Vercel |
| `docs/` | Evidence from the live subnet, simulator results, design specs and plans |
| `research/` | Research behind the design: Bittensor and SDK notes, threat model, red team, market, economics |
| `drafts/` | The Checkpoint #1 proposal text and the testnet TAO request message |
| `.github/` | CI: ruff and pytest on Ubuntu |

Deeper docs:

- Design: [docs/superpowers/specs/2026-12-09-ledgerline-design.md](docs/superpowers/specs/2026-12-09-ledgerline-design.md); site: [docs/superpowers/specs/2026-12-11-ledgerline-site-design.md](docs/superpowers/specs/2026-12-11-ledgerline-site-design.md)
- Mine on the subnet (outside miners; `ledgerline miner-check` scores your miner before you register): [docs/mining.md](docs/mining.md)
- Customer discovery kit (interview script, outreach, letter-of-intent template, evidence log): [docs/gtm/customer-discovery/](docs/gtm/customer-discovery/README.md)
- Go-to-market pitch: [docs/pitch.md](docs/pitch.md); form texts: [docs/pitch-form.md](docs/pitch-form.md); demo and pitch video: https://youtu.be/90gdTK1DvFQ (plan: [docs/demo-video.md](docs/demo-video.md))
- Checkpoint #2 state and first testnet evidence: [docs/checkpoint2.md](docs/checkpoint2.md)
- Mechanism switch on the live subnet: [docs/mechanism-deploy.md](docs/mechanism-deploy.md)
- Gateway: [docs/gateway.md](docs/gateway.md)
- Simulator: [docs/sim/results.md](docs/sim/results.md)
- Deploy runbook: [deploy/README.md](deploy/README.md)
- Raw evidence: [docs/evidence/](docs/evidence/)

---

## Core library

Deterministic document generator + scorer, no chain dependency.

```bash
uv sync
uv run python scripts/fetch_fonts.py      # bundled OFL fonts (Vietnamese coverage)
uv run playwright install chromium
uv run pytest                              # unit, property, golden and render tests
uv run python scripts/demo_round.py        # render one round into ./out
```

- `ledgerline.gen`: 32-byte seed → 8 documents (3 families × clean/scan/camera) with exact ground truth. The same seed gives byte-identical ground truth on any OS (`tests/golden/truth_v1.json`).
- `ledgerline.score`: typed field comparators (amounts exact, in minor units), Hungarian line-item F1, `doc_acc = 0.65·H + 0.35·F1_rows`, EMA with warm-up, baseline-relative skill, skill³ pool and a mirror of the SDK's u16 quantization (cross-checked against bittensor 11.3.8 in CI: tests/score/test_weights_sdk.py).
- `ledgerline.protocol.caps`: response size/depth/NaN/string/row caps: the size and depth caps run before parsing, the string and row caps run after `json.loads`.

## Recompute: check the validator from its published logs

`ledgerline recompute` replays the published round logs into the same scores, clusters and
weights (spec §7). Copy the published `rounds/` directory (`index.json` and
`round-NNNNNN.json.gz`, as `ledgerline serve-public` serves them) to `<dir>/rounds/`, then:

```bash
uv sync --extra chain                                               # Linux/macOS
uv run ledgerline recompute --public <dir>                          # the latest round
uv run ledgerline recompute --public <dir> --round 27               # one round
uv run ledgerline recompute --public <dir> --chain --netuid 697     # and against the chain
```

- Exit 0 `MATCH`, 1 `MISMATCH`, 2 input or config error, 3 inconclusive. Every check prints
  one line; a `skip` line says why it was not checked and is never a pass.
- `--chain` is read-only and needs no wallet and no validator settings: only the network
  (`--network`, else `$LEDGERLINE_NETWORK`, else `test`) and the subnet (`--netuid`, else
  `$LEDGERLINE_NETUID`; Ledgerline is netuid 697 on testnet). It checks the round against the
  validator's on-chain commitment (`chain_*`) and the drand pulse the chain stores
  (`chain_drand`); without `--round` it also finds the published round whose weight vector the
  chain holds now and recomputes it (exit 3 while that round is not published yet, or when the
  vector is a fallback re-submission no published `set` round produced). `chain_log_hash` is a
  `skip` for published rounds: the chain keeps only the latest commitment, which by then speaks
  about a newer round. The document images are not re-rendered (`images` is a `skip`).
- `--what-if FORMULA` computes another formula's clusters and weights from the logged inputs.
  Nothing that depends on the formula is compared, so the verdict is `WHAT-IF`, never `MATCH`;
  the checks it prints are checks of the log itself (hash chain, drand, rescore, ...) and a
  `FAIL` among them is exit 1. With `--chain` it needs `--round`.
- `--skip-signatures` takes the signature outcomes from the log (no bittensor; Windows).

## Public site

https://ledgerlinesubnet.com is the public face of the subnet: the live leaderboard,
every published round with the validator's self-check stamp, how to recompute a round yourself,
and the extraction API. It reads only the files the validator already publishes on port 8100, about once a minute, and
sends nothing to third parties. Code: `site/` (see `site/README.md`); evidence:
`docs/evidence/site/`.

## Public gateway

The product surface (spec §10): upload a photo (PNG or JPEG) or a one-page PDF of a receipt or
invoice and get the fields back as JSON from a miner, together with that miner's measured
accuracy. Live address, latency and sample answers: [docs/gateway.md](docs/gateway.md).

- Page: `http://77.216.230.5:8101/`. It says: demo, do not upload sensitive documents.
- API (an API key from the operator, `ledgerline gateway-key new`; 20 extractions a day each):

```bash
curl -H "Authorization: Bearer $KEY" -H "Content-Type: image/jpeg" \
  --data-binary @photo.jpg "http://77.216.230.5:8101/v1/extract?schema_id=receipt.v1"
```

- The answer: `result` (the schema's JSON), `confidence` (only if the miner gives one; ours do
  not), `served_by` (hotkey, uid, latency and every miner tried), `accuracy` and `upload` (size
  and sha256). `accuracy` is measured, not promised: there is no ground truth for an upload, so
  it is the serving miner's record on generated documents of the same schema from the published
  round logs (skill, EMA, rounds scored, median latency; per schema the mean document accuracy,
  line-item F1 and, per field, how often it was exact).
- Round pages with the validator's own recompute badge and the commands to check it yourself:
  `http://77.216.230.5:8100/rounds/index.html`.

### Gateway threat model

- **Cost abuse.** Every extraction is a paid model call. Before any miner call the gateway
  checks size (10 MiB, 50 megapixels, one PDF page), the per-address limit (10 an hour) and the
  key's quota; a global cap of 200 miner calls a UTC day bounds the spend at about $0.21 a day
  at the measured per-call cost, and at most 2 run at once. A flood from many addresses can use
  up the day's budget (the page then says so until 00:00 UTC); it cannot raise the spend.
- **Privacy.** Uploads stay in memory and are never written to disk or logs; the gateway keeps
  the time, schema, size, sha256, serving miner and latency. Client addresses live in memory
  for the hourly limit only. EXIF (GPS) is removed and the image is scaled to 2048 px before it
  leaves. The miner sends the image to its vision-model provider's API (a third party) and
  keeps the extracted JSON, not the image, in memory for up to 30 minutes. The port is plain
  HTTP, so an upload crosses the network unencrypted.
- **Trusted lane.** Uploads reach only the listed hotkeys at the listed loopback URLs (our two
  honest miners); a miner off the list is never contacted, however well it scores. The gateway
  signs with its own unregistered hotkey and refuses to start with the validator's or any
  registered hotkey, so a compromise of the internet-facing process exposes uploads and the
  daily budget, not a stake or validator key.
