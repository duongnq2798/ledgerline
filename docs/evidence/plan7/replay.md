# Plan 7: offline copy replay on published rounds

What this shows: what the production clustering (`ledgerline.score.clusters.find_clusters`,
formula `v4-syn-llr`) does with a synthetic copier of `vlm` (uid 11) that is not on the subnet,
over the published logs of netuid 697. The copier is added to the logged rounds by
`scripts/copy_replay.py`; the window and the clustering inputs are built from the logs the same
way the validator and `ledgerline recompute` build them (`obs_from_record` over the newest
round's `window_rounds`, the newest round's eligible hotkeys, coldkeys, axon IPs and coldkey
exemptions). Before adding the copier, the script reruns the clustering on the unmodified window
and compares it with the clusters logged in the newest round: the line "logged clusters
reproduced without the synthetic copier: yes" below.

Strategies, given `vlm`'s logged answer on each document:
- `exact`: the answer unchanged.
- `noisy`: the live `noisy` miner's rule (`ledgerline.miner.backends.adversarial.noisy_result`):
  on about 20% of documents one present header field is set to null (`NOISY_RATE = 0.20`). The live miner keys this
  on its own request ids, which the logs cannot hold for a copier that did not run, so the
  replay keys it on `sha256("copy-replay/<seed>/<doc_id>")`.
- `typo`: one character changed in every non-empty text field (header and line items).

Limits of the replay: the logs hold no ground truth, so a field the strategy changes is marked
"not fully correct" (the window only uses fully correct or not); a blanked field is an
abstention and is never counted as a wrong value. A blanked field whose truth is null keeps
`vlm`'s logged -1 in the replay (live it would score 1.0); this does not change any link,
because the statistical link never counts an abstention. Document scores are copied from
`vlm`; clustering does not read them.

## Inputs

- Downloaded 2026-12-12T10:46:54Z to 10:47:09Z (UTC) from
  `https://ledgerline-subnet.vercel.app/data`: `rounds/index.json` (107 rounds indexed, 15..121;
  file sha256 `21b7529019356d3ed35cdfc4ccd39862451e5868a068646de013c99a6c546f1b`) and the newest
  50 logs, rounds 72..121. Each log is checked against its index sha256 before use (round 121:
  `ab3ccf9a15c621fbb6f9dc734631617fd8c7d26692b34635c505001ff361fd28`).
- Round 121's `window_rounds` is 72..121, all loaded: 50 rounds, 400 documents.
- Runs at 2026-12-12T10:47:17Z (UTC), Windows, `uv run --offline`, `PYTHONUTF8=1`, noisy rate
  0.20 (the code default since the controller's ruling of 2026-12-12; the first run at 0.15 is
  summarised at the end).

## Commands and outputs

Download and the `noisy` run (seed 0; its output is identical to the `--dir` run below):

```
uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy noisy --rounds 50 --save <scratch>/dl2/rounds
```

The three runs from the saved copy (`<scratch>/dl2/rounds` is the directory above):

```
uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy noisy --dir <scratch>/dl2/rounds
```

```
window: rounds 72..121 (50 rounds, 400 documents), formula v4-syn-llr
logged clusters reproduced without the synthetic copier: yes
synthetic copier of uid 11 (5Fc21cpq…): strategy noisy, rate 0.2, seed 0
  identity: 321/400 shared documents canonically identical (0.802; links at >= 0.9 over >= 20) -> not linked
  llr: 78.36 (tau 6.908), informative 95 (min 10) over 400 documents -> linked
links of the synthetic copier: 4
  llr with uid 11 llr 78.36, informative 95
  llr with uid 8 llr 78.36, informative 95
  llr with uid 9 llr 78.36, informative 95
  llr with uid 10 llr 78.36, informative 95
clusters:
  [uid 3, uid 4, uid 5, uid 6]
  [uid 8, uid 9, uid 10, uid 11, synthetic]
  [uid 12]
```

```
uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy typo --dir <scratch>/dl2/rounds
```

```
window: rounds 72..121 (50 rounds, 400 documents), formula v4-syn-llr
logged clusters reproduced without the synthetic copier: yes
synthetic copier of uid 11 (5Fc21cpq…): strategy typo
  identity: 0/400 shared documents canonically identical (0.000; links at >= 0.9 over >= 20) -> not linked
  llr: 0.52 (tau 6.908), informative 46 (min 10) over 400 documents -> not linked
links of the synthetic copier: 0
clusters:
  [uid 3, uid 4, uid 5, uid 6]
  [uid 8, uid 9, uid 10, uid 11]
  [uid 12]
  [synthetic]
```

```
uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy exact --dir <scratch>/dl2/rounds
```

