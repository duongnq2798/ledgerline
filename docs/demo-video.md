# Ledgerline: demo and pitch video, recording plan

One video for the submission form's single "Demo & Pitch Video Link": the demo first, the pitch
after it. Target runtime 4:56 (allowed 4:30 to 5:00). Recorded on Windows with a screen
recorder (OBS Studio is assumed below) and a voice-over recorded separately and laid over the
picture.

Every number on screen or in the voice-over comes from a live read listed in
[Live reads behind this plan](#live-reads-behind-this-plan) or from a repository file named next
to it. If a number on screen differs on the day you record (the leaderboard moves every round),
say what the screen shows, not what this plan says.

**The round used throughout: round 117.** It is the newest published round, at the time of the
reads, in which the validator **set** weights (rounds 118 and 119 are `not_due`; weights go on
chain once per tempo). Its log shows everything the mechanism does: the honest miner and its
three copies in one cluster holding the winner pool, the second honest miner alone, four floor
miners at skill 0, the oversize miner rejected by the caps, and a u16 vector that recomputes to
`MATCH` on Windows. A published log never changes, so round 117 stays valid however late you
record.

---

## 1. Outline

| Time | Scene | Screen | Judging weight it serves |
|---|---|---|---|
| 0:00 to 0:17 | 1. Hook | Site home, hero and stamp | all |
| 0:17 to 0:39 | 2. Problem | Sample receipt image, then a title card | market 15% |
| 0:39 to 0:53 | 3. How a round works | Site home, "How a round works" | mechanism 30% |
| 0:53 to 1:44 | 4. Mechanism live: round 117 | Validator round page for round 117 | mechanism 30% |
| 1:44 to 2:03 | 5. Mechanism live: leaderboard | Site `/leaderboard` | mechanism 30% |
| 2:03 to 2:50 | 6. Verification | Git Bash: download, `recompute` MATCH, `--what-if v1-syn` | technical 25% |
| 2:50 to 3:13 | 7. The chain | Public block explorer; `recompute --chain` over ssh (founder runs) | technical 25%, Bittensor fit 10% |
| 3:13 to 3:42 | 8. The product | Gateway upload page and result page | market 15% |
| 3:42 to 4:07 | 9. Simulator (still) | `docs/sim/results.md` on GitHub | mechanism 30% |
| 4:07 to 4:42 | 10. Pitch | Title cards | go-to-market 10%, sustainability 10% |
| 4:42 to 4:56 | 11. Gaps, roadmap, links | Title card with links | go-to-market 10% |

Voice-over: 659 words. At 140 words a minute that is 4:42 of speech, which leaves about
14 seconds of silent beats (terminal output landing, the gateway answer arriving) inside 4:56.
Per-scene word counts are given with each scene. If a read runs long, cut from scene 10 first,
never from scenes 4 or 6.

---

## 2. Scenes

Conventions:

- **Screen**: the exact URL, page section or command.
- **Must see**: the line or number that proves the point. Zoom (OBS zoom or an editor crop) on
  it and hold it at least 2 seconds.
- **VO**: the voice-over, word for word, written the way it is spoken (numbers spelled out where
  they are read aloud).

### Scene 1. Hook (0:00 to 0:17, 38 words)

**Screen.** https://ledgerline-subnet.vercel.app/ at the top of the page. The hero line reads
"Every extraction has a receipt." Beside it is the stamp "Round N MATCH" for the newest round.

**Must see.** The hero line, the words "netuid 697" in the first paragraph, and the MATCH
stamp.

**VO.**

> This is Ledgerline, subnet six nine seven on Bittensor testnet. Miners read invoices and receipts
> and return JSON. Every round is scored against exact truth, published, and anyone can recompute
> it. The pages and commands shown are live.

### Scene 2. Problem (0:17 to 0:39, 50 words)

**Screen.** First 12 s: the image `out/04_receipt_scan_v1.jpg` full screen, a generated
Vietnamese retail receipt (invoice `#491882`, total 844,560 VND). Then a title card:

```
VAT e-invoices: already XML
Commercial invoices, receipts: no XML, keyed in by hand
First targets: accounting-service firms, freight forwarders (Vietnam)
```

**Must see.** The card's three lines.

**VO.**

> In Vietnam, VAT e-invoices already arrive as signed XML. Cross-border commercial invoices and
> shop receipts do not, so accounting firms and freight forwarders key them in by hand. Ledgerline
> turns those pages into JSON with a fixed schema, and publishes how accurate each miner is. Nobody
> pays for it yet.

**Sources.** XML already synced by MISA and Bizzi; hand re-keying by accounting-service firms;
the two target customer groups: `research/PART4_GTM_ECONOMICS_DEMO.md` §4.1. "Nobody pays for it
yet": README.md, first paragraph.

### Scene 3. How a round works (0:39 to 0:53, 31 words)

**Screen.** https://ledgerline-subnet.vercel.app/, scrolled to the section "How a round works".
It has three steps: "The validator makes the test", "Miners extract", "Scores, weights, then the
log".

**Must see.** The three step headings. Move the cursor across them as the VO names them.

**VO.**

> Each round, the validator generates eight documents from a seed nobody can choose: a committed
> hash chain mixed with a drand pulse. It knows every correct field. Nine miners answer, signed.

### Scene 4. Mechanism live: round 117 (0:53 to 1:44, 116 words)

**Screen.** http://77.216.230.5:8100/rounds/round-000117.html (the validator's own page for the
round; the site's https://ledgerline-subnet.vercel.app/rounds/117 shows the stamp and the
self-check numbers but not the skills table or the clusters, so use the validator page here).
Scroll order:

