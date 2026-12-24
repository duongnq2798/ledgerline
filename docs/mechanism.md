# Ledgerline mechanism: attacks, defenses, evidence

Ledgerline is a Bittensor subnet on testnet, **netuid 697**. Miners turn an invoice or receipt
image into JSON. One validator (uid 0, the owner) scores them. This page is for judges who run
subnets. It takes about 10 minutes.

Sources for every number below:

- Code at this commit. The weight rule below is `v4-syn-llr`'s (`ledgerline/score/mechanism.py`,
  `MECHANISMS`), live since round 46 ([mechanism-deploy.md](mechanism-deploy.md)). Since round 535
  the live formula id is `v5-hard-docs`, which keeps that rule and adds the `hard` tier.
- Published round logs, `https://ledgerline-subnet.vercel.app/data/rounds/`. At the read on
  2026-12-14, rounds 15 to 213 were published. Rounds 133 and 213 are quoted below.
- Chain reads of netuid 697 on 2026-12-14 at 08:33 UTC:
  [hyperparameters-697.txt](evidence/chain/hyperparameters-697.txt) and
  [metagraph-697.txt](evidence/chain/metagraph-697.txt).
- Tests in `tests/`. Each test named here exists and passes (`make test`). Tests marked
  `chain` need bittensor, so they run in CI on Ubuntu and are skipped on Windows.

## 1. The pipeline in one paragraph

Each round, the validator derives a seed `SHAKE256(domain || s_i || drand randomness)`
(`ledgerline/validator/randomness.py`). `s_i` comes from a hash chain whose anchor the validator
committed on chain before round 1. The drand pulse for the round is read from the chain. From
the seed, the generator renders 8 documents, and the ground truth is the generator's own data
(`ledgerline/gen/round.py`). Every registered hotkey except uid 0, the validator and excluded
hotkeys gets the same 8 documents (`ledgerline/validator/query.py`, `is_miner`). Requests are
signed with `btauth/1` and bound to the receiving hotkey. Each answer must carry the miner's
signature over the request id and the body (`ledgerline/protocol/signing.py`). The judge checks
the signature, then the size caps, then the schema, then scores (`ledgerline/validator/judge.py`).
A document scores `0.65 * header + 0.35 * row F1`. A header field scores from -3 to +1, and a
wrong critical field (invoice number, issue date, tax total, total, seller tax id) scores -3 with
weight 2 (`ledgerline/score/fields.py`, `ledgerline/score/document.py`). Skill is the hotkey's
EMA (`alpha = max(0.1, 1/n)`) measured above the EMA of a RapidOCR baseline that the validator
runs on the same documents: `(a - ref) / (1 - ref)`, and 0.02 or less becomes 0. A latency
factor between 0.95 and 1 multiplies it (`ledgerline/score/aggregate.py`). Over the last 50
rounds, hotkeys are joined into clusters by three links: same coldkey; identity (canonical
answers equal on at least 90% of at least 20 shared documents); and LLR (at least 10 shared rare
wrong values and a log-likelihood ratio of at least tau = 6.907756, which is ln 1000)
(`ledgerline/score/clusters.py`, `ledgerline/score/llr.py`). A cluster is paid as one miner at
its best member's skill, and its members split that share. 40% of the weight goes to one
"winner" cluster with hysteresis: a challenger with higher skill must beat the incumbent on the
same documents by more than `max(0.01, 2 * SE)`. The other 60% goes to all clusters in
proportion to skill cubed (`ledgerline/score/payout.py`, `ledgerline/score/weights.py`). Only
hotkeys queried this round get weight. Uid 0 and the validator never get weight, so there is no
uid-0 burn (`tests/validator/test_loop.py::test_uid0_and_self_never_weighted`). The round log
holds every input. It is published two tempos after the round, and `ledgerline recompute`
replays it with the same code.

Worked check on round 213 (log values): the cluster {uids 8, 9, 10, 11, 13} has skill 0.98149,
and uid 12 (`vlm-b`) has 0.95844. Skill cubed is 0.94551 and 0.88044. Uid 12 gets
`0.6 * 0.88044 / 1.82595 = 0.28931`. The cluster gets `0.4 + 0.6 * 0.94551 / 1.82595 = 0.71069`,
which is 0.14214 for each of its 5 members. The metagraph read shows the same split as
incentive: uid 12 0.289, uids 8, 9, 10, 11 and 13 0.142 each.

