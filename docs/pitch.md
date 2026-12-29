# Ledgerline: go-to-market pitch

Track 1 written summary. Live figures carry the date they were read; every other number cites its
repo file or its page. "Plan" means not built. "Assumption" means not measured.

## 1. Summary and problem

**Ledgerline is a Bittensor subnet (testnet netuid 697) that turns invoice and receipt images
into JSON in a fixed schema. Its accuracy is re-measured every 30 minutes, and anyone can
recompute the result.**

Vietnam already has the XML for its domestic e-invoices: about 8 billion a year, synced from the
tax portal by MISA and Bizzi (`research/DOC_AI_RESEARCH.md` §4.3, `research/GTM_MARKET_CHECK.md`
§1). We do not sell extraction for those. Documents with no XML are still keyed by hand
(`GTM_MARKET_CHECK.md` §1.3):

- **Cross-border trade documents.** Foreign suppliers send commercial invoices and packing
  lists as PDFs; staff key them into customs declarations. Ledgerline reads the invoices; it has
  no packing-list schema yet. Vietnam has more than 45,000
  logistics firms and more than 5,000 international forwarders (snippet source, §3.1).
- **Non-XML expense evidence.** Accounting-service firms key retail receipts and foreign SaaS
  invoices into MISA or Fast for their clients. Vietnam has 912 qualified tax-agent firms
  (May 2026, snippet) and 859,048 operating enterprises (census, snippet).

What buyers pay now: AWS Textract AnalyzeExpense and Azure prebuilt invoice cost $0.010 per
page; Veryfi $0.08 per receipt and $0.16 per invoice; Affinda $0.15 per page
(`DOC_AI_RESEARCH.md` §5.2, `GTM_MARKET_CHECK.md` §2). In Vietnam, Bizzi lists 250–1,000 VND
($0.010–0.038) per invoice (snippet). The global IDP market was about $3.0B in 2025 (Grand
View, `DOC_AI_RESEARCH.md` §5.1).

**Not measured:** minutes spent keying each page, and the share of a firm's pages with no XML,
which the research names as the number that decides our lead family (`GTM_MARKET_CHECK.md` §6).
We have held no interviews yet.

## 2. The commodity, and why Bittensor

The commodity: one document in, schema-valid JSON out, with a public accuracy record for the
miner that served it.

**Ground truth by construction is the unusual part.** Each round the validator derives a seed
from a hash chain anchored on chain and a drand pulse stored on chain. From that seed it
generates 8 documents and renders them from known JSON, so it holds the exact answer before any
miner sees the page. No human labels, no LLM judge; amounts must match exactly. Anyone can
regenerate the documents, rescore every answer and get the same weights the validator logged;
`--chain` also checks the seed commitment, the drand pulse and the weight row the chain holds
now (`README.md`, "How it works").

Why open competition fits:

- Scoring is objective and cheap, so miners compete on accuracy alone.
- Miners pay their own compute and earn only for skill above the validator's OCR baseline,
  which pushes them toward cheaper models at equal accuracy. Self-hosted 7B VLM estimates run
  $0.00005–0.0005 per page (`DOC_AI_RESEARCH.md` §6, throughput assumed).
- It has worked once with a stranger: a miner we do not run held 55% to 61% of the miner weight
  for 76 rounds in a row (443 to 518), more than all of ours together. It has failed since round
  549 (`docs/evidence/outside-miner/README.md`).
- The task can follow real documents. A check on real receipts showed both our miners reading a
  service charge as tax. We added a field for it, and on 100 more real receipts that mistake went
  from 13 to 0 (`docs/evidence/cord/validation/README.md`). It is live since round 898.
- Buyers get a recomputable record; the only Vietnamese vendor accuracy figure we found is a
  marketing "up to 98%" (`GTM_MARKET_CHECK.md` §2).

**Live now (read 2026-12-29, 08:30 UTC; current figures on https://ledgerlinesubnet.com/rounds):**
rounds 15 to 933 published (919, no gap).
Rounds 29 to 933 carry the validator's self-check stamp `MATCH` (905), none `MISMATCH`; 15 to 28
were never checked. Identical copies of a miner, and copies that differ only in whitespace, case
or row order, form one cluster and split one share. A copy that changes values can still be
caught by the statistical (LLR) link on shared rare mistakes: our `noisy` copier, which blanks a
header field on about 20% of documents, is in the copied miner's cluster by that link alone in
every published round from 133 to 213, and again in round 933. In round 933 our second honest
miner, `vlm-b`, gets 73.4% of the weight and that cluster's five hotkeys split 26.6% (round 933 log,
`weights.float`). A copy that changes one character in every text field is not linked by either
rule; that is an open limit (`docs/mechanism.md`). In the simulator, 8 exact-copy hotkeys get 0.421 of the weight, the same as one
hotkey; `v1-syn` gave 0.735 (`docs/sim/results.md`). Of the 11 miners queried now, 10 are ours.