1. The header line: "End block 8642511, formula v4-syn-llr, validator 5G71dY... (uid 0),
   8 documents, 9 miners, weights set."
2. The **Skills** table at the bottom of the page. Rows: uids 8, 9, 10 at 0.9642; uid 11 at
   0.9640; uid 12 at 0.9370; uids 6, 3, 4, 5 at 0.0000. Two rows have no uid (0.9580 and
   0.9411): those are retired hotkeys on the exclude list, kept in the state but never queried
   and never paid. Crop them out or leave them unzoomed.
3. Back up to the self-check output, its last five lines, in this order:
   `cluster [...5ChfdCuG..., ...5Dc6CjMq..., ...5Ey8Hz3N..., ...5FgVxE61...]` (the four floor
   miners, linked by a shared coldkey),
   `cluster [...5Fc21cpq..., ...5H3sCUWo..., ...5H6vz2JZ..., ...5HVrRuvh...] <- winner pool`,
   `cluster ['5HEKPcmb...']`,
   `u16 {"10": 40673, "11": 40673, "12": 65535, "8": 40673, "9": 40673}` and `MATCH`.

**Must see.** "weights set"; the four 0.0000 rows; the `<- winner pool` cluster line; the u16
line. Add one editor caption over the winner-pool cluster line: "identity link: 400 of 400 shared
documents identical once whitespace and case are normalised (round 117 log, `clusters.links`)". That count is in the log, not on the
page.