```
window: rounds 72..121 (50 rounds, 400 documents), formula v4-syn-llr
logged clusters reproduced without the synthetic copier: yes
synthetic copier of uid 11 (5Fc21cpq…): strategy exact
  identity: 400/400 shared documents canonically identical (1.000; links at >= 0.9 over >= 20) -> linked
  llr: not tested (source and copier are already in one hard-link group)
links of the synthetic copier: 4
  identity with uid 11 400/400
  identity with uid 8 400/400
  identity with uid 9 400/400
  identity with uid 10 400/400
clusters:
  [uid 3, uid 4, uid 5, uid 6]
  [uid 8, uid 9, uid 10, uid 11, synthetic]
  [uid 12]
```

uids 8, 9 and 10 are the live `copy-1`, `copy-2` and `perturb` miners, already identity-linked
to `vlm`; the noisy copier's LLR against each of them is the same because rarity counts that
hard-link group once.

## Sensitivity

`noisy` with other seeds (same data; identity and llr lines only):

```
uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy noisy --seed N --dir <scratch>/dl2/rounds
```

| seed | identical / shared | LLR | informative | identity link | llr link |
|---|---|---|---|---|---|
| 0 | 321/400 (0.802) | 78.36 | 95 | no | yes |
| 1 | 325/400 (0.812) | 78.36 | 95 | no | yes |
| 2 | 316/400 (0.790) | 76.53 | 93 | no | yes |
| 3 | 313/400 (0.782) | 78.36 | 95 | no | yes |
| 4 | 329/400 (0.823) | 77.04 | 93 | no | yes |