Anyone can check a round with one command (needs uv; Linux, macOS or Windows; signature checks
on Linux/macOS, where adding `--chain` also runs the chain checks):

```bash
uvx --python 3.12 --from "ledgerline[chain] @ git+https://github.com/duongnq2798/ledgerline" ledgerline verify --round 135
```

## 3. Target customers

Who pays is our assumption (`GTM_MARKET_CHECK.md` §3.2):

- **Beachhead: accounting-service firms and tax agents in Vietnam.** The owner pays per page,
  against staff time. They re-key client receipts and foreign invoices; weeks to close.
- **Beachhead: SME forwarders and customs brokers.** The operations manager pays per shipment.
  B2B trade data, so low privacy load.
- **Expansion: developers and AI agents,** self-serve, per call.
- **Later, trusted lane only: lenders reading bank statements.** They pay well, but the data is
  sensitive (Decree 356/2025) and deals take months.

The planned pilot: 1–2 accounting firms and 1 forwarder, each sending one month of non-XML
pages (about 500–2,000) through the trusted lane, and getting a MISA/Fast import sheet plus an
accuracy report against their own manual entry (`GTM_MARKET_CHECK.md` §3.2). No firm has
agreed yet.

## 4. Acquisition channels

All untested unless marked otherwise.

1. **Direct outreach in Vietnamese** by the founder, who lives there: free pilot pages for
   consented sample documents.
2. **The public leaderboard as the sales document.** Each round page carries the validator's
   check stamp and the commands to recompute it. Built; effect on sales untested.
3. **API.** `POST /v1/extract` returns the JSON plus the serving miner's measured record. Built,
   free, up to 20 calls per key per day; keys are issued by hand. Self-serve sign-up and an SDK are
   plans.
4. **Agent channels:** an MCP tool and x402 pay-per-call (plan, `PART4_GTM_ECONOMICS_DEMO.md`
   §4.2).
5. **Bittensor-native buyers through a gamma service** (plan). On mainnet, 23 subnets publish
   services (`SUBNET_ECONOMICS.md` §0, read 2026-12-09).
6. **MISA, Fast and ECUS import sheets** (plan).

## 5. Monetization and unit economics

**Planned prices** (`PART4_GTM_ECONOMICS_DEMO.md` §4.2): Standard $0.004 per page (best
miner); Verified $0.008 (two miners agree on critical fields, refund on audit failure); 500 free
pages a month. For Vietnamese pilots that end as an import-ready workflow, the research
suggests testing 300–800 VND ($0.012–0.03) per page (`GTM_MARKET_CHECK.md` §3.2). Nobody has
paid either price.

**Revenue rails** (`SUBNET_ECONOMICS.md` §3.2, spec §11):

| Rail | How it works | Status |
|---|---|---|
| Gamma | Customer burns Ledgerline alpha for USD credits (1 gamma ≈ $1) and spends them at our service hotkey: 100% buy-and-burn, nothing paid to us on chain | Enabled on testnet network-wide; not set up or exercised by us on netuid 697 |
| Card, USDC, x402 | 50% to TAO, then `stake-burn` on Ledgerline, daily, with public receipts; 30% infrastructure; 20% operations | Designed, not built |

**Unit economics.** Measured miner cost per call, one generated document image per call
(`deploy/README.md` §8, 12 documents each, 2026-12-10, list prices):

- Claude Haiku 5.5 (our miner `vlm`): $0.00093 per document.
- DeepSeek flash (our miner `vlm-b`): $0.00104 at peak, $0.00052 off-peak.

Accuracy of the same two miners, measured on far more documents than the cost:

| Mean score | `vlm` | `vlm-b` | Source |
|---|---|---|---|
| 100 real receipts, 2026-12-22, labelled fields only | 0.869 | 0.920 | `docs/evidence/cord/README.md` |
| Live rounds 884 to 933, 400 generated documents, a quarter of them `hard` | 0.863 | 0.906 | round logs, read 2026-12-29; an answer that is not valid counts 0 |