**Uid roles** (for the editor's captions; README.md "Live" and `docs/checkpoint2.md` "Nodes"):
uid 11 `vlm` (honest, Claude Haiku), uid 12 `vlm-b` (honest, DeepSeek), uids 8 and 9 exact
copies of `vlm`, uid 10 the copy that changes whitespace and case, uid 3 OCR baseline, uid 4
random, uid 5 prior, uid 6 oversize. In the round 117 log the four members of the `vlm`
cluster have four different coldkeys.

**VO.**

> Round one seventeen, on the validator's own page. Skill is accuracy above the validator's own OCR
> baseline. Our four floor miners score zero. The top four rows are one miner. Uid eleven is our
> honest vision-model miner; uids eight, nine and ten copy it. Two copy it exactly; one changes
> whitespace and letter case. Each has its own coldkey, but after normalising, their answers
> matched on four hundred of four hundred shared documents. So they form one cluster, marked winner
> pool, and split one miner's weight. Weights are scaled so the top one is sixty-five thousand five
> hundred thirty-five. That is uid twelve, our second honest miner, alone. Each copy gets about
> forty thousand seven hundred.

### Scene 5. Mechanism live: leaderboard (1:44 to 2:03, 42 words)

**Screen.** https://ledgerline-subnet.vercel.app/leaderboard.

**Must see.** The line "Weights in round N: ..." above the table; the **Cluster** column
("#2 (4 members, winner pool)" on four rows, "#3 (1 member)" on one row, "#1 (4 members)" on the
four floor miners); the **Submitted weight (u16)** column; and in the **Reasons** column of
uid 6 the caps that rejected it (at the 09:33 UTC read: "body_too_large ×3, cap ×5", valid docs
0 / 8). These values move every round; read what the screen shows.

**VO.**

> The leaderboard shows the newest published round. One cluster of four, an independent miner, and
> zero for the floor. The oversize miner's answers hit the size caps. Logs are published two tempos
> late, after commit-reveal, so scores cannot be copied in time.

### Scene 6. Verification (2:03 to 2:50, 102 words)

**Screen.** Git Bash (mintty), in a fresh clone prepared off camera (see the pre-flight list).
The prompt is a bare `$`.

**Commands, typed or pasted on camera.** The download block is the "Check it yourself" block of
https://ledgerline-subnet.vercel.app/rounds/117 with its last line replaced, as the README's
Windows note says (`--chain --network test --netuid 697` dropped, `--skip-signatures` added).
You may show the round page and its Copy button for one second first, but paste only the
download lines below, because the page's last line uses `--chain`, which needs bittensor and
fails on Windows with exit 2.

```bash
U=https://ledgerline-subnet.vercel.app/data
mkdir -p public/rounds
curl -fsS -o public/rounds/index.json "$U/rounds/index.json"
for n in 68 69 70 71 72 73 74 75 76 77 78 79 80 81 82 83 84 85 86 87 88 89 90 91 92 93 94 95 96 97 98 99 100 101 102 103 104 105 106 107 108 109 110 111 112 113 114 115 116 117 118; do
  f=$(printf "round-%06d.json.gz" "$n")
  curl -fsS -o "public/rounds/$f" "$U/rounds/$f"
done
uv run ledgerline recompute --public public --round 117 --skip-signatures
```

then:

```bash
uv run ledgerline recompute --public public --round 117 --skip-signatures --what-if v1-syn
```

**Run times measured on this machine (Windows 10, 2026-12-12), for the editor's cuts.**

| Step | Measured | Cut to |
|---|---|---|
| Download, 52 files through the site's CDN | 3 min 17 s (09:34:44 to 09:38:01 UTC) | about 4 s: the first `curl` line, then the prompt returning. Caption: "download: 3 min 17 s, cut" |
| `recompute ... --round 117 --skip-signatures` | 27.3 s wall, including `uv run` start-up | about 10 s: start, a fast scroll through the `ok` lines, then hold the end |
| `--what-if v1-syn` | 10.6 s wall | about 5 s: hold the last two lines |

**Must see (recompute).** These lines, as printed in the 09:38 UTC run:

```
  ok   ground_truth: 8 documents
  skip signatures: not verified: outcome taken from the log (--skip-signatures)
  ok   rescore: 72 responses
  ok   clusters
  ok   payout
  ok   u16: status set
  cluster [... four hotkeys ...]  <- winner pool
  u16 {"10": 40673, "11": 40673, "12": 65535, "8": 40673, "9": 40673}
MATCH
```

The skip lines (`chain_*`, `images`, `signatures`) are expected on Windows. Do not hide them; the
VO names them.

**Must see (what-if).** The last two lines:

```
  u16 {"10": 65535, "11": 65505, "12": 60151, "8": 65535, "9": 65535}
WHAT-IF v1-syn: computed from the logged inputs, not compared
```

The percentages in the VO are arithmetic on these two vectors. Under `v1-syn` the four cluster
hotkeys hold (3 × 65535 + 65505) / 322261 = 0.813 of the weight. Under the live `v4-syn-llr`
they hold 4 × 0.17821 = 0.713 (the log's `weights.float`). Uid 11 alone, with no copies, would
also get 0.713 under `v4-syn-llr`: 0.4 winner pool + 0.6 × 0.9642³ / (0.9642³ + 0.9370³).
Optional editor caption: "v1-syn: 81% to the four hotkeys; v4-syn-llr (live): 71%, the same as
the original alone".

**VO.**

> Now check it yourself, on Windows. These commands come from the round page. They fetch round one
> seventeen and the fifty rounds around it from the site's CDN. Recompute regenerates the eight
> documents from the seed, rescores all seventy-two answers and replays the clusters and weights.
> Without the chain library, signatures come from the log, and every skip is named. Last line:
> MATCH, with the same vector. Now what-if: the same inputs under our old formula, which paid
> copies like originals. The four hotkeys would take eighty-one percent of the weight. Live, they
> take seventy-one percent: what the original would get alone.

### Scene 7. The chain (2:50 to 3:13, 51 words)

Two shots. If either fails in the pre-flight, drop it and stretch the other.

**Shot 7a, public explorer (in the browser).**
https://polkadot.js.org/apps/?rpc=wss%3A%2F%2Ftest.finney.opentensor.ai%3A443#/explorer/query/8642521

Round 117's log records its weights call as `weights.receipt`: block 8642521, extrinsic
`8642521-0007`, block hash `0xd2b8865b836b97b340fa7e1bf6e3e8db3a49d7bc897c7cd1ce2146ab522c2dbf`.
A JSON-RPC read of the public testnet endpoint at 09:40:25 UTC returned the same hash for block
8642521, and the block has 8 extrinsics (index 7 exists). The polkadot.js page itself was **not
opened** when this plan was written: open it in the pre-flight and note the call name it shows
for extrinsic 7 (a weights commit is expected; under commit-reveal its payload is encrypted, so
it shows no plain u16). Must see: the block number and extrinsic 7. The round's commitment is in
block 8642518, extrinsic `8642518-0007` (hash `0xc738f7ba...7fd86`, also matched by RPC), if you
want a second cut-in.

**Shot 7b, recompute against the chain. Founder runs (ssh).** bittensor has no Windows wheels,
so `--chain` runs on the VPS. Run it from the local Git Bash window, so the prompt on screen
stays the local `$`. The command is from `deploy/README.md` §13:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/public --chain --netuid 697'
```

Without `--round`, it reads the weight row netuid 697 holds now, finds the published round that
submitted it and recomputes that round (`ledgerline/recompute.py`, `match_chain`). Must see: the
first line `on-chain row = round N's submitted u16 (set)`; `ok   chain_link: H^i(s_i) = the
committed s_0`; `ok   chain_drand: ...`; `ok   signatures: verified, 72 responses`;
`ok   u16: status set`; `MATCH`. Expected run time: 7 to 20 s; the self-check's chain runs took
6.6 to 20.0 s (`docs/gateway.md`, "Self-check") and 15.9 s for round 117 (its round page). If it
prints `on-chain row {...} is not the submitted vector of any of the newest ... published
rounds` (exit 3), the newest vector is not published yet: wait for the next round (about 30
minutes) and run it again.

Optional B-roll, founder runs: `ledgerline chain-info` prints the hyperparameter line
(`tempo=360`, `commit_reveal_period=2`, `commit_reveal_enabled=True`) and one line per uid. It
reads the validator env for the netuid. The runbook has no `chain-info` line; this env-sourcing
form is adapted from the `--what-if` line in `deploy/README.md` §13:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline chain-info'
```

It prints only public chain facts (`ledgerline/cli.py`, `cmd_chain_info`). Show its output, never
the env file.

**VO.**

> The log names round one seventeen's weights commit: block eight six four two five two one,
> extrinsic seven. Here it is on a public explorer. On Linux, recompute reads the weights the
> subnet holds now, finds the round that set them, checks the seed commitment and drand pulse, and
> prints MATCH.

### Scene 8. The product (3:13 to 3:42, 60 words)

**This scene spends API budget: one upload is one miner call, about $0.001** (measured cost per
call $0.00093 for `ll-vlm`, `deploy/README.md` §8). The gateway allows 200 miner calls a UTC day
for the whole service and 10 uploads per address per hour (`docs/gateway.md`, "What is live").
One take is fine.

**Screen.** http://77.216.230.5:8101/ (the upload page, titled "Ledgerline document
extraction"; the banner warns "do not upload sensitive documents").

1. **Document type**: change the dropdown from its default `commercial_invoice.v1` to
   `receipt.v1`.
2. File chooser: pick the copy of `out/04_receipt_scan_v1.jpg` you placed at
   `E:\ll-demo\sample\receipt.jpg` (so the dialog shows no user folder). It is a generated
   receipt with known truth in `out/04_receipt_scan_v1.json`.
3. Click **Extract**. The result page is titled "Extraction result".

**Must see on the result page** (`ledgerline/gateway/pages.py`, `result_page`):

- the first line: "Document type receipt.v1, answered by miner 5Fc21c... (uid 11) in N s." The
  miner is normally uid 11: the upload page lists hotkeys, not uids, and at 09:38 UTC it listed
  `5Fc21cpq...` first (published skill 0.955), which is uid 11 in `leaderboard.json` and in the
  README "Live" section. `5HEKPcmb...` (uid 12, skill 0.935) serves if uid 11 fails.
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
JSON in memory for 30 minutes and answers a repeat in about 0.01 s, which would show a latency
that is not a model call (`docs/gateway.md`, note on the receipt latency).

**VO.**

> This is the product. The upload page sends a document to our best-scoring miner. This receipt is
> one of our generated documents, so we know its truth. Total: eight hundred forty-four thousand
> five hundred sixty dong. Tax and invoice number match too. A customer's upload has no truth to
> score against, so the page shows the miner's published accuracy instead.

### Scene 9. Simulator, as a still (3:42 to 4:07, 57 words)

**Screen.** https://github.com/duongnq2798/ledgerline/blob/main/docs/sim/results.md, the table
"Operator share vs k". Use a screenshot (a still), not a scroll.

**Must see.** Highlight two rows (editor boxes):

| strategy | k | v1-syn | v3-syn-hard | v4-syn-llr |
|---|---|---|---|---|
| exact | 8 | 0.735 | 0.421 | 0.421 |
| perturb | 8 | 0.689 | 0.680 | 0.421 |

and the k = 1 row (0.421 under `v4-syn-llr`) for comparison. In the simulator a `perturb` copy
replaces each field with a fresh wrong value 3% of the time, so whole-document identity falls
below 90% while the source's mistakes are still shared (`ledgerline/sim/model.py`).

**Caveat, on the still and in the VO.** The 0.680 to 0.421 result holds at the simulator's
source error of 0.03 per field (`OPERATOR_ERROR` in `ledgerline/sim/experiments.py`) with 3%
perturbation noise. Copies of a near-perfect miner that add small typos are not caught yet: in a
replay of live rounds 100 to 119, a copy of uid 11 with one typo in every text field formed no
link (an internal mechanism review of 2026-12-12, attack A2; that review file is git-ignored,
so it is not in the public repository). Editor caption on
the still: "Simulated: source error 0.03 per field, 3% perturbation. Not caught yet: copies of a
near-perfect miner that add small typos."

**VO.**

> Copies that change some values have not appeared live, so here is the simulator. Eight such
> hotkeys take sixty-eight percent with only coldkey and identity links, forty-two percent with the
> statistical link: one hotkey's share. That assumes a source with three percent field errors.
> Copies of a near-perfect miner that add small typos are not caught yet.

### Scene 10. Pitch (4:07 to 4:42, 81 words)

**Screen.** Three title cards, about 12 s each. Plain text, one font, the site's colours.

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
pages, the planned channels, pricing, privacy lanes:
`research/PART4_GTM_ECONOMICS_DEMO.md` §4.2. Miner cost: `deploy/README.md` §8 (measured
2026-12-10). Revenue rails and their status: `research/PART4_GTM_ECONOMICS_DEMO.md` §4.3 and the
README "For judges" table ("Neither rail is built").

**VO.**

> How it makes money. We plan to start with one or two accounting firms and a freight forwarder in
> Vietnam, on free pilots. The REST API is built; an MCP tool that agents pay per call and
> accounting-software exports are planned. Planned price: four tenths of a cent a page; a miner
> call costs us about a tenth of a cent. Customer pages go only to vetted miners. Revenue would buy
> and burn the subnet's alpha. That is designed, not built.

### Scene 11. Gaps, roadmap and links (4:42 to 4:56, 31 words)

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
   - Browser tab 1: https://ledgerline-subnet.vercel.app/ (scenes 1 and 3)
   - Browser tab 2: http://77.216.230.5:8100/rounds/round-000117.html (scene 4)
   - Browser tab 3: https://ledgerline-subnet.vercel.app/leaderboard (scene 5)
   - Browser tab 4: https://ledgerline-subnet.vercel.app/rounds/117 (scene 6, one second)
   - Browser tab 5: the polkadot.js URL from scene 7a
   - Browser tab 6: http://77.216.230.5:8101/ (scene 8)
   - Browser tab 7: https://github.com/duongnq2798/ledgerline/blob/main/docs/sim/results.md
     (scene 9; take the screenshot now)
   - Git Bash window (scenes 6 and 7b)
   - An image viewer with `out/04_receipt_scan_v1.jpg` (scene 2)
4. The VPS ports 8100 and 8101 are rate-limited per address. Load each VPS page once per take;
   do not hold F5.

**Browser**

5. Use a clean browser profile or a guest window: no extensions, no bookmarks bar, no signed-in
   Google or GitHub account (GitHub shows your avatar when signed in), no autofill. Decline the
   cookie banners.
6. Zoom 125% on the site pages and 150% on the validator round page (its tables are small).
   Check that the Skills table and the last check lines fit without horizontal scroll.

**Terminal (Git Bash)**

7. Font size 16 or more: Options, Text, then a monospace font such as Consolas at 16 pt.
   Window about 120 columns wide, so the u16 line does not wrap.
8. Prepare a fresh clone off camera, outside your user folder:

   ```bash
   mkdir -p /e/ll-demo/sample && cd /e/ll-demo
   git clone https://github.com/duongnq2798/ledgerline
   cd ledgerline
   uv sync
   ```

   Then rehearse scene 6 once in full in this clone (it also warms uv's cache), and check that it
   ends in `MATCH`. That run was measured in the main checkout, not in a fresh clone, so the
   rehearsal is the first fresh-clone run. Delete the rehearsal's downloads before the take:
   `rm -rf public`.
9. Quiet prompt, then clear: `export PS1='$ '` and `clear`. The default Git Bash prompt shows your
   Windows user name and machine name.
10. For shot 7b, check that `ssh ledgerline-vps` works without a password prompt on screen. Do
    not show `~/.ssh/config`, a key file, `env/*.env`, a wallet folder or `btcli wallet` output.

**Data checks (each is one public GET)**

11. `curl -s http://77.216.230.5:8101/health` shows `"ok":true` and `budget_left_today` above 0.
    At 09:38 UTC it was `{"ok":true,"trusted_miners":2,"published_round":119,"budget_left_today":200}`.
12. Tab 2 still shows round 117 `MATCH`, "weights set", and the u16 line in scene 4.
13. Open the polkadot.js tab and check block 8642521 and extrinsic 7. Write down the call name
    for the editor. If the page does not load, drop shot 7a.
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
- **Scenes 1, 3, 4, 5, 9 and 11** (pages and stills): retake freely. The only limit is not to
  hammer port 8100.
- **Scene 6** (verification): if the download fails part-way (a `curl: (22)` line), run
  `rm -rf public` and record it again. Keep the real run and cut it; never edit a printed line.
  If `recompute` does not end in `MATCH`, stop and do not use the take. Investigate before
  recording again: it would be a real finding.
- **Scene 7b** (founder runs): exit 3 means the newest vector is not published yet. Wait one
  round (about 30 minutes) and run it again. Exit 1 (`MISMATCH`) or exit 2: do not use the take;
  investigate.
- **Scene 8** (gateway, spends budget): one call per take. On a 429 (the per-address limit), wait
  an hour. On a miner error, check `/health` first. A second take within 30 minutes with the same
  file is answered from the miner's memory in about 0.01 s. Either keep the first take, wait 30
  minutes, or use another generated file with a known truth, such as
  `out/07_commercial_invoice_clean_v1.png` with schema `commercial_invoice.v1` (total 472192370
  SGD minor units, 12 line items; change the VO numbers to match). Each retake is one more miner
  call, about $0.001.
- **VO too long for a scene**: cut words from the end of that scene's VO, not speed. The
  allowed total is 5:00.
- **If the VPS is down** on the day, the site pages show a "not answering" notice instead of
  data. Do not record scenes 1, 4, 5 or 8 then; wait and check `/health` again.

---

## 5. Optional 60-second cut (social posts, community voting)

Cut from the main recording; one new VO of 121 words (about 52 s at 140 words a minute).

| Time | Clip from | Must see |
|---|---|---|
| 0:00 to 0:06 | Scene 1 | Hero line and MATCH stamp |
| 0:06 to 0:22 | Scene 4 | `<- winner pool` cluster line and the u16 line |
| 0:22 to 0:36 | Scene 6 | `MATCH` at the end of recompute, then the what-if u16 line |
| 0:36 to 0:50 | Scene 8 | The result page: uid 11 line and `"total": 844560` |
| 0:50 to 1:00 | Scene 11 | End card with links |

**VO (60-second cut).**

> Ledgerline is subnet six nine seven on Bittensor testnet. Miners turn invoices and receipts into
> JSON. The validator generates every document, so it knows the truth and scores each field
> exactly. Here, three copies of our best miner are caught: four hotkeys, one cluster, one miner's
> weight. Anyone can check that. On Windows, recompute replays the published round from its log and
> prints MATCH, the same weights the validator logged. Under the old formula, copies would take
> more. This is the product: upload a receipt, get JSON, plus the serving miner's measured
> accuracy. Nobody pays for it yet, and every miner today is ours. We are looking for miners and
> for accounting teams that key documents in by hand. Links below.

---

## Live reads behind this plan

All on 2026-12-12, UTC. Public GETs only; no ssh, no `/v1/extract` call.

| UTC | Read | Result |
|---|---|---|
| 09:33:02 | `https://ledgerline-subnet.vercel.app/data/rounds/index.json` | rounds 15 to 119 published |
| 09:33 | `http://77.216.230.5:8100/leaderboard.json` | round 119, `weights_status` `not_due`; last set vector: uids 8, 9, 10, 11 at 40673, uid 12 at 65535, uids 3 to 6 at 0; uid 6 reasons `body_too_large` 3, `cap` 5 |
| 09:33 | round logs 112 to 119 through the CDN | `weights.status` `set` only in rounds 114 and 117; round 117: receipt block 8642521, `8642521-0007`; commitment `8642518-0007`; clusters {3, 4, 5, 6} (coldkey links), {8, 9, 10, 11} (identity links, 400 of 400 shared documents), {12}; `weights.float` 0.17821 for each of uids 8 to 11, 0.28715 for uid 12; one of the 8 documents defective |
| 09:34:44 to 09:38:01 | download of rounds 68 to 118 and the index through the CDN, Git Bash | 52 files, 3 min 17 s |
| 09:38:00 | `http://77.216.230.5:8101/health` and `/` | `{"ok":true,"trusted_miners":2,"published_round":119,"budget_left_today":200}`; upload page lists hotkeys `5Fc21cpq...` (skill 0.955) and `5HEKPcmb...` (0.935), which are uids 11 and 12 in `leaderboard.json` |
| 09:38:17 | `uv run ledgerline recompute --public public --round 117 --skip-signatures` (main checkout, Windows 10) | `MATCH`, exit 0, 27.3 s wall |
| about 09:39 | the same with `--what-if v1-syn` | `u16 {"10": 65535, "11": 65505, "12": 60151, "8": 65535, "9": 65535}`, `WHAT-IF v1-syn`, exit 0, 10.6 s |
| 09:38:53 | site pages `/`, `/leaderboard`, `/rounds`, `/rounds/117`, `/verify`, `/try` | all 200; `/rounds/117`: MATCH, 29 ok, 2 skipped (`chain_log_hash`, `images`), checked 08:17 UTC, 15.9 s |
| about 09:39 | `http://77.216.230.5:8100/rounds/round-000117.html` | header "8 documents, 9 miners, weights set"; Skills table; cluster lines with `<- winner pool`; u16 line; `MATCH` |
| 09:40:25 | JSON-RPC `chain_getBlockHash` 8642521 and 8642518 on `wss://test.finney.opentensor.ai:443` (HTTPS) | hashes equal the round 117 log's receipt and commitment hashes; block 8642521 has 8 extrinsics |

## Not verified when this plan was written

- The polkadot.js explorer page (shot 7a): the block was confirmed by RPC, the page was not
  opened.
- Shot 7b (`recompute --chain` over ssh) and the `chain-info` B-roll: not run for this plan
  (no ssh). The commands are the runbook's.
- The recompute in a fresh clone: measured in the main checkout only. The README records an
  earlier Windows run on round 20 that gave `MATCH`.
- The gateway answer for `04_receipt_scan_v1.jpg`: not called (it spends budget). Check it
  against the truth file before keeping the take.
