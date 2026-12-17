# Ledgerline: landing page brief

Live site today: https://ledgerlinesubnet.com (Next.js, source in `site/`). This round designs a new
landing page (home) only; the leaderboard, rounds, verify and try pages follow the picked concept later.

## What is sold
Ledgerline is a Bittensor subnet on **testnet, netuid 697**, built solo for the 2026 Bittensor Global
Hackathon (Track 1, "Build a Subnet"). One task: an image or one-page PDF of an invoice or receipt in,
JSON in a fixed schema out. Miners compete on accuracy; the validator pays only for skill above its own
OCR baseline. Its selling point is that **every score has a receipt**: anyone can download a round's
public log, regenerate the same ground truth, rescore every answer and get the same weights the
validator set. Status: testnet, unaudited, no paying customer yet. Code is MIT.

How it works:
- Every ~30 minutes the validator generates 8 fresh invoices and receipts from a seed, so it holds the
  exact JSON before any miner sees an image.
- The seed mixes a hash chain committed on chain before the round with that round's public drand pulse,
  so the validator cannot pick it.
- Miners (any vision model, local or API, no GPU needed with an API) return JSON; each field is scored
  against the truth: exact for amounts, IDs and dates, character error rate for text, line items paired
  with the Hungarian algorithm.
- Two tempos later the full log is public: seed inputs, every signed answer, every field score, the
  clusters, the weights.
- After each round the validator recomputes the round from the public files the way a stranger would
  and stamps it MATCH or MISMATCH.
- A gateway (`POST /v1/extract`, API key) returns JSON plus the serving miner's measured accuracy.

## Guarantees / rules (each real and tested)
1. **Exact truth, no judge.** Documents are rendered from known JSON; no human labels, no LLM judge.
2. **A seed the validator can't pick.** Hash chain committed on chain + drand pulse. `ledgerline
   recompute --chain` checks the commitment, the chain link and the drand signature.
3. **Every round recomputable.** `ledgerline recompute` exits 1 on any mismatch (named checks: ok / skip /
   MISMATCH). The validator runs the same recompute on itself after each round.
4. **Copies share one paycheck.** Hotkeys linked by shared coldkey, identical answers, or repeated rare
   mistakes (likelihood-ratio test) form one cluster, paid once at its best member's skill. Live test:
   5 hotkeys (1 honest + 4 copies), 1 share. Known limit, stated on the site: a copy that adds typos is
   not linked.
5. **Paid only above baseline.** Skill is accuracy above the validator's own OCR baseline (EMA; 0 = no
   better than baseline, 1 = every field right within 8 s). Floor miners score 0.

## Who buys
- **Primary: miners and validators on Bittensor** deciding whether the scoreboard is worth competing on.
  Pain: on most subnets you take the validator's scores on trust.
- **Also reading: hackathon judges** (six subnet operators) checking it is real.
- **Second reader: the business that sends documents** (first targets: accounting-service firms and
  freight forwarders in Vietnam re-keying cross-border invoices and receipts). They live with the
  accuracy without seeing the subnet.

## Main action
"Run a miner" (guide, about 30 minutes; `ledgerline miner-check` scores locally before registering).
Secondary: "Recompute a round" (/verify). Tertiary: "Try an invoice" (/try).

## Real evidence (use as-is, never invent more; numbers read 2026-12-17)
- Rounds 15-341 published (327 rounds, no gap). Rounds recomputed by the validator's self-check: 313
  (29-341), all MATCH, **0 MISMATCH**. Rounds 15-28 ran before the checker existed (say so if shown).
- 8 documents per round (2,600+ documents scored by round 341).
- Leaderboard, round 341 (weights set at round 339), uid / cluster / skill / valid docs / median latency:
  - 12 `vlm-b` (independent honest VLM), cluster 4, 0.9742, 8/8, 2.9 s
  - 11 `vlm` (honest VLM) with copies 8, 9 (exact), 10 (perturbed), 13 (`noisy`): one cluster of 5,
    skill 0.9282 (noisy 0.9146), 8/8, 4.8 s, each member weight 33291 of 65535
  - 14 **first outside miner** (not ours; joined round 277, 2026-12-15; runs qwen4 35b a3b per its
    operator): cluster 3, 0.8686, 8/8, 4.4 s
  - floor miners 3 baseline, 4 random, 5 prior, 6 oversize: skill 0.0
- Copier evidence: linking `noisy` moved 9.7 points of miner emission from the operator to `vlm-b`
  (round 132: operator 80.6% / vlm-b 19.4%; round 135: 70.9% / 29.1%).
- Recompute output example (round 135, formula v4-syn-llr): `ok chain_drand: drand round 34761108:
  signature and randomness = the chain's pulse`; `skip chain_log_hash: the latest commitment is round 140`.