Assumption: a one-page customer document costs about one call. Against the $0.004 page price:
0.00093 / 0.004 = 23%; 0.00104 / 0.004 = 26%.

Scenario at 1M pages a month (`SUBNET_ECONOMICS.md` §3.3; assumption: miners and owner sell all
their alpha emission, no other buyers, TAO = $148.77):

- Revenue: 1,000,000 × $0.004 = $4,000.
- Buyback 50% = $2,000; infrastructure $1,200; operations $800.
- Miners sell 2,952 of the 4,248 α sold per day, so they capture 2,952 / 4,248 = 69.5% of the
  buyback: 0.695 × $2,000 ≈ $1,390.
- Miner compute: 1,000,000 × $0.00093 = $930 to 1,000,000 × $0.00104 = $1,040.

At 1M pages miners roughly break even: a small business, not a flywheel.

## 6. Sustainability beyond emissions

Miners earn only alpha emission, so revenue reaches them only through the alpha price. A
subnet's TAO emission share follows its EMA alpha price, behind a gate at the 48th-ranked
share (`SUBNET_ECONOMICS.md` §2). At our scale that share is about zero; the plan does not count
on it. Buy pressure from paid use (stake-burn and gamma) holds the alpha price.

- **Organic weight (plan).** Miner weight = 0.7 × benchmark score + 0.3 × audited organic
  score; 5–10% of paid pages re-run on two other miners (`SUBNET_ECONOMICS.md` §3.2).
- **Wash trading loses money.** A miner buying its own pages for $W gets back at most
  0.5 (buyback) × 0.695 (miner capture) × 0.3 (organic slice) ≈ 0.10 × W (same section).
- **If emissions or price fall,** fewer miners stay; the benchmark still pays only for skill
  above baseline. The design asks top miners to publish open weights, so the trusted lane can
  serve from the operator's own inference (`GTM_MARKET_CHECK.md` §4.2). Not built; our live
  honest miners call hosted models.
- **No uid-0 burn.** Tatsu SN84 ended with a commit titled "100% burn" (`GTM_MARKET_CHECK.md`
  §7). Ledgerline gives uid 0 no weight, and sets no weights when no miner has positive skill.

## 7. Competition and differentiation

- **Textract, Azure, Google** ($0.010 per page): we plan a lower price and publish recomputable
  per-schema accuracy.
- **Veryfi, Affinda, Nanonets, Rossum** ($0.08 to about $2 per document, or from $18k a year):
  price.
- **Bizzi, MISA, FPT.AI, VNPT:** none publishes a per-page API with accuracy numbers
  (`GTM_MARKET_CHECK.md` §2).
