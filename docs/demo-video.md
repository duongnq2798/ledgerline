# Ledgerline: demo and pitch video, recording plan

**Short demo:** https://youtu.be/52I2P5Yg2vo (2:04, made on 2026-12-26; also on the home page and in the
README). It shows the demo only, not the pitch, and does not follow this plan. The voice is AI, made with
elevenlabs.io.

**Demo and pitch, current cut:** https://youtu.be/90gdTK1DvFQ (4:42, recorded on 2026-12-17 on the redesigned
site). It replaced the first cut below: same round 135, a new screen recording made with
Playwright, an ElevenLabs voice-over, Eleven Music, and burned-in captions.

**First cut:** https://youtu.be/Be1WdSiw2XY (4:53, recorded on 2026-12-13). The recording followed this plan's
scenes and words, but was captured with Playwright's Chromium instead of OBS, with an
ElevenLabs voice-over and burned-in captions. On that day the live pages showed round 177 and
the leaderboard 71.4% / 28.6%; the round 135 numbers are unchanged.

One video for the submission form's single "Demo & Pitch Video Link": the demo first, the pitch
after it. Target runtime 4:52 (allowed 4:30 to 5:00). Recorded on Windows with a screen
recorder (OBS Studio is assumed below) and a voice-over recorded separately and laid over the
picture.

Every number on screen or in the voice-over comes from a live read listed in
[Live reads behind this plan](#live-reads-behind-this-plan) or from a repository file named next
to it. Numbers marked **(moves)** change every round or every day: on the day you record, say
what the screen shows, not what this plan says. Numbers from a published round log (round 132,
round 135) never change.

**The round used throughout: round 135.** It is the site's specimen round: the home page's
receipt, stamp, round flow and verify section, and both tabs of `/verify`, show it. At the reads
(2026-12-13, 13:25 to 13:38 UTC) it held everything this video needs:

- published, and its log matches its sha256 in `rounds/index.json`;
- weights `set` (`weights.status` in the log; u16 `{"10": 31890, "11": 31890, "12": 65535,
  "13": 31890, "8": 31890, "9": 31890}`);
- `noisy` (uid 13) in `vlm`'s cluster by `llr` links only (LLR 15.94 on 16 informative values,
  no identity link; `clusters.links` in the log);
- self-check `MATCH`: 29 ok, 2 skipped (`chain_log_hash`, `images`), 0 failed, 17.9 s
  (`round-000135.check.json`).

A published log never changes, so round 135 stays valid however late you record.

---

## 1. Outline

| Time | Scene | Screen | Judging weight it serves |
|---|---|---|---|
| 0:00 to 0:16 | 1. Hook | Site home: hero, live line, round 135 stamp | all |
| 0:16 to 0:39 | 2. Problem | Sample receipt image, then a title card | market 15% |
| 0:39 to 1:08 | 3. The receipt and the self-check | Site home: specimen receipt, 48-round strip | mechanism 30%, technical 25% |
| 1:08 to 1:27 | 4. How a round works | Site home: "How a round works" (round 135 values) | mechanism 30% |
| 1:27 to 2:00 | 5. What stops gaming | Site home: legend, share bars, payout sentence, attack table | mechanism 30% |
| 2:00 to 2:12 | 6. Leaderboard | Site `/leaderboard` | mechanism 30% |
| 2:12 to 2:55 | 7. Verification on Windows | `/verify` tabs, then Git Bash: `uvx ... verify --round 135`, `--what-if v1-syn` | technical 25% |
| 2:55 to 3:16 | 8. The chain | `/verify` full chain tab; public block explorer | technical 25%, Bittensor fit 10% |
| 3:16 to 3:46 | 9. The product | Gateway upload page and result page | market 15% |
| 3:46 to 4:07 | 10. Simulator (still) | `docs/sim/results.md` on GitHub | mechanism 30% |
| 4:07 to 4:38 | 11. Pitch | Title cards | go-to-market 10%, sustainability 10% |
| 4:38 to 4:52 | 12. Gaps, roadmap, links | Title card with links | go-to-market 10% |

Voice-over: 617 words. At 140 words a minute that is 4:24 of speech. Each scene's slot adds
1.5 s for its visual beat, plus 6 s in scene 7 (terminal output landing) and 4 s in scene 9 (the
gateway answer arriving): 28 s of silent beats inside 4:52. Per-scene word counts are given with
each scene. If a read runs long, cut from scene 11 first, never from scenes 5 or 7.

---

## 2. Scenes

Conventions:

- **Screen**: the exact URL, page section or command.
- **Must see**: the line or number that proves the point. Zoom (OBS zoom or an editor crop) on
  it and hold it at least 2 seconds.