## 2. Attack table

"Live" points at a field in a published round log or at a chain read. "Test" is the exact
pytest id. The e2e cheater test (`tests/test_cheater_e2e.py`, section 7) plays most of these
attacks at once through the real miner apps, the real validator loop and `recompute`.

| # | Attack | Defense (code path) | Live evidence | Test |
|---|---|---|---|---|
| 1 | Exact copy: relay another miner's answers | Identity link: canonical fingerprints equal on >= 90% of >= 20 shared documents, so one cluster and one share (`score/clusters.py::identity_links`, `score/weights.py::winner_pool_weights`) | Round 213 `clusters.links`: identity links between uids 8, 9 (exact copies), 10 and 11 (`vlm`). Metagraph: each cluster member has incentive 0.142, `vlm-b` 0.289 | `tests/test_cheater_e2e.py::test_copies_join_the_source_cluster_and_split_one_share`, `tests/test_mechanism_e2e.py::test_copies_cluster_split_and_recompute`, `tests/score/test_weights.py::test_sybil_copies_gain_nothing`, `tests/sim/test_experiments.py::test_exact_copies_gain_nothing_once_clustered` |
| 2 | Perturbed copy: change whitespace, case, Unicode form (NFD) or row order | The fingerprint is at least as coarse as the scorer's normalization, so a change that keeps the score keeps the fingerprint (`score/fingerprint.py`) | Round 213: uid 10 (perturbed copy) identity-linked to uid 11 | `tests/score/test_fingerprint.py::test_perturbations_do_not_change_the_fingerprint`, `tests/miner/test_adversarial.py::test_perturb_changes_bytes_not_score`, `tests/sim/test_experiments.py::test_v4_perturbing_copies_gain_nothing` |
| 3 | Noisy copy: blank one header field on about 20% of documents, to stay under the 90% identity bar | LLR over the source's rare wrong values. A blank is an abstention, never a wrong value, so blanking does not hide the copy (`score/llr.py`) | Uid 13 (`noisy`) is in `vlm`'s cluster by an `llr` link only from round 133 (LLR 11.87, 11 informative values, 40 shared documents). Round 213: LLR 76.00, 86 informative, 400 documents | `tests/score/test_llr.py::test_a_copys_own_noise_does_not_hide_it`, `tests/score/test_llr.py::test_an_abstention_after_a_rare_mistake_is_a_miss`, `tests/test_copy_replay.py::test_cli_noisy_links_by_llr_not_identity` |
| 4 | **Typo copy: change one character in every text field. KNOWN FAIL** | None today. The copy repeats none of the source's wrong text values, and each one it does not repeat counts against the LLR link | Replay on live rounds 72 to 121: LLR 0.52 with 46 informative values, not linked ([replay.md](evidence/plan7/replay.md)). In the e2e run the typo copy gets 19.4% as its own cluster (section 7) | `tests/test_cheater_e2e.py::test_typo_copy_is_linked_to_its_source` (`xfail(strict=True)`), `tests/test_copy_replay.py::test_cli_typo_does_not_link` |
| 5 | Shared coldkey: many hotkeys on one coldkey | Coldkey link (`score/clusters.py::coldkey_links`) | Round 213: the four floor miners (uids 3 to 6) share a coldkey and are coldkey-linked | `tests/score/test_clusters.py::test_coldkey_links_and_exemption`, `tests/test_cheater_e2e.py::test_a_shared_coldkey_is_one_cluster` |
| 6 | Floor, random or prior spam | Skill is measured above the validator's OCR baseline, and 0.02 or less is 0. A wrong critical field scores -3 (`score/aggregate.py::stratum_skill`, `score/fields.py`) | Round 213: uids 3 (baseline), 4 (random) and 5 (prior) have skill 0.0 and weight 0. The baseline's mean document score that round is 0.355 | `tests/score/test_aggregate.py::test_below_baseline_is_zero`, `tests/score/test_aggregate.py::test_skill_floor`, `tests/score/test_document.py::test_critical_field_weighs_more`, `tests/test_cheater_e2e.py::test_floor_prior_random_and_oversize_get_zero` |
| 7 | Partition Sybil: split one model's work across k hotkeys | Skill cubed plus a 40% winner pool: pay grows faster than skill, so splitting loses | Simulator, `v4-syn-llr`: 1 hotkey 0.421, 2 hotkeys 0.045, 8 hotkeys 0.011 ([sim/results.md](sim/results.md)) | `tests/sim/test_experiments.py::test_partition_pays_less_than_running_one_miner` |
| 8 | Oversize or hostile response | Signature first, then caps before parsing: 262,144-byte body, depth 8, row and string limits, no NaN, valid UTF-8 (`protocol/caps.py`, `validator/judge.py`) | Uid 6 (`oversize`) scores 0 on every document; round 213 reasons `body_too_large`, `cap:too_deep`, `cap:too_many_rows` | `tests/protocol/test_caps.py::test_worst_case_is_fast`, `tests/miner/test_adversarial.py::test_oversize_modes_are_all_rejected_by_caps`, `tests/test_network_e2e.py::test_network_round_trip` |
| 9 | Re-registration or hotkey churn | Score state and the 50-round window are keyed by hotkey. A deregistered hotkey is forgotten (`score/aggregate.py::forget`, `validator/loop.py`). **Partial:** a new hotkey has no history, so a copier that takes a new hotkey every 2 rounds (16 shared documents, under the 20 the identity link needs) is never linked. Each new hotkey costs a registration burn (min_burn 0.0005 tTAO in the read) | None (no churner runs live) | `tests/validator/test_loop.py::test_deregistered_miner_is_forgotten`, `tests/test_mechanism_e2e.py::test_copies_cluster_split_and_recompute` (asserts that nobody is linked after 16 shared documents) |
| 10 | Relay the validator's signed request to another miner | `btauth/1` binds the request to the receiver's hotkey, a nonce, the path and the body. A wrong receiver is refused (`protocol/auth.py`). The answer must be signed by the queried hotkey (`protocol/signing.py`). A miner that re-signs as itself and asks a willing miner is a copy: rows 1 to 4 | None | `tests/protocol/test_auth_local.py::test_header_precheck_without_sdk`, `tests/protocol/test_auth.py::test_replay_wrong_receiver_stale_rejected` (chain), `tests/miner/test_server.py::test_signed_sender_must_match_the_claimed_one`, `tests/validator/test_judge.py::test_bad_signature_scores_zero_before_parsing` |
| 11 | Replay an old answer | Fresh documents every round, and the answer must echo this request's id under the miner's signature | None | `tests/validator/test_judge.py::test_wrong_request_id` |
| 12 | Seed grinding or skipped rounds (validator side) | `s_i` is fixed by the hash chain committed before round 1. The drand pulse is the chain's. The round index is fixed by the drand round. Skipped rounds are logged in `missed` and never replayed. `recompute` checks `hash_chain`, `seed`, `missed`, and with `--chain` also `chain_anchor`, `chain_link` and `chain_drand` | Round 213 `missed` is `[]`. Round 133 recomputed with `--chain` to MATCH in a clean environment ([replay.md](evidence/plan7/replay.md)) | `tests/validator/test_randomness.py::test_seed_depends_on_both_inputs`, `tests/test_mechanism_e2e.py::test_a_ground_drand_signature_fails_only_against_the_chain`, `tests/test_mechanism_e2e.py::test_a_self_consistent_forged_directory_fails_only_against_the_chain`, `tests/validator/test_loop.py::test_missed_rounds_are_recorded_not_replayed` |
| 13 | Weight copying by another validator | Commit-reveal is on with period 2. Our logs hold the weight vector, so they are published only after 2 tempos and do not reveal weights early (`validator/logs.py::publish_due`). **Caveat:** rankings are nearly static (section 3), so stale weights are almost as good as fresh ones | Chain read: `commit_reveal_weights_enabled` True, `commit_reveal_period` 2. Round 213 `hyper` has the same | `tests/validator/test_logs.py::test_publish_respects_two_tempos`, `tests/validator/test_loop.py::test_publishes_after_two_tempos` |
| 14 | Latency games: claim to be fast, or stall | Latency is measured on the validator's clock; a miner reports nothing. A timeout scores 0. The factor is the median over the last 20 rounds: 8 s or less is free, 20 s or more multiplies skill by 0.95 (`score/aggregate.py::latency_multiplier`). **Caveat:** latency is a logged input that `recompute` cannot check | None | `tests/score/test_aggregate.py::test_latency_multiplier`, `tests/validator/test_judge.py::test_timeout_records_full_latency`, `tests/validator/test_judge.py::test_latency_is_clamped_finite` |
| 15 | **Validator seed leak or favoritism. UNMITIGATED** | None while there is one validator. It knows every future `s_i`. The generator is public, so a leaked seed gives a favored miner the exact truth. "No answer" and latency are logged inputs, so the validator could also drop a miner's answer unseen | None can exist: a log cannot show the absence of a leak | None |

