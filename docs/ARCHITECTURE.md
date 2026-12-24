# Architecture

How Ledgerline works, from a seed to weights on chain to a verdict anyone can reproduce. Each
diagram below is drawn from the code at this commit; their source is
[`diagrams/src/build.py`](diagrams/src/build.py) (see [Regenerating the diagrams](#regenerating-the-diagrams)).

| Diagram | What it answers |
|---|---|
| [System overview](#system-overview) | Which parts exist and who talks to whom |
| [One round](#one-round-in-time-order) | What happens, in order, in one 30-minute round |
| [Scoring data flow](#how-a-round-is-scored) | How a seed becomes weights, and where copies lose |
| [Inside the package](#inside-the-package) | Which Python modules the validator, miners, gateway and verifier share |
| [Gateway](#the-gateway-from-an-upload-to-json) | What happens to a customer's upload |
| [Deployment](#where-it-runs) | What runs on which host |

## System overview

<p align="center"><img src="diagrams/system-architecture.svg" alt="System architecture: chain, validator, miners, round logs, site, gateway, verifier and customer" width="100%"></p>

*The validator (uid 0) is the only party that writes to the chain and the round logs. Everyone else reads: the site polls the logs every 60 s, the gateway reads each miner's measured accuracy from them, and a verifier downloads a round and checks it against the chain. Green paths are public HTTP.*

| Part | Code | What it does |
|---|---|---|
| Validator | `ledgerline/validator/` (`ledgerline validator run`) | Derives each round's seed, generates 8 documents, queries every miner, scores, clusters, sets weights, writes the round log |
| Miners | `ledgerline/miner/` (`ledgerline miner --backend …`) | `POST /extract`: verify the validator's signature, read the image, answer signed JSON |
| Round logs | `ledgerline serve-public`, `ledgerline selfcheck` | Serve `rounds/*.json.gz` and `leaderboard.json` on :8100; recompute each newly published round and stamp it `MATCH` or `MISMATCH` |
| Public site | `site/` (Next.js on Vercel) | Leaderboard, rounds, verify recipe, gateway page; re-reads :8100 every 60 s |
| Gateway | `ledgerline/gateway/` (`ledgerline gateway`) | The product surface: upload in, JSON plus measured accuracy out, served by trusted miners only |
| Verifier | `ledgerline verify`, `ledgerline recompute` | Downloads a published round and recomputes it with the validator's own code |

## One round, in time order

<p align="center"><img src="diagrams/round-sequence.svg" alt="Sequence of one round from the drand pulse to a verifier's MATCH" width="100%"></p>

*A round starts when the drand pulse lands on chain and ends, for the public, when a verifier recomputes it. Weights go on chain every third round (about 450 blocks) by commit-reveal; the round log is published two tempos later, so scores cannot undo commit-reveal.*

## How a round is scored

<p align="center"><img src="diagrams/scoring-flow.svg" alt="Data flow from seed to documents, answers, field scores, skill, clusters, payout and weights" width="100%"></p>

*Every arrow is deterministic code that recompute runs again. The one step that is not about accuracy is clustering: hotkeys that share a coldkey, give identical answers or repeat the same rare mistakes are one cluster and split one share.*

The steps in detail:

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
4. **Score.** Per field: +1 exact (amounts are integers in minor units, [scale](API.md#amounts), no tolerance), −1 wrong,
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
   chain every third round, the first that ends a full tempo after the last time, through commit-reveal (`commit_reveal_period` 2).
7. **Publish and check.** A round log is published two tempos after the round, so scores cannot
   undo commit-reveal. The log holds the seed inputs, every signed answer, every field score,
   the pre-state hash, the post-state, the clusters, the payout and the weights.
   `ledgerline recompute` replays it. Two logged inputs it cannot verify: that a miner gave no
   answer, and the measured latency; both are taken from the log. The validator's `selfcheck`
   process runs the same command on each newly published round and stamps the round page
   `MATCH` or `MISMATCH`. That stamp is self-attestation: the validator checking itself with its
   own code. The judge-style runs recorded in `docs/` were made by us, none by a third party,
   for example: rounds 46 and 48 in an empty environment with no wallet
   ([mechanism-deploy.md](mechanism-deploy.md)), round 86 from its page in a fresh
   directory on the VPS ([gateway.md](gateway.md)), round 20 on Windows from the
   site's CDN ([checkpoint2.md](checkpoint2.md)), round 133 from the site
   ([evidence/plan7/replay.md](evidence/plan7/replay.md)) and round 135 with the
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
[evidence/plan7/replay.md](evidence/plan7/replay.md). Its effect, and its limit
(copies of a near-perfect miner are often not linked; at per-field error 0.002, never in the
simulator), are shown in the simulator ([sim/results.md](sim/results.md)). How the
payout moved on chain from `v1-syn` to `v3-syn-hard` to `v4-syn-llr`:
[mechanism-deploy.md](mechanism-deploy.md).

One operator setting can weaken the coldkey link: `LEDGERLINE_COLDKEY_LINK_EXEMPT`, a list of
coldkeys whose hotkeys are not linked by coldkey alone. Each round logs it as `coldkey_exempt`,
so `recompute` uses the same list. It is not set on the live validator.

## Inside the package

<p align="center"><img src="diagrams/component-architecture.svg" alt="Module dependencies of the ledgerline Python package" width="100%"></p>

*The validator and recompute import the same generator (gen) and scorer (score), so a verifier runs the validator's own scoring code, not a re-implementation. Miners and the gateway share only the signed protocol.*

| Module | Responsibility |
|---|---|
| `ledgerline/gen/` | Seed → documents: families (commercial invoice, receipt, Vietnamese e-invoice), Jinja templates, Chromium rendering, image tiers (`clean`, `scan`, `camera`, `hard`), all draws from a SHAKE256 stream |
| `ledgerline/score/` | Field comparators, Hungarian line-item matching, `doc_acc`, EMA and skill, clusters (`clusters.py`, `llr.py`), payout, the SDK's u16 quantization, formula registry (`mechanism.py`, `aggregate.py`) |
| `ledgerline/protocol/` | Wire models for `POST /extract`, `btauth/1` request signing, response signatures (`X-Ledgerline-Sig`), size, depth, row and string caps |
| `ledgerline/schemas/` | The output schemas every answer is validated against |
| `ledgerline/validator/` | The round loop, chain access, query, journaling, logs, state |
| `ledgerline/miner/` | The miner HTTP app and its backends (vision model, OCR baseline, the demo floor and copy miners) |
| `ledgerline/gateway/` | Upload page and API, limits, isolated image decoding, routing to trusted miners, measured accuracy |
| `ledgerline/recompute.py`, `verify.py`, `selfcheck.py` | Replay a published round; download and replay; the validator's own stamp |
| `ledgerline/minercheck.py` | Scores a running miner on generated documents before it registers |
| `ledgerline/sim/` | Mechanism simulator (operator share against k hotkeys, calibration of τ) |
| `ledgerline/anchors/` | Photo-anchor pool: print PDF and photo guide (built; no photos in scoring yet) |

## The gateway: from an upload to JSON

<p align="center"><img src="diagrams/gateway-flow.svg" alt="User flow through the gateway from upload to JSON with measured accuracy" width="100%"></p>

*No miner is called until the limits pass. The upload is cleaned before it leaves the server, only the listed trusted miners are tried, best published skill first, and every answer must carry a valid signature and match the schema. The accuracy returned is the serving miner's record on generated documents, not a promise about this upload.*

### Gateway details

The product surface (spec §10): upload a photo (PNG or JPEG) or a one-page PDF
of a receipt or invoice (PDFs need the `pdf` extra; the live gateway has it) and get the fields back as JSON from a miner, together with that miner's measured
accuracy. Live address, latency and sample answers: [gateway.md](gateway.md).

- Page: `http://77.216.230.5:8101/`. It says: demo, do not upload sensitive documents.
- API (no key needed; a key from the operator, `ledgerline gateway-key new`, can also use the calls
  kept for keys, up to 20 extractions a day):

```bash
curl -H "Content-Type: image/jpeg" \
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

#### Gateway threat model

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

## Where it runs

<p align="center"><img src="diagrams/deployment.svg" alt="Deployment: one shared VPS, Vercel, GitHub and outside services" width="100%"></p>

*One shared VPS runs every Ledgerline process under supervisord; it is the single point of failure, and the one validator is stated as a limit. Code reaches the VPS as a git archive over SSH (scripts/deploy_push.sh) and the site through the Vercel CLI. The runbook is deploy/README.md.*

- Processes: `validator`, `public` (:8100), `selfcheck`, `gateway` (:8101) and ten demo miners
  (:8091 to :8099, :8102), from [`deploy/supervisord.conf.template`](../deploy/supervisord.conf.template).
- Ports 8100 and 8101 are public and rate-limited per address by iptables; the miner ports
  answer only the host itself. The rules are not persisted and are re-applied by hand after a
  reboot ([deploy/README.md](../deploy/README.md) §9 and §11).
- The outside miner (uid 14) runs on its own server; it is not drawn here.

## Regenerating the diagrams

The diagrams are drawn by hand in code, on a 4px grid, in the site's palette, with the site's
Red Hat fonts embedded so they render the same on GitHub and offline:

```bash
uv run python docs/diagrams/src/build.py
```

This rewrites `docs/diagrams/*.svg` and a review page per diagram in `docs/diagrams/src/`.
When a component, port or flow changes, edit its function in `build.py` and run it again.