- **VO**: the voice-over, word for word, written the way it is spoken (numbers spelled out where
  they are read aloud).

### Scene 1. Hook (0:00 to 0:16, 35 words)

**Screen.** https://ledgerline-subnet.vercel.app/ at the top of the page. The hero line reads
"Every score has a receipt." Under it: "A Bittensor subnet for invoice and receipt extraction:
miners compete on generated documents with known answers, and anyone can recompute every
score." Then the live line, "Live on testnet · netuid 697 · latest round N · MATCH, checked ..."
(N **(moves)**: 175 at the 13:28 UTC read).

**Must see.** The hero line, "netuid 697" in the live line, and the stamp on the receipt below
it: "ROUND 135 · RECOMPUTED" over "MATCH", sha256 a2a1691f.

**VO.**

> This is Ledgerline, subnet six nine seven on Bittensor testnet. Miners turn invoices and
> receipts into JSON. Every round is scored against exact truth and published, and anyone can
> recompute it. Everything shown is live.

### Scene 2. Problem (0:16 to 0:39, 49 words)

**Screen.** First 10 s: the image `out/04_receipt_scan_v1.jpg` full screen, a generated
Vietnamese retail receipt (invoice `#491882`, total 844,560 VND; `out/04_receipt_scan_v1.json`).
Then a title card:

```
VAT e-invoices: already XML
Commercial invoices, receipts: no XML, keyed in by hand
First targets: accounting-service firms, freight forwarders (Vietnam)
```

**Must see.** The card's three lines.

**VO.**

> In Vietnam, VAT e-invoices already arrive as XML. Cross-border commercial invoices and shop
> receipts do not, so accounting firms and freight forwarders key them in by hand. Ledgerline
> turns those pages into JSON with a fixed schema and publishes how accurate each miner is.
> Nobody pays for it yet.

**Sources.** XML already synced by MISA and Bizzi; hand re-keying by accounting-service firms;
the two target customer groups: `research/PART4_GTM_ECONOMICS_DEMO.md` §4.1, the home page's
"Why it matters" section. "Nobody pays for it yet": README.md, first paragraph.

### Scene 3. The receipt and the self-check (0:39 to 1:08, 63 words)

**Screen.** https://ledgerline-subnet.vercel.app/, the receipt under the hero, then the strip
below it.

1. The receipt (`site/content/specimen.json`): round 135, document 1 of 8, a
   `commercial_invoice.v1`. Under the image and the stamp, "From the validator's self-check of
   round 135" and its lines "drand round 34761108", "seed f0b83286…", "10 miners × 8 documents
   rescored", "log sha256 a2a1691f…". The table:
   "The first 6 of the 17 fields miner 11 returned for this document, beside the truth". Row
   `seller.address`: miner "9 Hoeun-daero, Busan 48939, South Korea", truth "9 Haeun-daero,
   Busan 48939, South Korea", "partly wrong, score 0.90". Under the table: "Document score 0.997
   · round 135, document 1 of 8 · miner 11 (honest VLM)".
2. The strip "The latest 48 rounds, each recomputed by the validator itself", ending
   "✓ 48 MATCH" (the range **(moves)**: rounds 128 to 175 at 13:28 UTC). Then the four figures:
   latest round, miners scored (10), top cluster skill **(moves)**, gateway.

**Must see.** The `seller.address` row with its 0.90; "Document score 0.997"; the stamp; "48
MATCH".

**VO.**

> The home page opens on one real document from round one thirty-five: what miner eleven read,
> beside the truth it was generated from. One street name is a letter off, so that field scores
> zero point nine, the document zero point nine nine seven. The stamp means the validator
> replayed the round and got the same result. Its latest forty-eight rounds: all MATCH.

If the strip shows anything other than 48 MATCH on the day, say what it shows.

### Scene 4. How a round works (1:08 to 1:27, 42 words)

**Screen.** https://ledgerline-subnet.vercel.app/, scrolled to "How a round works" ("The
specimen round (135), with its real values"). Nine steps, left to right: Hash chain + drand
(drand 34761108), Seed (f0b83286…), 8 documents (8 generated), 10 miners (10 queried), Scoring
(doc 1: 0.997), Commit-reveal (2 tempos), Published log (a2a1691f…), Verify (`ledgerline
verify`), Stamp (MATCH).

**Must see.** Move the cursor along the steps as the VO names them.

**VO.**

> A round, with its real values. The seed mixes a committed hash chain with a drand pulse, so
> nobody can choose it. Eight generated documents, ten signed answers. Weights go on chain
> hidden; then the log is published for anyone to replay.

### Scene 5. What stops gaming (1:27 to 2:00, 73 words)

**Screen.** https://ledgerline-subnet.vercel.app/, the section "What stops gaming", in page
order:

