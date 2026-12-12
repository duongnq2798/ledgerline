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
  on about 15% of documents one present header field is set to null. The live miner keys this
  on its own request ids, which the logs cannot hold for a copier that did not run, so the
  replay keys it on `sha256("copy-replay/<seed>/<doc_id>")`.
- `typo`: one character changed in every non-empty text field (header and line items).

Limits of the replay: the logs hold no ground truth, so a field the strategy changes is marked
"not fully correct" (the window only uses fully correct or not); a blanked field is an
abstention and is never counted as a wrong value. Document scores are copied from `vlm`;
clustering does not read them.

## Inputs

- Downloaded 2026-12-12T10:17:41Z (UTC) from `https://ledgerline-subnet.vercel.app/data`:
  `rounds/index.json` (106 rounds indexed, 15..120; file sha256
  `e2d605814dd74ffec7976be1b732074c70284df6f0ba08c1820ab2ff7f7c48fc`) and the newest 50 logs,
  rounds 71..120. Each log is checked against its index sha256 before use (round 120:
  `0d6b90bcc0ce869baf15e6874cd531a4e376d632b332bacd799d151ec8c42e23`).
- Round 120's `window_rounds` is 71..120, all loaded: 50 rounds, 400 documents.
- Runs at 2026-12-12T10:19:54Z (UTC), Windows, `uv run --offline`, `PYTHONUTF8=1`.

## Commands and outputs

Download and the `noisy` run (seed 0):

```
uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy noisy --rounds 50 --save <scratch>/dl/rounds
```

The same three runs from the saved copy (`<scratch>/dl/rounds` is the directory above):

```
uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy noisy --dir <scratch>/dl/rounds
```

```
window: rounds 71..120 (50 rounds, 400 documents), formula v4-syn-llr
logged clusters reproduced without the synthetic copier: yes
synthetic copier of uid 11 (5Fc21cpq…): strategy noisy, rate 0.15, seed 0
  identity: 342/400 shared documents canonically identical (0.855; links at >= 0.9 over >= 20) -> not linked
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
uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy typo --dir <scratch>/dl/rounds
```

```
window: rounds 71..120 (50 rounds, 400 documents), formula v4-syn-llr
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
uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy exact --dir <scratch>/dl/rounds
```

```
window: rounds 71..120 (50 rounds, 400 documents), formula v4-syn-llr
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
uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy noisy --seed N --dir <scratch>/dl/rounds
```

| seed | identical / shared | LLR | informative | identity link | llr link |
|---|---|---|---|---|---|
| 0 | 342/400 (0.855) | 78.36 | 95 | no | yes |
| 1 | 343/400 (0.858) | 78.36 | 95 | no | yes |
| 2 | 337/400 (0.843) | 76.53 | 93 | no | yes |
| 3 | 334/400 (0.835) | 78.36 | 95 | no | yes |
| 4 | 342/400 (0.855) | 77.96 | 94 | no | yes |

`noisy`, seed 0, over the newest N rounds only (`--rounds N`; the window of round 120 cut to the
rounds loaded, which is what a new miner's first N rounds look like to the validator):

```
uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy noisy --rounds N --dir <scratch>/dl/rounds
```

| N | rounds | identical / shared | LLR | informative | llr link |
|---|---|---|---|---|---|
| 3 | 118..120 | 20/24 (0.833) | 4.48 | 6 | no |
| 5 | 116..120 | 33/40 (0.825) | 9.46 | 12 | yes |
| 8 | 113..120 | 54/64 (0.844) | 13.13 | 16 | yes |
| 10 | 111..120 | 65/80 (0.812) | 15.88 | 19 | yes |
| 20 | 101..120 | 133/160 (0.831) | 32.97 | 41 | yes |

The 20-round row (rounds 101..120) agrees with the review's prototype on rounds 100..119
(LLR 33.0, 41 informative).

## Reading

- `exact` links by identity (400/400 identical), as before Plan 7.
- `noisy` is not identity-linked (0.835 to 0.858 identical over 400 shared documents, under
  0.9) and is linked by the statistical link (LLR 76.5 to 78.4 against tau 6.908, 93 to 95
  informative values against a minimum of 10).
- `typo` is not linked: it shares 46 rare wrong values with `vlm` on its non-text fields, but
  every wrong text value of `vlm` it no longer repeats counts against the link, and the pair's
  LLR (0.52) stays under tau. A copier that rewrites every text field is not caught by either
  link on this data. This is a stated limit of copy detection, not something this replay fixes.
- The noisy margin under the identity threshold is binomial: at a 15% blank rate over 400
  documents the expected identical share is 0.85 with a standard deviation of about 0.018
  (arithmetic: sqrt(400 x 0.15 x 0.85) = 7.1 documents), so a 50-round window reaching 0.9
  (at most 40 blanked documents instead of 60) is unlikely but not impossible (about 2.8
  standard deviations). If it did, `noisy` would be identity-linked instead, and stay in `vlm`'s cluster.
