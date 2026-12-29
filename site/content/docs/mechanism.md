# Attacks and limits

This is the attack table from [docs/mechanism.md](https://github.com/duongnq2798/ledgerline/blob/main/docs/mechanism.md), the subnet's threat
model. Each row names the defense's code path, the live evidence in a published round log or a
chain read, and the test that plays the attack. Two rows are open, and they say so.

For the chain parameters, the economics and what we would change next, read the full file on
GitHub. The simulator's numbers are in [docs/sim/results.md](https://github.com/duongnq2798/ledgerline/blob/main/docs/sim/results.md).

## Attack table

"Live" points at a field in a published round log or at a chain read. "Test" is the exact
pytest id. The e2e cheater test (`tests/test_cheater_e2e.py`) plays most of these
attacks at once through the real miner apps, the real validator loop and `recompute`.

| # | Attack | Defense (code path) | Live evidence | Test |
|---|---|---|---|---|
| 1 | Exact copy: relay another miner's answers | Identity link: canonical fingerprints equal on >= 90% of >= 20 shared documents, so one cluster and one share (`score/clusters.py::identity_links`, `score/weights.py::winner_pool_weights`) | Round 933 `clusters.links`: identity links between uids 8, 9 (our exact copies), 10 and 11 (`vlm`), equal on 374 of 374 shared documents. Metagraph, 2026-12-29: each cluster member has incentive 0.053, `vlm-b` 0.734 | `tests/test_cheater_e2e.py::test_copies_join_the_source_cluster_and_split_one_share`, `tests/test_mechanism_e2e.py::test_copies_cluster_split_and_recompute`, `tests/score/test_weights.py::test_sybil_copies_gain_nothing`, `tests/sim/test_experiments.py::test_exact_copies_gain_nothing_once_clustered` |
| 2 | Perturbed copy: change whitespace, case, Unicode form (NFD) or row order | The fingerprint is at least as coarse as the scorer's normalization, so a change that keeps the score keeps the fingerprint (`score/fingerprint.py`) | Round 933: uid 10 (our perturbed copy) identity-linked to uid 11, equal on 374 of 374 shared documents | `tests/score/test_fingerprint.py::test_perturbations_do_not_change_the_fingerprint`, `tests/miner/test_adversarial.py::test_perturb_changes_bytes_not_score`, `tests/sim/test_experiments.py::test_v4_perturbing_copies_gain_nothing` |
| 3 | Noisy copy: blank one header field on about 20% of documents, to stay under the 90% identity bar | LLR over the source's rare wrong values. A blank is an abstention, never a wrong value, so blanking does not hide the copy (`score/llr.py`) | Uid 13 (`noisy`, ours) is in `vlm`'s cluster by an `llr` link only from round 133 (LLR 11.87, 11 informative values, 40 shared documents). Round 213: LLR 76.00, 86 informative, 400 documents. Round 933: LLR 223.2, 254 informative, 374 documents | `tests/score/test_llr.py::test_a_copys_own_noise_does_not_hide_it`, `tests/score/test_llr.py::test_an_abstention_after_a_rare_mistake_is_a_miss`, `tests/test_copy_replay.py::test_cli_noisy_links_by_llr_not_identity` |
| 4 | **Typo copy: change one character in every text field. KNOWN FAIL** | None today. The copy repeats none of the source's wrong text values, and each one it does not repeat counts against the LLR link | Replay on live rounds 72 to 121: LLR 0.52 with 46 informative values, not linked ([replay.md](https://github.com/duongnq2798/ledgerline/blob/main/docs/evidence/plan7/replay.md)). In the e2e run the typo copy gets 19.7% as its own cluster (the e2e test) | `tests/test_cheater_e2e.py::test_typo_copy_is_linked_to_its_source` (`xfail(strict=True)`), `tests/test_copy_replay.py::test_cli_typo_does_not_link` |
| 5 | Shared coldkey: many hotkeys on one coldkey | Coldkey link (`score/clusters.py::coldkey_links`) | Round 213: the four floor miners (uids 3 to 6) share a coldkey and are coldkey-linked | `tests/score/test_clusters.py::test_coldkey_links_and_exemption`, `tests/test_cheater_e2e.py::test_a_shared_coldkey_is_one_cluster` |
| 6 | Floor, random or prior spam | Skill is measured above the validator's OCR baseline, and 0.02 or less is 0. A wrong critical field scores -3 (`score/aggregate.py::stratum_skill`, `score/fields.py`) | Round 213: uids 3 (baseline), 4 (random) and 5 (prior) have skill 0.0 and weight 0. The baseline's mean document score that round is 0.355 | `tests/score/test_aggregate.py::test_below_baseline_is_zero`, `tests/score/test_aggregate.py::test_skill_floor`, `tests/score/test_document.py::test_critical_field_weighs_more`, `tests/test_cheater_e2e.py::test_floor_prior_random_and_oversize_get_zero` |
| 7 | Partition Sybil: split one model's work across k hotkeys | Skill cubed plus a 40% winner pool: pay grows faster than skill, so splitting loses | Simulator, `v4-syn-llr`: 1 hotkey 0.421, 2 hotkeys 0.045, 8 hotkeys 0.011 ([sim/results.md](https://github.com/duongnq2798/ledgerline/blob/main/docs/sim/results.md)) | `tests/sim/test_experiments.py::test_partition_pays_less_than_running_one_miner` |
| 8 | Oversize or hostile response | Signature first, then caps before parsing: 262,144-byte body, depth 8, row and string limits, no NaN, valid UTF-8 (`protocol/caps.py`, `validator/judge.py`) | Uid 6 (`oversize`) scores 0 on every document; round 213 reasons `body_too_large`, `cap:too_deep`, `cap:too_many_rows` | `tests/protocol/test_caps.py::test_worst_case_is_fast`, `tests/miner/test_adversarial.py::test_oversize_modes_are_all_rejected_by_caps`, `tests/test_network_e2e.py::test_network_round_trip` |
| 9 | Re-registration or hotkey churn | Score state and the 50-round window are keyed by hotkey. A deregistered hotkey is forgotten (`score/aggregate.py::forget`, `validator/loop.py`). **Partial:** a new hotkey has no history, so a copier that takes a new hotkey every 2 rounds (16 shared documents, under the 20 the identity link needs) is never linked. Each new hotkey costs a registration burn (min_burn 0.0005 tTAO in the read) | None (no churner runs live) | `tests/validator/test_loop.py::test_deregistered_miner_is_forgotten`, `tests/test_mechanism_e2e.py::test_copies_cluster_split_and_recompute` (asserts that nobody is linked after 16 shared documents) |
| 10 | Relay the validator's signed request to another miner | `btauth/1` binds the request to the receiver's hotkey, a nonce, the path and the body. A wrong receiver is refused (`protocol/auth.py`). The answer must be signed by the queried hotkey (`protocol/signing.py`). A miner that re-signs as itself and asks a willing miner is a copy: rows 1 to 4 | None | `tests/protocol/test_auth_local.py::test_header_precheck_without_sdk`, `tests/protocol/test_auth.py::test_replay_wrong_receiver_stale_rejected` (chain), `tests/miner/test_server.py::test_signed_sender_must_match_the_claimed_one`, `tests/validator/test_judge.py::test_bad_signature_scores_zero_before_parsing` |
| 11 | Replay an old answer | Fresh documents every round, and the answer must echo this request's id under the miner's signature | None | `tests/validator/test_judge.py::test_wrong_request_id` |
| 12 | Seed grinding or skipped rounds (validator side) | `s_i` is fixed by the hash chain committed before round 1. The drand pulse is the chain's. The round index is fixed by the drand round. Skipped rounds are logged in `missed` and never replayed. `recompute` checks `hash_chain`, `seed`, `missed`, and with `--chain` also `chain_anchor`, `chain_link` and `chain_drand` | Round 213 `missed` is `[]`. Round 133 recomputed with `--chain` to MATCH in a clean environment ([replay.md](https://github.com/duongnq2798/ledgerline/blob/main/docs/evidence/plan7/replay.md)) | `tests/validator/test_randomness.py::test_seed_depends_on_both_inputs`, `tests/test_mechanism_e2e.py::test_a_ground_drand_signature_fails_only_against_the_chain`, `tests/test_mechanism_e2e.py::test_a_self_consistent_forged_directory_fails_only_against_the_chain`, `tests/validator/test_loop.py::test_missed_rounds_are_recorded_not_replayed` |
| 13 | Weight copying by another validator | Commit-reveal is on with period 2. Our logs hold the weight vector, so they are published only after 2 tempos and do not reveal weights early (`validator/logs.py::publish_due`). **Caveat:** `vlm-b` has held the winner pool since round 653 (see Known limits), and its weight stayed between 0.717 and 0.744 in rounds 884 to 933, so stale weights are almost as good as fresh ones | Chain read: `commit_reveal_weights_enabled` True, `commit_reveal_period` 2. Round 213 `hyper` has the same | `tests/validator/test_logs.py::test_publish_respects_two_tempos`, `tests/validator/test_loop.py::test_publishes_after_two_tempos` |
| 14 | Latency games: claim to be fast, or stall | Latency is measured on the validator's clock; a miner reports nothing. A timeout scores 0. The factor is the median over the last 20 rounds: 8 s or less is free, 20 s or more multiplies skill by 0.95 (`score/aggregate.py::latency_multiplier`). **Caveat:** latency is a logged input that `recompute` cannot check | None | `tests/score/test_aggregate.py::test_latency_multiplier`, `tests/validator/test_judge.py::test_timeout_records_full_latency`, `tests/validator/test_judge.py::test_latency_is_clamped_finite` |
| 15 | **Validator seed leak or favoritism. UNMITIGATED** | None while there is one validator. It knows every future `s_i`. The generator is public, so a leaked seed gives a favored miner the exact truth. "No answer" and latency are logged inputs, so the validator could also drop a miner's answer unseen | None can exist: a log cannot show the absence of a leak | None |

## Known limits

We list these because a judge will find them anyway.

- **Typo copy (row 4).** One typo per text field evades both identity and LLR. In the e2e run,
  an operator with `vlm` plus 3 linked copies gets 75.5% of the weight, the same as `vlm` alone.
  Adding the typo copy lifts the operator to 83.6%. The planned fix is a CER-tolerant
  near-identity rule, shipped as a new formula id with a simulated false-link rate.
- **Saturation.** In rounds 164 to 213, before the hard tier, `vlm` (uid 11) got every field and
  every row right on 318 of 400 documents (79.5%), and `vlm-b` on 257 of 400 (64.2%). Little
  ranking signal was left, and a near-perfect source makes few rare wrong values for the LLR link
  to use ([sim/results.md](https://github.com/duongnq2798/ledgerline/blob/main/docs/sim/results.md), "Limit: copies of a near-perfect miner"). A harder
  document tier is live since round 535 ([changelog](/docs/changelog)).
  In rounds 884 to 933, read on 2026-12-29, `vlm` is perfect on 255 of 400 documents and `vlm-b`
  on 227. The means are 0.863 and 0.906, and the hard documents make the difference: there `vlm-b`
  leads by 0.168 (103 documents, SE 0.042). On the other 297, `vlm` leads by 0.001 (SE 0.009).
  Part of `vlm`'s lower mean is its 26 answers that were not valid, 25 of them on hard documents;
  `vlm-b` has 2. On the 373 documents that both answered validly, `vlm` leads by 0.002 (SE 0.010).
  So between these two miners the hard tier mostly separates who returns a valid answer on a hard
  page.
- **Incumbency lock.** To take the 40% pool, a challenger needs strictly higher skill and a
  mean lead on the same documents above `max(0.01, 2 * SE)`. In rounds 164 to 213, against `vlm`'s
  0.982 mean, a perfect challenger would have led by 0.018 (SE 0.0031, so the bar was 0.01), and
  one that averaged below 0.992 could not take the pool. In rounds 884 to 933, against `vlm-b`'s
  0.906 mean, a perfect challenger would lead by 0.094 (SE 0.0095, so the bar is 0.019). In round
  213 the logged incumbent was uid 8, an exact copy: within a cluster the representative is the
  member with the highest skill, ties by hotkey (`payout.py::representative`), and uids 8 to 10
  had skill 6e-9 above uid 11. The pool goes to the whole cluster. It has changed hands since: in
  round 653, under `v5-hard-docs`, `vlm-b` (uid 12) took it from `vlm`'s cluster with a mean lead
  of 0.0266 over 400 shared documents (bar 0.0258). It is still the incumbent in round 933.
- **Honest convergence.** The identity link counts correct answers too. In the simulator, two
  independent miners with per-field error 0.005 or less are identity-linked in every window
  ([sim/results.md](https://github.com/duongnq2798/ledgerline/blob/main/docs/sim/results.md)). Live, in rounds 884 to
  933, `vlm` and `vlm-b` give identical answers on 196 of the 373 documents that both answered
  validly (53%), under the 90% bar. An outside miner running the same model as `vlm` could
  be linked to it.
- **One validator.** Yuma consensus has one input, so clipping never acts (mechanism.md §5.4). The
  owner runs the validator and 10 of the 11 queried miners; the other, uid 14, is an outside miner
  on its own server (since round 277).
- **Public generator, no photo anchors.** Every scored document is synthetic (rounds 884 to 933:
  all 400 documents have stratum `syn`). A miner tuned to the generator is not checked on real
  photos.
  The anchor code exists (`ledgerline/anchors/`); the photos and the `v2-syn-photo` mechanism
  entry do not. A one-off check on 100 real receipts (2026-12-22, outside the live score) gives
  `vlm` 0.869 and `vlm-b` 0.920, against 0.975 and 0.970 on generated receipts
  ([evidence](https://github.com/duongnq2798/ledgerline/blob/main/docs/evidence/cord/README.md)).
- **Organic traffic is distinguishable.** The gateway signs with its own unregistered hotkey,
  and customer documents go only to our two trusted miners. Organic answers are not scored.
- **Every miner gets the same documents.** See the next section.

## Why every miner gets the same documents

The organizer checklist asks for a task instance per miner. We chose shared documents. Shared
documents are what the copy defenses compare:

- The identity link compares two hotkeys' answers on the same document.
- The LLR link needs a shared wrong value on the same document and field, and it rates how rare
  that value is among the other operators' answers on that document.
- The challenger rule pairs two hotkeys' scores on the same documents. Pairing removes the
  difference in document difficulty, so a smaller lead can be told from noise: in rounds 884
  to 933 the standard error of `vlm-b`'s lead over `vlm` is 0.013 paired and 0.018 unpaired.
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