1. The legend: operator ("vlm, the honest VLM, and its four copies, all run by one operator"),
   vlm-b, noisy, floor; and "All 10 miners are our own demo fleet ... We attacked our own subnet
   to show the defences on chain."
2. "Linking noisy moved 9.7 points of the miners' emission from the operator to vlm-b". The two
   share bars: "Round 132, noisy not linked: operator 80.6%, vlm-b 19.4%" and "The specimen
   round (135), noisy linked: operator 70.9%, vlm-b 29.1%". Then the payout sentence: "a cluster
   is paid once, at its best member's skill. The top cluster gets 40% of the miners' emission,
   and the other 60% is split across clusters in proportion to skill cubed."
3. The attack table: Exact copy (identity rule), Noisy copy (LLR link, τ = ln 1000, at least 10
   rare mistakes in the last 50 rounds), Shared coldkey, Floor or spam answers.
4. "The limit." paragraph, ending "copies of a miner that is almost never wrong can escape both
   rules".

**Must see.** Both share bars; the payout sentence; the "Noisy copy" row; the limit paragraph.

These values come from the published logs of rounds 132 and 135 and do not move. Check them
against the logs if you like: round 132 `weights.float` gives the operator's five hotkeys
0.80581; round 135 gives 5 × 0.14174 = 0.70871.

**VO.**

> All ten miners are ours: we attacked our own subnet. Our honest miner and four copies, each on
> its own coldkey, are one operator. Exact copies give identical answers. The noisy copy blanks a
> field at times, but repeats the original's rare mistakes. Unlinked, in round one thirty-two,
> the operator took eighty point six percent. Linked, in round one thirty-five, seventy point
> nine: a cluster is paid once, at its best member's skill.

### Scene 6. Leaderboard (2:00 to 2:12, 25 words)

**Screen.** https://ledgerline-subnet.vercel.app/leaderboard, the table "Miners in the latest
published round".

**Must see** (all **(moves)**; at the 13:28 UTC read): the line "Published round 175 ...
Weights set at round 174; clusters from round 175"; "Cluster #1 · 5 members · 70.4% of emission ·
winner pool" (uids 8, 9, 10, 11, 13, each "submitted weight 31203 of 65535"); "Cluster #3 · 1
member · 29.6% of emission" (uid 12, 65535 of 65535); "Cluster #2 · 4 members · 0.0% of
emission" (the floor miners); uid 6 (oversize) with valid docs "0/8".

**VO.**

> The leaderboard shows the newest round. One cluster of five splits one share. The independent
> miner gets the highest single weight; the floor miners, nothing.

### Scene 7. Verification on Windows (2:12 to 2:55, 83 words)

**Screen.** First 3 s: https://ledgerline-subnet.vercel.app/verify, the two tabs "Quick check
(any OS)" and "Full chain check (Linux/macOS)", the quick tab open, its Copy button. Then Git Bash
(mintty) in `E:\ll-demo`, prompt a bare `$`.

**Commands, pasted on camera.** The first is the quick-check command from `/verify` with
`--keep ll135` added at the end, so the downloaded files stay for the second command:

```bash
uvx --python 3.12 --from "ledgerline[chain] @ git+https://github.com/duongnq2798/ledgerline" ledgerline verify --round 135 --keep ll135
```

then:

```bash
uvx --python 3.12 --from "ledgerline[chain] @ git+https://github.com/duongnq2798/ledgerline" ledgerline recompute --public ll135 --round 135 --skip-signatures --what-if v1-syn
```

On Windows the `chain` extra installs nothing (bittensor has no Windows wheels), so `verify`
sets `--skip-signatures` itself and prints a note first. `recompute` does not, so the second
command names `--skip-signatures`.

**Run times measured on this machine (Windows 10, 2026-12-13), for the editor's cuts.** Measured
from the checkout (`uv run --offline ledgerline ...`, same code as GitHub main 375c6c7), not with
`uvx`, and while the test suite was running on the same machine:

| Step | Measured | Cut to |
|---|---|---|
| `verify --round 135 --keep ...` (download of 51 logs and the index, then recompute) | 35.2 s wall (13:36:54 to 13:37:29 UTC) | about 12 s: start, the "downloaded round 135" line, a fast scroll, then hold the end |
| `recompute ... --what-if v1-syn` | 2.0 s wall | hold the last two lines |

The first `uvx` run on a machine also installs the package; the rehearsal in the pre-flight does
that off camera.

**Must see (verify).** These lines, as printed in the 13:37 UTC Windows run. They are the
committed transcript `site/content/verify-transcript-nochain.json` (Linux, 2026-12-13 03:40 UTC)
with two differences, both stated on `/verify`: the note comes first, and the signatures line is
a skip. The note is shortened here; the screen shows it whole.