- Owner/validator hotkey uid 0 `5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV`.
- Gateway health: `{"ok":true,"trusted_miners":2,"published_round":341,"budget_left_today":200}`.
- Links: site https://ledgerlinesubnet.com (/leaderboard, /rounds, /rounds/135, /verify, /try);
  repo https://github.com/duongnq2798/ledgerline; miner guide
  https://github.com/duongnq2798/ledgerline/blob/main/docs/mining.md; demo video (4:53)
  https://youtu.be/Be1WdSiw2XY; round files https://ledgerline-subnet.vercel.app/data/rounds/index.json.
- Discord: channel #t・ledgerline・697 in the Bittensor server (for miners and validators).

## Honesty rules (hard)
- No invented customers, logos, testimonials, user counts, revenue, TVL or "trusted by". No fake stats.
- No price, staking, token or investment talk. Never imply Opentensor/OTF endorsement ("built for the
  @opentensor hackathon" is fine; "official" is not).
- Example data inside a UI mock (an invoice image, extracted JSON) is clearly an example.
- State testnet / unaudited where the user commits keys, TAO or data (register, try upload), and on a
  limits line. No scary banner.
- Planned pricing ($0.004/page) is a plan, not a price anyone pays; leave it out or label it as planned.
- No violet or lavender (taste-skill rule).
- Real full-colour icons only for things really used (Bittensor, GitHub, Discord, drand, YouTube).

## Current brand (incumbent, evidence not a constraint)
Audit-ledger look: ink #0E100F, paper #ECE8DF, verified green #7FD6A8; Instrument Serif + Inter +
JetBrains Mono; a rotated MATCH stamp as the signature; line "Every score has a receipt."
Critique on file: `.impeccable/critique/2026-12-12T16-46-50Z__site-app-page-tsx.md` (25/40).
Concepts may keep or replace it; the receipt / MATCH idea is proven equity on X and Discord.

## Trade cues for the free choices (playbook "Fixed and free")
The look must come from this product's own trade, not from earlier projects. Real objects and rituals
of this trade: the invoice and the till receipt (thermal paper, perforated edge, totals line), the
auditor's stamp and tick marks, the round log as a dated record, the recompute verdict (MATCH /
MISMATCH), the hash chain and the drand beacon pulse, the field-by-field diff of an answer against
the truth. The incumbent site already uses a rotated MATCH stamp and the line "Every score has a
receipt"; the X and Discord posts use the receipt card. A metaphor or signature interaction may be
drawn from these (for example a stamp, a tear-off, a diff that resolves), as long as it is not a
hold and not "ledger voice" (both taken in registry.md).

## Clear of earlier projects (registry.md, last rows: Atropyle, Standing)
- Accent families taken: gold ~#86590E, blue #1A4BE0 (about +/-30 degrees of hue each).
- Display faces taken: Fraunces, Host Grotesk.
- Hero ids taken: collage; "the thread drawn from real data".
- Moments taken: iris-opens, letters-assemble, page transitions with a shared element.
- Metaphors taken: a thread; the ledger voice. Signature interaction taken: hold (both projects).

## Kind for taste-skill
- page type `software`, site-kind developer tool / protocol infrastructure, kind landing
- radius `sharp`
- Language: en