`noisy`, seed 0, over the newest N rounds only (the window of round 121 cut to the rounds
loaded, which is what a new miner's first N rounds look like to the validator):

```
uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy noisy --rounds N --dir <scratch>/dl2/rounds
```

| N | rounds | identical / shared | LLR | informative | llr link |
|---|---|---|---|---|---|
| 3 | 119..121 | 18/24 (0.750) | 2.75 | 3 | no |
| 5 | 117..121 | 29/40 (0.725) | 9.46 | 12 | yes |
| 8 | 114..121 | 49/64 (0.766) | 10.38 | 13 | yes |
| 10 | 112..121 | 63/80 (0.787) | 15.88 | 19 | yes |
| 20 | 102..121 | 124/160 (0.775) | 32.97 | 41 | yes |

The 20-round row gives the same LLR and informative count as the review's prototype on rounds
100..119 (LLR 33.0, 41 informative).

## Reading

- `exact` links by identity (400/400 identical), as before Plan 7.
- `noisy` is not identity-linked (0.782 to 0.823 identical over 400 shared documents, under
  0.9) and is linked by the statistical link (LLR 76.5 to 78.4 against tau 6.908, 93 to 95
  informative values against a minimum of 10). Blanking lowers the LLR only slightly (76.5 to
  78.4 across seeds): when the blanked field is one of `vlm`'s wrong values, that value is still
  tested and missed (`ledgerline/score/llr.py`); every other field still repeats `vlm`'s rare
  wrong values.
- IP: the replay gives the synthetic copier no axon IP, so its LLR has no IP bonus. The live
  `noisy` miner runs on the same VPS as `vlm` (every miner axon in round 121 is
  `77.216.230.5:<port>`), so its live LLR against `vlm` includes `ip_bonus` = ln 10, about 2.30
  more than the replay shows. IP cannot link on its own: a link still needs at least 10
  informative shared wrong values, and `vlm-b` (uid 12) shares the IP with `vlm` and is not
  linked (it is a singleton in the clusters above).
- `typo` is not linked: it shares 46 rare wrong values with `vlm` on its non-text fields, but
  every wrong text value of `vlm` it no longer repeats counts against the link, and the pair's
  LLR (0.52) stays under tau. A copier that rewrites every text field is not caught by either
  link on this data. This is a stated limit of copy detection, not something this replay fixes.
- The noisy margin under the identity threshold is binomial. At a 20% blank rate over 400
  documents the expected identical share is 0.80 with a standard deviation of 0.020
  (arithmetic: sqrt(400 x 0.20 x 0.80) = 8 documents). Reaching 0.9 needs at most 40 blanked
  documents instead of the expected 80, which is 5.0 standard deviations. At the earlier 0.15
  rate it was 0.85 with a standard deviation of about 0.018, so 2.8 standard deviations
  (at most 40 blanked instead of 60). Windows slide every round, so 0.15 left a real chance that
  some window would identity-link; at 0.20 that is far less likely. If it ever happened,
  `noisy` would be identity-linked instead, and stay in `vlm`'s cluster.
- The 5.0 standard deviations hold only for a full 400-document window. A new `noisy` miner's
  window holds only the rounds since it started, and the identity link needs just 20 shared
  documents at 90% identical, so the first rounds carry a real chance of an identity link (and
  the LLR did not link before 5 rounds in the table above). The chance that n shared documents
  are at least 90% identical when each is identical with probability 0.8 (exact binomial,
  P[X >= ceil(0.9 n)], 8 documents a round, every document shared):

  | rounds of noisy | shared docs n | identical needed | P(identity link) |
  |---|---|---|---|
  | 3 | 24 | 22 | 11.5% |
  | 4 | 32 | 29 | 9.31% |
  | 5 | 40 | 36 | 7.59% |
  | 6 | 48 | 44 | 2.48% |
  | 8 | 64 | 58 | 1.82% |
  | 10 | 80 | 72 | 1.31% |
  | 15 | 120 | 108 | 0.252% |
  | 20 | 160 | 144 | 0.051% |
  | 50 | 400 | 360 | 5.0e-8 |

  Command: `python -c "from math import comb, ceil; [print(r, 8*r, ceil(0.9*8*r-1e-9), sum(comb(8*r, i) * 0.8**i * 0.2**(8*r-i) for i in range(ceil(0.9*8*r-1e-9), 8*r+1))) for r in (3,4,5,6,8,10,15,20,50)]"`.
  So the live check, and any demo capture, should wait for at least 15 to 20 rounds of `noisy`
  (about 8 to 10 hours at 30 minutes a round).

## Live deploy (2026-12-12)

`miner-noisy` went live on netuid 697 on 2026-12-12 (user-approved): VPS at commit f3c2f75,
wallet `ll-noisy` (coldkey `5Ct6R1kvUtZe7j5oPJgYjWpd9E4bmXyHRL5J3dc8L9SXEiax`, hotkey
`5Cg6JVvyt7PgjHfjqZKSJzGaLaFSwDEWmpbvTN73kVKbNmiu`, uid 13), axon `77.216.230.5:8102`
(serve-axon extrinsic 8644284-0007), the 8102 firewall rule added before the axon was published,
`miner-vlm` allowlist + `LEDGERLINE_MAX_CONCURRENCY='12'`.

Round 129 (validator log `round 129 done: 10 miners`) is its first round: 8 of 8 answers,
mean score 0.983 against 0.994 for `vlm`; 2 of its 8 answers differ from `vlm`'s, each by one
blanked header field (`seller`, `buyer`), the other 6 are identical. It is a singleton cluster in
round 129, as expected with 8 shared documents (an identity link needs at least 20, an `llr`
link at least 10 informative values).

Link check (2026-12-12, 16:16 UTC, on the validator's round logs; the per-round script prints the
`noisy` row of each round's logged `clusters`, as the section 16 check does):

| Round | in `vlm`'s cluster | `llr` link to `vlm` (LLR, informative, shared docs) | identity links |
|---|---|---|---|
| 129-132 | no | none | 0 |
| 133 | yes | 11.87, 11, 40 | 0 |
| 134 | yes | 14.62, 14, 48 | 0 |
| 135 | yes | 15.94, 16, 56 | 0 |
| 136 | yes | 17.77, 18, 64 | 0 |
| 137 | yes | 18.18, 19, 72 | 0 |

From round 133 (its 5th round, as the replay predicted) `noisy` has an `llr` link to each of the
4 members of `vlm`'s cluster (`vlm` and its 3 copiers answer identically, so the 4 links carry
the same value) and no identity link. The live LLR includes the shared-IP bonus ln 10 (about
2.30); the link still needs at least 10 informative values. Over rounds 129-131 its raw answers
were identical to `vlm`'s on 19 of 24 shared documents.

Recompute of round 133 from the public site (`https://ledgerline-subnet.vercel.app/data`, rounds
84..133 downloaded after round 133 was published, 2026-12-12 ~16:17 UTC):

- Windows checkout: `ledgerline recompute --public public --round 133 --skip-signatures` -> MATCH
  (`clusters` ok, the `noisy` cluster recomputed).
- A fresh directory on the VPS, `env -i`, no wallet:
  `ledgerline recompute --chain --network test --netuid 697 --public public --round 133` ->
  MATCH; `signatures: verified, 80 responses`, `chain_link`, `chain_anchor`, `chain_drand` ok;
  `chain_log_hash` and `images` skipped (as for every published round; see the README).

Both runs were made by us.

## Earlier run at rate 0.15 (superseded)

On rounds 71..120 (downloaded 2026-12-12T10:17:41Z, run at 10:19:54Z, same commands with the
then-default rate 0.15): noisy seed 0 was 342/400 identical (0.855), LLR 78.36, 95 informative,
llr-linked; seeds 1-4 were 0.835 to 0.858 identical, all llr-linked; typo had LLR 0.52 with 46
informative (not linked); exact was 400/400 (identity-linked); logged clusters were reproduced.