```
note: sr25519 verification needs bittensor, which comes with the 'chain' extra on Linux/macOS; signatures taken from the log (--skip-signatures). ...
downloaded round 135 and its window from https://ledgerline-subnet.vercel.app/data
round 135 formula v4-syn-llr
  ok   ground_truth: 8 documents
  skip signatures: not verified: outcome taken from the log (--skip-signatures)
  ok   rescore: 80 responses
  ok   window: 49 earlier round(s) 86..134
  ok   clusters
  ok   payout
  ok   u16: status set
  cluster [... five hotkeys ...]  <- winner pool
  u16 {"10": 31890, "11": 31890, "12": 65535, "13": 31890, "8": 31890, "9": 31890}
MATCH
```

The skip lines (`chain_*`, `images`, `signatures`) are expected on Windows. Do not hide them; the
VO names them.

**Must see (what-if).** The last two lines:

```
  u16 {"10": 65535, "11": 65530, "12": 61837, "13": 64211, "8": 65535, "9": 65535}
WHAT-IF v1-syn: computed from the logged inputs, not compared
```

The percentages in the VO are arithmetic on these vectors. Under `v1-syn` the operator's five
hotkeys hold (3 × 65535 + 65530 + 64211) / 388183 = 0.841 of the weight. Under the live
`v4-syn-llr` they hold 5 × 0.14174 = 0.709 (the log's `weights.float`), which is
0.4 + 0.6 × 0.97193³ / (0.97193³ + 0.95329³), the payout of one cluster at its best member's skill
against `vlm-b` (skills from the round 135 log). Note: 0.841 also appears in scene 10 with
another meaning (the simulator's near-perfect-copy limit); here it is round 135's what-if share
under `v1-syn`. Optional editor caption: "v1-syn: 84.1% to the
operator's five hotkeys; v4-syn-llr (live): 70.9%".

**VO.**

> Now check it yourself, on Windows. This is the quick check from the verify page. It downloads
> round one thirty-five and the rounds it depends on, checks every hash, regenerates the eight
> documents, rescores all eighty answers and replays the clusters and weights. On Windows,
> signatures come from the log, and every skip is named. Last line: MATCH. Now what-if: the same
> inputs under our old formula, which paid copies like originals. The operator would take eighty-
> four percent. Live, seventy point nine.

### Scene 8. The chain (2:55 to 3:16, 46 words)

Two shots. If either fails in the pre-flight, drop it and stretch the other.

**Shot 8a, the recorded chain check (in the browser).** https://ledgerline-subnet.vercel.app/verify,
the tab "Full chain check (Linux/macOS)": the command ends in `--chain`, "Recorded run of this
command, 2026-12-12 19:44 UTC, Linux" (`site/content/verify-transcript.json`). Must see:
`ok   chain_validator: log: uid 0 = 5G71dY...; chain: uid 0 = 5G71dY...`,
`ok   chain_link: H^i(s_i) = the committed s_0`,
`ok   chain_drand: drand round 34761108: signature and randomness = the chain's pulse`,
`ok   signatures: verified, 80 responses`, `MATCH`.

**Shot 8b, public explorer (in the browser).**
https://polkadot.js.org/apps/?rpc=wss%3A%2F%2Ftest.finney.opentensor.ai%3A443#/explorer/query/8645225

Round 135's log records its weights call as `weights.receipt`: block 8645225, extrinsic
`8645225-0007`, block hash `0x128ee99cb6220ea7eec130de9fe89efe7bb2e8153cbf8d62f9d84e21b436ae80`.
A JSON-RPC read of the public testnet endpoint at 13:37:59 UTC returned the same hash for block
8645225, and the block has 8 extrinsics (index 7 exists). The round's commitment is in block
8645222, extrinsic `8645222-0009` (hash `0x69c7b2be...a2913c`, matched by RPC at 13:38:07 UTC;
that block has 10 extrinsics). The polkadot.js page itself was **not opened** when this plan was
written: open it in the pre-flight and note the call name it shows for extrinsic 7 (a weights
commit is expected; under commit-reveal its payload is encrypted, so it shows no plain u16).
Must see: the block number and extrinsic 7.

Optional, founder runs (ssh): a live `--chain` run on the VPS, from the local Git Bash window,
with the command from `deploy/README.md` §13:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/public --chain --netuid 697'
```

Without `--round`, it reads the weight row netuid 697 holds now, finds the published round that
submitted it and recomputes that round (`ledgerline/recompute.py`, `match_chain`). If it prints
`on-chain row {...} is not the submitted vector of any of the newest ... published rounds`
(exit 3), the newest vector is not published yet: wait for the next round (about 30 minutes).
Not run for this plan (no ssh).

**VO.**

> On Linux, add dash dash chain. This recorded run also checks the validator's identity, the
> seed's commitment, the drand pulse on chain and all eighty signatures: MATCH. The weights
> commit is block eight six four five two two five, extrinsic seven, here on a public explorer.

### Scene 9. The product (3:16 to 3:46, 56 words)

**This scene spends API budget: one upload is one miner call, about $0.001** (measured cost per
call $0.00093 for `ll-vlm`, `deploy/README.md` §8). The gateway allows 200 miner calls a UTC day
for the whole service and 10 uploads per address per hour (`docs/gateway.md`, "What is live").
One take is fine.

**Screen.** http://77.216.230.5:8101/ (the upload page, titled "Ledgerline document
extraction"; the banner: "Demo service on Bittensor testnet: do not upload sensitive
documents").

1. **Document type**: change the dropdown from its default `commercial_invoice.v1` to
   `receipt.v1`.
2. File chooser: pick the copy of `out/04_receipt_scan_v1.jpg` you placed at
   `E:\ll-demo\sample\receipt.jpg` (so the dialog shows no user folder). It is a generated
   receipt with known truth in `out/04_receipt_scan_v1.json`.
3. Click **Extract**. The result page is titled "Extraction result".

**Must see on the result page** (`ledgerline/gateway/pages.py`, `result_page`):

- the first line: "Document type receipt.v1, answered by miner 5Fc21c... (uid 11) in N s." The
  upload page lists hotkeys, best published skill first; at 13:38 UTC it listed `5Fc21cpq...`
  first (published skill 0.968 **(moves)**), which is uid 11 in `leaderboard.json`, then
  `5HEKPcmb...` (uid 12, 0.942 **(moves)**), which serves if uid 11 fails.
- under **Extracted fields**: `"invoice_number": "#491882"`, `"tax_total": 62560`,
  `"total": 844560`, and the three line items. The truth file has `subtotal` 782000,
  `tax_total` 62560, `total` 844560, 3 line items.
- under **Confidence**: "The miner gave no per-field confidence." (show it; do not hide it).
- under **How accurate is this miner?**: the sentence that starts "There is no ground truth for
  your upload", and the table (published round, skill, rounds scored, median latency).

**Before you keep the take:** compare the JSON with `out/04_receipt_scan_v1.json`. The VO says the
total, tax and invoice number match. If any of them differs, say what the screen shows instead
(for example "the tax is wrong"). Never claim a match you have not checked.

Do not upload the same file in a rehearsal within 30 minutes of the take. The miner keeps the
JSON in memory for 30 minutes and answers a repeat from memory (the upload page says so), which
would show a latency that is not a model call (`docs/gateway.md`, note on the receipt latency).

**VO.**

> The product: upload a document, and our best-scoring miner reads it. This receipt is one of our
> generated documents, so we know its truth. Total: eight hundred forty-four thousand five
> hundred sixty dong. Tax and invoice number match too. A customer's upload has no truth to score
> against, so the page shows the miner's published accuracy.

### Scene 10. Simulator, as a still (3:46 to 4:07, 47 words)

**Screen.** https://github.com/duongnq2798/ledgerline/blob/main/docs/sim/results.md, the table
"Operator share vs k", then the section "Limit: copies of a near-perfect miner". Use screenshots
(stills), not a scroll.

**Must see.** Highlight two rows of the first table (editor boxes):

| strategy | k | v1-syn | v3-syn-hard | v4-syn-llr |
|---|---|---|---|---|
| exact | 8 | 0.735 | 0.421 | 0.421 |
| perturb | 8 | 0.689 | 0.680 | 0.421 |

and the k = 1 row (0.421 under `v4-syn-llr`) for comparison. In the simulator a `perturb` copy
replaces each field with a fresh wrong value 3% of the time, so whole-document identity falls
below 90% while the source's mistakes are still shared (`ledgerline/sim/model.py`). This holds at
the simulator's source error of 0.03 per field (`OPERATOR_ERROR` in
`ledgerline/sim/experiments.py`).

Then the limit row: at per-field error 0.002, 8 hotkeys (the operator and 7 copies that blank one
field) take 0.841 against 0.575 for 1 hotkey, with no link (same file). Note: this 0.841 is a
simulator result and only equals by chance the round 135 what-if share under `v1-syn` in scene 7. On the published logs, a
copy of `vlm` that changes one character in every text field is not linked either (LLR 0.52;
`docs/evidence/plan7/replay.md`). Editor caption: "Simulated: source error 0.03 per field, 3%
perturbation. Not caught: copies of a near-perfect miner."

**VO.**

> Live, we run one noisy copier. In the simulator, eight hotkeys that copy with small changes
> take sixty-eight percent with only the hard links, forty-two with the statistical link: one
> hotkey's share. The limit: copies of a miner that is almost never wrong can escape both rules.

### Scene 11. Pitch (4:07 to 4:38, 67 words)

**Screen.** Three title cards, about 10 s each. Plain text, one font, the site's colours.

Card 1, customers and channels:

```
First users (plan): 1-2 accounting-service firms + 1 freight forwarder, Vietnam
Free pilot pages in exchange for consented sample documents
Channels: REST API (built) · MCP tool + x402 pay-per-call (planned) · accounting-tool exports (planned)
```

Card 2, price and cost:

```
Planned price: $0.004 / page (Standard) · $0.008 / page (Verified)
Measured miner cost: $0.00093 - $0.00104 per call
Open lane: generated documents only · customer pages: vetted miners only
```

Card 3, revenue to the subnet:

```
Gateway revenue -> part staked and burned on Ledgerline, public receipts
Gamma: customer buys and burns Ledgerline alpha
Status: designed, not built
```

**Sources.** Only the REST API (`/v1/extract`, `docs/gateway.md`) is built. Customers, free pilot
pages, the planned channels, pricing, privacy lanes: `research/PART4_GTM_ECONOMICS_DEMO.md` §4.2
and [docs/pitch.md](pitch.md). Miner cost: `deploy/README.md` §8 (measured 2026-12-10). Revenue
rails and their status: `research/PART4_GTM_ECONOMICS_DEMO.md` §4.3 and the README "For judges"
table ("Neither rail is built").

**VO.**

> How it makes money. We plan to start with one or two accounting firms and a freight forwarder
> in Vietnam, on free pilots. The REST API is built; an agent pay-per-call tool and accounting
> exports are planned. Planned price: four tenths of a cent a page; a miner call costs about a
> tenth of a cent. Revenue would buy and burn the subnet's alpha: designed, not built.

### Scene 12. Gaps, roadmap and links (4:38 to 4:52, 31 words)

**Screen.** End card:

```
Ledgerline · Bittensor testnet netuid 697
Site      https://ledgerline-subnet.vercel.app
Verify    https://ledgerline-subnet.vercel.app/verify
Code      https://github.com/duongnq2798/ledgerline
Gateway   http://77.216.230.5:8101
Not yet: real phone photos in scoring · outside miners · a second validator
Mainnet registration: 220.65 TAO as of 2026-12-09, not guaranteed
```

**Sources.** Gaps: README "For judges" table. Mainnet cost 220.65 TAO as of 2026-12-09, not
guaranteed: `research/PART4_GTM_ECONOMICS_DEMO.md` §4.3.

**VO.**

> Not done yet: real phone photos in scoring, outside miners, a second validator. Next: photo
> anchors and design partners, then mainnet, which costs about two hundred twenty TAO. Links are
> below.

---

## 3. Pre-flight checklist

Do these in order on the day, before the first take.

**Machine and windows**

1. Display 1920 × 1080, scaling 100% or 125%. OBS: canvas and output 1920 × 1080, 30 fps,
   recording format MKV (remux to MP4 afterwards), one scene per window.
2. Turn on Windows Focus assist (no notifications). Hide the taskbar or crop it. Close chat
   apps, mail and the file manager.
3. Open these, each in its own window or tab, in scene order:
   - Browser tab 1: https://ledgerline-subnet.vercel.app/ (scenes 1, 3, 4 and 5)
   - Browser tab 2: https://ledgerline-subnet.vercel.app/leaderboard (scene 6)
   - Browser tab 3: https://ledgerline-subnet.vercel.app/verify (scenes 7 and 8a)
   - Browser tab 4: the polkadot.js URL from shot 8b
   - Browser tab 5: http://77.216.230.5:8101/ (scene 9)
   - Browser tab 6: https://github.com/duongnq2798/ledgerline/blob/main/docs/sim/results.md
     (scene 10; take the screenshots now)
   - Git Bash window (scene 7)
   - An image viewer with `out/04_receipt_scan_v1.jpg` (scene 2)
4. The VPS ports 8100 and 8101 are rate-limited per address. Load each VPS page once per take;
   do not hold F5. The site pages read the VPS about once a minute; a page served from the cache
   can be one refresh behind, so load each site tab twice before a take.

**Browser**

5. Use a clean browser profile or a guest window: no extensions, no bookmarks bar, no signed-in
   Google or GitHub account (GitHub shows your avatar when signed in), no autofill. Decline the
   cookie banners.
6. Zoom 125% on the site pages. Check that the receipt table, the share bars and the attack
   table fit without horizontal scroll.

**Terminal (Git Bash)**

7. Font size 16 or more: Options, Text, then a monospace font such as Consolas at 16 pt.
   Window about 140 columns wide, so the u16 lines do not wrap (the `uvx` command lines will).
8. Install uv if it is not installed (https://docs.astral.sh/uv/getting-started/installation/).
   Make a scratch folder outside your user folder and rehearse scene 7 once in full there, off
   camera:

   ```bash
   mkdir -p /e/ll-demo/sample && cd /e/ll-demo
   ```

   then the two commands of scene 7. The first `uvx` run installs the package and Python 3.12
   into uv's cache, so the take does not show the install. Check that `verify` ends in `MATCH`
   and the what-if ends in `WHAT-IF v1-syn`. Delete the rehearsal's downloads before the take:
   `rm -rf ll135`.
9. Quiet prompt, then clear: `export PS1='$ '` and `clear`. The default Git Bash prompt shows your
   Windows user name and machine name.
10. For the optional ssh shot, check that `ssh ledgerline-vps` works without a password prompt on
    screen. Do not show `~/.ssh/config`, a key file, `env/*.env`, a wallet folder or
    `btcli wallet` output.

**Data checks (each is one public GET)**

11. `curl -s http://77.216.230.5:8101/health` shows `"ok":true` and `budget_left_today` above 0.
    At 13:26 UTC it was `{"ok":true,"trusted_miners":2,"published_round":175,"budget_left_today":200}`.
12. Tab 1 still shows the round 135 stamp `MATCH`, the share bars 80.6% / 70.9% and the round
    flow with round 135's values; tab 3 still shows round 135 in both tabs.
13. Open the polkadot.js tab and check block 8645225 and extrinsic 7. Write down the call name
    for the editor. If the page does not load, drop shot 8b.
14. Copy `out/04_receipt_scan_v1.jpg` to `E:\ll-demo\sample\receipt.jpg`. Keep
    `out/04_receipt_scan_v1.json` open off screen to check the answer.

**Personal information: never on screen**

15. Not on screen: your email, your Windows user name (the default prompt, `C:\Users\...` paths
    in file dialogs), the home IP address (no `ipconfig`, no router pages, no "what is my IP"
    sites), wallet mnemonics, wallet files, env files, API keys, and the HackQuest account page.
    Public chain addresses (hotkeys, coldkeys) and the VPS address 77.216.230.5 are already
    public on the site and in the README, so they may appear.

**Voice-over**

16. Record the VO separately (Audacity or OBS audio only), in a quiet room, one file per scene.
    Read each scene against a stopwatch; the per-scene word counts above assume 140 words a
    minute. Say numbers as written in the VO.

---

## 4. Retake plan

- **Record each scene as its own clip**, picture and VO apart. A bad scene is retaken alone.
- **Scenes 1 to 6, 8, 10, 11 and 12** (pages and stills): retake freely. The only limit is not
  to hammer port 8100.
- **Scene 7** (verification): if `verify` stops with exit 2 (a download or sha256 error), run
  `rm -rf ll135` and record it again. Keep the real run and cut it; never edit a printed line.
  If it does not end in `MATCH`, stop and do not use the take. Investigate before recording
  again: it would be a real finding.
- **Optional ssh shot** (founder runs): exit 3 means the newest vector is not published yet.
  Wait one round (about 30 minutes) and run it again. Exit 1 (`MISMATCH`) or exit 2: do not use
  the take; investigate.
- **Scene 9** (gateway, spends budget): one call per take. On a 429 (the per-address limit), wait
  an hour. On a miner error, check `/health` first. A second take within 30 minutes with the same
  file is answered from the miner's memory. Either keep the first take, wait 30 minutes, or use
  another generated file with a known truth, such as `out/07_commercial_invoice_clean_v1.png`
  with schema `commercial_invoice.v1` (total 472192370 SGD minor units, 12 line items; change the
  VO numbers to match). Each retake is one more miner call, about $0.001.
- **VO too long for a scene**: cut words from the end of that scene's VO, not speed. The
  allowed total is 5:00.
- **If the VPS is down** on the day, the site pages show a "not answering" notice instead of
  live data. Do not record scenes 1, 3, 6 or 9 then; wait and check `/health` again.

---

## 5. Optional 60-second cut (social posts, community voting)

Cut from the main recording; one new VO of 125 words (about 54 s at 140 words a minute).

| Time | Clip from | Must see |
|---|---|---|
| 0:00 to 0:06 | Scene 1 | Hero line and the round 135 MATCH stamp |
| 0:06 to 0:22 | Scene 5 | The two share bars (80.6% and 70.9%) |
| 0:22 to 0:36 | Scene 7 | `MATCH` at the end of verify, then the what-if u16 line |
| 0:36 to 0:50 | Scene 9 | The result page: uid 11 line and `"total": 844560` |
| 0:50 to 1:00 | Scene 12 | End card with links |

**VO (60-second cut).**

> Ledgerline is subnet six nine seven on Bittensor testnet. Miners turn invoices and receipts into
> JSON. The validator generates every document, so it knows the truth and scores each field
> exactly. We attacked our own subnet with copies of our best miner. Once the last copy was
> linked, the operator's share fell from eighty point six to seventy point nine percent: five
> hotkeys, one share. Anyone can
> check that. On Windows, one command replays the round from its log and prints MATCH. This is
> the product: upload a receipt, get JSON, plus the serving miner's measured accuracy. Nobody
> pays for it yet, and every miner today is ours. We are looking for miners and for accounting
> teams that key documents in by hand. Links below.

---

## Live reads behind this plan

All on 2026-12-13, UTC. Public GETs and one public JSON-RPC endpoint only; no ssh, no
`/v1/extract` call.

| UTC | Read | Result |
|---|---|---|
| 13:25:26 | `https://ledgerline-subnet.vercel.app/data/rounds/index.json` | rounds 15 to 175 published, no gap; byte-identical to `http://77.216.230.5:8100/rounds/index.json` (13:25:34) |
| 13:25:35 | `http://77.216.230.5:8100/leaderboard.json` | round 175, `weights_round` 174, `weights_status` `not_due`; uids 8, 9, 10, 11, 13 in cluster 1 (5 members, winner pool) at u16 31203; uid 12 alone at 65535; uids 3 to 6 at 0 |
| 13:25:50 to 13:25:58 | site pages `/`, `/leaderboard`, `/verify`, `/rounds/135`, `/rounds`, `/try` | all 200 (the first copies were cached from 11:34 UTC; reloaded at 13:28 they showed round 175) |
| 13:26:00 | `http://77.216.230.5:8101/health` | `{"ok":true,"trusted_miners":2,"published_round":175,"budget_left_today":200}` |
| 13:28:29 to 13:28:44 | site `/`, `/leaderboard`, `/verify` (reloaded) | home: latest round 175, strip rounds 128 to 175, 48 MATCH; leaderboard: published round 175, weights set at round 174, cluster #1 70.4%, cluster #3 29.6%, cluster #2 0.0%, uid 6 valid docs 0/8; `/verify`: both tabs on round 135 |
| 13:29:28 to 13:30:09 | all 161 round logs through the CDN | each matches its sha256 in the index; round 135: `weights.status` `set`, receipt block 8645225, `8645225-0007`; commitment `8645222-0009`; `noisy` linked to the 4 members of `vlm`'s cluster by `llr` only (15.94, 16 informative); round 132: `noisy` not linked, operator's `weights.float` sum 0.80581 |
| 13:30:09 to 13:32:47 | `round-NNNNNN.check.json` for rounds 29 to 175 (and 15, 20, 28) | rounds 29 to 175 `MATCH`, each for the log's current bytes; rounds 15, 20, 28: 404; round 135: 29 ok, 2 skipped, 17.9 s |
| 13:36:54 to 13:37:29 | `uv run --offline ledgerline verify --round 135 --keep ...` (checkout at 375c6c7, Windows 10) | note, `skip signatures`, `MATCH`, exit 0, 35.2 s wall |
| 13:37:35 | `uv run --offline ledgerline recompute --public ... --round 135 --skip-signatures --what-if v1-syn` | `u16 {"10": 65535, "11": 65530, "12": 61837, "13": 64211, "8": 65535, "9": 65535}`, `WHAT-IF v1-syn`, exit 0, 2.0 s |
| 13:37:59, 13:38:07 | JSON-RPC `chain_getBlockHash` 8645225 and 8645222, `chain_getBlock` for both, on `https://test.finney.opentensor.ai:443` | hashes equal the round 135 log's receipt and commitment hashes; 8 and 10 extrinsics |
| 13:38:21 | `http://77.216.230.5:8101/` and `http://77.216.230.5:8100/rounds/round-000135.html` | upload page lists `5Fc21cpq...` (skill 0.968) then `5HEKPcmb...` (0.942); round 135 page: "8 documents, 10 miners, weights set", `MATCH` |

## Not verified when this plan was written

- The polkadot.js explorer page (shot 8b): the block was confirmed by RPC, the page was not
  opened.
- The optional ssh shot (`recompute --chain` on the VPS): not run for this plan (no ssh). The
  command is the runbook's.
- The two `uvx` commands of scene 7 on Windows: the same code was run from the checkout with
  `uv run`; the `uvx` install from GitHub was not run on this machine. The site's quick-check
  transcript is a `uvx` run on Linux.
- The gateway answer for `04_receipt_scan_v1.jpg`: not called (it spends budget). Check it
  against the truth file before keeping the take.