- **ECUS.AI** (Thái Sơn) is the closest rival for customs brokers: it digitises a dossier's
  attachments and drafts the declaration inside ECUS5VNACCS, free while in pilot
  ([article, 2026-05-29](https://thuehaiquan.tapchikinhtetaichinh.vn/bo-sung-tinh-nang-ecusai-phuc-vu-thong-quan-tap-trung-157521.html)).
  We cannot win there on price. The article gives no accuracy figure, which is the one thing we can
  show; whether a broker cares is a question for the interviews.
- **MISA AVA** is the closest for accounting firms: it reads JPG, PNG and PDF files into MISA's own
  vouchers ([help page, updated 2026-11-09](https://helpact.misa.vn/?p=119047); no accuracy figure or
  price there). A firm already on MISA has little reason to leave it, so we aim at firms that need
  the data somewhere else, or need the accuracy shown.
- **Building it yourself** on a model API is the real alternative for a developer. Mistral lists OCR
  at $2 to $4 per 1,000 pages ([pricing, read 2026-12-24](https://docs.mistral.ai/inference/pricing));
  a Claude Haiku 5.5 call cost us $0.00093, or $0.93 per 1,000 documents (§5). So the model is cheap,
  and it is not what we plan to sell. That is a public accuracy record anyone can recompute, measured
  every 30 minutes on generated documents. How well its order holds on real pages is not proven (§9).
- **Tatsu SN84** burned 70%, then 100%, of miner emission. We sell a fixed business schema
  through a planned paid API.
- **DocuNet** was a near-identical ideathon pitch, not built. **Chutes docuextract (SN64)** is
  raw inference with no measured accuracy, and a possible miner backend.
- **Pecunia** (testnet 661) is an invoice entry in this hackathon, 3 neurons on 2026-12-09; not
  yet compared in depth (`COMPETITOR_SNAPSHOT.md`).

## 8. Roadmap to mainnet

Done since the first submission in December:

- **2026-12-20, round 535:** `v5-hard-docs`, a harder document tier.
- **2026-12-24:** load test with 256 simulated miners: a round in about 6 minutes
  (`docs/evidence/scale/README.md`).
- **2026-12-28, round 898:** `v6-service-charge`, a service charge field on receipts, announced to
  miners five days ahead ([notice](https://github.com/duongnq2798/ledgerline/issues/39)).

Everything below is a plan.

- **Jan 4–11:** gamma service and one testnet payment attempt; first interviews. Not started.
- **Jan 17:** final submission refresh (the window closes 2027-01-19 23:59 UTC+8, moved from 2027-01-12;
  read on the hackathon page 2026-12-22).
- **After the submission, dates to be set then:** photo anchors, about 120 phone photos of printed
  documents with exact truth (pool code, print PDF and guide exist; the photos do not); a second
  validator.
- **Q1 2027:** 1–2 accounting firms and 1 forwarder as design partners, if they agree; card/USDC
  rail with a public buyback ledger.
- **Q1–Q2 2027:** fund the mainnet lock, 220.65 TAO (about $32.8k on 2026-12-09;
  non-refundable; it moves), after design partners and testnet uptime. Routes: the Track 1
  Bitstarter slot if we win (due diligence; no mainnet guarantee), a Bitstarter crowdloan of
  about 250–300 TAO, or Yuma (`SUBNET_ECONOMICS.md` §4).
- **At mainnet:** gamma service on day 1; recycle at 20% or more, stepped down as buybacks
  start. Without demand, the gateway stays on testnet.

## 9. Risks and what we have not proven

- **Demand:** no customer, interview or letter of intent.
- **Sim-to-real:** every scored document is synthetic; photo anchors not live. Measured once, on
  2026-12-22: on 100 real receipts (CORD v2, Indonesia) `vlm` scores 0.869 and `vlm-b` 0.920,
  against 0.975 and 0.970 on generated receipts, same fields. The largest cause was a
  service charge read as tax (`docs/evidence/cord/README.md`). `receipt.v2` has a field for it: on
  100 more real receipts that mistake went from 13 to 0, and it is live since round 898 (§2).
- **Miner diversity:** 10 of the 11 queried miners are ours, on one shared VPS. The one outside
  miner (uid 14, since round 277) has skill 0 in round 933 (read 2026-12-29).
- **Copy detection:** both rules fire live, but only against our own copiers: the identity rule
  on three copiers, the statistical rule on the `noisy` copier from round 133. Replayed on the
  published logs, a copy of `vlm` that changes one character in every text field is linked by
  neither rule (LLR 0.52, `docs/evidence/plan7/replay.md`). In the simulator, copies of a
  near-perfect miner escape too: at per-field error 0.002 they are never linked
  (`docs/sim/results.md`). Also in the simulator, two independent miners wrong on 0.5% of fields
  or less are identity-linked in every window and split one share (same file).
- **Single validator:** it knows every future seed and could leak one to a miner, undetected
  today. Timeouts and latency are logged, not verifiable by recompute.
- **Revenue:** neither rail built.
- **Privacy:** hosted-model miners send uploads to their provider; customer data needs the
  trusted lane (Decree 356/2025).
- **Economics:** the scenario is an assumption; a meaningful TAO share needs about 100M pages a
  month (`SUBNET_ECONOMICS.md` §3.3).
- **Spec gaps:** confidence (Brier) and the ANLS*/field-F1 leaderboard are not built. The CORD
  realism check was run once by hand (above); it is not part of the live score.

## 10. Links

- Site: https://ledgerlinesubnet.com (`/leaderboard`, `/rounds`, `/verify`, `/try`)
- Recompute recipe and the one-line `ledgerline verify` command: https://ledgerlinesubnet.com/verify
- Repo: https://github.com/duongnq2798/ledgerline
- Subnet: Bittensor testnet, netuid 697
- Gateway (demo): http://77.216.230.5:8101
- Validator files: http://77.216.230.5:8100