## 3. Known limits

We list these because a judge will find them anyway.

- **Typo copy (row 4).** One typo per text field evades both identity and LLR. In the e2e run,
  an operator with `vlm` plus 3 linked copies gets 76.1% of the weight, the same as `vlm` alone.
  Adding the typo copy lifts the operator to 83.8%. The planned fix is a CER-tolerant
  near-identity rule, shipped as a new formula id with a simulated false-link rate.
- **Saturation.** In the 50 published rounds 164 to 213, `vlm` (uid 11) gets every field and
  every row right on 318 of 400 documents (79.5%); `vlm-b` on 257 of 400 (64.2%). `vlm`'s mean
  document score is 0.982 and its skill in round 213 is 0.98149. Little ranking signal is left,
  and a near-perfect source makes few rare wrong values for the LLR link to use
  ([sim/results.md](sim/results.md), "Limit: copies of a near-perfect miner"). The fix, a
  harder document tier, is live as `v5-hard-docs` since round 535 ([changelog](https://ledgerlinesubnet.com/docs/changelog));
  how much signal it restores is still being measured.
- **Incumbency lock.** To take the 40% pool, a challenger needs strictly higher skill and a
  mean lead on the same documents above `max(0.01, 2 * SE)`. Against `vlm`'s 0.982 mean over
  rounds 164 to 213, a perfect challenger would lead by 0.018 (SE 0.0031, so the bar is 0.01).
  A challenger that averages below 0.992 cannot take the pool. In round 213 the logged incumbent
  was uid 8, an exact copy: within a cluster the representative is the member with the highest
  skill, ties by hotkey (`payout.py::representative`), and uids 8 to 10 had skill 6e-9 above uid
  11. The pool goes to the whole cluster. It has changed hands since: in round 653, under
  `v5-hard-docs`, `vlm-b` (uid 12) took it from `vlm`'s cluster with a mean lead of 0.0266 over
  400 shared documents (bar 0.0258), and still held it in round 683.
- **Honest convergence.** The identity link counts correct answers too. In the simulator, two
  independent miners with per-field error 0.005 or less are identity-linked in every window
  ([sim/results.md](sim/results.md)). Live, `vlm` and `vlm-b` give identical answers on 228 of
  400 documents (57%), under the 90% bar. An outside miner running the same model as `vlm` could
  be linked to it.
- **One validator.** Yuma consensus has one input, so clipping never acts (section 5.4). The
  owner runs the validator and 10 of the 11 queried miners; the other, uid 14, is an outside miner
  on its own server (since round 277).
- **Public generator, no photo anchors.** Every scored document is synthetic (round 213: all 8
  documents have stratum `syn`). A miner tuned to the generator is not checked on real photos.
  The anchor code exists (`ledgerline/anchors/`); the photos and the `v2-syn-photo` mechanism
  entry do not. A one-off check on 100 real receipts (2026-12-22, outside the live score) gives
  `vlm` 0.869 and `vlm-b` 0.920, against 0.975 and 0.970 on generated receipts
  ([evidence](evidence/cord/README.md)).
- **Organic traffic is distinguishable.** The gateway signs with its own unregistered hotkey,
  and customer documents go only to our two trusted miners. Organic answers are not scored.
- **Every miner gets the same documents.** See section 4.

## 4. Why every miner gets the same documents

The organizer checklist asks for a task instance per miner. We chose shared documents. Shared
documents are what the copy defenses compare:

- The identity link compares two hotkeys' answers on the same document.
- The LLR link needs a shared wrong value on the same document and field, and it rates how rare
  that value is among the other operators' answers on that document.
- The challenger rule pairs two hotkeys' scores on the same documents. Pairing removes the
  difference in document difficulty, so a 0.01 lead can be told from noise.
- Every miner faces the same mix of schemas and tiers in a round.

What per-miner instances would buy, and cost:

- **A per-miner truth** (different values per hotkey) ends identity, LLR and pairing. A copier
  then has to pay one extraction per hotkey, but nothing can link its hotkeys, and pay grows
  with the number of hotkeys. Running k copies of one model becomes k paid miners. That is the
  opposite of what we want.
- **A per-miner render of the same truth** (layout or augmentation seed per hotkey) keeps the
  truth comparable, so identity on correct values still works. It costs 8 renders per miner per
  round instead of 8 in total. It weakens the LLR link, because an honest model's mistakes
  depend on the image, so the source and a copy see different images. It does not stop a proxy
  copier, which forwards its own image to the source. It does stop a result cache keyed on the
  image: today `vlm`'s cache lets a copy cost nothing (`LEDGERLINE_RESULT_CACHE`,
  `deploy/README.md`), and with per-miner renders each copy would cost one call (measured
  $0.00093 per call for `vlm`'s model, `deploy/README.md`).
- **Middle path (roadmap):** keep 6 shared documents per round for clustering and pairing, and
  render 2 per hotkey for honeypot and cost purposes.

## 5. Chain parameters and economics

### 5.1 What the chain holds

Read on 2026-12-14 at 08:33 UTC ([hyperparameters-697.txt](evidence/chain/hyperparameters-697.txt),
[metagraph-697.txt](evidence/chain/metagraph-697.txt)):

| Parameter | Value |
|---|---|
| `yuma3_enabled` / `yuma_version` | True / 3 |
| `liquid_alpha_enabled` | False (`alpha_low` 0.7, `alpha_high` 0.9) |
| `commit_reveal_weights_enabled` / `commit_reveal_period` | True / 2 |
| `tempo` | 360 blocks |
| `weights_version` | 0 |
| Emission split owner / validator / miner | 0.18 / 0.41 / 0.41 (the default) |
| `kappa` | 32767, about 0.5 |
| `bonds_moving_avg` | 0.9 |
| `bonds_penalty` | 65535, about 1 |
| `immunity_period` | 5000 blocks |
| `min_burn` | 0.0005 tTAO |
| Incentive (metagraph) | uid 12 0.289; uids 8, 9, 10, 11, 13 0.142 each; all others 0 |
| Dividends (metagraph) | uid 0 1.000 |

The metagraph marks uids 8 to 13 with validator permits. Their stake is the alpha they earned
as miners, and `max_validators` is 64. They set no weights, so they are inactive. Uid 0 holds
27,971 of the 39,655 alpha staked on permit holders (70.5%).

### 5.2 Liquid alpha stays off with one validator

Liquid alpha changes the bond EMA rate per validator and miner, between `alpha_low` and
`alpha_high`, by how far the validator's weight is from consensus. It rewards a validator that
weights a rising miner before the others do. With one validator, its weights are the consensus,
so there is no "before the others". Turning it on would change nothing we can measure. We
recommend turning it on when a second validator registers. Yuma 3 is already on.

### 5.3 `weights_version` 0: formula changes are versioned in the logs, not on chain

The chain refuses `set_weights` calls whose version key is below the subnet's
`weights_version`. Our validator reads `weights_version` from the chain into the round journal
and passes that same value as the version key (`ledgerline/validator/loop.py`,
`journal["weights_version"]`). So the check always passes and enforces nothing. Formula changes are versioned in the
logs instead: each log names its `formula` and its `mechanism` constants, a switch is logged as
`formula_change`, and `recompute` replays each round with that round's formula.

Roadmap (not done): give each formula id an integer (`v1-syn` 1, `v3-syn-hard` 3, `v4-syn-llr`
4), pass it as the version key, and raise the subnet's `weights_version` with each formula
switch. A validator still running an old formula would then be refused by the chain. With one
validator there is no such validator yet, so this matters from the second one on.

### 5.4 Yuma clipping and a colluding validator

Today Yuma has one input: uid 0's weights are the consensus, and miner incentive equals our
weight vector (the round 213 check in section 1). Clipping starts to matter with a second
validator. For each miner, Yuma finds the largest weight w such that validators holding at
least `kappa` (0.5) of the stake each give that miner at least w. That is the consensus weight.
Every validator's weight on that miner is then cut down to the consensus weight. Yuma 3 changes
how bonds accrue; this clip is the same as in earlier versions.

Example. An honest validator H holds 60% of the stake. A colluding validator C holds 40% and
owns miner X, which does no useful work.

| | A (best honest) | B (honest) | X (C's miner) |
|---|---|---|---|
| H's weights (60% stake) | 0.71 | 0.29 | 0 |
| C's weights (40% stake) | 0 | 0 | 1.00 |
| Consensus weight (kappa 0.5) | 0.71 | 0.29 | 0 |
| C's weights after clipping | 0 | 0 | 0 |
| Incentive with clipping | 0.71 | 0.29 | 0 |
| Incentive without clipping | 0.426 | 0.174 | 0.400 |

Only 40% of the stake puts weight on X, which is less than kappa, so X's consensus weight is 0.
C's 1.00 on X is cut to 0, and X gets no incentive. Without clipping, X would take 40% of the
miner emission. C's clipped row is all zeros. With `bonds_penalty` 1, bonds are built from
clipped weights, so this row builds C no bonds and earns it no dividends. A partial version, where C copies H on half its weight
and puts 0.5 on X, gives the same result for X: 0.

The limit: clipping protects against a minority. If C held 60%, C would set the consensus, X
would keep its weight, and H's weights on A and B would be clipped to 0. Clipping limits a
colluder below kappa of the stake. It does not limit one above it.

### 5.5 The emission split stays at the default 18 / 41 / 41

- The miner share pays for the work. 41% is the network default, so an outside miner can
  compare us with other subnets on the same terms.
- The validator share pays dividends. A second, independent validator is the fix for our worst
  limit, so we do not want to make validating less attractive.
- The owner share funds hosting and the API spend of the demo miners.
- Today the owner runs the validator and 10 of the 11 queried miners, and the outside one (uid 14)
  had skill 0 on 2026-12-24 because its server returns errors, so the split changes little about
  who is paid. It starts to matter with more outside participants, and we have not seen a reason
  to move away from the default.

### 5.6 The trust root today

The single owner validator is the trust root. `ledgerline recompute` (and `ledgerline verify`,
which downloads a round first) proves these things about a published round:

- The seed was fixed before the round: `hash_chain`, `seed`, and with `--chain`, `chain_anchor`,
  `chain_link` and `chain_drand` against the chain's drand pulse.
- The documents and ground truth follow from the seed (`ground_truth`).
- Every logged answer rescores to its logged score (`rescore`), and on Linux/macOS each answer's
  sr25519 signature verifies (`signatures`), so the validator cannot invent a miner's answer.
- The baseline, skills, clusters, payout, state hashes and u16 vector follow from the logged
  inputs (`baseline`, `skills`, `clusters`, `payout`, `post_state`, `u16`).
- With `--chain` and no `--round`, the weight row on chain equals a published round's u16.
- A validator that edits a log and its hash together is caught
  (`tests/test_mechanism_e2e.py::test_recompute_catches_a_consistent_lie`).

It does not prove:

- That the validator did not leak a seed or the documents to a miner (row 15).
- That a logged "no answer" or a logged latency is true. These are inputs.
- That the logged images are the rendered ones: `images` is skipped (it needs the logged
  Chromium build).
- `chain_log_hash` for older rounds: the chain keeps only the latest commitment, so it is
  skipped for every round but the latest.

A second validator with its own seeds would remove the single trust root. It is on the roadmap,
not live.

## 6. What we would change next

In order of effect on the mechanism:

1. A harder document tier as a new formula id, to restore ranking signal and LLR evidence.
   Live as `v5-hard-docs` (`ledgerline/gen/hard.py`, the `hard` tier) since round 535.
2. A service charge field on receipts (`receipt.v2`), so that a charge is never read as tax and
   two honest miners do not share that mistake. Built as `v6-service-charge`, not live;
   the switch is [planned for 2026-12-28](https://github.com/duongnq2798/ledgerline/issues/39)
   ([design](superpowers/specs/2026-12-22-receipt-v2-design.md)).
3. A CER-tolerant near-identity rule as a new formula id, to link the typo copy (row 4). Then
   flip the xfail test.
4. A second validator on its own host with its own anchor, then liquid alpha on.
5. `weights_version` tied to the formula id (5.3).
6. Photo anchors live, with their own stratum (`v2-syn-photo`).

## 7. Run it yourself

```sh
git clone https://github.com/duongnq2798/ledgerline && cd ledgerline
make install      # uv sync --locked --all-extras, font check, Playwright Chromium
make test         # uv run pytest (what CI runs)
make lint         # uv run ruff check .
make e2e          # the cheater end to end, prints the share table below
make verify       # download the newest published round and recompute it
make verify ROUND=135 VERIFY_FLAGS=--chain   # one round, also against testnet netuid 697
```

On a machine without `make` (Windows), run the commands in the [Makefile](../Makefile) by hand.
`--chain` and signature checks need bittensor, which has no Windows wheels.

`make e2e` runs `tests/test_cheater_e2e.py`: 11 miners play 6 rounds of 8 documents through the
real miner apps, the real validator loop with `v4-syn-llr`, and a fake chain. The test asserts
that the linked copies are in `vlm`'s cluster and split one share, that the floor, prior,
random and oversize miners get 0, that every round recomputes to MATCH, and that the on-chain
row matches the last round. The validator's secret is fixed, so the run is the same every time.
Its output:

```
round 6 of 6, formula v4-syn-llr. v1 share: the same round under v1-syn (no clusters), from `recompute --what-if v1-syn`.

actor     uid  what it does                          cluster links        skill v4 share v1 share
-------------------------------------------------------------------------------------------------
typo        6  copy of vlm, 1 typo per text field    #2      -            0.915    19.4%    13.5%
vlm         2  honest model (source)                 #1      identity,llr 0.986    16.1%    16.9%
copy        3  exact copy of vlm                     #1      identity,llr 0.986    16.1%    16.9%
perturb     4  whitespace/case/NFD copy of vlm       #1      identity,llr 0.986    16.1%    16.9%
noisy       5  copy of vlm, blanks a field on ~20%   #1      llr          0.972    16.1%    16.2%
vlm-b       7  independent honest model              #3      coldkey      0.781     8.1%     8.4%
same-ck     8  second model on vlm-b's coldkey       #3      coldkey      0.860     8.1%    11.2%
floor       9  sends the baseline's answer           #4      -            0.000     0.0%     0.0%
prior      10  constant prior                        #6      -            0.000     0.0%     0.0%
random     11  random values                         #7      -            0.000     0.0%     0.0%
oversize   12  bodies over the caps                  #5      -            0.000     0.0%     0.0%

One operator, in this round's payout arithmetic (other hotkeys removed):
runs                                       v4 share v1 share
vlm alone                                     76.1%    46.3%
vlm + copy + perturb + noisy (linked)         76.1%    77.3%
vlm + those 3 + typo (typo: KNOWN FAIL)       83.8%    80.4%
```

How to read it. The "links" column lists the kinds of link a hotkey has to any other.
`vlm`, `copy` and `perturb` show `llr` because `noisy` links to each of them. Under `v4-syn-llr`,
three linked copies add nothing to their operator (76.1% with or without them). Under `v1-syn`
(no clusters) the same copies would lift it from 46.3% to 77.3%. The typo copy is the known
fail: it is its own cluster and lifts its operator from 76.1% to 83.8%. `test_typo_copy_is_linked_to_its_source`
is marked `xfail(strict=True)`, so the suite turns red the day a fix makes it pass, and the
marker must then be removed.
