# Ledgerline Plan 3: Copy clusters, the 40% winner pool and `recompute` (weight mechanism) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the Sybil gap that Plan 2 shows honestly (check_ordering E4: "copies are paid like vlm"). By the end, the live testnet subnet (netuid 697) should:
- cluster hotkeys by hard links (shared coldkey, or canonically identical answers) and by statistical links (rare wrong values they share);
- pay 40% of miner weight to the top cluster, with a challenger rule against rank flapping, and 60% ∝ skill³ across all clusters, members splitting their cluster's weight equally;
- switch formula through a logged, versioned config change (`v1-syn` → `v3-syn-hard` → `v4-syn-llr`);
- let anyone replay a published round log into the same clusters and u16 weights with `ledgerline recompute`, and match the validator's on-chain weights to the round that set them;
- back the constants (τ, δ) with a seeded simulator: operator share vs k, the honest-pair LLR null, rank swaps vs δ.

**Architecture:**
- **Pure scoring layer (`ledgerline/score/`)**, no I/O:
  - `fingerprint.py`: canonical per-document fingerprints and per-field value digests (the "canonically identical" of §6.5).
  - `window.py`: `DocObs`, the per-document observations, derived from a round-log record by one function shared by the validator and `recompute`.
  - `mechanism.py`: the formula registry. Every constant of the scores → weights rule, keyed by formula id and logged per round.
  - `clusters.py` (hard links, components) and `llr.py` (statistical links).
  - `payout.py`: cluster skill, the challenger rule, `run_mechanism`. `weights.py` gains the winner pool.
- **The window is derived, not stored.** The validator rebuilds the last 50 rounds of observations from its own round logs at start (`validator/history.py`) and appends each round after writing its log. `recompute` builds the same window from the published logs. `state.json` gains only the incumbent hotkey.
- **Validator:** `run_round` calls `run_mechanism` where it called `pool_weights`. Round logs become `ll-round/3`: the inputs (registered hotkeys, axons, window rounds, mechanism constants) and outputs (clusters, payout) of the mechanism.
- **`ledgerline recompute`** replays one published round from the published directory alone: hash chain, drand, seed, ground truth, signatures, re-judging, state transition, window, clusters, payout, u16. `--chain` also checks the hash chain against the validator's on-chain commitment (D20) and matches its on-chain weights row to the round that set it. `--what-if FORMULA` previews a formula on live logs before the switch.
- **Simulator (`ledgerline/sim/`)**: seeded worlds of honest and copying miners whose observations are real `DocObs`, so the production clusters/LLR/payout code runs unchanged. It produces τ (`ledgerline/score/calibration.json`) and the §13 tables (`docs/sim/`).

**Tech Stack:**
- Plans 1–2: Python 3.12, uv, pytest + hypothesis, FastAPI/httpx, bittensor 11.3.8 (extra `chain`, Linux/macOS only), FakeChain.
- Nothing new: the simulator uses `random.Random` (stable stream per seed across Python versions), not numpy.

**Spec:** `docs/superpowers/specs/2026-12-09-ledgerline-design.md`. Read §6 (steps 5–7), §7, §9, §10 and §13 before starting.

**Base:** commit `c226639` ("Test the documented re-anchor with miners that answer") on `feat/network`. Every code block below was run on a scratch copy of that commit: after Task 9, after Task 10, after Task 13 and after Task 14 the full suite and `ruff check` pass. Line numbers in diffs refer to `c226639`. `feat/network` has since moved to `07d65bb`, which adds only docs (`docs/checkpoint2.md`, `docs/superpowers/plans/2026-12-09-plan2-rulings.md`), so every diff applies unchanged.

**Series:** Plan 3 of 3.
- **Plan 1** (`feat/core-library`; PR #1 into `main` is open, not merged): core library.
- **Plan 2** (`feat/network`, live since Checkpoint #2 prep): network, validator, testnet.
- **Plan 3** (this plan, Dec 10 – Jan 2): mechanism. Checkpoint #2 is 2026-12-22: Tasks 1–11 (the `v3-syn-hard` increment) should be live by then.

**Increments.** Each ends deployable, with the full suite green:
- Tasks 1–10: hard-link clusters, the 40/60 payout, the formula switch, the leaderboard column, `recompute` with the on-chain commitment check, and Plan 2's residual fixes (Task 10). Task 11 deploys `v3-syn-hard` (GATED).
- Tasks 12–14: statistical links, the simulator, τ and `v4-syn-llr`, the §13 tables. Task 15 deploys `v4-syn-llr` and records the recompute evidence (GATED).

---

## Plan-time decisions

Decisions the spec leaves open or that the live fleet forces. Each is applied in the task named.

| # | Decision | Why |
|---|---|---|
| D1 | **The live fleet violates spec §9** ("demo miners that must not be hard-linked run under separate coldkeys"): `vlm`, `vlm-b`, `baseline`, `random`, `prior` and `oversize` share the owner coldkey `ledgerline`. The coldkey link is implemented as specified. Task 11 (GATE) registers `vlm` and `vlm-b` again under new coldkeys `ll-vlm` / `ll-vlmb` and excludes their old hotkeys. The floor miners stay coldkey-linked, which is harmless at skill 0 and shows the coldkey rule live. Fallback, not recommended: `LEDGERLINE_COLDKEY_LINK_EXEMPT=<owner coldkey ss58>`, logged per round as `coldkey_exempt`. | Without it the coldkey rule merges `vlm` and `vlm-b` (and the floor miners) into one cluster. `vlm-b` would then be paid exactly like `vlm`, the opposite of the demo. |
| D2 | **The 50-round window is derived from round logs, never stored in state.** `History.load` rebuilds it from `data/rounds` at start; `_finish` appends each round after its log is written. `recompute` rebuilds it from `public/rounds`. | One source of truth: the published log *is* the input, so recompute cannot diverge from a hidden state. It survives restarts and the journal for free (a resumed round's journaled record is what gets appended). |
| D3 | **Window = round indices (i − 50, i]**, this round included. The rounds actually used are logged as `window_rounds`. A missing, unreadable, tampered (sha256 ≠ index) or foreign-anchor log is left out and named in the error log, never fatal. | Round indices, not wall time: missed rounds shrink the window instead of stretching it. Logging `window_rounds` makes a skipped log visible to recompute. |
| D4 | **"Shared documents."** Identity link: documents where both responses passed the gate. Paired challenger test: documents where both were judged (a failed response scores 0). | An identity link needs two real answers; a challenger that times out must lose the paired test. |
| D5 | **Canonical fingerprint** = sha256 over header values canonicalized per field type (text: `canon_text` casefold; id: `canon_id`; date/enum: stripped; quantity: ×1000 rounded) and the line-item rows canonicalized and sorted. `confidence` is ignored. Per-field digests use the same values (the rows form one composite field `line_items`). | The live `perturb` miner (whitespace, case, row order) stays canonically identical, as §9 requires; any change the scorer can see changes the fingerprint. |
| D6 | **The statistical link is a likelihood ratio, not the spec's raw sum.** For an ordered pair (source a, copy b), each informative wrong value of a adds `log((φ + (1−φ)p̂)/p̂)` if b repeats it and `log(1−φ)` if not (φ = 0.5). LLR = max over both directions, + log 10 for equal axon IPs. p̂ = (n + 1)/(M + 2) over the **other** hard-link groups (the pair left out, a hard-linked group counted once). Informative: p̂ ≤ 0.5. Link: ≥ 10 shared informative wrong values **and** LLR ≥ τ. | The spec's `Σ −log p̂` has no cost for unshared errors, so its honest null is dominated by error-prone honest pairs and copies of a strong model never clear it. Testing only the source's mistakes keeps a perturbing copy's own noise from hiding it. Leaving the pair out keeps k copies from making their shared mistake look common. |
| D7 | **τ = max(99.9th percentile of the honest-pair null, log 1000)**, the null drawn with the IP bonus in every sample (10 honest miners on one IP, 50 rounds × 8 documents, 200 seeded worlds). Stored in `ledgerline/score/calibration.json`; a test pins it. A different τ is a new formula id, never an edit. | The demo miners all share one IP, so the null must include the bonus. The floor guarantees ≥ 1000:1 evidence even where the null is far below it. |
| D8 | **Formula ids** `v3-syn-hard` (hard links only) and `v4-syn-llr` (+ statistical links), both `skill = skill_syn`. Switched by `LEDGERLINE_FORMULA`; unset keeps the formula in `state.json`. The switch is logged as `formula_change` and every log carries the formula's constants as `mechanism`. All mechanism constants (including the LLR ones) exist from `v3-syn-hard` on, so a logged `mechanism` dict never changes meaning. | §6.3: "a logged, versioned config change, and recompute reads the version from the round log". `v2-syn-photo` stays reserved for photo anchors. |
| D9 | **Challenger rule.** Representative of a cluster = its highest-skill member (ties: smallest hotkey); the incumbent is stored as that hotkey. No, vanished or zero-skill incumbent → the best cluster wins outright. Otherwise the best cluster replaces the incumbent's only if paired mean(score_best − score_incumbent) over shared documents in the window > δ = max(0.01, 2·SE), SE = stdev/√n, n ≥ 2. | §6.6, with the undefined parts fixed so recompute is exact. |
| D10 | **`recompute --chain`** reads `SubtensorModule.Weights[netuid][validator uid]`, finds the newest published round whose submitted u16 vector equals it, and recomputes that round. No match → exit 3 (inconclusive), never a pass. | The chain keeps only the latest revealed vector. Commit-reveal (period 2) reveals a vector 1–2 tempos after it is set and logs are published 2 tempos after their round, so the revealed vector's round is published for only part of each tempo: before that the answer is "retry", never a pass. |
| D11 | **Log format `ll-round/3`** adds `registered`, `miners[].axon`, `formula_change`, `mechanism`, `coldkey_exempt`, `window_rounds`, `mechanism_error`, `clusters`, `payout`. `ll-round/2` logs stay readable: they feed the window, and recompute replays them (forget set taken from `post_state`). | The live logs are `ll-round/2`; the window and recompute must accept them. |
| D12 | **No `STATE_VERSION` bump.** `ScoreState.incumbent` is optional and omitted from `to_dict` when `None`, so a `v1-syn` state hashes exactly as before. | The live `state.json` loads unchanged; `pre_state_hash` of the first Plan 3 round equals the last Plan 2 `state_hash`. |
| D13 | **`recompute` lives in `ledgerline/recompute.py`** (logic, testable without a CLI) with `ledgerline recompute` in `cli.py`. Signatures are verified with bittensor's sr25519 unless `--skip-signatures`. Images are not re-rendered: that needs the logged Chromium build, so the check is reported as skipped. Exit 0 match, 1 mismatch, 2 input error, 3 inconclusive. | §7 steps 1–6; a skipped check is printed, never silently passed. |
| D14 | **The simulator is pure Python and seeded** (`random.Random.random()` only) and emits JSON plus markdown tables (`docs/sim/results.{json,md}`); no charts. Common random numbers across strategies and k. | Reproducible on any OS, no new dependency; tables diff cleanly in review. |
| D15 | **Partition Sybil model** (red-team Evasion 2): certain fields (hardness < 1) are relayed by every copy; each uncertain field is answered by one copy in turn and the others return null. **Perturb** in the simulator replaces each field with a fresh wrong value with probability 0.03 (a semantic perturbation, unlike the live `perturb` miner, which is canonically identical). | The live perturb is already caught by identity (Task 9 e2e); the simulator explores the evasions identity cannot see. |
| D16 | **Two gated deployments**: `v3-syn-hard` (Task 11, before Checkpoint #2) and `v4-syn-llr` (Task 15, final). | Each increment is live and recomputable on its own; the statistical layer can slip without blocking the copy fix. |
| D17 | **Validators get weight 0 and UID 0 no burn** through the existing eligibility rule (uid ≠ 0, not the validator's own hotkey, not in `LEDGERLINE_EXCLUDE_HOTKEYS`) applied after the mechanism. The mechanism sees only judged miners, so the validator is never in a cluster. | Already enforced and tested in Plan 2 (`test_uid0_and_self_never_weighted`). |
| D18 | **Unknown `LEDGERLINE_FORMULA`** is a `ConfigError` (exit 2) in settings and a `ValueError` in `Validator.__init__`, raised before the data dir is read. A broken `calibration.json` fails at import. | A typo must not start a round under some other formula. |
| D19 | **Floating point.** The LLR is a `math.fsum` of `math.log` terms rounded to 9 decimals. Recompute is exact on the validator's platform (Linux, glibc); elsewhere a last-ulp `log` difference can only matter within 1e-9 of τ. | `math.log` is libm. This is the residual of the Plan 1 follow-up on libm determinism; integer cubes and `fsum` elsewhere keep weights exact. |
| D20 | **`recompute --chain` checks step 1 against the chain, not only against the log's own anchor.** The commitment layout fixes what can be checked: field 1 = s_0, field 2 = the schedule (r_start, Δ, n, round j), field 3 = sha256(prev_log_hash_j + state_hash_j). No s_j is ever committed, and `CommitmentOf` keeps only the latest commitment. Hence five checks: `chain_validator` (the commitment was read for the log's validator hotkey, which holds the logged uid now, since the weights row is read by uid); `chain_anchor` (committed s_0 and schedule = the log's anchor); `chain_round` (i ≤ j); `chain_link` (H^i(s_i) = the committed s_0); `chain_log_hash` (field 3 when j = i, from log i, or j = i + 1 with log i+1 published, which binds every byte of log i; skipped otherwise). Without a chain read all five print `skip`, and a skip is never a pass. After a re-anchor, the old directory fails `chain_anchor`; its logs can then be checked only against an archive node (Deferred). | Plan 2 ledger T20 L152: the hash chain was verified against the log's own anchor, so a forged but self-consistent directory passed. s_i stays secret until round i, so only the validator can publish values that hash to the s_0 it committed. |
| D21 | **A vector whose `set_weights` outcome is unknown is not shown as set on later not-due rounds** (Plan 2 parked M6). `state.json` gains an optional `last_weights_unconfirmed`, written only when true, with no `STATE_VERSION` bump (as D12). | The leaderboard shows only vectors that reached the chain (Plan 2 review I2 / m13(d)); a call resumed after a restart may not have. |
| D22 | **A missing or changed bittensor SDK fails the round** (`VerifierUnavailable`) instead of scoring every reply 0. Everything a reply can trigger still scores that reply 0 (Plan 2 Minor 3). | A silent all-zero round looks like "every miner is bad". A failed round shows in the heartbeat, and after `max_failures` the validator exits (`ValidatorStuck`). |

---

## Global Constraints

Copied verbatim from the spec (§6 steps 5–7, §7) and from the brief. Where a decision above refines a spec sentence, the decision wins and is named.

**Spec §6.5 Clusters.**
- **Hard links** union two hotkeys when they:
  - share a coldkey (`MetagraphNeuron.coldkey` [C]); or
  - return canonically identical responses on ≥ 90% of shared documents over the last 50 rounds, with ≥ 20 documents.
- **Statistical links** use `LLR_ij = Σ_f 1[ô_i,f = ô_j,f ≠ gt_f]·(−log p̂_f(ô))` over canonical values in the last 50 rounds. `p̂_f(v)` is the Laplace-smoothed share of all miners that output v for field f on that document. Two hotkeys link when `LLR_ij ≥ τ` and they share ≥ 10 informative errors. τ is set from the simulator's honest-pair null distribution at the 99.9th percentile. [V1] replaces this with a permutation test. *(Refined by D6, D7.)*
- **IP is evidence, not proof.** Exact-IP equality adds `+log 10` to the LLR. Many honest miners share cloud /24 ranges, and our own demo miners share one VPS.
- Clusters are the connected components. A cluster's skill is `max` over its members, and members split the cluster's weight equally.

**Spec §6.6 Payout.**
- **40%** of miner weight goes to the **top cluster**. A challenger replaces the incumbent only when its paired mean difference over shared documents (last 50 rounds) exceeds `δ = max(0.01, 2·SE_paired)`.
- **60%** is shared ∝ `skill³` across all clusters, including the top one.
- Validators get weight 0, and **UID 0 gets no burn**.

**Spec §6.7 Quantization mirror.** `weights.py` reproduces the SDK's normalization and u16 quantization exactly, so recompute matches the chain. Before enabling the 40% pool, check `max_weight_limit` / `min_allowed_weights` on our subnet.

**Spec §6.3.** The switch to the two-stratum formula is a logged, versioned config change, and recompute reads the version from the round log.

**Spec §7 `ledgerline recompute <round>`:** 1. Verify the hash chain against the committed anchor and the drand pulse. 2. Regenerate the synthetic ground truth from `seed_i`. 3. Verify the response signatures. 4. Re-score. 5. Apply the state transition from the logged pre-state. 6. Compare the u16 weights with the chain's revealed weights. It exits non-zero on any mismatch. Miner strings are HTML-escaped on every page.

**Spec §9.** Demo miners that must **not** be hard-linked run under **separate coldkeys**. The copies deliberately do too, so detection is shown to come from behaviour, not the coldkey.

**Carried from Plans 1–2 (unchanged):**
- **Branch:** `feat/mechanism`, cut from `feat/network` at `c226639` (or from `main` once `feat/network` is merged). Every commit message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Python** `>=3.12,<3.13`, `uv` for everything local. `bittensor`, `rapidocr`, `onnxruntime` and `playwright` are imported only inside functions (`tests/test_boundaries.py`). Chain access lives only in `ledgerline/validator/chain.py`.
- **Determinism for recompute:** a scoring or weight outcome must never depend on wall-clock time, dict order or platform-specific float formatting. Sort before iterating; use `math.fsum`; round logged floats that feed comparisons.
- **Logs:** canonical JSON, gzip `mtime=0`, H(log) = sha256 of the canonical bytes. The leaderboard is built only from the latest published log.

**The shared VPS and secrets (from the brief, verbatim):**
- "the VPS is shared — touch only /root/ledgerline, no apt/global installs, ports outside 11000–22999"
- "never print or commit mnemonics, API keys or .env files"
- "nothing is pushed or merged without the user's approval; repo stays private"

**User gates (stop and ask; never assume).** Marked **GATE** in Tasks 11 and 15:
- creating coldkeys or hotkeys, any tTAO transfer, registration or stake (state the amounts);
- `deploy_push.sh` and every `supervisorctl restart` on the VPS;
- any change to a VPS env file (`LEDGERLINE_FORMULA`, `LEDGERLINE_EXCLUDE_HOTKEYS`, miner wallets, `LEDGERLINE_UPSTREAM_HOTKEY`);
- `git push`, opening or merging a PR.

---

## Review Focus

The five failure modes most likely to hurt someone running this mechanism. Each is pinned by a test in the task named.

1. **Honest miners behind one IP get linked.** All demo miners share 77.216.230.5. Expected: IP equality adds log 10 but never links on its own; a link also needs ≥ 10 shared informative wrong values. Task 12: `test_ip_evidence_alone_never_links`; live, Task 7's check_ordering E5 ("honest miners never share a cluster").
2. **The validator restarts, or crashes mid-round, after the switch.** Expected: the rebuilt window equals the in-memory one, and a resumed round logs exactly the clusters it journaled. Task 6: `test_restart_rebuilds_the_same_window_from_logs`, `test_resumed_journal_logs_the_journaled_clusters`.
3. **Upgrading the live validator** (v1-syn `state.json` without `incumbent`, `ll-round/2` logs, Plan 2 journals). Expected: the old logs feed the window, `pre_state_hash` continues the chain, the switch is logged once, and old logs still recompute. Task 6: `test_upgrade_from_v1_state_and_v2_logs`; Task 9: `test_recompute_replays_ll_round_2_log`.
4. **A log in the window is missing, corrupt, tampered or from another anchor, or the whole published directory is forged.** Expected: left out and named, never fatal; recompute flags the window check. A self-consistent forged directory passes every self-check but fails `chain_anchor`, `chain_link` and `chain_log_hash` under `recompute --chain`; without a chain read those checks print `skip`, never `ok`. Task 5: `test_window_skips_unreadable_and_foreign_logs`; Task 9: `test_a_self_consistent_forged_directory_fails_only_against_the_chain`.
5. **Near-tie leaders, or the incumbent deregisters.** Expected: no flip inside δ; a vanished or zero-skill incumbent hands the pool to the best cluster at once. Task 4: `test_near_tie_does_not_flip_incumbent`, `test_vanished_or_zero_incumbent_is_replaced_without_a_test`.

---

## File Structure

```
ledgerline/score/fingerprint.py     canonical values, document fingerprint, per-field digests (D5)
ledgerline/score/window.py          DocObs + obs_from_record(record): the mechanism's inputs from a round log
ledgerline/score/mechanism.py       Mechanism dataclass + MECHANISMS registry (v1-syn, v3-syn-hard, v4-syn-llr)
ledgerline/score/clusters.py        Link, Clustering, coldkey/identity links, components, find_clusters
ledgerline/score/llr.py             statistical links: pair evidence, rarity, IP evidence (D6)
ledgerline/score/payout.py          cluster skill, paired test, choose_top, run_mechanism, MechResult
ledgerline/score/weights.py         + _groups (disjoint clusters), winner_pool_weights
ledgerline/score/aggregate.py       + FORMULAS v3/v4, ScoreState.incumbent
ledgerline/score/calibration.json   tau for v4-syn-llr (written by `ledgerline sim calibrate`)
ledgerline/validator/history.py     History: the 50-round window rebuilt from round logs (D2, D3)
ledgerline/validator/query.py       + axon_ip
ledgerline/validator/logs.py        ll-round/3; leaderboard cluster column; no unconfirmed vector on not-due rounds
ledgerline/validator/loop.py        formula switch, run_mechanism, window, ll-round/3 record, last_set_unconfirmed
ledgerline/validator/state.py       + last_weights_unconfirmed (optional key, D21)
ledgerline/validator/chain.py       + Chain.weights_row, parse_weights_row, Commitment, Chain.commitment, parse_commitment
ledgerline/validator/fakechain.py   + weights_row, commitment; drand randomness = sha256(signature) like quicknet
ledgerline/validator/randomness.py  verify_chain_value bounded by n; parse_schedule
ledgerline/validator/judge.py       VerifierUnavailable propagates; one-line warnings (brief)
ledgerline/protocol/signing.py      + VerifierUnavailable
ledgerline/recompute.py             PublishedLogs, recompute_round, OnChain + chain_* checks, match_chain, Report
ledgerline/sim/__init__.py
ledgerline/sim/model.py             Miner, simulate_round, run_world
ledgerline/sim/experiments.py       null_llr (tau), operator_share, rank_swaps, identity_false_links, markdown
ledgerline/config.py                + LEDGERLINE_FORMULA, LEDGERLINE_COLDKEY_LINK_EXEMPT
ledgerline/cli.py                   + `ledgerline recompute`, `ledgerline sim calibrate|experiments`; public-port errors at WARNING
scripts/check_ordering.py           E4 flips to "copies clustered and split"; new E5
deploy/env/validator.env.example    + LEDGERLINE_FORMULA, LEDGERLINE_COLDKEY_LINK_EXEMPT (documented, empty)
deploy/env/miner.env.example        wallet table: vlm and vlm-b under their own coldkeys (D1)
deploy/README.md                    section 10: a re-anchor move that survives a missing public/rounds; + section 13
docs/sim/results.json, results.md   generated §13 tables
docs/mechanism-deploy.md            evidence from the two live deployments
tests/score/test_{fingerprint,window,clusters,payout,llr}.py, tests/validator/test_history.py,
tests/sim/test_{model,experiments}.py, tests/test_mechanism_e2e.py  (+ appends to existing tests)
```

---
### Task 1: Canonical fingerprints and per-document observations

Spec §6.5 "canonically identical responses", D4, D5. This is the input layer of the mechanism. One function turns a round-log record into per-document observations, and it is the only one: the validator (Task 6) and `recompute` (Task 9) both call it on the same canonical-JSON record.

**Files:**
- Create: `ledgerline/score/fingerprint.py`
- Create: `ledgerline/score/window.py`
- Test: `tests/score/test_fingerprint.py`, `tests/score/test_window.py`

**Interfaces:**
- Consumes:
  - `ledgerline.schemas.get_schema(schema_id)` (`.header` and `.line`, both `list[FieldSpec]`), `get_path(obj, path)`;
  - `ledgerline.score.normalize.canon_text(s, casefold=True)`, `canon_id(s)`;
  - `ledgerline.canon.canonical_json`, `sha256_hex`;
  - the round-log record shape of Plan 2 (`docs[]`: `doc_id`, `schema_id`; `miners[]`: `hotkey`, `results[]` = `Judgement.to_dict()` + evidence `body_b64`).
- Produces:
  - `canonical_value(f: FieldSpec, v: Any) -> Any`, `canonical_rows(schema_id, result) -> list[dict]`, `canonical_result(schema_id, result) -> dict`;
  - `fingerprint(schema_id: str, result: dict) -> str` (16 hex);
  - `field_names(schema_id) -> tuple[str, ...]` (header paths, then `"line_items"`), `field_digests(schema_id, result) -> tuple[str, ...]` (same order);
  - `@dataclass(frozen=True) DocObs(round: int, doc_id: str, fields: tuple[str, ...], scores: dict[str, float], fps: dict[str, str], values: dict[str, tuple[str, ...]], errors: dict[str, tuple[bool, ...]])`. `scores` has every judged miner; `fps`, `values` and `errors` only gate-passing (`valid`) responses;
  - `obs_from_record(record: Mapping) -> list[DocObs]`. Raises `ValueError("malformed round record: ...")` on any shape problem, and `ValueError` for a result naming an unknown `doc_id`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/score/test_fingerprint.py
import copy

import pytest

from ledgerline.gen.round import build_truth, plan_round
from ledgerline.miner.backends.adversarial import perturb_result
from ledgerline.schemas import get_schema
from ledgerline.score.fingerprint import (
    LINE_FIELD,
    canonical_value,
    field_digests,
    field_names,
    fingerprint,
)

PLANS = plan_round(b"\x07" * 32, 9)  # every family x tier at least once


@pytest.mark.parametrize("plan", PLANS, ids=lambda p: f"{p.schema_id}-{p.tier}")
def test_perturbations_do_not_change_the_fingerprint(plan):
    truth = build_truth(plan).truth
    p = perturb_result(plan.schema_id, copy.deepcopy(truth))
    p["line_items"] = list(reversed(p.get("line_items") or []))  # order-invariant scoring
    assert fingerprint(plan.schema_id, p) == fingerprint(plan.schema_id, truth)
    assert field_digests(plan.schema_id, p) == field_digests(plan.schema_id, truth)


def test_a_real_difference_changes_the_fingerprint():
    plan = PLANS[0]
    truth = build_truth(plan).truth
    wrong = copy.deepcopy(truth)
    wrong["total"] = truth["total"] + 1
    assert fingerprint(plan.schema_id, wrong) != fingerprint(plan.schema_id, truth)
    names = field_names(plan.schema_id)
    a, b = field_digests(plan.schema_id, truth), field_digests(plan.schema_id, wrong)
    assert [n for n, x, y in zip(names, a, b) if x != y] == ["total"]


def test_field_names_are_header_paths_then_line_items():
    spec = get_schema("receipt.v1")
    assert field_names("receipt.v1") == tuple(f.path for f in spec.header) + (LINE_FIELD,)
    assert len(field_digests("receipt.v1", {})) == len(field_names("receipt.v1"))


def test_canonical_values():
    spec = {f.path: f for f in get_schema("receipt.v1").header}
    line = {f.path: f for f in get_schema("receipt.v1").line}
    assert canonical_value(spec["seller.name"], "  ") is None
    assert canonical_value(spec["seller.address"], "12  LÊ  LỢI") == canonical_value(
        spec["seller.address"], "12 lê lợi")  # every text field is casefolded
    assert canonical_value(spec["invoice_number"], "#ab-01") == "AB-01"
    assert canonical_value(line["quantity"], 2) == canonical_value(line["quantity"], 2.0004) == 2000
    assert canonical_value(line["quantity"], 2.001) == 2001
    assert canonical_value(line["quantity"], 1e308) == repr(1e308)
    assert canonical_value(spec["total"], 125000) == 125000
```

```python
# tests/score/test_window.py
import base64
import copy

import pytest

from ledgerline.canon import canonical_json
from ledgerline.gen.round import build_truth, doc_id, plan_round
from ledgerline.score.document import score_document
from ledgerline.score.fingerprint import LINE_FIELD, field_names, fingerprint
from ledgerline.score.window import obs_from_record

SEED = b"\x05" * 32


def result_entry(did, sid, truth, result, rid="ab" * 16):
    ds = score_document(sid, truth, result)
    body = canonical_json({"request_id": rid, "schema_id": sid, "result": result,
                           "confidence": {}})
    return {"doc_id": did, "score": ds.doc_acc, "valid": ds.valid, "reason": ds.reason,
            "field_values": dict(ds.field_values), "f1_rows": ds.f1_rows,
            "body_b64": base64.b64encode(body).decode(), "sig": "0x00", "status": 200}


def record(results_by_hotkey, k=2, i=7):
    plans = plan_round(SEED, k)
    docs = [{"doc_id": doc_id(SEED, p.doc_idx), "schema_id": p.schema_id} for p in plans]
    truths = [build_truth(p).truth for p in plans]
    miners = []
    for hk, make in results_by_hotkey.items():
        miners.append({"hotkey": hk, "results": [
            make(d["doc_id"], d["schema_id"], t) for d, t in zip(docs, truths)]})
    return {"round": i, "docs": docs, "miners": miners}, truths


def test_obs_from_a_round_record():
    def good(did, sid, t):
        return result_entry(did, sid, t, copy.deepcopy(t))

    def wrong_total(did, sid, t):
        r = copy.deepcopy(t)
        r["total"] = (t["total"] or 0) + 1
        return result_entry(did, sid, t, r)

    def timeout(did, sid, t):
        return {"doc_id": did, "score": 0.0, "valid": False, "reason": "timeout",
                "field_values": {}, "f1_rows": 0.0, "body_b64": None, "sig": None,
                "status": None}

    rec, truths = record({"a": good, "b": wrong_total, "c": timeout})
    obs = obs_from_record(rec)
    assert [o.doc_id for o in obs] == [d["doc_id"] for d in rec["docs"]]
    o, sid = obs[0], rec["docs"][0]["schema_id"]
    assert o.round == 7 and o.fields == field_names(sid)
    assert set(o.scores) == {"a", "b", "c"} and o.scores["c"] == 0.0
    assert set(o.fps) == {"a", "b"} and "c" not in o.values and "c" not in o.errors
    assert o.fps["a"] == fingerprint(sid, truths[0]) != o.fps["b"]
    assert not any(o.errors["a"])
    assert [n for n, e in zip(o.fields, o.errors["b"]) if e] == ["total"]
    assert o.fields[-1] == LINE_FIELD


@pytest.mark.parametrize("mutate", [
    lambda r: r["miners"][0]["results"][0].update(body_b64="!!notbase64!!"),
    lambda r: r["miners"][0]["results"][0].update(doc_id="nope"),
    lambda r: r.pop("docs"),
])
def test_malformed_record_is_a_value_error(mutate):
    rec, _ = record({"a": lambda did, sid, t: result_entry(did, sid, t, copy.deepcopy(t))})
    mutate(rec)
    with pytest.raises(ValueError):
        obs_from_record(rec)
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/score/test_fingerprint.py tests/score/test_window.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.score.fingerprint'`.

- [ ] **Step 3: Implement the fingerprint**

```python
"""Canonical response fingerprints for copy detection (spec §6.5).

The canonical form is at least as coarse as the scorer's normalization: every text field is
casefolded (the scorer casefolds only names), ids go through canon_id, quantities are compared
on the scorer's 1/1000 grid, blank strings are null, and line items are an unordered multiset.
So a response that a perturbation (whitespace, case, NFD, row order) leaves score-equal also
leaves fingerprint-equal. Confidence is never part of the fingerprint.
"""

from __future__ import annotations

import math
from typing import Any

from ..canon import canonical_json, sha256_hex
from ..schemas import FieldSpec, get_path, get_schema
from .normalize import canon_id, canon_text

LINE_FIELD = "line_items"  # the composite pseudo-field for all rows
DIGEST_HEX = 16  # 64-bit value digests: collisions are negligible at window scale


def canonical_value(f: FieldSpec, v: Any) -> Any:
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if f.type == "text" and isinstance(v, str):
        return canon_text(v, casefold=True)
    if f.type == "id" and isinstance(v, str):
        return canon_id(v)
    if f.type in ("date", "enum") and isinstance(v, str):
        return v.strip()
    if f.type == "quantity" and isinstance(v, (int, float)) and not isinstance(v, bool):
        try:
            return round(v * 1000) if math.isfinite(v) else repr(v)
        except OverflowError:
            return repr(v)
    return v  # amount (int), bool, or a mistyped value (only gate-passing responses get here)


def canonical_rows(schema_id: str, result: dict[str, Any]) -> list[dict[str, Any]]:
    spec = get_schema(schema_id)
    rows = result.get(LINE_FIELD)
    out = [{f.path: canonical_value(f, r.get(f.path)) for f in spec.line}
           for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict)]
    out.sort(key=canonical_json)
    return out


def canonical_result(schema_id: str, result: dict[str, Any]) -> dict[str, Any]:
    spec = get_schema(schema_id)
    return {"header": {f.path: canonical_value(f, get_path(result, f.path)) for f in spec.header},
            "rows": canonical_rows(schema_id, result)}


def digest(obj: Any) -> str:
    return sha256_hex(canonical_json(obj))[:DIGEST_HEX]


def fingerprint(schema_id: str, result: dict[str, Any]) -> str:
    return digest(canonical_result(schema_id, result))


def field_names(schema_id: str) -> tuple[str, ...]:
    return tuple(f.path for f in get_schema(schema_id).header) + (LINE_FIELD,)


def field_digests(schema_id: str, result: dict[str, Any]) -> tuple[str, ...]:
    """One digest per field_names(schema_id) entry, in that order."""
    canon = canonical_result(schema_id, result)
    return tuple(digest(canon["header"][p]) for p in field_names(schema_id)[:-1]) + (
        digest(canon["rows"]),)
```

- [ ] **Step 4: Implement the observations**

```python
"""Per-document observations derived from one round log record (spec §6.5 inputs).

The validator and `ledgerline recompute` both build the 50-round window with this one function
over the same log records, so their clusters agree by construction.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .fingerprint import field_digests, field_names, fingerprint


@dataclass(frozen=True)
class DocObs:
    round: int
    doc_id: str
    fields: tuple[str, ...]
    scores: dict[str, float]  # every judged miner (a failed response scored 0)
    fps: dict[str, str]  # gate-passing responses only
    values: dict[str, tuple[str, ...]]  # per-field value digests, gate-passing only
    errors: dict[str, tuple[bool, ...]]  # per-field "not fully correct", gate-passing only


def _doc_obs(i: int, did: str, sid: str, miners: list[Any]) -> DocObs:
    scores: dict[str, float] = {}
    fps: dict[str, str] = {}
    values: dict[str, tuple[str, ...]] = {}
    errors: dict[str, tuple[bool, ...]] = {}
    names = field_names(sid)
    for m in miners:
        hk = m["hotkey"]
        for r in m["results"]:
            if r["doc_id"] != did:
                continue
            scores[hk] = float(r["score"])
            if r.get("valid") is not True or not r.get("body_b64"):
                continue
            result = json.loads(base64.b64decode(r["body_b64"], validate=True))["result"]
            if not isinstance(result, dict):  # one ValueError contract for malformed logs
                msg = f"round {i}: valid result for {hk} on {did} is not an object"
                raise ValueError(msg)  # noqa: TRY004
            fv = r.get("field_values") or {}
            fps[hk] = fingerprint(sid, result)
            values[hk] = field_digests(sid, result)
            errors[hk] = tuple(float(fv.get(p, 0.0)) < 1.0 for p in names[:-1]) + (
                float(r.get("f1_rows", 0.0)) < 1.0,)
    return DocObs(i, did, names, scores, fps, values, errors)


def obs_from_record(record: Mapping[str, Any]) -> list[DocObs]:
    """One DocObs per logged document, in log order. Raises ValueError on a malformed record."""
    try:
        i = int(record["round"])
        docs = [(d["doc_id"], d["schema_id"]) for d in record["docs"]]
        known = {did for did, _ in docs}
        for m in record["miners"]:
            for r in m["results"]:
                if r["doc_id"] not in known:
                    raise ValueError(f"round {i}: result for unknown doc {r['doc_id']!r}")
        return [_doc_obs(i, did, sid, record["miners"]) for did, sid in docs]
    except (KeyError, TypeError, AttributeError, binascii.Error, json.JSONDecodeError) as e:
        raise ValueError(f"malformed round record: {type(e).__name__}: {e}") from e
```

- [ ] **Step 5: Run the tests**

Run: `uv run pytest tests/score/test_fingerprint.py tests/score/test_window.py -q && uv run ruff check ledgerline tests`
Expected: all pass; `All checks passed!`. If `test_perturbations_do_not_change_the_fingerprint` fails for a seed, the canonical form is finer than the scorer's normalization: make `canonical_value` coarser for that type; never relax the test.

- [ ] **Step 6: Commit**

```bash
git add ledgerline/score/fingerprint.py ledgerline/score/window.py tests/score/test_fingerprint.py tests/score/test_window.py
git commit -m "feat(score): canonical fingerprints and per-document observations from round logs

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 2: Formula registry and hard-link clusters

Spec §6.5 hard links and connected components; D8 (every constant lives in the registry and is logged), D1 (the coldkey exemption is a logged input, empty by default).

**Files:**
- Create: `ledgerline/score/mechanism.py`
- Create: `ledgerline/score/clusters.py`
- Modify: `ledgerline/score/aggregate.py` (`FORMULAS` gains `v3-syn-hard`)
- Test: `tests/score/test_clusters.py`, `tests/score/test_aggregate.py` (append)

**Interfaces:**
- Consumes: `DocObs` (Task 1).
- Produces:
  - `@dataclass(frozen=True) Mechanism(formula, clusters, window=50, identity_share=0.9, identity_min_docs=20, llr_tau=None, llr_min_informative=10, informative_p=0.5, llr_fidelity=0.5, ip_bonus=log 10, winner_share=0.4, delta_floor=0.01, se_mult=2.0, power=3)` with `to_dict()`. The LLR fields are defined now (D8) even though only Task 12 reads them;
  - `MECHANISMS: dict[str, Mechanism]` (`v1-syn`, `v3-syn-hard`), `mechanism(formula) -> Mechanism` (`ValueError("no weight mechanism for formula ...")`);
  - `@dataclass(frozen=True) Link(a, b, kind, docs=0, same=0, llr=0.0, informative=0, same_ip=False)`, `kind` ∈ `coldkey | identity | llr`;
  - `@dataclass(frozen=True) Clustering(clusters: tuple[tuple[str, ...], ...], links: tuple[Link, ...])` with `cluster_of(hk)` and `to_dict() -> {"clusters": [[...]], "links": [{...}]}`;
  - `coldkey_links(coldkeys: Mapping[str, str], exempt=frozenset()) -> list[Link]`;
  - `identity_links(window, hotkeys, min_docs, share) -> list[Link]`;
  - `components(hotkeys, links) -> tuple[tuple[str, ...], ...]` (sorted members, sorted clusters, singletons included);
  - `find_clusters(window, hotkeys, coldkeys, mech, *, ips=None, coldkey_exempt=frozenset()) -> Clustering`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/score/test_clusters.py
from ledgerline.score.aggregate import FORMULAS
from ledgerline.score.clusters import (
    Link,
    coldkey_links,
    components,
    find_clusters,
    identity_links,
)
from ledgerline.score.mechanism import MECHANISMS, mechanism
from ledgerline.score.window import DocObs

V3 = mechanism("v3-syn-hard")


def obs(i, fps, scores=None):
    """One document: fps = {hotkey: fingerprint or None (failed response)}."""
    ok = {h: f for h, f in fps.items() if f is not None}
    return DocObs(i, f"d{i}", ("total",), scores or {h: 1.0 for h in fps}, ok,
                  {h: (f,) for h, f in ok.items()}, {h: (False,) for h in ok})


def window(n, **fps_by_hk):
    """n documents; fps_by_hk[h] is a function doc index -> fingerprint (or None)."""
    return [obs(i, {h: f(i) for h, f in fps_by_hk.items()}) for i in range(n)]


def test_registry_formulas_exist_in_aggregate():
    assert set(MECHANISMS) <= set(FORMULAS)
    assert V3.clusters and not mechanism("v1-syn").clusters
    assert (V3.window, V3.identity_share, V3.identity_min_docs) == (50, 0.9, 20)
    assert (V3.winner_share, V3.delta_floor, V3.se_mult, V3.power) == (0.4, 0.01, 2.0, 3)


def test_coldkey_links_and_exemption():
    cks = {"a": "ck1", "b": "ck1", "c": "ck2", "d": "ck1", "e": ""}
    got = {(lk.a, lk.b) for lk in coldkey_links(cks)}
    assert got == {("a", "b"), ("a", "d"), ("b", "d")}
    assert coldkey_links(cks, frozenset({"ck1"})) == []


def test_identity_needs_20_shared_docs_and_90_percent():
    same = window(20, a=lambda i: f"x{i}", b=lambda i: f"x{i}")
    assert [(lk.a, lk.b, lk.docs, lk.same) for lk in identity_links(same, ["a", "b"], 20, 0.9)] \
        == [("a", "b", 20, 20)]
    assert identity_links(same[:19], ["a", "b"], 20, 0.9) == []
    # exactly 90% identical links; one more difference does not
    w = window(20, a=lambda i: f"x{i}", b=lambda i: f"x{i}" if i >= 2 else "other")
    assert len(identity_links(w, ["a", "b"], 20, 0.9)) == 1
    w = window(20, a=lambda i: f"x{i}", b=lambda i: f"x{i}" if i >= 3 else "other")
    assert identity_links(w, ["a", "b"], 20, 0.9) == []


def test_failed_responses_are_not_shared_documents():
    # both time out on 30 docs (no fingerprint): never "identical"
    dead = window(30, a=lambda i: None, b=lambda i: None)
    assert identity_links(dead, ["a", "b"], 20, 0.9) == []


def test_components_are_transitive_and_sorted():
    links = [Link("c", "d", "identity"), Link("a", "c", "coldkey"), Link("x", "y", "coldkey")]
    assert components(["d", "c", "b", "a"], links) == (("a", "c", "d"), ("b",))


def test_find_clusters_on_copies():
    w = window(24, vlm=lambda i: f"v{i}", copy=lambda i: f"v{i}", honest=lambda i: f"h{i}")
    cl = find_clusters(w, ["vlm", "copy", "honest"],
                       {"vlm": "ck1", "copy": "ck2", "honest": "ck3"}, V3)
    assert cl.clusters == (("copy", "vlm"), ("honest",))
    assert cl.cluster_of("vlm") == ("copy", "vlm") and cl.cluster_of("zzz") is None
    assert cl.to_dict()["clusters"] == [["copy", "vlm"], ["honest"]]
    assert [lk["kind"] for lk in cl.to_dict()["links"]] == ["identity"]
```

Append to `tests/score/test_aggregate.py`:

```python
# -- Plan 3 formulas ------------------------------------------------------------------------


def test_v3_formula_is_known():
    d = to_dict(run(ScoreState(), [0.8]))
    d["formula"] = "v3-syn-hard"
    assert from_dict(d).formula == "v3-syn-hard"
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/score/test_clusters.py tests/score/test_aggregate.py -q`
Expected: FAIL: `ModuleNotFoundError: No module named 'ledgerline.score.clusters'`, and `ValueError: state: unknown formula 'v3-syn-hard'`.

- [ ] **Step 3: Add the formula to `aggregate.py`**

```diff
--- a/ledgerline/score/aggregate.py
+++ b/ledgerline/score/aggregate.py
@@ -18,6 +18,7 @@
 FORMULAS: dict[str, dict[str, float]] = {
     "v1-syn": {"syn": 1.0},
     "v2-syn-photo": {"syn": 0.7, "photo": 0.3},
+    "v3-syn-hard": {"syn": 1.0},
 }
 
 
```

- [ ] **Step 4: Create the registry**

```python
"""Formula registry: every constant of the scores -> weights rule, keyed by formula id (spec §6).

A round log names its formula and logs these parameters, and recompute replays a round with the
parameters of the formula that round used. Changing any value needs a new formula id.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Mechanism:
    formula: str
    clusters: bool  # False: the Plan 2 skill^3 pool, no clusters, no winner pool
    window: int = 50  # rounds (spec §6.5, §6.6)
    identity_share: float = 0.9  # hard link: identical on >= 90% of shared documents...
    identity_min_docs: int = 20  # ...with at least 20 shared documents
    llr_tau: float | None = None  # None: no statistical links
    llr_min_informative: int = 10
    informative_p: float = 0.5  # a shared wrong value is informative when p-hat <= this
    llr_fidelity: float = 0.5  # H1: a copy repeats its source's wrong value with this prob.
    ip_bonus: float = math.log(10)  # exact-IP equality adds log 10 to the LLR (evidence only)
    winner_share: float = 0.4
    delta_floor: float = 0.01
    se_mult: float = 2.0
    power: int = 3

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


MECHANISMS: dict[str, Mechanism] = {
    "v1-syn": Mechanism("v1-syn", clusters=False),
    "v3-syn-hard": Mechanism("v3-syn-hard", clusters=True),
}


def mechanism(formula: str) -> Mechanism:
    try:
        return MECHANISMS[formula]
    except KeyError:
        raise ValueError(f"no weight mechanism for formula {formula!r}; known: "
                         f"{sorted(MECHANISMS)}") from None
```

- [ ] **Step 5: Create the clusters module**

```python
"""Clusters (spec §6.5): hard links -> connected components. Pure; no I/O."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from itertools import combinations
from typing import Any

from .mechanism import Mechanism
from .window import DocObs


@dataclass(frozen=True)
class Link:
    a: str
    b: str
    kind: str  # "coldkey" | "identity" | "llr"
    docs: int = 0  # identity: documents where both responses passed the gate
    same: int = 0  # identity: canonically identical among them
    llr: float = 0.0  # llr: rarity-weighted shared wrong values (+ IP evidence)
    informative: int = 0  # llr: shared wrong values with p-hat <= informative_p
    same_ip: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Clustering:
    clusters: tuple[tuple[str, ...], ...]  # disjoint, sorted members; singletons included
    links: tuple[Link, ...]

    def cluster_of(self, hk: str) -> tuple[str, ...] | None:
        return next((c for c in self.clusters if hk in c), None)

    def to_dict(self) -> dict[str, Any]:
        return {"clusters": [list(c) for c in self.clusters],
                "links": [lk.to_dict() for lk in self.links]}


def coldkey_links(coldkeys: Mapping[str, str], exempt: frozenset[str] = frozenset()
                  ) -> list[Link]:
    by_ck: dict[str, list[str]] = {}
    for hk in sorted(coldkeys):
        ck = coldkeys[hk]
        if ck and ck not in exempt:
            by_ck.setdefault(ck, []).append(hk)
    return [Link(a, b, "coldkey") for ck in sorted(by_ck) for a, b in combinations(by_ck[ck], 2)]


def identity_links(window: Sequence[DocObs], hotkeys: Sequence[str], min_docs: int,
                   share: float) -> list[Link]:
    """Pairs whose canonical fingerprints agree on >= share of their shared documents."""
    hks = sorted(set(hotkeys))
    shared = {p: 0 for p in combinations(hks, 2)}
    same = dict(shared)
    for o in window:
        present = [h for h in hks if h in o.fps]
        for a, b in combinations(present, 2):
            shared[(a, b)] += 1
            if o.fps[a] == o.fps[b]:
                same[(a, b)] += 1
    return [Link(a, b, "identity", docs=shared[(a, b)], same=same[(a, b)])
            for a, b in sorted(shared)
            if shared[(a, b)] >= min_docs and same[(a, b)] / shared[(a, b)] >= share]


def components(hotkeys: Iterable[str], links: Iterable[Link]) -> tuple[tuple[str, ...], ...]:
    parent = {h: h for h in hotkeys}

    def root(h: str) -> str:
        while parent[h] != h:
            parent[h] = parent[parent[h]]
            h = parent[h]
        return h

    for lk in links:
        if lk.a in parent and lk.b in parent:
            ra, rb = root(lk.a), root(lk.b)
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)
    groups: dict[str, list[str]] = {}
    for h in sorted(parent):
        groups.setdefault(root(h), []).append(h)
    return tuple(sorted(tuple(g) for g in groups.values()))


def find_clusters(window: Sequence[DocObs], hotkeys: Iterable[str], coldkeys: Mapping[str, str],
                  mech: Mechanism, *, ips: Mapping[str, str | None] | None = None,
                  coldkey_exempt: frozenset[str] = frozenset()) -> Clustering:
    """Connected components over the eligible hotkeys. `ips` is used by statistical links only."""
    hks = sorted(set(hotkeys))
    links = coldkey_links({h: coldkeys.get(h, "") for h in hks}, coldkey_exempt)
    links += identity_links(window, hks, mech.identity_min_docs, mech.identity_share)
    return Clustering(components(hks, links), tuple(links))
```

`identity_links` compares `same / shared >= share` (a division), not `same >= share * shared`: `0.9 * 30` is `27.000000000000004` in floating point, which would refuse a pair identical on exactly 27 of 30 documents.

- [ ] **Step 6: Run the tests**

Run: `uv run pytest tests/score -q && uv run ruff check ledgerline tests`
Expected: all pass.

- [ ] **Step 7: Commit**

```bash
git add ledgerline/score/mechanism.py ledgerline/score/clusters.py ledgerline/score/aggregate.py tests/score/test_clusters.py tests/score/test_aggregate.py
git commit -m "feat(score): formula registry and hard-link clusters (coldkey, canonical identity)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 3: The 40/60 winner pool and disjoint clusters

Spec §6.6 (40% to the top cluster, 60% ∝ skill³ across all clusters, members split equally) and the Plan 1 follow-up "`pool_weights` requires disjoint, transitively merged clusters; overlapping clusters let a copy-set gain extra cubed shares": overlapping clusters are now a `ValueError`.

**Files:**
- Modify: `ledgerline/score/weights.py` (new `_groups`, `winner_pool_weights`; `pool_weights` uses `_groups`)
- Test: `tests/score/test_weights.py` (append)

**Interfaces:**
- Consumes: nothing new.
- Produces:
  - `pool_weights(skills, clusters=None, power=3)`: unchanged signature and results for disjoint clusters; overlapping clusters raise `ValueError("overlapping clusters: [...]")`;
  - `winner_pool_weights(skills: dict[str, float], clusters, top, winner_share=0.4, power=3) -> dict[str, float]`. `top` is the member list of the top cluster. It must equal exactly one group (a given cluster or a singleton) with positive skill whenever any skill is positive; otherwise `ValueError("top cluster ... is not a positive-skill group")`. All 0.0 when no skill is positive; `winner_share` outside [0, 1] is a `ValueError`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/score/test_weights.py`:

```python
# -- Plan 3: winner pool (spec §6.6) and disjoint clusters ---------------------------------

from ledgerline.score.weights import winner_pool_weights


def test_overlapping_clusters_are_rejected():
    with pytest.raises(ValueError, match="overlapping"):
        pool_weights({"a": 0.5, "b": 0.5, "c": 0.5}, clusters=[{"a", "b"}, {"b", "c"}])


def test_winner_pool_split():
    w = winner_pool_weights({"a": 1.0, "b": 0.5, "c": 1.0}, [{"a", "c"}], ["a", "c"])
    s = 1.0 + 0.125
    assert w["a"] == w["c"] == pytest.approx((0.4 + 0.6 * 1.0 / s) / 2)
    assert w["b"] == pytest.approx(0.6 * 0.125 / s)
    assert math.fsum(w.values()) == pytest.approx(1.0)


def test_winner_pool_copies_gain_nothing():
    solo = winner_pool_weights({"x": 0.8, "h": 0.7}, [], ["x"])["x"]
    split = winner_pool_weights({"x1": 0.8, "x2": 0.8, "x3": 0.8, "h": 0.7},
                                [{"x1", "x2", "x3"}], ["x1", "x2", "x3"])
    assert split["x1"] + split["x2"] + split["x3"] == pytest.approx(solo)


def test_winner_pool_top_must_be_a_positive_group():
    with pytest.raises(ValueError, match="top cluster"):
        winner_pool_weights({"a": 1.0, "b": 0.5}, [], ["a", "b"])
    with pytest.raises(ValueError, match="top cluster"):
        winner_pool_weights({"a": 1.0, "b": 0.0}, [], ["b"])
    with pytest.raises(ValueError, match="top cluster"):
        winner_pool_weights({"a": 1.0}, [], None)
    assert winner_pool_weights({"a": 0.0}, [], None) == {"a": 0.0}
    with pytest.raises(ValueError):
        winner_pool_weights({"a": 1.0}, [], ["a"], winner_share=1.5)
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/score/test_weights.py -q`
Expected: FAIL with `ImportError: cannot import name 'winner_pool_weights'`.

- [ ] **Step 3: Implement**

```diff
--- a/ledgerline/score/weights.py
+++ b/ledgerline/score/weights.py
@@ -18,12 +18,11 @@
     return x ** power
 
 
-def pool_weights(skills: dict[str, float], clusters: list[set[str]] | None = None,
-                 power: int = 3) -> dict[str, float]:
-    """Skill^power pool weights, summing to 1 (or all 0.0 when no skill is positive).
+def _groups(skills: dict[str, float], clusters) -> list[list[str]]:
+    """Validated skills -> disjoint groups (given clusters, then singletons), sorted.
 
-    Precondition: `clusters` must be disjoint (transitively merged). Overlapping clusters are
-    resolved first-come, so a copy-set split across two clusters can gain extra shares.
+    Overlapping clusters raise ValueError: resolving them first-come would let a copy-set split
+    across two clusters gain extra shares (Plan 1 carry-forward).
     """
     for hk, s in skills.items():
         if not math.isfinite(s) or s < 0:
@@ -31,12 +30,22 @@
     groups: list[list[str]] = []
     seen: set[str] = set()
     for c in clusters or []:
-        members = sorted(hk for hk in c if hk in skills and hk not in seen)
+        members = sorted(hk for hk in c if hk in skills)
+        if seen.intersection(members):
+            raise ValueError(f"overlapping clusters: {sorted(seen.intersection(members))}")
         if members:
             groups.append(members)
             seen.update(members)
-    groups += [[hk] for hk in sorted(skills) if hk not in seen]
+    return groups + [[hk] for hk in sorted(skills) if hk not in seen]
 
+
+def pool_weights(skills: dict[str, float], clusters: list[set[str]] | None = None,
+                 power: int = 3) -> dict[str, float]:
+    """Skill^power pool weights, summing to 1 (or all 0.0 when no skill is positive).
+
+    `clusters` must be disjoint (ValueError otherwise); members split their cluster's share.
+    """
+    groups = _groups(skills, clusters)
     raw = [_pow(max(skills[hk] for hk in g), power) for g in groups]
     total = math.fsum(raw)
     out = {hk: 0.0 for hk in skills}
@@ -45,6 +54,33 @@
     for g, r in zip(groups, raw):
         for hk in g:
             out[hk] = r / total / len(g)
+    return out
+
+
+def winner_pool_weights(skills: dict[str, float], clusters, top, winner_share: float = 0.4,
+                        power: int = 3) -> dict[str, float]:
+    """Spec §6.6: `winner_share` to the `top` cluster, the rest proportional to cluster
+    skill^power over all clusters (top included); members split their cluster's weight equally.
+
+    `top` must be exactly one of the groups and have positive skill whenever any skill is
+    positive (ValueError otherwise). All 0.0 when no skill is positive.
+    """
+    if not 0.0 <= winner_share <= 1.0:
+        raise ValueError(f"winner_share must be in [0, 1], got {winner_share!r}")
+    groups = _groups(skills, clusters)
+    raw = [_pow(max(skills[hk] for hk in g), power) for g in groups]
+    total = math.fsum(raw)
+    out = {hk: 0.0 for hk in skills}
+    if total <= 0.0:
+        return out
+    want = sorted(top or ())
+    hits = [k for k, g in enumerate(groups) if g == want]
+    if len(hits) != 1 or raw[hits[0]] <= 0.0:
+        raise ValueError(f"top cluster {want} is not a positive-skill group")
+    for k, (g, r) in enumerate(zip(groups, raw)):
+        w = (1.0 - winner_share) * r / total + (winner_share if k == hits[0] else 0.0)
+        for hk in g:
+            out[hk] = w / len(g)
     return out
 
 
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/score -q && uv run ruff check ledgerline tests`
Expected: all pass. `test_winner_pool_copies_gain_nothing` is the economic claim: three identical copies in one cluster earn together exactly what one of them earns alone.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/score/weights.py tests/score/test_weights.py
git commit -m "feat(score): 40/60 winner pool; overlapping clusters are an error

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 4: Challenger rule, `run_mechanism` and the incumbent in state

Spec §6.5 (cluster skill = max; members split equally) and §6.6 (challenger δ = max(0.01, 2·SE_paired) over shared documents in the last 50 rounds); D9, D12, D17. `run_mechanism` is the single entry point shared by the validator, `recompute` and the simulator.

**Files:**
- Create: `ledgerline/score/payout.py`
- Modify: `ledgerline/score/aggregate.py` (`ScoreState.incumbent`, `to_dict`, `from_dict`)
- Test: `tests/score/test_payout.py`, `tests/score/test_aggregate.py` (append)

**Interfaces:**
- Consumes: `find_clusters`, `Clustering`, `Mechanism`/`mechanism` (Task 2); `pool_weights`, `winner_pool_weights` (Task 3); `DocObs` (Task 1).
- Produces:
  - `Challenge(incumbent, challenger, n, mean, se, delta, replaced)` with `to_dict()`;
  - `MechResult(formula, weights, clustering, top, incumbent, challenge)` with `log_fields() -> {"clusters": ..., "payout": {"weights", "top", "incumbent", "challenge"}}`; this dict is what the round log carries (Task 6) and what recompute compares (Task 9);
  - `cluster_skill(members, skills) -> float`, `representative(members, skills) -> str`;
  - `paired_stats(window, a, b) -> (n, mean, se | None)`: d = score_b − score_a over documents where both were judged; `se = stdev(d)/√n` for n ≥ 2;
  - `choose_top(clustering, skills, window, incumbent, mech) -> (top members, new incumbent, Challenge | None)`;
  - `run_mechanism(formula, skills, coldkeys, window, incumbent, *, ips=None, coldkey_exempt=frozenset(), mech=None) -> MechResult`. For `v1-syn` it returns the Plan 2 `pool_weights` result unchanged. `mech` overrides the registered constants; only the simulator passes it;
  - `ScoreState.incumbent: str | None = None`. `to_dict` omits it when `None`, so a `v1-syn` state hashes as before (D12). `from_dict` accepts it when absent and rejects a non-string or empty value.

- [ ] **Step 1: Write the failing tests**

```python
# tests/score/test_payout.py
import math

import pytest

from ledgerline.score.clusters import Clustering
from ledgerline.score.mechanism import mechanism
from ledgerline.score.payout import (
    choose_top,
    paired_stats,
    representative,
    run_mechanism,
)
from ledgerline.score.weights import pool_weights
from ledgerline.score.window import DocObs

V3 = mechanism("v3-syn-hard")


def doc(i, scores, fps=None):
    fps = fps if fps is not None else {h: f"{h}{i}" for h in scores}
    return DocObs(i, f"d{i}", ("total",), dict(scores), fps, {h: (f,) for h, f in fps.items()},
                  {h: (False,) for h in fps})


def test_paired_stats():
    w = [doc(0, {"a": 0.5, "b": 0.7}), doc(1, {"a": 0.5, "b": 0.9}), doc(2, {"a": 0.4})]
    n, mean, se = paired_stats(w, "a", "b")
    assert n == 2 and mean == pytest.approx(0.3)
    assert se == pytest.approx(math.sqrt(0.02) / math.sqrt(2))
    assert paired_stats(w[:1], "a", "b")[2] is None
    assert paired_stats([], "a", "b") == (0, 0.0, None)


def test_representative_is_max_skill_then_smallest_hotkey():
    assert representative(("b", "a", "c"), {"a": 0.5, "b": 0.7, "c": 0.7}) == "b"


def clustering(*groups):
    return Clustering(tuple(tuple(sorted(g)) for g in sorted(groups)), ())


def test_no_incumbent_takes_the_best_cluster():
    top, inc, ch = choose_top(clustering(["a"], ["b"]), {"a": 0.5, "b": 0.6}, [], None, V3)
    assert top == ("b",) and inc == "b" and ch is None


def test_near_tie_does_not_flip_incumbent():
    """Review Focus 5: a challenger that is better by noise keeps losing the paired test."""
    sk = {"a": 0.80, "b": 0.81}
    w = [doc(i, {"a": 0.8 + (0.05 if i % 2 else -0.05), "b": 0.805}) for i in range(40)]
    top, inc, ch = choose_top(clustering(["a"], ["b"]), sk, w, "a", V3)
    assert top == ("a",) and inc == "a"
    assert ch.challenger == "b" and not ch.replaced and ch.mean <= ch.delta
    assert ch.delta == max(0.01, 2 * ch.se)


def test_clearly_better_challenger_replaces_incumbent():
    sk = {"a": 0.70, "b": 0.90}
    w = [doc(i, {"a": 0.7, "b": 0.9 + (0.001 if i % 2 else 0.0)}) for i in range(40)]
    top, inc, ch = choose_top(clustering(["a"], ["b"]), sk, w, "a", V3)
    assert top == ("b",) and inc == "b" and ch.replaced and ch.n == 40


def test_vanished_or_zero_incumbent_is_replaced_without_a_test():
    """Review Focus 5: a deregistered/excluded or zero-skill incumbent loses the pool at once."""
    for inc, sk in (("gone", {"a": 0.5, "b": 0.6}), ("a", {"a": 0.0, "b": 0.6})):
        top, new, ch = choose_top(clustering(["a"], ["b"]), sk, [], inc, V3)
        assert top == ("b",) and new == "b" and ch is None


def test_lower_skill_challenger_never_challenges():
    top, inc, ch = choose_top(clustering(["a"], ["b"]), {"a": 0.6, "b": 0.5}, [], "a", V3)
    assert top == ("a",) and inc == "a" and ch is None


def test_single_paired_doc_never_replaces():
    w = [doc(0, {"a": 0.0, "b": 1.0})]
    _top, inc, ch = choose_top(clustering(["a"], ["b"]), {"a": 0.5, "b": 0.6}, w, "a", V3)
    assert inc == "a" and ch.n == 1 and ch.se is None and ch.delta is None and not ch.replaced


def copies_window(n=24):
    return [doc(i, {"vlm": 0.99, "copy": 0.99, "perturb": 0.99, "vlmb": 0.9},
                fps={"vlm": f"v{i}", "copy": f"v{i}", "perturb": f"v{i}", "vlmb": f"b{i}"})
            for i in range(n)]


def test_run_mechanism_v3_clusters_copies_and_splits():
    sk = {"vlm": 0.99, "copy": 0.99, "perturb": 0.99, "vlmb": 0.9}
    cks = {"vlm": "c1", "copy": "c2", "perturb": "c3", "vlmb": "c4"}
    r = run_mechanism("v3-syn-hard", sk, cks, copies_window(), None)
    assert r.clustering.clusters == (("copy", "perturb", "vlm"), ("vlmb",))
    assert r.top == ("copy", "perturb", "vlm") and r.incumbent == "copy"
    s_top, s_b = 0.99 ** 3, 0.9 ** 3
    cluster_w = 0.4 + 0.6 * s_top / (s_top + s_b)
    for hk in ("vlm", "copy", "perturb"):
        assert r.weights[hk] == pytest.approx(cluster_w / 3)
    assert r.weights["vlmb"] == pytest.approx(0.6 * s_b / (s_top + s_b))
    assert math.fsum(r.weights.values()) == pytest.approx(1.0)
    log = r.log_fields()
    assert log["clusters"]["clusters"] == [["copy", "perturb", "vlm"], ["vlmb"]]
    assert log["payout"]["top"] == ["copy", "perturb", "vlm"]
    assert log["payout"]["incumbent"] == "copy" and log["payout"]["challenge"] is None


def test_run_mechanism_v1_is_the_plan2_pool():
    sk = {"a": 0.5, "b": 0.25}
    r = run_mechanism("v1-syn", sk, {"a": "c", "b": "c"}, [], None)
    assert r.weights == pool_weights(sk) and r.clustering is None and r.incumbent is None
    assert r.log_fields() == {"clusters": None, "payout": {
        "weights": pool_weights(sk), "top": [], "incumbent": None, "challenge": None}}


def test_run_mechanism_all_zero_and_unknown_formula():
    r = run_mechanism("v3-syn-hard", {"a": 0.0, "b": 0.0}, {}, [], "a")
    assert r.weights == {"a": 0.0, "b": 0.0} and r.top == () and r.incumbent is None
    with pytest.raises(ValueError, match="no weight mechanism"):
        run_mechanism("v2-syn-photo", {"a": 1.0}, {}, [], None)
```

Append to `tests/score/test_aggregate.py`:

```python
# -- Plan 3: incumbent in the score state ---------------------------------------------------


def test_incumbent_round_trips_and_absent_means_none():
    s = run(ScoreState(), [0.8])
    before = to_dict(s)
    assert "incumbent" not in before  # v1-syn state bytes (and hashes) are unchanged
    assert from_dict(before).incumbent is None
    s.incumbent = "5Hk"
    d = to_dict(s)
    assert d["incumbent"] == "5Hk" and from_dict(d).incumbent == "5Hk"
    assert state_hash(s) != state_hash(from_dict(before))


@pytest.mark.parametrize("bad", ["", 3, ["x"]])
def test_bad_incumbent_is_rejected(bad):
    d = to_dict(run(ScoreState(), [0.8]))
    d["incumbent"] = bad
    with pytest.raises(ValueError, match="incumbent"):
        from_dict(d)
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/score/test_payout.py tests/score/test_aggregate.py -q`
Expected: FAIL: `ModuleNotFoundError: No module named 'ledgerline.score.payout'`, and `AttributeError` on `incumbent`.

- [ ] **Step 3: Add the incumbent to the score state**

```diff
--- a/ledgerline/score/aggregate.py
+++ b/ledgerline/score/aggregate.py
@@ -44,6 +44,9 @@
     formula: str = "v1-syn"
     miners: dict[str, Track] = field(default_factory=dict)
     baseline: Track = field(default_factory=Track)
+    # Representative hotkey of the cluster holding the winner pool (spec §6.6); None until a
+    # clustered formula picks one. Omitted from to_dict when None, so v1-syn hashes are unchanged.
+    incumbent: str | None = None
 
 
 def _num(x: Any) -> bool:
@@ -163,8 +166,11 @@
 
 
 def to_dict(state: ScoreState) -> dict[str, Any]:
-    return {"formula": state.formula, "baseline": _track_dict(state.baseline),
-            "miners": {hk: _track_dict(t) for hk, t in sorted(state.miners.items())}}
+    d: dict[str, Any] = {"formula": state.formula, "baseline": _track_dict(state.baseline),
+                         "miners": {hk: _track_dict(t) for hk, t in sorted(state.miners.items())}}
+    if state.incumbent is not None:
+        d["incumbent"] = state.incumbent
+    return d
 
 
 def from_dict(d: dict[str, Any]) -> ScoreState:
@@ -178,8 +184,12 @@
         raise ValueError(f"state: unknown formula {formula!r}")
     if not isinstance(miners, dict):
         raise ValueError("state: miners must be a dict")  # noqa: TRY004 - strict ValueError contract
+    incumbent = d.get("incumbent")  # absent in v1-syn state files: None
+    if incumbent is not None and (not isinstance(incumbent, str) or not incumbent):
+        raise ValueError("state: incumbent must be a non-empty string when present")
     return ScoreState(formula=formula, baseline=_track_from(baseline, "baseline"),
-                      miners={hk: _track_from(t, f"miner {hk}") for hk, t in miners.items()})
+                      miners={hk: _track_from(t, f"miner {hk}") for hk, t in miners.items()},
+                      incumbent=incumbent)
 
 
 def state_hash(state: ScoreState) -> str:
```

- [ ] **Step 4: Implement the payout**

```python
"""Clusters + winner pool + challenger rule -> float weights (spec §6.5-6.6). Pure; no I/O.

`run_mechanism` is the one entry point the validator and `ledgerline recompute` share.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from .clusters import Clustering, find_clusters
from .mechanism import Mechanism, mechanism
from .weights import pool_weights, winner_pool_weights
from .window import DocObs


@dataclass(frozen=True)
class Challenge:
    incumbent: str  # representative hotkey of the incumbent cluster
    challenger: str  # representative hotkey of the highest-skill other cluster
    n: int  # documents both representatives were judged on, in the window
    mean: float  # mean of (challenger score - incumbent score) over them
    se: float | None  # standard error of that mean; None when n < 2
    delta: float | None  # max(delta_floor, se_mult * se); None when n < 2
    replaced: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MechResult:
    formula: str
    weights: dict[str, float]
    clustering: Clustering | None  # None for formulas without clusters
    top: tuple[str, ...]  # members of the top cluster; () when none
    incumbent: str | None  # the incumbent after this round (state)
    challenge: Challenge | None

    def log_fields(self) -> dict[str, Any]:
        return {"clusters": None if self.clustering is None else self.clustering.to_dict(),
                "payout": {"weights": dict(sorted(self.weights.items())), "top": list(self.top),
                           "incumbent": self.incumbent,
                           "challenge": None if self.challenge is None
                           else self.challenge.to_dict()}}


def cluster_skill(members: Sequence[str], skills: Mapping[str, float]) -> float:
    return max(skills.get(h, 0.0) for h in members)


def representative(members: Sequence[str], skills: Mapping[str, float]) -> str:
    """The member with the highest skill; ties go to the smallest hotkey."""
    return min(members, key=lambda h: (-skills.get(h, 0.0), h))


def paired_stats(window: Sequence[DocObs], a: str, b: str) -> tuple[int, float, float | None]:
    """(n, mean, se) of score_b - score_a over documents both were judged on."""
    d = [o.scores[b] - o.scores[a] for o in window if a in o.scores and b in o.scores]
    n = len(d)
    if n == 0:
        return 0, 0.0, None
    mean = math.fsum(d) / n
    if n < 2:
        return n, mean, None
    return n, mean, statistics.stdev(d) / math.sqrt(n)


def choose_top(clustering: Clustering, skills: Mapping[str, float], window: Sequence[DocObs],
               incumbent: str | None, mech: Mechanism
               ) -> tuple[tuple[str, ...], str | None, Challenge | None]:
    """(top cluster, new incumbent, challenge). The incumbent keeps the winner pool unless the
    best other cluster has strictly higher skill AND beats it on paired documents by delta."""
    ranked = sorted((c for c in clustering.clusters if cluster_skill(c, skills) > 0.0),
                    key=lambda c: (-cluster_skill(c, skills), representative(c, skills)))
    if not ranked:
        return (), None, None
    best = ranked[0]
    inc = clustering.cluster_of(incumbent) if incumbent else None
    if inc is None or cluster_skill(inc, skills) <= 0.0:
        return best, representative(best, skills), None
    if best == inc or cluster_skill(best, skills) <= cluster_skill(inc, skills):
        return inc, representative(inc, skills), None
    a, b = representative(inc, skills), representative(best, skills)
    n, mean, se = paired_stats(window, a, b)
    delta = None if se is None else max(mech.delta_floor, mech.se_mult * se)
    replaced = delta is not None and mean > delta
    top = best if replaced else inc
    return top, representative(top, skills), Challenge(a, b, n, mean, se, delta, replaced)


def run_mechanism(formula: str, skills: Mapping[str, float], coldkeys: Mapping[str, str],
                  window: Sequence[DocObs], incumbent: str | None, *,
                  ips: Mapping[str, str | None] | None = None,
                  coldkey_exempt: frozenset[str] = frozenset(),
                  mech: Mechanism | None = None) -> MechResult:
    """Float weights for the eligible hotkeys in `skills` (spec §6.5-6.6).

    `window` holds the observations of the last `mechanism(formula).window` rounds, this round
    included. `mech` overrides the registered constants (the simulator's sweeps only; the
    validator and recompute never pass it). Raises ValueError for an unknown formula or
    invalid skills.
    """
    mech = mech if mech is not None else mechanism(formula)
    sk = {hk: float(s) for hk, s in sorted(skills.items())}
    if not mech.clusters:
        return MechResult(formula, pool_weights(sk, power=mech.power), None, (), None, None)
    clustering = find_clusters(window, sk, coldkeys, mech, ips=ips,
                               coldkey_exempt=coldkey_exempt)
    top, new_incumbent, challenge = choose_top(clustering, sk, window, incumbent, mech)
    weights = winner_pool_weights(sk, [set(c) for c in clustering.clusters], top or None,
                                  mech.winner_share, mech.power)
    return MechResult(formula, weights, clustering, top, new_incumbent, challenge)
```

- [ ] **Step 5: Run the tests**

Run: `uv run pytest tests/score -q && uv run ruff check ledgerline tests`
Expected: all pass. `test_near_tie_does_not_flip_incumbent` and `test_vanished_or_zero_incumbent_is_replaced_without_a_test` are Review Focus 5.

- [ ] **Step 6: Commit**

```bash
git add ledgerline/score/payout.py ledgerline/score/aggregate.py tests/score/test_payout.py tests/score/test_aggregate.py
git commit -m "feat(score): challenger rule, run_mechanism, incumbent in the score state

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 5: The 50-round window, rebuilt from round logs

D2, D3. The window lives in the logs, not in `state.json`: the validator rebuilds it at start from `data/rounds` and appends each finished round. Because the live `ll-round/2` logs already hold every miner's signed body, the first `v3-syn-hard` round has a full window on day one.

**Files:**
- Create: `ledgerline/validator/history.py`
- Test: `tests/validator/test_history.py`

**Interfaces:**
- Consumes: `log_hash`, `log_name`, `read_log`, `write_log` (`validator/logs.py`); `obs_from_record`, `DocObs` (Task 1).
- Produces:
  - `WINDOW_ROUNDS = 50`;
  - `load_round_obs(rounds_dir: Path, anchor: dict, rounds: Iterable[int]) -> tuple[dict[int, list[DocObs]], dict[int, str]]`: (observations by round, problem by round). Problems: `"not in index.json"`, `"sha256 differs from index.json"`, `"different anchor"`, `"file holds round N"`, or the exception type and message;
  - `History(anchor: dict, size: int = 50)` with `History.load(rounds_dir, anchor, last_round, size=50) -> History` (logs each problem as `round N left out of the cluster window: ...` at ERROR), `add(i, obs)` (stores round i, prunes rounds ≤ i − size) and `window(i) -> (used rounds, observations)` for the rounds j with i − size < j < i, oldest first. The caller appends round i's own observations.

- [ ] **Step 1: Write the failing tests**

```python
# tests/validator/test_history.py
import gzip
import json
import logging

from ledgerline.canon import canonical_json
from ledgerline.validator.history import History, load_round_obs
from ledgerline.validator.logs import log_name, write_log

A = {"s0": "11" * 32, "r_start": 5, "delta": 600, "n": 10000, "version": 1}
B = {**A, "s0": "22" * 32}


def rec(i, anchor=A):
    return {"round": i, "end_block": 100 + i, "anchor": anchor,
            "docs": [{"doc_id": f"d{i}", "schema_id": "receipt.v1"}],
            "miners": [{"hotkey": "a", "results": [
                {"doc_id": f"d{i}", "score": 0.5, "valid": False, "body_b64": None}]}]}


def test_window_bounds_and_pruning(tmp_path):
    for i in range(1, 61):
        write_log(tmp_path, rec(i))
    h = History.load(tmp_path, A, last_round=60)
    used, obs = h.window(61)
    assert used == list(range(12, 61)) and len(obs) == 49  # 61 - 50 < j < 61
    assert [o.round for o in obs] == used
    h.add(61, [])
    assert h.window(62)[0] == list(range(13, 62))
    assert 11 not in h._rounds and 12 in h._rounds


def test_window_skips_unreadable_and_foreign_logs(tmp_path, caplog):
    """Review Focus 4: a bad log in the window is left out (and named), never fatal."""
    for i in range(1, 6):
        write_log(tmp_path, rec(i, B if i == 3 else A))
    (tmp_path / log_name(2)).write_bytes(b"not gzip")
    index = json.loads((tmp_path / "index.json").read_text())
    del index["4"]
    (tmp_path / "index.json").write_text(json.dumps(index))
    (tmp_path / log_name(5)).write_bytes(gzip.compress(canonical_json(rec(5) | {"x": 1})))
    obs, problems = load_round_obs(tmp_path, A, range(1, 6))
    assert sorted(obs) == [1]
    assert problems[3] == "different anchor" and problems[4] == "not in index.json"
    assert problems[5] == "sha256 differs from index.json" and problems[2].startswith("Bad")
    with caplog.at_level(logging.ERROR):
        h = History.load(tmp_path, A, last_round=5)
    assert h.window(6)[0] == [1]
    assert "round 2 left out of the cluster window" in caplog.text


def test_empty_dir_is_an_empty_window(tmp_path):
    assert History.load(tmp_path / "none", A, last_round=0).window(1) == ([], [])
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/validator/test_history.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.validator.history'`.

- [ ] **Step 3: Implement**

```python
"""The observation window for clusters and the challenger rule (spec §6.5-6.6).

The window is a pure function of round logs: the validator rebuilds it from its private logs at
start and appends each finished round; `ledgerline recompute` rebuilds the same window from the
published copies of the same logs. Nothing about it is stored in state.json, so the crash
journal, the state file and the published post_state stay small, and the live v1-syn logs
already provide a full window when a clustered formula is switched on.

Window of round i: completed rounds j with i - size < j <= i (round indices, so missed rounds
contribute nothing). A log that is unreadable, does not match its index.json sha256, or belongs
to another anchor is skipped with an error; each round log lists the rounds it actually used
(`window_rounds`), so recompute uses exactly the same set.
"""

from __future__ import annotations

import json
import logging
import zlib
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ..score.window import DocObs, obs_from_record
from .logs import log_hash, log_name, read_log

log = logging.getLogger("ledgerline.validator")
WINDOW_ROUNDS = 50


def _index(rounds_dir: Path) -> dict[str, Any]:
    p = Path(rounds_dir) / "index.json"
    if not p.exists():
        return {}
    d = json.loads(p.read_bytes())
    if not isinstance(d, dict):
        raise ValueError(f"{p} is not an object")  # noqa: TRY004 - caught as a bad log
    return d


def load_round_obs(rounds_dir: Path, anchor: dict[str, Any], rounds: Iterable[int]
                   ) -> tuple[dict[int, list[DocObs]], dict[int, str]]:
    """(observations by round, problem by round) for the requested rounds in `rounds_dir`.

    Every log is checked against index.json's sha256, its own round number and `anchor` (the
    Anchor.to_dict() of the chain the window belongs to). Failures are returned, never raised.
    """
    index = _index(rounds_dir)
    obs: dict[int, list[DocObs]] = {}
    problems: dict[int, str] = {}
    for j in sorted(set(rounds)):
        meta = index.get(str(j))
        if not isinstance(meta, dict):
            problems[j] = "not in index.json"
            continue
        try:
            rec = read_log(Path(rounds_dir) / log_name(j))
            if log_hash(rec) != meta.get("sha256"):
                problems[j] = "sha256 differs from index.json"
            elif rec.get("round") != j:
                problems[j] = f"file holds round {rec.get('round')!r}"
            elif rec.get("anchor") != anchor:
                problems[j] = "different anchor"
            else:
                obs[j] = obs_from_record(rec)
        except (OSError, EOFError, ValueError, zlib.error) as e:
            problems[j] = f"{type(e).__name__}: {str(e)[:120]}"
    return obs, problems


class History:
    def __init__(self, anchor: dict[str, Any], size: int = WINDOW_ROUNDS) -> None:
        self.anchor = anchor
        self.size = size
        self._rounds: dict[int, list[DocObs]] = {}

    @classmethod
    def load(cls, rounds_dir: Path, anchor: dict[str, Any], last_round: int,
             size: int = WINDOW_ROUNDS) -> History:
        h = cls(anchor, size)
        wanted = [int(j) for j in _index(rounds_dir) if last_round - size < int(j) <= last_round]
        obs, problems = load_round_obs(rounds_dir, anchor, wanted)
        for j, why in sorted(problems.items()):
            log.error("round %d left out of the cluster window: %s", j, why)
        h._rounds = obs
        return h

    def add(self, i: int, obs: list[DocObs]) -> None:
        self._rounds[i] = obs
        for j in [j for j in self._rounds if j <= i - self.size]:
            del self._rounds[j]

    def window(self, i: int) -> tuple[list[int], list[DocObs]]:
        """(rounds used, observations) of completed rounds before i inside i's window."""
        used = sorted(j for j in self._rounds if i - self.size < j < i)
        return used, [o for j in used for o in self._rounds[j]]
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/validator/test_history.py -q && uv run ruff check ledgerline tests`
Expected: all pass. `test_window_skips_unreadable_and_foreign_logs` is Review Focus 4.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/validator/history.py tests/validator/test_history.py
git commit -m "feat(validator): rebuild the 50-round cluster window from round logs

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 6: Validator integration: formula switch, `ll-round/3`, clusters every round

Spec §6.3 ("a logged, versioned config change") applied to the weight formula; D2, D3, D8, D11, D12, D17, D18. After this task, deploying the code with `LEDGERLINE_FORMULA` unset changes no payout: the live `v1-syn` state keeps its formula and `run_mechanism("v1-syn", ...)` is the Plan 2 pool. The logs become `ll-round/3`.

What changes in `run_round` (in order):
1. `pre_state_hash` is taken **before** the formula switch, so it still equals the previous round's `state_hash`.
2. If `cfg.formula` differs from the state's formula, the switch is applied and recorded as `formula_change`. A switch to a formula without clusters clears the incumbent.
3. After aggregation and forgetting, the round's own observations (`obs_from_record` over the canonical-JSON `docs` + `miners` records, exactly what the log will hold) join the window from `History`. `run_mechanism` then gets the judged miners' skills, coldkeys, axon IPs and the incumbent.
4. A `ValueError`/`TypeError` from the mechanism is `mechanism_error`: same fallback as an aggregate error (re-submit the previous vector).
5. `_finish` appends the round to the history after its log is written. A resumed round appends its journaled record, so a crash never changes what the window holds.

**Files:**
- Modify: `ledgerline/config.py` (`LEDGERLINE_FORMULA`, `LEDGERLINE_COLDKEY_LINK_EXEMPT`)
- Modify: `ledgerline/cli.py` (`_validator_parts` passes both to `ValidatorConfig`)
- Modify: `ledgerline/validator/query.py` (`axon_ip`)
- Modify: `ledgerline/validator/logs.py` (`LOG_VERSION = "ll-round/3"`, docstring)
- Modify: `ledgerline/validator/loop.py`
- Modify: `deploy/env/validator.env.example`
- Test: `tests/validator/test_loop.py`, `tests/test_config.py`, `tests/validator/test_query.py`

**Interfaces:**
- Consumes: `mechanism`, `MECHANISMS` (Task 2); `run_mechanism`, `MechResult.log_fields` (Task 4); `obs_from_record` (Task 1); `History` (Task 5).
- Produces:
  - `ValidatorSettings.formula: str | None`, `ValidatorSettings.coldkey_exempt: frozenset[str]`. An unknown formula is `ConfigError("LEDGERLINE_FORMULA must be one of v1-syn/v3-syn-hard")` (exit 2); a malformed exempt entry is a `ConfigError` naming `LEDGERLINE_COLDKEY_LINK_EXEMPT`;
  - `ValidatorConfig.formula: str | None = None`, `ValidatorConfig.coldkey_exempt: frozenset[str] = frozenset()`; `Validator.__init__` raises `ValueError("no weight mechanism ...")` for an unknown formula before reading the data dir;
  - `Validator.history: History`;
  - `axon_ip(axon: str | None) -> str | None`;
  - round-log fields (`ll-round/3`): `registered: list[str]`, `miners[].axon: str | None`, `formula_change: {"from", "to"} | None`, `mechanism: dict | None` (`Mechanism.to_dict()`), `coldkey_exempt: list[str]`, `window_rounds: list[int]` (this round last), `mechanism_error: str`, `clusters`, `payout` (`MechResult.log_fields()`, or both `None` after an error).

- [ ] **Step 1: Write the failing tests**

Apply to `tests/validator/test_loop.py`. The three fallback tests now break the mechanism instead of `pool_weights`; the version assertion moves to `ll-round/3`; the Plan 3 tests are appended:

```diff
--- a/tests/validator/test_loop.py
+++ b/tests/validator/test_loop.py
@@ -231,7 +231,7 @@
     def boom(*a, **k):
         raise ValueError("bad skill")
 
-    monkeypatch.setattr(loop_mod, "pool_weights", boom)
+    monkeypatch.setattr(loop_mod, "run_mechanism", boom)
     chain.advance(DELTA)
     rec = v.run_round()
     assert rec["weights"]["status"] == "fallback"
@@ -470,7 +470,7 @@
     def boom(*a, **k):
         raise ValueError("bad skill")
 
-    monkeypatch.setattr(loop_mod, "pool_weights", boom)
+    monkeypatch.setattr(loop_mod, "run_mechanism", boom)
     # uid 3 is recycled to a new hotkey: it must not inherit "bad"'s weight
     chain.neurons = [n if n.uid != 3 else Neuron(3, "newbie", "ck9", "127.0.0.1:9003", False, 0.0)
                      for n in chain.neurons]
@@ -493,7 +493,7 @@
     def boom(*a, **k):
         raise TypeError("bad skill")
 
-    monkeypatch.setattr(loop_mod, "pool_weights", boom)
+    monkeypatch.setattr(loop_mod, "run_mechanism", boom)
     v.cfg = dataclasses.replace(v.cfg, exclude_hotkeys=frozenset({"bad"}))
     chain.advance(DELTA)
     rec = v.run_round()
@@ -581,7 +581,7 @@
     v.cfg = dataclasses.replace(v.cfg, exclude_hotkeys=frozenset({"zz-excluded"}))
     snap_block = chain.block()
     rec = v.run_round()
-    assert rec["version"] == "ll-round/2"
+    assert rec["version"] == "ll-round/3"
     assert rec["hyper"] == dataclasses.asdict(chain.hyper)
     assert rec["validator"] == {"hotkey": "vali", "uid": 1}
     assert rec["exclude_hotkeys"] == ["zz-excluded"]
@@ -1189,3 +1189,126 @@
 def test_poll_deadline_default_is_generous(tmp_path):
     cfg = ValidatorConfig(data_dir=tmp_path / "d", public_dir=tmp_path / "p")
     assert cfg.poll_deadline_s == 900.0  # 15 min, five times a worst-case round
+
+
+# -- Plan 3: clusters, winner pool, formula switch, window from logs ----------------------
+
+
+def v3(v):
+    v.cfg = dataclasses.replace(v.cfg, formula="v3-syn-hard")
+    return v
+
+
+def rounds(v, chain, n):
+    out = []
+    for _ in range(n):
+        out.append(v.run_round())
+        chain.advance(DELTA)
+    return out
+
+
+def test_formula_switch_is_logged_and_versioned(world):
+    _net, chain, _cfg, make = world(tempo=10)
+    v = make()
+    r1 = v.run_round()
+    assert r1["formula"] == "v1-syn" and r1["formula_change"] is None
+    assert r1["mechanism"]["formula"] == "v1-syn" and r1["clusters"] is None
+    chain.advance(DELTA)
+    r2 = v3(v).run_round()
+    assert r2["formula_change"] == {"from": "v1-syn", "to": "v3-syn-hard"}
+    assert r2["formula"] == r2["post_state"]["formula"] == r2["mechanism"]["formula"] \
+        == "v3-syn-hard"
+    assert r2["pre_state_hash"] == r1["state_hash"]  # hashed before the switch
+    assert r2["window_rounds"] == [1, 2] and r2["clusters"]["clusters"] == [["bad"], ["good"]]
+    assert r2["payout"]["top"] == ["good"] and r2["post_state"]["incumbent"] == "good"
+    chain.advance(DELTA)
+    assert v.run_round()["formula_change"] is None
+
+
+def test_unknown_formula_refuses_to_start(world):
+    _net, _chain, cfg, make = world()
+    make()  # init
+    with pytest.raises(ValueError, match="no weight mechanism"):
+        Validator(dataclasses.replace(cfg, formula="v2-syn-photo"), FakeChain(list(NEURONS)),
+                  Signer(), fake_docs, lambda i, s: {})
+
+
+def test_identical_miners_are_clustered_and_split(world):
+    net, chain, _cfg, make = world(tempo=10)
+    net.behaviour[9003] = "oracle"  # "bad" now answers exactly like "good"
+    v = v3(make())
+    recs = rounds(v, chain, 7)  # 3 docs per round: 21 shared documents by round 7
+    assert recs[5]["clusters"]["clusters"] == [["bad"], ["good"]]  # 18 docs: not yet
+    last = recs[6]
+    assert last["clusters"]["clusters"] == [["bad", "good"]]
+    assert [lk["kind"] for lk in last["clusters"]["links"]] == ["identity"]
+    assert last["payout"]["weights"] == {"bad": 0.5, "good": 0.5}
+    _, uids, weights, _ = chain.weights[-1]
+    assert uids == [2, 3] and weights == [0.5, 0.5]
+
+
+def test_restart_rebuilds_the_same_window_from_logs(world):
+    """Review Focus 2: a restarted validator sees exactly the window it had in memory."""
+    _net, chain, _cfg, make = world(tempo=10)
+    v = v3(make())
+    rounds(v, chain, 4)
+    v2 = v3(make())
+    assert v2.history.window(5) == v.history.window(5)
+    assert v2.run_round()["window_rounds"] == [1, 2, 3, 4, 5]
+
+
+def test_resumed_journal_logs_the_journaled_clusters(world, monkeypatch):
+    net, _chain, cfg, make = world(tempo=10)
+    v = v3(make())
+    real_write = loop_mod.write_log
+    calls = {"n": 0}
+
+    def flaky_write(*a, **k):
+        calls["n"] += 1
+        if calls["n"] == 1:
+            raise OSError("disk full")
+        return real_write(*a, **k)
+
+    monkeypatch.setattr(loop_mod, "write_log", flaky_write)
+    v.run_forever(stop=lambda: v.state.last_round >= 1, sleep=lambda s: None)
+    rec = read_log(cfg.rounds_dir / "round-000001.json.gz")
+    assert rec["clusters"]["clusters"] == [["bad"], ["good"]] and len(net.hits) == 6
+    assert v.history.window(2)[0] == [1]
+
+
+def test_upgrade_from_v1_state_and_v2_logs(world):
+    """Review Focus 3: live data written by Plan 2 code (ll-round/2 logs, a v1-syn state
+    without incumbent) feeds the window, and the switch is logged on the next round."""
+    from ledgerline.validator.logs import write_log
+    from ledgerline.validator.state import load_state, save_state
+
+    _net, chain, cfg, make = world(tempo=10)
+    r1 = make().run_round()
+    old = {k: v for k, v in r1.items() if k not in (
+        "registered", "formula_change", "mechanism", "coldkey_exempt", "window_rounds",
+        "mechanism_error", "clusters", "payout")}
+    old["version"] = "ll-round/2"
+    old["miners"] = [{k: v for k, v in m.items() if k != "axon"} for m in r1["miners"]]
+    h = write_log(cfg.rounds_dir, old)
+    st = load_state(cfg.state_path)
+    assert "incumbent" not in r1["post_state"]
+    st.last_log_hash = h
+    save_state(cfg.state_path, st)
+    chain.advance(DELTA)
+    v = v3(make())
+    r2 = v.run_round()
+    assert r2["window_rounds"] == [1, 2] and r2["prev_log_hash"] == h
+    assert r2["formula_change"] == {"from": "v1-syn", "to": "v3-syn-hard"}
+    assert r2["pre_state_hash"] == r1["state_hash"]
+
+
+def test_v3_round_log_carries_mechanism_inputs(world):
+    _net, _chain, cfg, make = world(tempo=10)
+    v = v3(make())
+    v.cfg = dataclasses.replace(v.cfg, coldkey_exempt=frozenset({"ck9"}))
+    rec = v.run_round()
+    assert rec["registered"] == ["bad", "good", "owner", "vali"]
+    assert [m["axon"] for m in rec["miners"]] == ["127.0.0.1:9002", "127.0.0.1:9003"]
+    assert rec["coldkey_exempt"] == ["ck9"] and rec["mechanism_error"] == ""
+    assert rec["mechanism"]["identity_min_docs"] == 20
+    assert read_log(cfg.rounds_dir / "round-000001.json.gz") == rec
```

Apply to `tests/test_config.py` and `tests/validator/test_query.py`:

```diff
--- a/tests/test_config.py
+++ b/tests/test_config.py
@@ -302,3 +302,26 @@
     tempo_drand_rounds = 360 * 12 // 3
     assert math.ceil(tempo_drand_rounds / MIN_ROUND_DELTA) * 100 <= 3100 // 2
     assert math.ceil(tempo_drand_rounds / 600) * 100 <= 3100  # the live anchor
+
+
+# -- Plan 3: formula switch and coldkey-link exemption ---------------------------------------
+
+
+def test_formula_switch_setting():
+    base = {"LEDGERLINE_WALLET_HOTKEY": "v", "LEDGERLINE_NETUID": "1"}
+    assert validator_settings(base).formula is None
+    assert validator_settings({**base, "LEDGERLINE_FORMULA": ""}).formula is None
+    assert validator_settings({**base, "LEDGERLINE_FORMULA": "v3-syn-hard"}).formula == \
+        "v3-syn-hard"
+    for bad in ("v2-syn-photo", "v9", "V3-SYN-HARD"):
+        with pytest.raises(ConfigError, match="LEDGERLINE_FORMULA"):
+            validator_settings({**base, "LEDGERLINE_FORMULA": bad})
+
+
+def test_coldkey_link_exempt_setting():
+    base = {"LEDGERLINE_WALLET_HOTKEY": "v", "LEDGERLINE_NETUID": "1"}
+    assert validator_settings(base).coldkey_exempt == frozenset()
+    s = validator_settings({**base, "LEDGERLINE_COLDKEY_LINK_EXEMPT": f"{VALI}"})
+    assert s.coldkey_exempt == frozenset({VALI})
+    with pytest.raises(ConfigError, match="LEDGERLINE_COLDKEY_LINK_EXEMPT"):
+        validator_settings({**base, "LEDGERLINE_COLDKEY_LINK_EXEMPT": "ledgerline"})
```

```diff
--- a/tests/validator/test_query.py
+++ b/tests/validator/test_query.py
@@ -170,3 +170,12 @@
 
     r = run_queries(plan(), FakeSigner(), transport=httpx.MockTransport(handler))["m1"]["d0"]
     assert r.error == "timeout"
+
+
+def test_axon_ip():
+    """Plan 3: the IP evidence of spec §6.5 is the host part of the logged axon."""
+    from ledgerline.validator.query import axon_ip
+
+    assert axon_ip("77.216.230.5:8091") == "77.216.230.5"
+    assert axon_ip("[2001:db8::1]:8091") == "2001:db8::1"
+    assert axon_ip(None) is None and axon_ip("") is None and axon_ip("no-port") is None
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/validator/test_loop.py tests/test_config.py tests/validator/test_query.py -q`
Expected: FAIL. `AttributeError: ... has no attribute 'run_mechanism'` in the fallback tests, `TypeError: ... unexpected keyword argument 'formula'` from `dataclasses.replace`, `ImportError: cannot import name 'axon_ip'`, and the config tests' `AttributeError: 'ValidatorSettings' object has no attribute 'formula'`.

- [ ] **Step 3: Settings and CLI wiring**

```diff
--- a/ledgerline/config.py
+++ b/ledgerline/config.py
@@ -15,6 +15,7 @@
 from urllib.parse import urlsplit
 
 from .miner.backends.vlm import VlmConfig
+from .score.mechanism import MECHANISMS
 
 # Review N1: see MinerSettings.limit_concurrency.
 DEFAULT_LIMIT_CONCURRENCY = 900
@@ -213,6 +214,19 @@
     code_sha_file: Path | None = None
     max_failures: int = 10
     poll_deadline_s: int = 900
+    formula: str | None = None
+    coldkey_exempt: frozenset[str] = frozenset()
+
+
+def _formula(env: Mapping[str, str]) -> str | None:
+    """LEDGERLINE_FORMULA: the weight formula to switch to (logged as formula_change). Unset or
+    empty keeps the formula in state.json, so deploying new code alone changes no payout."""
+    v = env.get("LEDGERLINE_FORMULA", "").strip()
+    if not v:
+        return None
+    if v not in MECHANISMS:
+        raise ConfigError(f"LEDGERLINE_FORMULA must be one of {'/'.join(sorted(MECHANISMS))}")
+    return v
 
 
 def _netuid(env: Mapping[str, str]) -> int:
@@ -238,6 +252,9 @@
         max_failures=_int_range(env, "LEDGERLINE_MAX_FAILURES", "10", 1, 10_000),
         # Poll watchdog (review Minor 7): at least 5 min, above a worst-case round (~3 min).
         poll_deadline_s=_int_range(env, "LEDGERLINE_POLL_DEADLINE_S", "900", 300, 86_400),
+        formula=_formula(env),
+        coldkey_exempt=frozenset(_ss58_list(env, "LEDGERLINE_COLDKEY_LINK_EXEMPT",
+                                            required=False)),
     )
 
 
```

```diff
--- a/ledgerline/cli.py
+++ b/ledgerline/cli.py
@@ -97,7 +97,9 @@
     chain = BittensorChain(s.network, s.netuid, wallet)
     cfg = ValidatorConfig(data_dir=s.data_dir, public_dir=s.public_dir, allow_local=s.allow_local,
                           exclude_hotkeys=s.exclude_hotkeys, poll_s=s.poll_s,
-                          max_failures=s.max_failures, poll_deadline_s=float(s.poll_deadline_s))
+                          max_failures=s.max_failures,
+                          poll_deadline_s=float(s.poll_deadline_s), formula=s.formula,
+                          coldkey_exempt=s.coldkey_exempt)
     return wallet, chain, cfg
 
 
```

```diff
--- a/deploy/env/validator.env.example
+++ b/deploy/env/validator.env.example
@@ -34,6 +34,14 @@
 #                             6 h ceiling keeps weights (at most once per round) far inside the
 #                             activity cutoff (5000 blocks ~ 16.7 h), even after a missed round.
 #                             Left unset, a re-run of init on an existing data dir is silent.
+#   LEDGERLINE_FORMULA        optional weight formula (Plan 3): a formula id of
+#                             ledgerline/score/mechanism.py, e.g. v3-syn-hard.
+#                             Empty keeps the formula in state.json. A change takes effect on the
+#                             next round after a restart and is logged as formula_change; preview
+#                             it first with `ledgerline recompute --what-if <formula>`.
+#   LEDGERLINE_COLDKEY_LINK_EXEMPT  optional comma list of coldkey ss58s that do NOT hard-link
+#                             their hotkeys (logged per round as coldkey_exempt). Leave empty:
+#                             spec 9 wants demo miners that must not be linked on own coldkeys.
 # Validation rules: booleans are 1/0/true/false/yes/no/on/off only; POLL_S >= 1; NETUID <= 65535.
 LEDGERLINE_WALLET_NAME='ledgerline'
 LEDGERLINE_WALLET_HOTKEY='vali'
@@ -47,3 +55,5 @@
 LEDGERLINE_POLL_S='12'
 LEDGERLINE_CODE_SHA_FILE='/root/ledgerline/app/DEPLOYED_SHA'
 LEDGERLINE_ROUND_DELTA='600'
+LEDGERLINE_FORMULA=''
+LEDGERLINE_COLDKEY_LINK_EXEMPT=''
```

- [ ] **Step 4: `axon_ip` and the log version**

```diff
--- a/ledgerline/validator/query.py
+++ b/ledgerline/validator/query.py
@@ -54,6 +54,15 @@
     if special and not allow_local:
         return None, "address_refused"
     return (f"http://[{ip}]:{p}" if ip.version == 6 else f"http://{ip}:{p}"), ""
+
+
+def axon_ip(axon: str | None) -> str | None:
+    """The IP part of an "ip:port" / "[v6]:port" axon string (IP evidence, spec §6.5)."""
+    if not axon:
+        return None
+    host, sep, _port = axon.rpartition(":")
+    host = host.strip("[]")
+    return host if sep and host else None
 
 
 async def _fetch(client: httpx.AsyncClient, target: Target, body: bytes, signer: RequestSigner,
```

```diff
--- a/ledgerline/validator/logs.py
+++ b/ledgerline/validator/logs.py
@@ -2,6 +2,15 @@
 
 The index.json files assume a single writer: `ledgerline validator init|run` hold an exclusive
 lock on the data dir for their lifetime (validator.lock), so a second process exits instead.
+
+Log format `ll-round/3` adds, for clusters and the winner pool (Plan 3):
+- registered (sorted metagraph hotkeys at snapshot_block: which state entries were forgotten),
+  miners[].axon ("ip:port", the IP evidence), formula_change ({"from", "to"} or null),
+  mechanism (the formula's constants, score/mechanism.py), coldkey_exempt, window_rounds (the
+  completed rounds whose observations fed the mechanism, this round included),
+  mechanism_error, clusters ({"clusters", "links"} or null), payout ({"weights", "top",
+  "incumbent", "challenge"} or null).
+`ll-round/2` logs remain readable: they feed the window and recompute replays them.
 
 Log format `ll-round/2` (v1 lacked the recompute inputs marked *):
 - round, end_block (the chain block read just before the queries; publication counts from
@@ -39,7 +48,7 @@
 from ..canon import canonical_json, sha256_hex
 from .state import atomic_write
 
-LOG_VERSION = "ll-round/2"
+LOG_VERSION = "ll-round/3"
 PUBLISH_TEMPOS = 2
 
 
```

- [ ] **Step 5: The validator loop**

```diff
--- a/ledgerline/validator/loop.py
+++ b/ledgerline/validator/loop.py
@@ -30,8 +30,12 @@
 from ..protocol.models import build_request, to_body
 from ..protocol.signing import verify_response
 from ..score.aggregate import forget, skills, state_hash, to_dict, update_round
-from ..score.weights import U16_MAX, chain_u16, pool_weights
+from ..score.mechanism import mechanism
+from ..score.payout import run_mechanism
+from ..score.weights import U16_MAX, chain_u16
+from ..score.window import obs_from_record
 from .chain import Chain, Hyper, Neuron, Snapshot
+from .history import History
 from .judge import Judgement, Verify, judge, judge_result
 from .logs import (
     LOG_VERSION,
@@ -44,7 +48,7 @@
     write_leaderboard,
     write_log,
 )
-from .query import Reply, Target, axon_url, run_queries
+from .query import Reply, Target, axon_ip, axon_url, run_queries
 from .randomness import (
     DELTA,
     ZERO32,
@@ -94,6 +98,10 @@
     # One poll (a round, chain calls included) running longer than this exits the process 1
     # (PollWatchdog, review Minor 7). 15 min is five times a worst-case round (~3 min).
     poll_deadline_s: float = 900.0
+    # Plan 3: the formula to switch to (None = keep the state's formula) and coldkeys whose
+    # shared-coldkey hard link is waived. Both are logged in every round.
+    formula: str | None = None
+    coldkey_exempt: frozenset[str] = frozenset()
 
     @property
     def state_path(self) -> Path:
@@ -336,6 +344,8 @@
         """Reads and checks the whole data dir (and public/rounds) before anything else, so
         `validator run` reports a permanent problem (DataError, exit 3) before the expensive
         renderer/OCR start-up. Only a v1 state.json is written here (anchor adoption)."""
+        if cfg.formula is not None:
+            mechanism(cfg.formula)  # unknown formula: ValueError before the data dir is read
         self.cfg, self.chain, self.signer = cfg, chain, signer
         self.make_docs, self.baseline, self.verify = make_docs, baseline, verify
         self.transport = transport
@@ -358,6 +368,10 @@
             raise
         except (ValueError, OSError, EOFError) as e:  # unreadable or corrupt: permanent
             raise DataError(_err(e)) from e
+        # The cluster window (spec §6.5) is rebuilt from this data dir's own round logs; an
+        # unreadable log is left out and named in the error log, never fatal.
+        self.history = History.load(cfg.rounds_dir, self.anchor.to_dict(),
+                                    self.state.last_round)
 
     def _bind_anchor(self) -> None:
         """Refuse a data dir or public/rounds that were not written under the committed anchor
@@ -437,7 +451,14 @@
         judgements, evidence = self._query_and_judge(seed, docs, snap)
         base_runs = [self._baseline(d) for d in docs]
         base = [j for j, _ in base_runs]
-        pre_hash = state_hash(work.score)
+        pre_hash = state_hash(work.score)  # before a formula switch: the previous post_state
+        formula_change = None
+        if self.cfg.formula is not None and self.cfg.formula != work.score.formula:
+            formula_change = {"from": work.score.formula, "to": self.cfg.formula}
+            log.warning("round %d: formula %s -> %s", i, work.score.formula, self.cfg.formula)
+            work.score.formula = self.cfg.formula
+            if not mechanism(self.cfg.formula).clusters:
+                work.score.incumbent = None
 
         agg_error = ""
         try:
@@ -452,13 +473,43 @@
         for hk in list(work.score.miners):
             if hk not in registered:
                 forget(work.score, hk)
-        sh = state_hash(work.score)
         try:
             sk = skills(work.score)
         except (ValueError, TypeError) as e:
             sk = {}
             agg_error = agg_error or _err(e)
-        plan = self._plan_weights(work, snap, hyper, block, agg_error)
+        miners_rec = [{"uid": registered[hk].uid, "hotkey": hk, "coldkey": registered[hk].coldkey,
+                       "axon": registered[hk].axon,
+                       "results": [{**j.to_dict(), **e} for j, e in zip(js, evidence[hk])]}
+                      for hk, js in judgements.items()]
+        docs_rec = [{"doc_id": d.doc_id, "stratum": d.stratum, "schema_id": d.plan.schema_id,
+                     "tier": d.plan.tier, "variant": d.plan.variant,
+                     "defective": d.plan.defective, "image_sha256": d.image_sha256,
+                     "truth_sha256": d.truth_sha256} for d in docs]
+        window_rounds, prior = self.history.window(i)
+        mech_out, mech_error = None, ""
+        if not agg_error:
+            try:
+                cur = obs_from_record(json.loads(canonical_json(
+                    {"round": i, "docs": docs_rec, "miners": miners_rec})))
+                mech_out = run_mechanism(
+                    work.score.formula, {hk: s for hk, s in sk.items() if hk in judgements},
+                    {n["hotkey"]: n["coldkey"] for n in miners_rec}, prior + cur,
+                    work.score.incumbent,
+                    ips={n["hotkey"]: axon_ip(n["axon"]) for n in miners_rec},
+                    coldkey_exempt=self.cfg.coldkey_exempt)
+                if mechanism(work.score.formula).clusters:
+                    work.score.incumbent = mech_out.incumbent
+            except (ValueError, TypeError) as e:
+                mech_error = _err(e)
+                log.error("weight mechanism failed: %s", mech_error)
+        sh = state_hash(work.score)
+        plan = self._plan_weights(work, snap, hyper, block, agg_error or mech_error,
+                                  None if mech_out is None else mech_out.weights)
+        try:
+            params = mechanism(work.score.formula).to_dict()
+        except ValueError:
+            params = None
 
         me = self.signer.hotkey
         record = {
@@ -478,17 +529,20 @@
             "exclude_hotkeys": sorted(self.cfg.exclude_hotkeys),
             "query": {"timeout_s": self.cfg.timeout_s, "per_miner": self.cfg.per_miner,
                       "allow_local": self.cfg.allow_local},
-            "docs": [{"doc_id": d.doc_id, "stratum": d.stratum, "schema_id": d.plan.schema_id,
-                      "tier": d.plan.tier, "variant": d.plan.variant,
-                      "defective": d.plan.defective, "image_sha256": d.image_sha256,
-                      "truth_sha256": d.truth_sha256} for d in docs],
+            # ll-round/3: the metagraph's hotkeys (which state entries are forgotten), the
+            # formula switch, the mechanism's constants and inputs, and its outputs.
+            "registered": sorted(registered),
+            "formula_change": formula_change, "mechanism": params,
+            "coldkey_exempt": sorted(self.cfg.coldkey_exempt),
+            "window_rounds": [*window_rounds, i],
+            "docs": docs_rec,
             # The baseline's raw output per doc, so A_ref is checkable without re-running OCR.
             "baseline": [{**j.to_dict(), "result": r} for j, r in base_runs],
-            "miners": [{"uid": registered[hk].uid, "hotkey": hk, "coldkey": registered[hk].coldkey,
-                        "results": [{**j.to_dict(), **e} for j, e in zip(js, evidence[hk])]}
-                       for hk, js in judgements.items()],
-            "aggregate_error": agg_error, "skills": sk, "pre_state_hash": pre_hash,
-            "post_state": to_dict(work.score), "state_hash": sh,
+            "miners": miners_rec,
+            "aggregate_error": agg_error, "mechanism_error": mech_error, "skills": sk,
+            **(mech_out.log_fields() if mech_out is not None
+               else {"clusters": None, "payout": None}),
+            "pre_state_hash": pre_hash, "post_state": to_dict(work.score), "state_hash": sh,
         }
         journal = {"journal": JOURNAL_VERSION, "round": i, "base_last_round": self.state.last_round,
                    "tempo": hyper.tempo, "weights_version": hyper.weights_version,
@@ -553,6 +607,10 @@
         save_state(self.cfg.state_path, work)
         self.state = work
         self._journal_path(i).unlink(missing_ok=True)
+        try:
+            self.history.add(i, obs_from_record(record))
+        except ValueError as e:  # the log is written: later windows just lack this round
+            log.error("round %d left out of the cluster window: %s", i, _err(e))
         log.info("round %d done: %d miners, commit=%s, weights=%s", i, len(record["miners"]),
                  commit.get("ok"), weights["status"])
         return record
@@ -643,7 +701,7 @@
         return ""
 
     def _plan_weights(self, work: ValidatorState, snap: Snapshot, hyper: Hyper, block: int,
-                      agg_error: str) -> dict[str, Any]:
+                      error: str, weights: dict[str, float] | None) -> dict[str, Any]:
         """Decide this round's weights without touching the chain (journaled before any call)."""
         if work.last_weights_block >= 0 and block - work.last_weights_block < hyper.tempo:
             return {"status": "not_due", "u16": {},
@@ -658,10 +716,10 @@
                     and hk not in self.cfg.exclude_hotkeys)
 
         try:
-            if agg_error:
-                raise ValueError(agg_error)
-            pool = pool_weights({hk: s for hk, s in skills(work.score).items() if eligible(hk)})
-            pairs = sorted((by_hk[hk].uid, w, hk) for hk, w in pool.items() if w > 0)
+            if error or weights is None:
+                raise ValueError(error or "no weights computed")
+            pairs = sorted((by_hk[hk].uid, w, hk) for hk, w in weights.items()
+                           if w > 0 and eligible(hk))
             return self._vector("set", pairs, hyper, self_uid, block)
         except (ValueError, TypeError) as e:
             # Re-submit the previous vector, but only to uids that still belong to the hotkey
```

- [ ] **Step 6: Run the validator tests, then everything**

Run: `uv run pytest tests/validator tests/test_config.py tests/test_cli.py tests/test_deploy_kit.py -q && uv run pytest -q && uv run ruff check ledgerline tests scripts`
Expected: all pass. In particular:
- `test_formula_switch_is_logged_and_versioned`: `pre_state_hash` of the switch round equals the previous `state_hash`; the switch is logged once;
- `test_identical_miners_are_clustered_and_split`: two oracle miners link after 21 shared documents (7 rounds × 3), not after 18, and split the weight 0.5/0.5;
- `test_restart_rebuilds_the_same_window_from_logs` and `test_resumed_journal_logs_the_journaled_clusters` (Review Focus 2);
- `test_upgrade_from_v1_state_and_v2_logs` (Review Focus 3).

- [ ] **Step 7: Commit**

```bash
git add ledgerline/config.py ledgerline/cli.py ledgerline/validator/query.py ledgerline/validator/logs.py ledgerline/validator/loop.py deploy/env/validator.env.example tests/validator/test_loop.py tests/test_config.py tests/validator/test_query.py
git commit -m "feat(validator): run the weight mechanism each round; formula switch; ll-round/3 logs

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 7: Leaderboard cluster column, check_ordering E4 flips to "copies clustered and split", and no unconfirmed vector on not-due rounds

Spec §10 (`/leaderboard`: "cluster membership") and §13 integration row ("copies clustered"). The Plan 2 check printed a NOTE that copies are paid like `vlm`. Plan 3 replaces it with checks that fail unless the mechanism works:
- **E4:** every `copy` and `perturb` miner is in `vlm`'s cluster, and that cluster's members have equal payout weights. A log without clusters (`v1-syn`) makes E4 "not evaluated", which is a violation.
- **E5 (new):** `vlm` and `vlm-b` are never in one cluster. All demo miners share one IP, so this is the live check that IP evidence alone links nobody (Review Focus 1).

The same page carries Plan 2's parked **M6**: a round where weights are not due shows the vector last set (`last_set_u16`, from `state.last_weights`). `state.last_weights` is also updated after a `set_weights` call resumed after a restart, whose outcome is unknown, so the not-due rounds after it showed that vector as set. Fix (D21): `state.json` gains an optional `last_weights_unconfirmed`, written only when true, so existing files and their hashes are unchanged and `STATE_VERSION` stays 1 (as D12). A not-due plan carries `last_set_unconfirmed: true` while it is set, and `chain_weights` then reports `(None, "not_due:unconfirmed")`. The next confirmed set clears it.

**Files:**
- Modify: `ledgerline/validator/logs.py` (`cluster_membership`; `leaderboard_rows` gains `cluster`, `cluster_size`, `winner_pool`; the page gains a Cluster column and the formula; `chain_weights` hides an unconfirmed carried vector)
- Modify: `ledgerline/validator/state.py` (`last_weights_unconfirmed`)
- Modify: `ledgerline/validator/loop.py` (`_plan_weights`, `_set_weights`)
- Modify: `scripts/check_ordering.py`
- Test: `tests/validator/test_logs.py` (append), `tests/test_check_ordering.py`, `tests/validator/test_state.py` (append), `tests/validator/test_loop.py` (append)

**Interfaces:**
- Consumes: the `ll-round/3` fields `formula`, `clusters`, `payout` (Task 6).
- Produces:
  - `cluster_membership(log) -> dict[hotkey, {"cluster": int (1-based), "cluster_size": int, "winner_pool": bool}]`; `{}` for a log without clusters;
  - leaderboard rows: `cluster: int | None`, `cluster_size: int | None`, `winner_pool: bool`. The HTML shows `#k (n members[, winner pool])`, or `—` without clusters. Hotkeys stay HTML-escaped;
  - `check(log, roles) -> list[str]` now also returns `E4: ...` (clusters) and `E5: ...` violations; malformed `clusters` / `payout.weights` are `InputError` (exit 2). `e4_notes` is removed. `main` prints the formula and, per role, the cluster index and payout weight;
  - `ValidatorState.last_weights_unconfirmed: bool = False`: true after a resumed `set_weights` (outcome unknown), false after a confirmed one; `state.json` holds the key only when true, and anything but a boolean is a `ValueError`;
  - a `not_due` weights plan carries `last_set_unconfirmed: true` while the flag is set; `chain_weights` returns `(None, "not_due:unconfirmed")` for it, and the page says the outcome is unknown.

- [ ] **Step 1: Write the failing tests**

Append to `tests/validator/test_logs.py`:

```python
def test_leaderboard_cluster_column(tmp_path):
    """Spec §10: each row names its cluster; logs without clusters show none."""
    log = mk(9, 1)
    assert leaderboard_rows(log)[0]["cluster"] is None  # Plan 2 log
    log["clusters"] = {"clusters": [["5Hb", "5Ha"]], "links": []}
    log["payout"] = {"top": ["5Ha"], "weights": {}}
    from ledgerline.validator.logs import cluster_membership

    assert cluster_membership(log) == {
        "5Hb": {"cluster": 1, "cluster_size": 2, "winner_pool": False},
        "5Ha": {"cluster": 1, "cluster_size": 2, "winner_pool": True}}
    priv, pub = tmp_path / "rounds", tmp_path / "public"
    lg = mk(1, 100)
    hk = lg["miners"][0]["hotkey"]
    lg["formula"] = "v3-syn-hard"
    lg["clusters"] = {"clusters": [[hk, "other"]], "links": []}
    lg["payout"] = {"top": [hk, "other"], "weights": {hk: 0.5, "other": 0.5}}
    write_log(priv, lg)
    publish_due(priv, pub, current_block=10_000, tempo=360)
    write_leaderboard(pub)
    row = json.loads((pub / "leaderboard.json").read_text(encoding="utf-8"))["rows"][0]
    assert (row["cluster"], row["cluster_size"], row["winner_pool"]) == (1, 2, True)
    html = (pub / "index.html").read_text(encoding="utf-8")
    assert "<th>Cluster</th>" in html and "#1 (2 members, winner pool)" in html
    assert "Formula <b>v3-syn-hard</b>" in html


def test_not_due_round_hides_an_unconfirmed_last_set_vector(tmp_path):
    """Plan 2 parked M6: a not-due round carrying the vector of a set_weights call resumed
    after a restart (outcome unknown) shows "not set", not that vector."""
    log = mk(9, 1)
    log["weights"] = {"status": "not_due", "u16": {}, "last_set_u16": {"3": 1234},
                      "last_set_unconfirmed": True}
    assert chain_weights(log) == (None, "not_due:unconfirmed")
    assert leaderboard_rows(log)[0]["weight_u16"] is None
    priv, pub = tmp_path / "rounds", tmp_path / "public"
    lg = mk(1, 100)
    lg["weights"] = log["weights"]
    write_log(priv, lg)
    publish_due(priv, pub, current_block=10_000, tempo=360)
    write_leaderboard(pub)
    html = (pub / "index.html").read_text(encoding="utf-8")
    assert "<b>not_due:unconfirmed</b>" in html and "outcome is unknown" in html
```

Apply to `tests/test_check_ordering.py` (the E4 tests are rewritten for clusters; `CLUSTERED` is the expected Plan 3 shape of a log):

```diff
--- a/tests/test_check_ordering.py
+++ b/tests/test_check_ordering.py
@@ -1,5 +1,6 @@
 # tests/test_check_ordering.py
 # ruff: noqa: C408  (dict(a=...) keeps skill tables readable and the brief tests verbatim)
+import copy
 import importlib.util
 from pathlib import Path
 
@@ -12,8 +13,17 @@
          "f": "oversize", "g": "copy", "h": "perturb"}
 
 
-def log(**sk):
-    return {"round": 7, "skills": sk}
+# Plan 3: the copies (g copy, h perturb) share the vlm miner's (a) cluster and split its weight.
+CLUSTERED = {
+    "formula": "v3-syn-hard",
+    "clusters": {"clusters": [["a", "g", "h"], ["b"], ["c"], ["d"], ["e"], ["f"]], "links": []},
+    "payout": {"weights": {"a": 0.2, "g": 0.2, "h": 0.2, "b": 0.4, "c": 0.0, "d": 0.0, "e": 0.0,
+                           "f": 0.0}, "top": ["a", "g", "h"], "incumbent": "a", "challenge": None},
+}
+
+
+def log(mech=CLUSTERED, **sk):
+    return {"round": 7, "skills": sk, **copy.deepcopy(mech)}
 
 
 def test_expected_ordering_passes():
@@ -23,7 +33,9 @@
 
 def test_violations_are_named():
     sk = dict(a=0.40, b=0.35, c=0.0, d=0.5, e=0.0, f=0.1, g=0.20, h=0.40)
-    v = mod.check(log(**sk), ROLES)
+    lg = log(**sk)
+    lg["clusters"]["clusters"] = [["a", "h"], ["b"], ["c"], ["d"], ["e"], ["f"], ["g"]]
+    v = mod.check(lg, ROLES)
     assert any("E2" in x and "random" in x for x in v)
     assert any("E3" in x for x in v)
     assert any("E4" in x and "copy" in x for x in v)
@@ -45,22 +57,41 @@
     return {**GOOD, **over}
 
 
-def test_e4_violation_is_worded_as_a_defect():
-    # Review I1: a copy diverging from vlm is a proxy/capacity defect, not the Plan 2 gap.
-    v = [x for x in mod.check(log(**sk_with(g=0.10)), ROLES) if "E4" in x]
-    assert v and all("copy diverges from vlm: proxy or capacity failure" in x for x in v)
-    assert not any("not a bug" in x or "Plan 3" in x for x in v)
-
-
-def test_e4_holding_always_notes_the_plan2_gap():
-    note = "E4: copy/perturb are paid like vlm (Plan 2 gap, closed by Plan 3 clustering)"
-    assert mod.e4_notes(ROLES, mod.check(log(**GOOD), ROLES)) == [note]
-    # no note when E4 fails, is not evaluated, or there are no copy/perturb miners
-    assert mod.e4_notes(ROLES, mod.check(log(**sk_with(g=0.1)), ROLES)) == []
-    assert mod.e4_notes(ROLES, mod.check(log(**sk_with(a=0.0)), ROLES)) == []
-    assert mod.e4_notes(ROLES, mod.check(log(a=0.0, b=0.0), ROLES)) == []
-    no_copies = {k: v for k, v in ROLES.items() if v not in ("copy", "perturb")}
-    assert mod.e4_notes(no_copies, []) == []
+def test_e4_holds_when_copies_are_clustered_and_split():
+    assert mod.check(log(**GOOD), ROLES) == []
+
+
+def test_e4_unequal_split_is_a_violation():
+    lg = log(**GOOD)
+    lg["payout"]["weights"]["g"] = 0.25
+    assert any("E4" in x and "not paid equally" in x for x in mod.check(lg, ROLES))
+
+
+def test_e4_not_evaluated_without_clusters():
+    plan2 = {"formula": "v1-syn", "clusters": None, "payout": None}
+    assert mod.check(log(mech=plan2, **GOOD), ROLES) == [
+        "E4: not evaluated: formula v1-syn has no clusters"]
+    assert mod.check({"round": 7, "skills": GOOD}, ROLES) == [  # an ll-round/2 log
+        "E4: not evaluated: formula ? has no clusters"]
+
+
+def test_e5_honest_miners_in_one_cluster():
+    lg = log(**GOOD)
+    lg["clusters"]["clusters"] = [["a", "b", "g", "h"], ["c"], ["d"], ["e"], ["f"]]
+    lg["payout"]["weights"].update(a=0.25, b=0.25, g=0.25, h=0.25)
+    assert mod.check(lg, ROLES) == ["E5: honest miners a and b share a cluster"]
+
+
+def test_malformed_clusters_are_input_errors():
+    for bad in ({"clusters": "x"}, {"clusters": [["a", 3]]}, "x"):
+        lg = log(**GOOD)
+        lg["clusters"] = bad
+        with pytest.raises(mod.InputError):
+            mod.check(lg, ROLES)
+    lg = log(**GOOD)
+    lg["payout"] = {"weights": {"a": "x"}}
+    with pytest.raises(mod.InputError):
+        mod.check(lg, ROLES)
 
 
 @pytest.mark.parametrize("hk", ["c", "e", "f", "d"])
@@ -75,22 +106,15 @@
     assert not any("E2" in x for x in mod.check(log(**sk_with(d=0.34)), ROLES))
 
 
-def test_e4_boundary_exactly_5_percent_passes():
-    s = {"a": 1.0, "b": 0.9, "c": 0.0, "d": 0.0, "e": 0.0, "f": 0.0, "g": 1.05, "h": 0.95}
-    assert mod.check(log(**s), ROLES) == []
-    s["g"] = 1.0501
-    assert any("E4" in x and "copy" in x for x in mod.check(log(**s), ROLES))
-
-
-def test_perturb_fails_e4():
-    v = mod.check(log(**sk_with(h=0.10)), ROLES)
-    assert any("E4" in x and "perturb" in x for x in v)
+def test_perturb_outside_the_vlm_cluster_fails_e4():
+    lg = log(**GOOD)
+    lg["clusters"]["clusters"] = [["a", "g"], ["h"], ["b"], ["c"], ["d"], ["e"], ["f"]]
+    assert any("E4" in x and "perturb" in x for x in mod.check(lg, ROLES))
 
 
 def test_vlm_zero_with_vlm_b_positive():
-    v = mod.check(log(**sk_with(a=0.0)), ROLES)
-    assert not any("E1" in x for x in v)
-    assert any("E4" in x and "not evaluated" in x for x in v)
+    # clusters come from answers, not skill: E4 is still evaluated and holds
+    assert mod.check(log(**sk_with(a=0.0)), ROLES) == []
 
 
 def test_vacuous_ok_is_not_ok():
@@ -138,7 +162,7 @@
 
 
 def _lg(**sk):
-    return {"round": 7, "end_block": 100, "skills": sk or GOOD}
+    return {"round": 7, "end_block": 100, "skills": sk or GOOD, **copy.deepcopy(CLUSTERED)}
 
 
 def _roles(tmp_path, data=ROLES):
@@ -151,17 +175,16 @@
     pub = _publish(tmp_path, _lg())
     assert mod.main(["x", str(pub), str(_roles(tmp_path))]) == 0
     out = capsys.readouterr().out
-    assert "OK" in out
-    assert ("NOTE E4: copy/perturb are paid like vlm (Plan 2 gap, closed by Plan 3 clustering)"
-            in out)
+    assert out.rstrip().endswith("OK") and "formula v3-syn-hard" in out
+    assert "copy      g  skill=0.4000  cluster=#1 weight=0.200000" in out
 
 
 def test_cli_e4_violation_exits_1(tmp_path, capsys):
-    pub = _publish(tmp_path, _lg(**sk_with(g=0.1)))
+    lg = _lg()
+    lg["clusters"]["clusters"] = [["a", "h"], ["g"], ["b"], ["c"], ["d"], ["e"], ["f"]]
+    pub = _publish(tmp_path, lg)
     assert mod.main(["x", str(pub), str(_roles(tmp_path))]) == 1
-    out = capsys.readouterr().out
-    assert "copy diverges from vlm: proxy or capacity failure" in out
-    assert "not a bug" not in out and "NOTE E4" not in out
+    assert "VIOLATION E4: copy g is not in the vlm cluster" in capsys.readouterr().out
 
 
 def test_cli_vacuous_roles_exit_1(tmp_path):
```

Append to `tests/validator/test_state.py` and `tests/validator/test_loop.py` (M6):

```diff
--- a/tests/validator/test_state.py
+++ b/tests/validator/test_state.py
@@ -191,3 +191,17 @@
     d["anchor"] = bad
     with pytest.raises(ValueError, match="state.anchor"):
         state_from_dict(d)
+
+
+def test_last_weights_unconfirmed_is_optional_and_strict():
+    """Plan 2 parked M6: the flag is written only when set, so existing state files are
+    unchanged, and anything but a boolean is refused."""
+    vs = sample()
+    assert "last_weights_unconfirmed" not in state_to_dict(vs)
+    vs.last_weights_unconfirmed = True
+    d = state_to_dict(vs)
+    assert d["last_weights_unconfirmed"] is True
+    assert state_from_dict(d).last_weights_unconfirmed is True
+    d["last_weights_unconfirmed"] = 1
+    with pytest.raises(ValueError, match="boolean"):
+        state_from_dict(d)
```

```diff
--- a/tests/validator/test_loop.py
+++ b/tests/validator/test_loop.py
@@ -1312,3 +1312,40 @@
     assert rec["coldkey_exempt"] == ["ck9"] and rec["mechanism_error"] == ""
     assert rec["mechanism"]["identity_min_docs"] == 20
     assert read_log(cfg.rounds_dir / "round-000001.json.gz") == rec
+
+
+# -- Plan 2 parked M6: a resumed set is carried as unconfirmed ---------------------------------
+
+
+def test_not_due_rounds_after_a_resumed_set_show_no_vector(world):
+    """The vector of a call resumed after a restart (outcome unknown) is not shown as set by
+    the not-due rounds that carry it, across restarts, until a confirmed set replaces it."""
+    from ledgerline.validator.logs import chain_weights, leaderboard_rows
+
+    _net, chain, _cfg, make = world()
+    v = make()
+    real_set = chain.set_weights
+
+    def set_then_die(*a, **k):
+        real_set(*a, **k)
+        raise Crash
+
+    chain.set_weights = set_then_die
+    with pytest.raises(Crash):
+        v.run_round()
+    chain.set_weights = real_set
+    v2 = make()
+    assert v2.run_round()["weights"]["resumed"] is True
+    assert v2.state.last_weights_unconfirmed is True
+    chain.advance(DELTA)
+    rec = make().run_round()  # a restart in between: the flag is in state.json
+    w = rec["weights"]
+    assert w["status"] == "not_due" and w["last_set_u16"] == {"2": 65535}
+    assert w["last_set_unconfirmed"] is True
+    assert chain_weights(rec) == (None, "not_due:unconfirmed")
+    assert leaderboard_rows(rec)[0]["weight_u16"] is None
+    chain.advance(DELTA * 8)  # past the tempo: due again, and this set has a receipt
+    v3_ = make()
+    rec = v3_.run_round()
+    assert rec["weights"]["status"] == "set" and "resumed" not in rec["weights"]
+    assert v3_.state.last_weights_unconfirmed is False
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/validator/test_logs.py tests/test_check_ordering.py tests/validator/test_state.py tests/validator/test_loop.py -q`
Expected: FAIL: `ImportError: cannot import name 'cluster_membership'`, `KeyError: 'cluster'`, E4/E5 assertion failures, `KeyError: 'last_weights_unconfirmed'` (test_state), `AttributeError: 'ValidatorState' object has no attribute 'last_weights_unconfirmed'` (test_loop), and `chain_weights` returning `({'3': 1234}, 'not_due')` (test_logs).

- [ ] **Step 3: Leaderboard and `chain_weights`**

```diff
--- a/ledgerline/validator/logs.py
+++ b/ledgerline/validator/logs.py
@@ -151,7 +160,8 @@
     The vector is returned only when it was actually submitted: a `set`/`fallback` call with a
     receipt, or, in a round where weights were not due, the vector carried from the last set
     (`last_set_u16`). Anything else (an `error`, a `skip:*` plan whose `u16` was never sent, a
-    call resumed after a restart whose outcome is unknown) returns None: "not set".
+    call resumed after a restart whose outcome is unknown, and the not-due rounds that carry
+    such a call's vector, `last_set_unconfirmed`) returns None: "not set".
     """
     w = log.get("weights") or {}
     status = str(w.get("status") or "unknown")
@@ -162,13 +172,25 @@
             return None, f"{status}:unconfirmed"  # sent before a restart; outcome unknown
         return None, f"{status}:no_receipt"
     if status == "not_due" and isinstance(w.get("last_set_u16"), dict):
+        if w.get("last_set_unconfirmed"):
+            return None, f"{status}:unconfirmed"  # carried from a resumed call (Plan 2 M6)
         return dict(w["last_set_u16"]), status
     return None, status
+
+
+def cluster_membership(log: dict[str, Any]) -> dict[str, dict[str, Any]]:
+    """hotkey -> {"cluster": 1-based index, "cluster_size", "winner_pool"} from an ll-round/3
+    log; empty for logs whose formula has no clusters (spec §10 leaderboard column)."""
+    clusters = (log.get("clusters") or {}).get("clusters") or []
+    top = set((log.get("payout") or {}).get("top") or [])
+    return {hk: {"cluster": k, "cluster_size": len(members), "winner_pool": hk in top}
+            for k, members in enumerate(clusters, start=1) for hk in members}
 
 
 def leaderboard_rows(log: dict[str, Any]) -> list[dict[str, Any]]:
     state = log.get("post_state", {}).get("miners", {})
     u16, _ = chain_weights(log)
+    member = cluster_membership(log)
     rows = []
     for m in log.get("miners", []):
         hk = m["hotkey"]
@@ -191,6 +213,10 @@
                 "reasons": dict(
                     Counter(r["reason"].split(":")[0] for r in results if r.get("reason"))
                 ),
+                # None: this round's formula has no clusters (Plan 2 logs, v1-syn)
+                "cluster": member.get(hk, {}).get("cluster"),
+                "cluster_size": member.get(hk, {}).get("cluster_size"),
+                "winner_pool": member.get(hk, {}).get("winner_pool", False),
             }
         )
     rows.sort(key=lambda r: (-r["skill"], r["uid"]))
@@ -215,14 +241,25 @@
         meaning = "submitted on chain"
     elif vector is not None:
         meaning = "not due; the column shows the vector last set"
+    elif weights_status.endswith(":unconfirmed"):
+        meaning = "the last vector was sent just before a restart and its outcome is unknown"
     else:
         meaning = "not set: no weight vector reached the chain in this round"
     atomic_write(
         public_dir / "leaderboard.json",
         canonical_json({"round": log["round"], "weights_status": weights_status, "rows": rows}),
     )
+
+    def cluster_cell(r: dict[str, Any]) -> str:
+        if r["cluster"] is None:
+            return "&mdash;"
+        size = r["cluster_size"]
+        return (f"#{r['cluster']} ({size} member{'s' if size != 1 else ''}"
+                f"{', winner pool' if r['winner_pool'] else ''})")
+
     trs = "".join(
         f"<tr><td>{e(str(r['uid']))}</td><td><code>{e(r['hotkey'])}</code></td>"
+        f"<td>{cluster_cell(r)}</td>"
         f"<td>{r['skill']:.4f}</td><td>{r['ema_syn']:.4f}</td><td>{r['rounds']}</td>"
         f"<td>{'' if r['median_latency_s'] is None else format(r['median_latency_s'], '.1f')}</td>"
         f"<td>{'not set' if r['weight_u16'] is None else r['weight_u16']}</td>"
@@ -240,7 +277,11 @@
         f"(published {PUBLISH_TEMPOS} tempos after it ran, so scores cannot undo "
         "commit-reveal). Skill is relative to the validator's OCR baseline.</p>"
         f"<p>Weights in this round: <b>{e(weights_status)}</b> ({meaning}).</p>"
-        "<table><tr><th>UID</th><th>Hotkey</th><th>Skill</th><th>EMA syn</th><th>Rounds</th>"
+        f"<p>Formula <b>{e(str(log.get('formula', '?')))}</b>. A cluster is a set of hotkeys "
+        "linked by a shared coldkey or by their answers; it is paid as one miner and its "
+        "members split that weight equally.</p>"
+        "<table><tr><th>UID</th><th>Hotkey</th><th>Cluster</th><th>Skill</th><th>EMA syn</th>"
+        "<th>Rounds</th>"
         "<th>Median latency (s)</th><th>Submitted weight (u16; revealed after commit-reveal)</th>"
         "<th>Valid docs</th><th>Reasons</th>"
         f"</tr>{trs}</table><h2>Round logs</h2><p>{links}</p>"
```

- [ ] **Step 4: State and loop (M6)**

```diff
--- a/ledgerline/validator/state.py
+++ b/ledgerline/validator/state.py
@@ -34,6 +34,9 @@
     # The hotkey each weighted uid had when last_weights was set, so a fallback re-submission
     # never pays a recycled uid (spec §4.2: never fall back to unearned weights).
     last_weights_hotkeys: dict[int, str] = field(default_factory=dict)
+    # True when last_weights came from a set_weights call resumed after a restart, whose outcome
+    # is unknown. Not-due rounds then do not show that vector as set (Plan 2 parked M6).
+    last_weights_unconfirmed: bool = False
     last_log_hash: str = "00" * 32
     missed: list[int] = field(default_factory=list)
     # anchor_ref() of the anchor these rounds ran under. Round indices, last_round and the log
@@ -58,6 +61,8 @@
          "last_log_hash": vs.last_log_hash, "missed": list(vs.missed)}
     if vs.anchor is not None:  # unbound states serialise exactly as before the field existed
         d["anchor"] = dict(vs.anchor)
+    if vs.last_weights_unconfirmed:  # optional key, written only when set (same version)
+        d["last_weights_unconfirmed"] = True
     return d
 
 
@@ -109,6 +114,9 @@
             raise ValueError("state: wrong container types")  # noqa: TRY004 - strict ValueError contract
         if len(h) != 64 or any(c not in "0123456789abcdef" for c in h):
             raise ValueError("state.last_log_hash must be 64 lowercase hex chars")
+        unconfirmed = d.get("last_weights_unconfirmed", False)
+        if not isinstance(unconfirmed, bool):
+            raise ValueError("state.last_weights_unconfirmed must be a boolean")  # noqa: TRY004
         weights = {}
         for k, v in lw.items():
             uid = _uid_key(k)
@@ -122,6 +130,7 @@
                                                       d["last_weights_block"], -1),
                               last_weights=weights,
                               last_weights_hotkeys=_uid_hotkeys(d.get("last_weights_hotkeys", {})),
+                              last_weights_unconfirmed=unconfirmed,
                               last_log_hash=h,
                               missed=[_int("missed[]", m, 1) for m in missed],
                               anchor=_anchor_binding(d.get("anchor")))
```

```diff
--- a/ledgerline/validator/loop.py
+++ b/ledgerline/validator/loop.py
@@ -704,8 +704,11 @@
                       error: str, weights: dict[str, float] | None) -> dict[str, Any]:
         """Decide this round's weights without touching the chain (journaled before any call)."""
         if work.last_weights_block >= 0 and block - work.last_weights_block < hyper.tempo:
-            return {"status": "not_due", "u16": {},
+            plan = {"status": "not_due", "u16": {},
                     "last_set_u16": {str(u): w for u, w in sorted(work.last_weights.items())}}
+            if work.last_weights_unconfirmed:  # sent before a restart: outcome unknown (M6)
+                plan["last_set_unconfirmed"] = True
+            return plan
         by_hk = snap.by_hotkey()
         by_uid = {n.uid: n for n in snap.neurons}
         me = self.signer.hotkey
@@ -780,6 +783,7 @@
             work.last_weights_block = plan["block"]
             work.last_weights = {int(u): w for u, w in plan["u16"].items()}
             work.last_weights_hotkeys = {int(u): hk for u, hk in plan["hotkeys"].items()}
+            work.last_weights_unconfirmed = bool(out.get("resumed"))
         return out
 
     # -- loop -------------------------------------------------------------------------------
```

- [ ] **Step 5: check_ordering**

```diff
--- a/scripts/check_ordering.py
+++ b/scripts/check_ordering.py
@@ -23,11 +23,12 @@
 'aggregate_error' it is printed prominently, since E1 then reflects a scoring failure, not
 miner quality.
 
-E4 (copy and perturb each within 5% of vlm) is expected to HOLD in Plan 2: copies are paid
-like the original until Plan 3 adds clustering. That is the known Sybil gap, so whenever E4
-holds and copy/perturb miners exist, a NOTE says so explicitly (an OK must never hide it).
-An E4 violation means a copy diverged from vlm, which is a defect (a proxy timeout, VLM
-capacity, or a perturbation that changes the score), not the clustering gap.
+E4 (Plan 3, spec section 9 "copies clustered and split"): every copy and perturb miner is in
+the vlm miner's cluster, and every member of that cluster has the same payout weight. A log
+whose formula has no clusters (Plan 2's v1-syn) cannot show this: E4 is then "not evaluated",
+a violation, so an OK never hides unclustered copies.
+E5: the honest miners (vlm, vlm-b) are never in one cluster. All demo miners share one IP, so
+this is also the check that IP evidence alone links nobody.
 """
 
 from __future__ import annotations
@@ -45,8 +46,7 @@
 MAX_COMPRESSED = 8 * 1024 * 1024
 MAX_DECOMPRESSED = 64 * 1024 * 1024
 MAX_ROLES = 1024 * 1024
-E4_DEFECT = "copy diverges from vlm: proxy or capacity failure"
-E4_NOTE = "E4: copy/perturb are paid like vlm (Plan 2 gap, closed by Plan 3 clustering)"
+SPLIT_TOL = 1e-12
 
 
 class InputError(ValueError):
@@ -118,27 +118,59 @@
         )
     if any(s != 0.0 for s in by_role.get("oversize", [])):
         out.append("E3: oversize has non-zero skill")
-    ref = max(by_role.get("vlm", [0.0]))
-    if ref <= 0 and (by_role.get("copy") or by_role.get("perturb")):
-        out.append("E4: not evaluated: vlm skill is 0 (or no vlm miner), nothing to compare to")
-    for role in ("copy", "perturb"):
-        out.extend(
-            f"E4: {role} skill {s:.4f} differs from vlm {ref:.4f} by > 5% ({E4_DEFECT})"
-            for s in by_role.get(role, [])
-            if ref > 0 and abs(s - ref) > 0.05 * ref + 1e-12
-        )
+    out.extend(_e4_e5(log, roles))
     return out
 
 
-def e4_notes(roles: dict[str, str], problems: list[str]) -> list[str]:
-    """The Plan 2 Sybil-gap NOTE: printed whenever E4 was evaluated and holds while copy or
-    perturb miners exist, so a clean OK never hides that copies earn full weight."""
-    roles = _check_roles(roles)
-    if not any(r in ("copy", "perturb") for r in roles.values()):
-        return []
-    if any(p.startswith(("E1", "E4")) for p in problems):  # E4 failed or was not evaluated
-        return []
-    return [E4_NOTE]
+def _clusters(log: dict) -> list[list[str]] | None:
+    raw = log.get("clusters")
+    if raw is None:
+        return None
+    groups = raw.get("clusters") if isinstance(raw, dict) else None
+    if not isinstance(groups, list) or not all(
+            isinstance(g, list) and all(isinstance(h, str) for h in g) for g in groups):
+        raise InputError("log 'clusters' is malformed")
+    return groups
+
+
+def _payout_weights(log: dict) -> dict[str, float]:
+    w = (log.get("payout") or {}).get("weights") if isinstance(log.get("payout"), dict) else None
+    if not isinstance(w, dict) or not all(
+            isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)
+            for v in w.values()):
+        raise InputError("log 'payout.weights' is missing or malformed")
+    return {str(k): float(v) for k, v in w.items()}
+
+
+def _e4_e5(log: dict, roles: dict[str, str]) -> list[str]:
+    copies = [hk for hk, r in sorted(roles.items()) if r in ("copy", "perturb")]
+    vlm = [hk for hk, r in sorted(roles.items()) if r == "vlm"]
+    groups = _clusters(log)
+    if groups is None:
+        if not copies:
+            return []
+        return [f"E4: not evaluated: formula {_s(log.get('formula', '?'))} has no clusters"]
+    of = {hk: tuple(g) for g in groups for hk in g}
+    out: list[str] = []
+    if copies and not vlm:
+        out.append("E4: not evaluated: no vlm miner to cluster the copies with")
+    if copies and vlm:
+        home = of.get(vlm[0])
+        weights = _payout_weights(log)
+        for hk in copies:
+            if home is None or hk not in home:
+                out.append(f"E4: {roles[hk]} {_s(hk)} is not in the vlm cluster "
+                           f"{[_s(h) for h in home or ()]}")
+        if home is not None:
+            ws = [weights.get(h, 0.0) for h in home]
+            if max(ws) - min(ws) > SPLIT_TOL:
+                out.append(f"E4: the vlm cluster's members are not paid equally: "
+                           f"{[round(w, 6) for w in ws]}")
+    honest = [hk for hk, r in sorted(roles.items()) if r in HONEST and hk in of]
+    for k, a in enumerate(honest):
+        out.extend(f"E5: honest miners {_s(a)} and {_s(b)} share a cluster"
+                   for b in honest[k + 1:] if of[a] == of[b])
+    return out
 
 
 def _read_capped(path: Path, cap: int, what: str) -> bytes:
@@ -206,7 +238,9 @@
         log = _load_log(Path(argv[1]))
         sk = _skills(log)
         problems = check(log, roles)
-        notes = coverage_notes(log, roles) + e4_notes(roles, problems)
+        notes = coverage_notes(log, roles)
+        member = {hk: k for k, g in enumerate(_clusters(log) or [], start=1) for hk in g}
+        pay = _payout_weights(log) if member else {}
     except InputError as e:
         print(f"error: {e}", file=sys.stderr)
         return 2
@@ -217,8 +251,11 @@
     if log.get("aggregate_error"):
         print(f"WARNING aggregate_error in this round: {_s(log['aggregate_error'])}")
         print("WARNING skills below come from a failed aggregation, not miner quality")
+    print(f"formula {_s(log.get('formula', '?'))}")
     for hk, role in sorted(roles.items(), key=lambda kv: kv[1]):
-        print(f"  {role:9s} {_s(hk)}  skill={sk.get(hk, 0.0):.4f}")
+        extra = (f"  cluster=#{member[hk]} weight={pay.get(hk, 0.0):.6f}" if hk in member
+                 else "")
+        print(f"  {role:9s} {_s(hk)}  skill={sk.get(hk, 0.0):.4f}{extra}")
     for n in notes:
         print("NOTE", n)
     for p in problems:
```

- [ ] **Step 6: Run the tests**

Run: `uv run pytest tests/validator/test_logs.py tests/test_check_ordering.py tests/validator/test_state.py tests/validator/test_loop.py -q && uv run pytest -q && uv run ruff check ledgerline tests scripts`
Expected: all pass. `test_not_due_rounds_carry_last_set_vector` (Plan 2) still passes unchanged: a confirmed set adds no key to the plan.

- [ ] **Step 7: Commit**

```bash
git add ledgerline/validator/logs.py ledgerline/validator/state.py ledgerline/validator/loop.py scripts/check_ordering.py tests/validator/test_logs.py tests/test_check_ordering.py tests/validator/test_state.py tests/validator/test_loop.py
git commit -m "feat: leaderboard cluster column; check_ordering E4 = copies clustered and split, E5;
not-due rounds no longer show an unconfirmed vector (Plan 2 M6)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 8: The chain's weights row and commitment, `_wrap`'s negative paths, and quicknet randomness in FakeChain

Spec §7 step 6 ("compare the u16 weights with the chain's revealed weights") needs a read of `SubtensorModule.Weights`. Step 1 ("verify the hash chain against the committed anchor") needs a read of the validator's commitment, `Commitments.CommitmentOf[netuid][hotkey]`: Plan 2's checks compare a log only with its own anchor, so a forged but self-consistent directory passes them (Plan 2 ledger T20 L152; Task 9 uses this read). Step 1 ("... and the drand pulse") also needs FakeChain to behave like quicknet, where `randomness = sha256(signature)`; Plan 2's FakeChain derived the two independently.

Both storage reads follow the documented `client.query(descriptor, params)` pattern (research/SDK_11_3_8_API.md, "Storage descriptors" and §7 "Read back"), but neither storage item has been probed. `parse_commitment` therefore accepts the documented shape (`{"block", "deposit", "info": {"fields": [...]}}`, one-key field dicts with 0x-hex values) plus two plausible decoder variants (bytes or byte lists; the field list wrapped once more), and raises a `ValueError` naming anything else. Task 11 Step 4 probes both reads read-only on the VPS before anything relies on them.

`_wrap` maps SDK exceptions to typed failures by class name (Plan 2 ledger T7 L76), and only its positive paths were tested. This task pins the negative paths: look-alike names, other exceptions and interrupts propagate unchanged; a typed failure passes through as the same object; a matching name anywhere in the MRO maps, with the cause kept.

**Files:**
- Modify: `ledgerline/validator/chain.py` (`Chain.weights_row`, `parse_weights_row`, `BittensorChain.weights_row`; `Commitment`, `Chain.commitment`, `parse_commitment`, `BittensorChain.commitment`)
- Modify: `ledgerline/validator/fakechain.py` (`_signature`, `drand_randomness` = sha256(signature), `weights_row`, `committer`, `commitment`)
- Test: `tests/validator/test_chain.py` (append)

**Interfaces:**
- Consumes: `chain_u16` (Plan 2).
- Produces:
  - `Chain.weights_row(uid: int) -> dict[int, int]`: the (uid → u16) pairs the chain holds for validator `uid`;
  - `parse_weights_row(v) -> dict[int, int]`: `None`/`[]` → `{}`; anything but a list of (u16, u16) pairs → `ValueError`;
  - `FakeChain.weights_row(uid)`: the last accepted vector through `chain_u16` (commit-reveal is instant in the fake); `FakeChain.drand_pulse(r).randomness == sha256(signature)`;
  - `Commitment(block: int, fields: tuple[tuple[str, bytes], ...])`, fields in the shape `commit` takes (`"Sha256"` / `"Raw"`);
  - `Chain.commitment(hotkey: str) -> Commitment | None`: the hotkey's latest commitment on the subnet (the chain keeps no history); `parse_commitment(v) -> Commitment | None`;
  - `FakeChain.committer: str | None` (the hotkey that signs `commit`; `None` answers any hotkey) and `FakeChain.commitment(hotkey)`: the latest commit at its block.

- [ ] **Step 1: Write the failing tests**

Append to `tests/validator/test_chain.py`:

```python
def test_parse_weights_row():
    from ledgerline.validator.chain import parse_weights_row

    assert parse_weights_row(None) == {} and parse_weights_row([]) == {}
    assert parse_weights_row([(2, 65535), [3, 12]]) == {2: 65535, 3: 12}
    for bad in ("x", [(1,)], [(1, 70000)], [(-1, 5)], [(True, 5)], [(1.0, 5)]):
        with pytest.raises(ValueError):
            parse_weights_row(bad)


def test_fake_chain_weights_row_and_quicknet_randomness():
    import hashlib

    c = FakeChain([Neuron(2, "m2", "c2", None, False, 0.0), Neuron(3, "m3", "c3", None, False,
                                                                     0.0)])
    assert c.weights_row(1) == {}
    c.set_weights([2, 3], [0.75, 0.25], 0)
    assert c.weights_row(1) == {2: 65535, 3: 21845}
    p = c.drand_pulse(5)
    assert p.randomness == hashlib.sha256(p.signature).digest() == c.drand_randomness(5)


def test_parse_commitment():
    from ledgerline.validator.chain import Commitment, parse_commitment

    s0, sched = bytes(range(32)), b"ll1;" + bytes(20)
    want = Commitment(7, (("Sha256", s0), ("Raw", sched), ("Sha256", bytes(32))))
    as_hex = {"block": 7, "deposit": 0, "info": {"fields": [
        {"Sha256": "0x" + s0.hex()}, {"Raw24": "0x" + sched.hex()}, {"Sha256": "0x" + "00" * 32}]}}
    assert parse_commitment(as_hex) == want
    as_bytes = {"block": 7, "info": {"fields": [[
        {"Sha256": s0}, {"Raw24": list(sched)}, {"Sha256": bytes(32)}]]}}  # wrapped once more
    assert parse_commitment(as_bytes) == want
    assert parse_commitment(None) is None
    for bad in ("x", {"block": 7}, {"block": True, "info": as_hex["info"]},
                {"block": 7, "info": {"fields": []}},
                {"block": 7, "info": {"fields": [{"Sha256": "0x00"}]}},  # not 32 bytes
                {"block": 7, "info": {"fields": [{"Raw5": "0x" + sched.hex()}]}},  # N != len
                {"block": 7, "info": {"fields": [{"Sha256": s0, "Raw1": b"x"}]}},
                {"block": 7, "info": {"fields": [{"Sha256": s0.hex()}]}},  # hex without 0x
                {"block": 7, "info": {"fields": [{"TimelockEncrypted": b"x"}]}}):
        with pytest.raises(ValueError):
            parse_commitment(bad)


def test_fake_chain_commitment_is_the_latest_commit_of_its_committer():
    c = _fc()
    assert c.commitment("vali") is None
    c.commit([("Sha256", bytes(32))])
    c.advance(400)
    c.commit([("Sha256", b"\x01" * 32), ("Raw", b"ll1;")])
    got = c.commitment("vali")
    assert got.block == c.block() and got.fields == (("Sha256", b"\x01" * 32), ("Raw", b"ll1;"))
    c.committer = "vali"
    assert c.commitment("vali") == got and c.commitment("someone-else") is None


# -- Review T7 L76: _wrap's negative paths -----------------------------------------------------


def _raiser(e):
    def f():
        raise e
    return f


def test_wrap_leaves_other_errors_alone():
    """Only classes named exactly ChainError or BittensorError (anywhere in the MRO) map to
    ChainRejected. Everything else, including look-alike names, propagates unchanged."""
    class MyChainError(Exception):
        code = "RATE_LIMITED"

    class ChainErrorLike(Exception):
        pass

    for e in (ValueError("v"), KeyError("k"), LookupError("l"), MyChainError("m"),
              ChainErrorLike("c")):
        with pytest.raises(type(e)) as got:
            _wrap(_raiser(e))
        assert got.value is e
    with pytest.raises(KeyboardInterrupt):
        _wrap(_raiser(KeyboardInterrupt()))
    assert _wrap(lambda: 5) == 5


def test_wrap_matches_names_through_the_mro_and_keeps_the_cause():
    class BittensorError(Exception):
        pass

    class ExtrinsicFailed(BittensorError):  # a subclass the SDK might raise
        pass

    class ChainError(Exception):
        code = None

    e = ExtrinsicFailed("NotRegistered")
    with pytest.raises(ChainRejected, match="NotRegistered") as got:
        _wrap(_raiser(e))
    assert got.value.__cause__ is e
    with pytest.raises(ChainRejected, match="no code"):  # code None: the message instead
        _wrap(_raiser(ChainError("no code")))


def test_wrap_passes_typed_failures_through_and_names_empty_os_errors():
    mine = ChainRejected("mine")
    with pytest.raises(ChainRejected) as got:
        _wrap(_raiser(mine))
    assert got.value is mine
    with pytest.raises(ChainUnavailable, match="ConnectionRefusedError"):
        _wrap(_raiser(ConnectionRefusedError()))
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/validator/test_chain.py -q`
Expected: FAIL with `ImportError: cannot import name 'parse_weights_row'` / `'Commitment'`, then `AttributeError: 'FakeChain' object has no attribute 'weights_row'` / `'commitment'`. The three `_wrap` tests pass at once: they pin Plan 2 behaviour, so a later change to `_wrap` that breaks it fails here.

- [ ] **Step 3: Implement**

```diff
--- a/ledgerline/validator/chain.py
+++ b/ledgerline/validator/chain.py
@@ -82,6 +82,16 @@
 
     randomness: bytes
     signature: bytes | None
+
+
+@dataclass(frozen=True)
+class Commitment:
+    """A hotkey's commitment on the subnet as `Commitments.CommitmentOf` holds it: only the
+    latest one, with the block it was stored at. `fields` are (kind, bytes) pairs, kind
+    "Sha256" or "Raw", in the shape `commit` takes."""
+
+    block: int
+    fields: tuple[tuple[str, bytes], ...]
 
 
 class Chain(Protocol):
@@ -93,6 +103,8 @@
     def drand_pulse(self, round_: int) -> Pulse | None: ...
     def commit(self, fields: list[tuple[str, bytes]]) -> Receipt: ...
     def set_weights(self, uids: list[int], weights: list[float], version_key: int) -> Receipt: ...
+    def weights_row(self, uid: int) -> dict[int, int]: ...
+    def commitment(self, hotkey: str) -> Commitment | None: ...
 
 
 def neuron_from(n: Any) -> Neuron:
@@ -151,6 +163,71 @@
     return {"fields": out}
 
 
+def parse_weights_row(v: Any) -> dict[int, int]:
+    """Decoded `SubtensorModule.Weights[netuid][uid]`: the revealed (uid, u16) pairs of one
+    validator. None or empty means no weights. Any other shape is a ValueError naming it."""
+    if v is None:
+        return {}
+    if not isinstance(v, (list, tuple)):
+        raise ValueError(f"unexpected weights row shape: {type(v).__name__}")  # noqa: TRY004
+    out: dict[int, int] = {}
+    for pair in v:
+        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
+            raise ValueError(f"unexpected weights row entry: {pair!r}")
+        uid, w = pair
+        if (not isinstance(uid, int) or not isinstance(w, int) or isinstance(uid, bool)
+                or isinstance(w, bool) or not 0 <= uid <= 65535 or not 0 <= w <= 65535):
+            raise ValueError(f"weights row entry out of range: {pair!r}")
+        out[uid] = w
+    return out
+
+
+def _field_bytes(v: Any) -> bytes:
+    if isinstance(v, (bytes, bytearray)):
+        return bytes(v)
+    if isinstance(v, str) and v.startswith("0x"):
+        return bytes.fromhex(v[2:])
+    if isinstance(v, (list, tuple)) and all(
+            isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 255 for x in v):
+        return bytes(v)
+    raise ValueError(f"unexpected commitment field value: {type(v).__name__}")
+
+
+def parse_commitment(v: Any) -> Commitment | None:
+    """Decoded `Commitments.CommitmentOf[netuid][hotkey]` (research/SDK_11_3_8_API.md §7,
+    "Read back": {"block", "deposit", "info": {"fields": [...]}}), or None when the hotkey has
+    no commitment. A field is a one-key dict, {"Sha256": v} or {"Raw<N>": v}, where v is bytes,
+    "0x" hex or a list of byte values; a field list wrapped in one more list is unwrapped. The
+    read is unprobed until the deploy task's probe, so any other shape is a ValueError naming
+    what it found."""
+    if v is None:
+        return None
+    if not isinstance(v, dict) or not isinstance(v.get("info"), dict):
+        raise ValueError(f"unexpected commitment shape: {type(v).__name__}")  # noqa: TRY004
+    block = v.get("block")
+    if not isinstance(block, int) or isinstance(block, bool) or block < 0:
+        raise ValueError(f"unexpected commitment block: {block!r}")
+    fields = v["info"].get("fields")
+    if (isinstance(fields, (list, tuple)) and len(fields) == 1
+            and isinstance(fields[0], (list, tuple))):
+        fields = fields[0]
+    if not isinstance(fields, (list, tuple)) or not 1 <= len(fields) <= MAX_FIELDS:
+        raise ValueError(f"unexpected commitment fields: {type(fields).__name__}")
+    out = []
+    for f in fields:
+        if not isinstance(f, dict) or len(f) != 1:
+            raise ValueError(f"unexpected commitment field: {f!r}"[:200])
+        ((kind, raw),) = f.items()
+        data = _field_bytes(raw)
+        if kind == "Sha256" and len(data) == 32:
+            out.append(("Sha256", data))
+        elif kind == f"Raw{len(data)}" and 0 < len(data) <= RAW_MAX:
+            out.append(("Raw", data))
+        else:
+            raise ValueError(f"unexpected commitment field {kind!r} of {len(data)} bytes")
+    return Commitment(block, tuple(out))
+
+
 def hyper_from(d: dict[str, Any]) -> Hyper:
     try:
         return Hyper(tempo=int(d["tempo"]), max_weights_limit=int(d["max_weights_limit"]),
@@ -244,6 +321,16 @@
         res = _wrap(go)
         return receipt_from(res)
 
+    def weights_row(self, uid: int) -> dict[int, int]:
+        """The weights the chain holds for validator `uid` (the latest revealed vector)."""
+        return parse_weights_row(_wrap(lambda: self._client.query(
+            self._bt.storage.SubtensorModule.Weights, [self.netuid, uid])))
+
+    def commitment(self, hotkey: str) -> Commitment | None:
+        """`hotkey`'s latest commitment on this subnet (None: it has none). Read-only."""
+        return parse_commitment(_wrap(lambda: self._client.query(
+            self._bt.storage.Commitments.CommitmentOf, [self.netuid, hotkey])))
+
     def set_weights(self, uids: list[int], weights: list[float], version_key: int) -> Receipt:
         intent = self._bt.SetWeights(netuid=self.netuid, uids=list(uids), weights=list(weights),
                                      version_key=version_key)
```

```diff
--- a/ledgerline/validator/fakechain.py
+++ b/ledgerline/validator/fakechain.py
@@ -11,6 +11,7 @@
 from .chain import (
     ChainRejected,
     ChainUnavailable,
+    Commitment,
     Hyper,
     Neuron,
     Pulse,
@@ -33,6 +34,9 @@
                            weights_version=weights_version, commit_reveal_period=2,
                            commit_reveal_enabled=True)
         self.commits: list[tuple[int, list[tuple[str, bytes]]]] = []
+        # The hotkey that signs `commit` (None: any hotkey reads these commits, as in the
+        # single-validator tests).
+        self.committer: str | None = None
         self.weights: list[tuple[int, list[int], list[float], int]] = []
         self.weights_rate_limit = weights_rate_limit
         self.fail_commit = 0
@@ -55,17 +59,22 @@
     def drand_last_round(self) -> int:
         return self._last
 
+    @staticmethod
+    def _signature(round_: int) -> bytes:
+        return hashlib.sha384(b"fake-drand-sig/" + round_.to_bytes(8, "big")).digest()
+
     def drand_randomness(self, round_: int) -> bytes | None:
         if round_ <= 0 or round_ > self._last:
             return None
-        return hashlib.sha256(b"fake-drand/" + round_.to_bytes(8, "big")).digest()
+        # As on drand quicknet: randomness = sha256(signature), so recompute can check it.
+        return hashlib.sha256(self._signature(round_)).digest()
 
     def drand_pulse(self, round_: int) -> Pulse | None:
         # Goes through drand_randomness so tests that patch it affect both.
         r = self.drand_randomness(round_)
         if r is None:
             return None
-        return Pulse(r, hashlib.sha384(b"fake-drand-sig/" + round_.to_bytes(8, "big")).digest())
+        return Pulse(r, self._signature(round_))
 
     def _receipt(self) -> Receipt:
         self._n += 1
@@ -79,6 +88,13 @@
             raise ChainUnavailable("fake rpc dropped (commit)")
         self.commits.append((self._block, list(fields)))
         return self._receipt()
+
+    def commitment(self, hotkey: str) -> Commitment | None:
+        """As `Commitments.CommitmentOf`: the latest commit only, at its block."""
+        if not self.commits or (self.committer is not None and hotkey != self.committer):
+            return None
+        block, fields = self.commits[-1]
+        return Commitment(block, tuple(fields))
 
     def _check_weights(self, uids: list[int], weights: list[float]) -> None:
         if len(uids) != len(weights):
@@ -96,6 +112,14 @@
         if len(out_uids) < self.hyper.min_allowed_weights:
             raise ChainRejected("INVALID_ARGUMENT: fewer than min_allowed_weights")
 
+    def weights_row(self, uid: int) -> dict[int, int]:
+        """Commit-reveal is instant here: the last accepted vector, as the chain stores it."""
+        if not self.weights:
+            return {}
+        _, uids, weights, _ = self.weights[-1]
+        q_uids, q_w = chain_u16(uids, weights, self.hyper.max_weights_limit)
+        return dict(zip(q_uids, q_w))
+
     def set_weights(self, uids: list[int], weights: list[float], version_key: int) -> Receipt:
         if self.fail_weights:
             self.fail_weights -= 1
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest -q && uv run ruff check ledgerline tests`
Expected: all pass. No test depends on FakeChain's old randomness bytes; if one does, it pinned an arbitrary fake value: update the expectation, not the derivation.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/validator/chain.py ledgerline/validator/fakechain.py tests/validator/test_chain.py
git commit -m "feat(chain): read a validator's weights row and commitment; pin _wrap's negative paths;
FakeChain randomness = sha256(signature)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 9: `ledgerline recompute` and the mechanism end to end

Spec §7 steps 1–6; D10, D11, D13, D20. `recompute` reads only the published directory (`public/rounds/*.json.gz` and `index.json`), plus the chain with `--chain`. Each step is a named check, so a reader sees what was verified and what was skipped:

| Check | Compares |
|---|---|
| `hash_chain`, `drand_round`, `drand_randomness`, `seed` | H^i(s_i) = s_0; the anchor's drand round; sha256(signature) = randomness; SHAKE256 seed |
| `chain_validator`, `chain_anchor`, `chain_round`, `chain_link`, `chain_log_hash` (`--chain` only; skipped otherwise, never passed) | the log's validator uid holds its hotkey on chain; the committed s_0 and schedule are the log's anchor; i ≤ the latest committed round j; H^i(s_i) = the **committed** s_0; commitment field 3 when j = i or j = i + 1 with log i+1 published (D20) |
| `prev_log_hash`, `missed` | the previous published log under the same anchor |
| `ground_truth` (and `images`: skipped) | `plan_round` + `build_truth` per logged document |
| `signatures`, `rescore`, `baseline` | every response re-judged from the logged signed body |
| `pre_state_hash`, `formula_change`, `formula`, `aggregate_error`, `registered`, `skills` | the state transition from the previous log's `post_state` |
| `mechanism_params`, `window`, `clusters`, `payout` | `run_mechanism` over the logged `window_rounds`, rebuilt from the published logs |
| `post_state`, `state_hash`, `u16` | the SDK quantization mirror against the logged submitted vector |

`--chain` closes steps 1 and 6. It reads, once and without a wallet, the validator's latest commitment, the hotkey holding its uid and its weights row. The `chain_*` checks then compare step 1 with the chain rather than with the log's own anchor: a forged directory can be self-consistent, but its chain values cannot hash to the committed s_0 without the validator's secret (Plan 2 ledger T20 L152). Without `--round`, it also finds the published round that submitted exactly the on-chain vector. No match is exit 3 ("inconclusive"), because the newest vector usually belongs to a round that is not published yet. With `--round N` it recomputes round N with the chain checks and no row matching.

The round index comes from a published log here, so it is bounded before any hashing (Plan 2 ledger T6 L67): `verify_chain_value` refuses i outside [0, n], recompute refuses i outside (0, anchor.n] and an anchor longer than `CHAIN_N` (`InputError`, exit 2), and `PublishedLogs.get(i)` refuses a file whose `round` is not i (it already checked the sha256 against `index.json`).

**Files:**
- Create: `ledgerline/recompute.py`
- Modify: `ledgerline/validator/randomness.py` (`verify_chain_value` bounded by n; `parse_schedule`)
- Modify: `ledgerline/cli.py` (`cmd_recompute`, `_read_chain`, `_formula_arg`, the `recompute` subcommand)
- Test: `tests/test_mechanism_e2e.py`, `tests/validator/test_randomness.py` (append)

**Interfaces:**
- Consumes:
  - `plan_round`, `build_truth`, `doc_id`, `truth_sha256`, `RenderedDoc` (Plan 1); `judge`, `judge_result`, `Verify`, `Judgement` (Plan 2); `Anchor`, `verify_chain_value`, `derive_seed`, `derive_request_id`; `read_log`, `log_hash`, `log_name`, `chain_weights`, `ON_CHAIN`;
  - `from_dict`, `to_dict`, `state_hash`, `update_round`, `forget`, `skills`; `run_mechanism` (Task 4); `obs_from_record` (Task 1); `load_round_obs` (Task 5); `axon_ip` (Task 6); `chain_u16`; `Chain.weights_row`, `Chain.commitment`, `Commitment` (Task 8); `Chain.snapshot` (Plan 2).
- Produces:
  - `EXIT_OK, EXIT_MISMATCH, EXIT_INPUT, EXIT_INCONCLUSIVE = 0, 1, 2, 3`; `InputError(ValueError)`;
  - `Check(name, ok: bool | None, detail)`, `Report(round, formula, checks, result: MechResult | None, u16)` with `.ok` (no check is `False`) and `.lines()` (ends with `MATCH` or `MISMATCH`);
  - `PublishedLogs(public_dir)` with `.rounds()`, `.get(i)` (sha256-checked against `index.json`, and the file's `round` must be i), `.previous(i, anchor)`;
  - `OnChain(hotkey, commitment: Commitment | None, uid_hotkey: str | None)`: what `--chain` read; `CHAIN_CHECKS` = the five `chain_*` names;
  - `recompute_round(logs, i, *, verify: Verify | None = None, what_if: str | None = None, onchain: OnChain | None = None) -> Report`. `verify=None` takes signature outcomes from the log. `what_if` computes another formula's clusters and u16 for the same round without comparing. `onchain=None` reports every `chain_*` check as skipped. `InputError` when i is outside (0, anchor.n] or anchor.n > `CHAIN_N`;
  - `match_chain(logs, row: dict[int, int], *, verify=None, newest=12, onchain=None) -> (exit code, lines)`;
  - `verify_chain_value(s_i, i, s0, n=CHAIN_N)`: `ValueError` for i outside [0, n]; `parse_schedule(b) -> (r_start, delta, n, i)`, the inverse of `schedule_bytes`;
  - CLI: `ledgerline recompute [--public DIR] [--round N] [--chain] [--what-if FORMULA] [--skip-signatures]`. `--public` defaults to `$LEDGERLINE_PUBLIC_DIR`; `--chain` reads `LEDGERLINE_NETWORK`/`LEDGERLINE_NETUID` like `chain-info` and never loads a wallet.

- [ ] **Step 1: Write the failing end-to-end tests**

Real miner apps and proxies over ASGI, as in `tests/test_network_e2e.py`: an oracle `vlm`, a verbatim `copy` proxy, a `perturb` proxy and an independent `vlm-b` that is wrong on about half the totals, each on its own coldkey, 8 documents a round. After 3 rounds (24 ≥ 20 shared documents) the three copies of `vlm` must be one cluster, paid equally; `vlm-b` stays alone. Then everything is recomputed from the published directory and the FakeChain's commitment, the FakeChain weights row is matched to round 3, a consistent lie is caught, a Plan 2 log is replayed, and the CLI exit codes are pinned. A second validator process with its own secret publishes a fully self-consistent "forged" directory: it passes every check without a chain read and fails exactly `chain_anchor`, `chain_link` and `chain_log_hash` against the first validator's commitment.

```python
# tests/test_mechanism_e2e.py
"""Plan 3 end to end: real miner apps and proxies over ASGI, the v3 mechanism on FakeChain,
then `recompute` from the published logs alone, and the on-chain row matched to its round."""

import copy
import hashlib
import json
from types import SimpleNamespace

import httpx
import pytest

from ledgerline.cli import main
from ledgerline.gen.round import RenderedDoc, build_truth, doc_id, plan_round, truth_sha256
from ledgerline.miner.auth import Authorizer
from ledgerline.miner.backends.adversarial import ProxyBackend
from ledgerline.miner.server import create_app
from ledgerline.protocol.auth import AuthFailed
from ledgerline.protocol.signing import response_message
from ledgerline.recompute import (
    CHAIN_CHECKS,
    EXIT_INCONCLUSIVE,
    EXIT_OK,
    InputError,
    OnChain,
    PublishedLogs,
    match_chain,
    recompute_round,
)
from ledgerline.validator.chain import Commitment, Neuron
from ledgerline.validator.fakechain import FakeChain
from ledgerline.validator.logs import publish_due, read_log, write_log
from ledgerline.validator.loop import Validator, ValidatorConfig, init_validator
from ledgerline.validator.randomness import CHAIN_N, DELTA

TRUTH: dict[bytes, dict] = {}


def make_docs(seed):
    out = []
    for p in plan_round(seed, 8):
        truth = build_truth(p).truth
        did = doc_id(seed, p.doc_idx)
        img = b"img/" + did.encode()
        TRUTH[img] = truth
        out.append(RenderedDoc(did, p, truth, img, "image/png", hashlib.sha256(img).hexdigest(),
                               truth_sha256(truth)))
    return out


class Oracle:
    name = "oracle"

    async def extract(self, job):
        return TRUTH[job.image]


class Sloppy:
    """An independent honest model: right on most documents, a different total on about half."""

    name = "sloppy"

    async def extract(self, job):
        t = copy.deepcopy(TRUTH[job.image])
        if hashlib.sha256(job.image).digest()[0] % 2:
            t["total"] += 1
        return t


class KeyedSigner:
    def __init__(self, hk):
        self.hotkey = hk

    def sign(self, message):
        return hashlib.sha512(self.hotkey.encode() + message).digest()

    def headers(self, *, path, body, receiver):
        mac = hashlib.sha512(self.hotkey.encode() + receiver.encode() + path.encode()
                             + body).hexdigest()
        return {"x-test-sender": self.hotkey, "x-test-receiver": receiver, "x-test-mac": mac}


class HeaderVerifier:
    def __init__(self, me):
        self.me = me

    def claimed_sender(self, headers):
        if headers.get("x-test-receiver") != self.me or not headers.get("x-test-sender"):
            raise AuthFailed("WrongReceiver")
        return headers["x-test-sender"]

    def verify(self, headers, body, *, path):
        sender = self.claimed_sender(headers)
        mac = hashlib.sha512(sender.encode() + self.me.encode() + path.encode()
                             + body).hexdigest()
        if headers.get("x-test-mac") != mac:
            raise AuthFailed("BadSignature")
        return sender


def verify(hk, rid, body, sig):
    return sig == "0x" + hashlib.sha512(hk.encode() + response_message(rid, body)).hexdigest()


class Router(httpx.AsyncBaseTransport):
    def __init__(self):
        self.apps = {}

    async def handle_async_request(self, request):
        return await self.apps[request.url.port].handle_async_request(request)


def fleet(tmp_path, formula="v3-syn-hard"):
    router, up = Router(), "http://127.0.0.1:9002"
    miners = {  # uid: (hotkey, port, backend, allowlist); every miner on its own coldkey
        2: ("vlm", 9002, Oracle(), ["vali", "copy", "perturb"]),
        3: ("copy", 9003, ProxyBackend("copy", up, "vlm", KeyedSigner("copy"),
                                       transport=router), ["vali"]),
        4: ("perturb", 9004, ProxyBackend("perturb", up, "vlm", KeyedSigner("perturb"),
                                          perturb=True, transport=router), ["vali"]),
        5: ("vlm-b", 9005, Sloppy(), ["vali"]),
    }
    neurons = [Neuron(0, "owner", "ck", "127.0.0.1:9000", True, 1e3),
               Neuron(1, "vali", "ck", None, True, 1e3)]
    for uid, (hk, port, backend, allow) in miners.items():
        router.apps[port] = httpx.ASGITransport(app=create_app(
            backend=backend, verifier=HeaderVerifier(hk), authorizer=Authorizer(allow),
            signer=KeyedSigner(hk)))
        neurons.append(Neuron(uid, hk, f"ck-{hk}", f"127.0.0.1:{port}", False, 0.0))
    chain = FakeChain(neurons, tempo=10)
    cfg = ValidatorConfig(data_dir=tmp_path / "data", public_dir=tmp_path / "public",
                          allow_local=True, timeout_s=10.0, formula=formula)
    init_validator(cfg, chain)
    chain.advance(DELTA)
    v = Validator(cfg, chain, KeyedSigner("vali"), make_docs, lambda img, sid: {},
                  verify=verify, transport=router)
    return v, chain, cfg


def test_copies_cluster_split_and_recompute(tmp_path):
    v, chain, cfg = fleet(tmp_path)
    recs = []
    for _ in range(3):
        recs.append(v.run_round())
        chain.advance(DELTA)
    assert recs[0]["formula_change"] == {"from": "v1-syn", "to": "v3-syn-hard"}
    # 16 shared documents after round 2 (< 20): nobody is linked yet
    assert all(len(c) == 1 for c in recs[1]["clusters"]["clusters"])
    last = recs[2]
    assert last["clusters"]["clusters"] == [["copy", "perturb", "vlm"], ["vlm-b"]]
    assert {lk["kind"] for lk in last["clusters"]["links"]} == {"identity"}
    w = last["payout"]["weights"]
    assert w["copy"] == w["perturb"] == w["vlm"] and w["vlm"] * 3 > w["vlm-b"]
    assert last["payout"]["top"] == ["copy", "perturb", "vlm"]

    # Everything below reads only the published directory.
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    logs = PublishedLogs(cfg.public_dir)
    assert logs.rounds() == [1, 2, 3]
    onchain = OnChain("vali", chain.commitment("vali"), "vali")  # what --chain reads
    for i in (1, 2, 3):
        rep = recompute_round(logs, i, verify=verify, onchain=onchain)
        assert rep.ok, "\n".join(rep.lines())
        # The latest commitment is round 3's: its field 3 speaks about rounds 3 and 2 only.
        skipped = [c.name for c in rep.checks if c.ok is None]
        assert skipped == (["chain_log_hash"] if i == 1 else []) + ["images"]
    code, lines = match_chain(logs, chain.weights_row(1), verify=verify, onchain=onchain)
    assert code == EXIT_OK and lines[0] == "on-chain row = round 3's submitted u16 (set)"
    assert match_chain(logs, {7: 1}, verify=verify)[0] == EXIT_INCONCLUSIVE


def test_what_if_v1_pays_copies_in_full(tmp_path):
    v, chain, cfg = fleet(tmp_path)
    for _ in range(3):
        v.run_round()
        chain.advance(DELTA)
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    rep = recompute_round(PublishedLogs(cfg.public_dir), 3, verify=verify, what_if="v1-syn")
    assert rep.result.clustering is None
    assert rep.u16["2"] == rep.u16["3"] == rep.u16["4"] == 65535


def published_on(tmp_path, n=3, formula="v3-syn-hard"):
    """n rounds, all published: the public dir and the FakeChain its validator committed to."""
    v, chain, cfg = fleet(tmp_path, formula)
    for _ in range(n):
        v.run_round()
        chain.advance(DELTA)
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    return cfg.public_dir, chain


def published(tmp_path, n=3, formula="v3-syn-hard"):
    return published_on(tmp_path, n, formula)[0]


def rewrite(pub, i, edit):
    """A validator that lies consistently: the log is changed AND its published hash with it."""
    lg = read_log(pub / "rounds" / f"round-{i:06d}.json.gz")
    edit(lg)
    write_log(pub / "rounds", lg)


def test_recompute_catches_a_consistent_lie(tmp_path):
    pub = published(tmp_path)

    def pay_the_copy_more(lg):
        lg["payout"]["weights"]["copy"] += 0.01

    rewrite(pub, 3, pay_the_copy_more)
    rep = recompute_round(PublishedLogs(pub), 3, verify=verify)
    assert not rep.ok and [c.name for c in rep.checks if c.ok is False] == ["payout"]


def test_recompute_replays_ll_round_2_log(tmp_path):
    """Review Focus 3: a Plan 2 log (no registered/window/clusters fields) still recomputes."""
    pub = published(tmp_path, n=2, formula=None)
    plan3 = ("registered", "formula_change", "mechanism", "coldkey_exempt", "window_rounds",
             "mechanism_error", "clusters", "payout")

    def to_v2(lg):
        for k in plan3:
            del lg[k]
        lg["version"] = "ll-round/2"
        for m in lg["miners"]:
            del m["axon"]

    rewrite(pub, 2, to_v2)
    logs = PublishedLogs(pub)
    rep = recompute_round(logs, 2, verify=verify)
    assert rep.ok, rep.lines()
    assert any(c.name == "registered" and c.ok is None for c in rep.checks)
    what_if = recompute_round(logs, 2, verify=verify, what_if="v3-syn-hard")
    assert what_if.result.clustering is not None and what_if.u16


def test_recompute_cli_exit_codes(tmp_path, capsys):
    pub = published(tmp_path)
    base = ["recompute", "--public", str(pub), "--skip-signatures"]
    assert main([*base, "--round", "3"]) == 0
    assert capsys.readouterr().out.rstrip().endswith("MATCH")
    assert main([*base, "--round", "3", "--what-if", "v1-syn"]) == 0
    assert main([*base, "--round", "9"]) == 2
    assert main(["recompute", "--public", str(tmp_path / "none"), "--skip-signatures"]) == 2
    rewrite(pub, 3, lambda lg: lg["skills"].update(copy=0.5))
    assert main([*base, "--round", "3"]) == 1
    assert "FAIL skills" in capsys.readouterr().out


# -- Spec §7 step 1 against the chain (review T20 L152, T6 L67) ------------------------------


def test_a_self_consistent_forged_directory_fails_only_against_the_chain(tmp_path):
    """A directory published by another validator process (its own secret, committed on
    another chain) passes every self-consistency check. Only the chain checks catch it, and
    without a chain read they are skipped, never passed."""
    _real, chain = published_on(tmp_path / "real")
    logs = PublishedLogs(published(tmp_path / "forged"))
    alone = recompute_round(logs, 3, verify=verify)
    assert alone.ok and [c.name for c in alone.checks if c.ok is None] == [*CHAIN_CHECKS,
                                                                            "images"]
    rep = recompute_round(logs, 3, verify=verify,
                          onchain=OnChain("vali", chain.commitment("vali"), "vali"))
    assert not rep.ok
    assert [c.name for c in rep.checks if c.ok is False] == [
        "chain_anchor", "chain_link", "chain_log_hash"]
    assert rep.lines()[-1] == "MISMATCH"


def test_chain_checks_name_what_the_chain_cannot_vouch_for(tmp_path):
    pub, chain = published_on(tmp_path)
    logs = PublishedLogs(pub)
    latest = chain.commitment("vali")

    def outcome(i, onchain):
        rep = recompute_round(logs, i, verify=verify, onchain=onchain)
        return {c.name: c.ok for c in rep.checks if c.name in CHAIN_CHECKS}

    ok = dict.fromkeys(CHAIN_CHECKS, True)
    assert outcome(3, OnChain("vali", latest, "vali")) == ok
    # The read was for another hotkey: nothing else is compared.
    assert outcome(3, OnChain("owner", latest, "vali")) == {
        "chain_validator": False, **dict.fromkeys(CHAIN_CHECKS[1:])}
    # The logged uid is held by another hotkey now.
    assert outcome(3, OnChain("vali", latest, "owner")) == {**ok, "chain_validator": False}
    # No commitment at all.
    assert outcome(3, OnChain("vali", None, "vali")) == {
        "chain_validator": True, "chain_anchor": False, **dict.fromkeys(CHAIN_CHECKS[2:])}
    # The latest commitment is older than the round (round 2's commit, read for round 3).
    block, fields = chain.commits[-2]
    assert outcome(3, OnChain("vali", Commitment(block, tuple(fields)), "vali")) == {
        **ok, "chain_round": False, "chain_log_hash": None}
    # Round 3 is the latest commitment, but it is not published: round 2 cannot be bound.
    del logs.index["3"]
    assert outcome(2, OnChain("vali", latest, "vali")) == {**ok, "chain_log_hash": None}


def test_recompute_refuses_a_swapped_file_and_an_unbounded_round(tmp_path):
    """Review T6 L67: a file must hold the round it is published as, and the round index is
    bounded by the logged anchor's chain length before any hashing."""
    pub = published(tmp_path)
    rewrite(pub, 2, lambda lg: lg["anchor"].update(n=1))
    with pytest.raises(InputError, match="outside the logged anchor's chain"):
        recompute_round(PublishedLogs(pub), 2, verify=verify)
    rewrite(pub, 2, lambda lg: lg["anchor"].update(n=CHAIN_N + 1))
    with pytest.raises(InputError, match="at most 10000"):
        recompute_round(PublishedLogs(pub), 2, verify=verify)
    rounds = pub / "rounds"
    index = json.loads((rounds / "index.json").read_text(encoding="utf-8"))
    (rounds / "round-000003.json.gz").write_bytes((rounds / "round-000002.json.gz").read_bytes())
    index["3"] = index["2"]
    (rounds / "index.json").write_text(json.dumps(index), encoding="utf-8")
    with pytest.raises(InputError, match="holds round 2"):
        PublishedLogs(pub).get(3)


def test_recompute_cli_chain_reads_the_commitment(tmp_path, monkeypatch, capsys):
    import ledgerline.cli as cli_mod
    from ledgerline.validator import chain as chain_mod

    pub, chain = published_on(tmp_path)
    chain.close = lambda: None
    monkeypatch.setattr(chain_mod, "BittensorChain", lambda network, netuid, wallet: chain)
    monkeypatch.setattr(cli_mod, "validator_settings",
                        lambda env: SimpleNamespace(network="test", netuid=697))
    base = ["recompute", "--public", str(pub), "--skip-signatures", "--chain"]
    assert main(base) == 0
    out = capsys.readouterr().out
    assert "on-chain row = round 3's submitted u16 (set)" in out and "ok   chain_link" in out
    assert main([*base, "--round", "2"]) == 0  # --round: that round, no row matching
    out = capsys.readouterr().out
    assert "on-chain row" not in out and "ok   chain_log_hash: round 3" in out
    chain.committer = "someone-else"  # the validator's hotkey has no commitment
    assert main([*base, "--round", "2"]) == 1
    assert "FAIL chain_anchor: vali: no commitment on chain" in capsys.readouterr().out
```

Append to `tests/validator/test_randomness.py`:

```diff
--- a/tests/validator/test_randomness.py
+++ b/tests/validator/test_randomness.py
@@ -108,3 +108,26 @@
     r1 = derive_request_id(seed, "doc1", "hkA")
     assert r1 == derive_request_id(seed, "doc1", "hkA") and len(r1) == 32
     assert r1 != derive_request_id(seed, "doc1", "hkB") != derive_request_id(seed, "doc2", "hkA")
+
+
+def test_verify_chain_value_bounds_the_index():
+    """Review T6 L67: recompute takes i from a published log, so the work is bounded by n."""
+    a = make_anchor(X, r_start=1000, n=16)
+    assert verify_chain_value(chain_value(X, 16, 16), 16, a.s0, 16)
+    for bad in (-1, 17, 2**40, True, 1.0):
+        with pytest.raises(ValueError):
+            verify_chain_value(a.s0, bad, a.s0, 16)
+    with pytest.raises(ValueError):
+        verify_chain_value(a.s0, CHAIN_N + 1, a.s0)  # default n = CHAIN_N
+
+
+def test_parse_schedule_inverts_schedule_bytes():
+    from ledgerline.validator.randomness import parse_schedule
+
+    a = make_anchor(X, r_start=2**40 + 3, delta=600)
+    assert parse_schedule(schedule_bytes(a, 42)) == (2**40 + 3, 600, CHAIN_N, 42)
+    assert parse_schedule(commitment_fields(a, 7, ZERO32, ZERO32)[1][1])[3] == 7
+    one = schedule_bytes(a, 1)
+    for bad in (b"", b"ll2;" + bytes(20), one[:-1], one + b"x", "ll1;"):
+        with pytest.raises(ValueError):
+            parse_schedule(bad)
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/test_mechanism_e2e.py tests/validator/test_randomness.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.recompute'`, `TypeError: verify_chain_value() takes 3 positional arguments but 4 were given` and `ImportError: cannot import name 'parse_schedule'`.

- [ ] **Step 3: Implement `recompute`**

The bound and the schedule parser first:

```diff
--- a/ledgerline/validator/randomness.py
+++ b/ledgerline/validator/randomness.py
@@ -91,7 +91,11 @@
     return Anchor(s0=chain_value(x, 0, n), r_start=r_start, delta=delta, n=n)
 
 
-def verify_chain_value(s_i: bytes, i: int, s0: bytes) -> bool:
+def verify_chain_value(s_i: bytes, i: int, s0: bytes, n: int = CHAIN_N) -> bool:
+    """H^i(s_i) == s0. The work is i hashes, so i must lie in [0, n] (review T6 L67:
+    `recompute` takes i from a published log); anything else is a ValueError."""
+    _uint("chain length", n, 1, 2**32 - 1)
+    _uint("round index", i, 0, n)
     v = s_i
     for _ in range(i):
         v = _h(v)
@@ -110,6 +114,15 @@
             + anchor.n.to_bytes(4, "big") + i.to_bytes(4, "big"))
 
 
+def parse_schedule(b: bytes) -> tuple[int, int, int, int]:
+    """Inverse of schedule_bytes: (r_start, delta, n, i). ValueError for anything else."""
+    t = len(SCHEDULE_TAG)
+    if not isinstance(b, bytes) or len(b) != t + 20 or not b.startswith(SCHEDULE_TAG):
+        raise ValueError("not a ledgerline schedule field")
+    return (int.from_bytes(b[t:t + 8], "big"), int.from_bytes(b[t + 8:t + 12], "big"),
+            int.from_bytes(b[t + 12:t + 16], "big"), int.from_bytes(b[t + 16:t + 20], "big"))
+
+
 def commitment_fields(anchor: Anchor, i: int, prev_log_hash: bytes,
                       state_hash: bytes) -> list[tuple[str, bytes]]:
     if len(prev_log_hash) != 32 or len(state_hash) != 32:
```

Then the module:

```python
"""`ledgerline recompute`: replay a published round log into the same weights (spec §7).

Inputs are the published logs only (public/rounds/*.json.gz + index.json). For round i:
1. the hash chain (H^i(s_i) = s_0), the drand round, randomness = sha256(signature) (quicknet)
   and the seed; the link to the previous published log (prev_log_hash) and the missed list;
2. the synthetic ground truth, regenerated from the seed (images are not re-rendered: that
   needs the logged Chromium build);
3. every response: request id, signature (unless skipped) and score, re-judged from the logged
   signed body;
4. the state transition from the previous log's post_state: the formula switch, the EMAs, the
   forgotten hotkeys, the skills;
5. the weight mechanism over the logged window_rounds (clusters, challenger, payout);
6. the u16 vector the validator submitted, through the SDK quantization mirror.

Each step is a named check; any mismatch exits 1. `--chain` adds what only the chain can say.
Step 1 is checked against the validator's on-chain commitment, not only against the log's own
anchor: a forged directory can be self-consistent, but its chain values cannot hash to the
committed s_0 (`chain_*` checks; skipped, never passed, without a chain read). Without
`--round`, it also finds the published round whose submitted vector the chain holds now (the
chain keeps only the latest revealed vector, so no match among published rounds is
"inconclusive", exit 3, never a pass).
"""

from __future__ import annotations

import base64
import dataclasses
import hashlib
import json
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .gen.round import RenderedDoc, build_truth, doc_id, plan_round, truth_sha256
from .score.aggregate import (
    ScoreState,
    forget,
    from_dict,
    skills,
    state_hash,
    to_dict,
    update_round,
)
from .score.mechanism import mechanism
from .score.payout import MechResult, run_mechanism
from .score.weights import chain_u16
from .score.window import obs_from_record
from .validator.chain import Commitment
from .validator.history import load_round_obs
from .validator.judge import Judgement, Verify, judge, judge_result
from .validator.logs import ON_CHAIN, chain_weights, log_hash, log_name, read_log
from .validator.query import Reply, axon_ip
from .validator.randomness import (
    CHAIN_N,
    Anchor,
    derive_request_id,
    derive_seed,
    parse_schedule,
    verify_chain_value,
)

EXIT_OK, EXIT_MISMATCH, EXIT_INPUT, EXIT_INCONCLUSIVE = 0, 1, 2, 3
_COMPARED = ("score", "valid", "reason", "field_values", "header", "f1_rows")
CHAIN_CHECKS = ("chain_validator", "chain_anchor", "chain_round", "chain_link",
                "chain_log_hash")


class InputError(ValueError):
    """A published log is missing, unreadable, tampered with, or too old to recompute."""


@dataclass
class Check:
    name: str
    ok: bool | None  # None: skipped (the detail says why)
    detail: str = ""


@dataclass
class Report:
    round: int
    formula: str
    checks: list[Check] = field(default_factory=list)
    result: MechResult | None = None
    u16: dict[str, int] | None = None

    @property
    def ok(self) -> bool:
        return all(c.ok is not False for c in self.checks)

    def add(self, name: str, ok: bool | None, detail: str = "") -> None:
        self.checks.append(Check(name, ok, detail))

    def lines(self) -> list[str]:
        mark = {True: "ok  ", False: "FAIL", None: "skip"}
        out = [f"round {self.round} formula {self.formula}"]
        out += [f"  {mark[c.ok]} {c.name}{': ' + c.detail if c.detail else ''}"
                for c in self.checks]
        if self.result is not None and self.result.clustering is not None:
            for c in self.result.clustering.clusters:
                pool = "  <- winner pool" if c == self.result.top else ""
                out.append(f"  cluster {list(c)}{pool}")
        if self.u16 is not None:
            out.append(f"  u16 {json.dumps(self.u16, sort_keys=True)}")
        out.append("MATCH" if self.ok else "MISMATCH")
        return out


@dataclass(frozen=True)
class OnChain:
    """What `recompute --chain` read, once: the latest commitment of `hotkey` (None: it has
    none) and the hotkey that holds the logged validator uid now (None: nobody)."""

    hotkey: str
    commitment: Commitment | None
    uid_hotkey: str | None


class PublishedLogs:
    def __init__(self, public_dir: Path) -> None:
        self.rounds_dir = Path(public_dir) / "rounds"
        p = self.rounds_dir / "index.json"
        try:
            index = json.loads(p.read_bytes())
        except (OSError, ValueError) as e:
            raise InputError(f"no readable published index at {p}: {type(e).__name__}") from e
        if not isinstance(index, dict):
            raise InputError(f"{p} is not an object")
        self.index = index
        self._cache: dict[int, dict[str, Any]] = {}

    def rounds(self) -> list[int]:
        return sorted(int(i) for i in self.index)

    def get(self, i: int) -> dict[str, Any]:
        if i not in self._cache:
            meta = self.index.get(str(i))
            if not isinstance(meta, dict):
                raise InputError(f"round {i} is not published")
            try:
                lg = read_log(self.rounds_dir / log_name(i))
            except (OSError, EOFError, ValueError, zlib.error) as e:
                raise InputError(f"round {i}: unreadable log ({type(e).__name__})") from e
            if not isinstance(lg, dict) or log_hash(lg) != meta.get("sha256"):
                raise InputError(f"round {i}: log does not match its published sha256")
            if type(lg.get("round")) is not int or lg["round"] != i:  # review T6 L67
                raise InputError(f"round {i}: the published file holds round {lg.get('round')!r}")
            self._cache[i] = lg
        return self._cache[i]

    def previous(self, i: int, anchor: dict[str, Any]) -> int | None:
        """The last published round before i under the same anchor."""
        for j in reversed([j for j in self.rounds() if j < i]):
            if self.get(j).get("anchor") == anchor:
                return j
        return None


def _trust_logged_signature(reason: str) -> Verify:
    return lambda _hk, _rid, _body, _sig: reason != "bad_signature"


def _docs(lg: dict[str, Any], seed: bytes, rep: Report) -> dict[str, RenderedDoc]:
    docs, bad = {}, []
    for p, d in zip(plan_round(seed, len(lg["docs"])), lg["docs"], strict=True):
        truth = build_truth(p).truth
        did = doc_id(seed, p.doc_idx)
        if (did, p.schema_id, p.tier, truth_sha256(truth)) != (
                d["doc_id"], d["schema_id"], d["tier"], d["truth_sha256"]):
            bad.append(d["doc_id"])
        docs[d["doc_id"]] = RenderedDoc(d["doc_id"], p, truth, b"", "image/png",
                                        d["image_sha256"], truth_sha256(truth),
                                        d.get("stratum", "syn"))
    rep.add("ground_truth", not bad, f"differs for {bad}" if bad else f"{len(docs)} documents")
    rep.add("images", None, "not re-rendered (needs the logged Chromium build)")
    return docs


def _rejudge(lg: dict[str, Any], seed: bytes, docs: dict[str, RenderedDoc],
             verify: Verify | None, rep: Report) -> dict[str, list[Judgement]]:
    timeout = float((lg.get("query") or {}).get("timeout_s", 20.0))
    out: dict[str, list[Judgement]] = {}
    bad: list[str] = []
    for m in lg["miners"]:
        hk, js = m["hotkey"], []
        for r in m["results"]:
            d = docs[r["doc_id"]]
            rid = derive_request_id(seed, d.doc_id, hk)
            body = None if r.get("body_b64") is None else base64.b64decode(r["body_b64"])
            reply = Reply(body, r.get("sig"), r.get("status"), float(r["latency_s"]),
                          "" if body is not None else r["reason"])
            j = judge(d, hk, rid, reply, timeout_s=timeout,
                      verify=verify or _trust_logged_signature(r["reason"]))
            if rid != r["request_id"] or any(getattr(j, k) != r[k] for k in _COMPARED):
                bad.append(f"{hk}/{d.doc_id[:8]}")
            js.append(j)
        out[hk] = js
    rep.add("signatures", None if verify is None else not any(
        "bad_signature" in b for b in bad),
        "not verified: outcome taken from the log (--skip-signatures)" if verify is None
        else "sr25519 verified")
    rep.add("rescore", not bad, f"differs for {bad[:5]}" if bad else
            f"{sum(len(v) for v in out.values())} responses")
    return out


def _baseline(lg: dict[str, Any], docs: dict[str, RenderedDoc], rep: Report) -> list[Judgement]:
    out, bad = [], []
    for b in lg["baseline"]:
        d = docs[b["doc_id"]]
        if b["reason"] == "baseline_error":
            j = dataclasses.replace(judge_result(d, "baseline", "", None), reason="baseline_error")
        else:
            j = judge_result(d, "baseline", "", b["result"])
        if (j.score, j.valid, j.reason) != (b["score"], b["valid"], b["reason"]):
            bad.append(d.doc_id[:8])
        out.append(j)
    rep.add("baseline", not bad, f"differs for {bad}" if bad else "")
    return out


def _window(logs: PublishedLogs, lg: dict[str, Any], i: int, size: int, rep: Report) -> list:
    wr = lg.get("window_rounds")
    published = [j for j in logs.rounds() if i - size < j < i]
    if wr is None:  # ll-round/2 (what-if only): every published round in range
        wr = [*published, i]
    prior = [j for j in wr if j != i]
    ok = wr[-1:] == [i] and all(i - size < j < i for j in prior)
    obs, problems = load_round_obs(logs.rounds_dir, lg["anchor"], prior)
    unused = sorted(set(published) - set(prior))
    rep.add("window", ok and not problems,
            f"unreadable {problems}" if problems else
            f"rounds {prior[:1]}..{prior[-1:]} ({len(prior)})"
            + (f"; published but unused by the validator: {unused}" if unused else ""))
    return [o for j in sorted(obs) for o in obs[j]] + obs_from_record(lg)


def recompute_round(logs: PublishedLogs, i: int, *, verify: Verify | None = None,
                    what_if: str | None = None, onchain: OnChain | None = None) -> Report:
    lg = logs.get(i)
    if "hyper" not in lg or "validator" not in lg:
        raise InputError(f"round {i}: {lg.get('version')} logs lack the recompute inputs")
    try:
        return _recompute(logs, i, lg, verify, what_if, onchain)
    except (KeyError, TypeError, AttributeError) as e:
        raise InputError(f"round {i}: malformed log ({type(e).__name__}: {e})") from e


def _recompute(logs: PublishedLogs, i: int, lg: dict[str, Any], verify: Verify | None,
               what_if: str | None, onchain: OnChain | None) -> Report:
    rep = Report(i, what_if or lg["formula"])
    anchor = Anchor.from_dict(lg["anchor"])
    if anchor.n > CHAIN_N or not 0 < i <= anchor.n:  # review T6 L67: bounded hashing work
        raise InputError(f"round {i} is outside the logged anchor's chain (n = {anchor.n}; "
                         f"ledgerline anchors have at most {CHAIN_N})")
    s_i, rnd = bytes.fromhex(lg["chain_value"]), bytes.fromhex(lg["drand_randomness"])
    rep.add("hash_chain", verify_chain_value(s_i, i, anchor.s0, anchor.n))
    _chain_checks(logs, i, lg, anchor, s_i, onchain, rep)
    rep.add("drand_round", lg["drand_round"] == anchor.drand_round(i))
    sig = lg.get("drand_signature")
    rep.add("drand_randomness", None if sig is None else
            hashlib.sha256(bytes.fromhex(sig)).digest() == rnd,
            "no signature logged" if sig is None else "sha256(signature)")
    seed = derive_seed(s_i, rnd)
    rep.add("seed", seed.hex() == lg["seed"])
    prev = logs.previous(i, lg["anchor"])
    rep.add("prev_log_hash", lg["prev_log_hash"] == ("00" * 32 if prev is None else
                                                     logs.index[str(prev)]["sha256"]))
    rep.add("missed", lg["missed"] == list(range((prev or 0) + 1, i)))

    docs = _docs(lg, seed, rep)
    judged = _rejudge(lg, seed, docs, verify, rep)
    base = _baseline(lg, docs, rep)

    state = ScoreState() if prev is None else from_dict(logs.get(prev)["post_state"])
    rep.add("pre_state_hash", state_hash(state) == lg["pre_state_hash"])
    change = lg.get("formula_change")
    if change:
        rep.add("formula_change", change["from"] == state.formula, f"{change}")
        state.formula = change["to"]
    if what_if:
        state.formula = what_if
    if (change or what_if) and not mechanism(state.formula).clusters:
        state.incumbent = None
    if not what_if:
        rep.add("formula", state.formula == lg["formula"])

    strata = {d: docs[d].stratum for d in docs}
    agg_error = ""
    try:
        update_round(
            state,
            {hk: _by_stratum(js, strata, lambda j: j.score) for hk, js in judged.items()},
            {hk: [j.latency_s for j in js] for hk, js in judged.items()},
            _by_stratum(base, strata, lambda j: j.score))
    except (ValueError, TypeError) as e:
        agg_error = f"{type(e).__name__}: {e}"
    rep.add("aggregate_error", bool(agg_error) == bool(lg["aggregate_error"]), agg_error)
    if "registered" in lg:
        gone = [hk for hk in state.miners if hk not in set(lg["registered"])]
    else:
        gone = [hk for hk in state.miners if hk not in lg["post_state"]["miners"]]
        rep.add("registered", None, f"{lg.get('version')}: forget set taken from post_state")
    for hk in gone:
        forget(state, hk)
    try:
        sk = skills(state)
    except (ValueError, TypeError) as e:
        sk, agg_error = {}, agg_error or f"{type(e).__name__}: {e}"
    if not what_if:
        rep.add("skills", sk == lg["skills"])

    mech = mechanism(state.formula)
    if not what_if and lg.get("mechanism") is not None:
        rep.add("mechanism_params", mech.to_dict() == lg["mechanism"])
    eligible = {m["hotkey"]: m for m in lg["miners"]}
    window = _window(logs, lg, i, mech.window, rep) if mech.clusters else obs_from_record(lg)
    if not agg_error:
        try:
            rep.result = run_mechanism(
                state.formula, {hk: s for hk, s in sk.items() if hk in eligible},
                {hk: m["coldkey"] for hk, m in eligible.items()}, window, state.incumbent,
                ips={hk: axon_ip(m.get("axon")) for hk, m in eligible.items()},
                coldkey_exempt=frozenset(lg.get("coldkey_exempt") or ()))
            if mech.clusters:
                state.incumbent = rep.result.incumbent
        except (ValueError, TypeError) as e:
            rep.add("mechanism", False, f"{type(e).__name__}: {e}")
    if what_if:
        rep.u16 = _u16(lg, rep.result)
        return rep
    if "payout" in lg:
        got = rep.result.log_fields() if rep.result is not None else {"clusters": None,
                                                                       "payout": None}
        rep.add("clusters", got["clusters"] == lg["clusters"])
        rep.add("payout", got["payout"] == lg["payout"])
    rep.add("post_state", to_dict(state) == lg["post_state"])
    rep.add("state_hash", state_hash(state) == lg["state_hash"])
    _weights_check(lg, rep)
    return rep


def _chain_checks(logs: PublishedLogs, i: int, lg: dict[str, Any], anchor: Anchor, s_i: bytes,
                  onchain: OnChain | None, rep: Report) -> None:
    """Spec §7 step 1 against the chain (review T20 L152), as named checks:
    - chain_validator: the read was for the log's validator, and its uid holds that hotkey;
    - chain_anchor: the committed s_0 and schedule (r_start, Δ, n) are the log's anchor;
    - chain_round: round i is not after the latest committed round j;
    - chain_link: H^i(s_i) = the committed s_0, which needs the validator's secret to forge;
    - chain_log_hash: commitment field 3, when the latest commitment still speaks about round i.
    Without a chain read every check is skipped, never passed."""
    if onchain is None:
        for name in CHAIN_CHECKS:
            rep.add(name, None, "no chain read (ledgerline recompute --chain)")
        return
    me, uid = lg["validator"]["hotkey"], lg["validator"]["uid"]
    rep.add("chain_validator", me == onchain.hotkey == onchain.uid_hotkey,
            f"log: uid {uid} = {me}; chain: uid {uid} = {onchain.uid_hotkey}")
    if me != onchain.hotkey:
        for name in CHAIN_CHECKS[1:]:
            rep.add(name, None, f"the commitment read is {onchain.hotkey}'s")
        return
    c = onchain.commitment
    fields = list(c.fields) if c is not None else []
    try:
        if [k for k, _ in fields] != ["Sha256", "Raw", "Sha256"]:
            raise ValueError("not a ledgerline commitment")
        r_start, delta, n, j = parse_schedule(fields[1][1])
    except ValueError as e:
        rep.add("chain_anchor", False, f"{me}: {'no commitment on chain' if c is None else e}")
        for name in CHAIN_CHECKS[2:]:
            rep.add(name, None, "nothing committed to compare with")
        return
    s0, field3 = fields[0][1], fields[2][1]
    at = f"latest commitment: round {j}, block {c.block}"
    rep.add("chain_anchor", (s0, r_start, delta, n) == (anchor.s0, anchor.r_start,
                                                        anchor.delta, anchor.n), at)
    rep.add("chain_round", i <= j, at)
    rep.add("chain_link", i <= n and verify_chain_value(s_i, i, s0, n),
            "H^i(s_i) = the committed s_0")
    rep.add("chain_log_hash", *_field3(logs, i, lg, j, field3))


def _field3(logs: PublishedLogs, i: int, lg: dict[str, Any], j: int, field3: bytes
            ) -> tuple[bool | None, str]:
    """Field 3 of round j's commitment is sha256(prev_log_hash_j + state_hash_j), and the
    chain keeps only the latest commitment. So it speaks about round i only when j = i (log i's
    own two hashes) or j = i + 1 with log i+1 published (its prev_log_hash is H(log i), which
    binds every byte of log i)."""
    def h(prev_hex: str, state_hex: str) -> bytes:
        return hashlib.sha256(bytes.fromhex(prev_hex) + bytes.fromhex(state_hex)).digest()

    if j == i:
        return (h(lg["prev_log_hash"], lg["state_hash"]) == field3,
                f"round {i}: sha256(prev_log_hash + state_hash)")
    if j == i + 1 and str(j) in logs.index:
        return (h(logs.index[str(i)]["sha256"], logs.get(j)["state_hash"]) == field3,
                f"round {j}: sha256(H(log {i}) + state_hash of round {j})")
    return None, (f"the latest commitment is round {j}; it speaks about round {i} only while "
                  f"it is round {i}, or round {i + 1} with that round published")


def _by_stratum(js: list[Judgement], strata: dict[str, str], f: Callable[[Judgement], float]
                ) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for j in js:
        out.setdefault(strata[j.doc_id], []).append(f(j))
    return out


def _u16(lg: dict[str, Any], result: MechResult | None) -> dict[str, int] | None:
    if result is None:
        return None
    me, excluded = lg["validator"]["hotkey"], set(lg["exclude_hotkeys"])
    uid = {m["hotkey"]: m["uid"] for m in lg["miners"]
           if m["uid"] != 0 and m["hotkey"] != me and m["hotkey"] not in excluded}
    pairs = sorted((uid[hk], w) for hk, w in result.weights.items() if w > 0 and hk in uid)
    if not pairs:
        return {}
    q_uids, q_w = chain_u16([u for u, _ in pairs], [w for _, w in pairs],
                            lg["hyper"]["max_weights_limit"], lg["validator"]["uid"])
    return {str(u): w for u, w in zip(q_uids, q_w)}


def _weights_check(lg: dict[str, Any], rep: Report) -> None:
    w = lg.get("weights") or {}
    status = str(w.get("status"))
    if status in ("set", "skip:below_min_allowed_weights", "skip:no_positive_skill"):
        rep.u16 = _u16(lg, rep.result)
        rep.add("u16", rep.u16 == (w.get("u16") or {}), f"status {status}")
    elif status == "fallback":
        rep.add("u16", None, "fallback re-submits the last set vector: recompute that round")
    else:
        rep.add("u16", None, f"no vector planned this round ({status})")


def match_chain(logs: PublishedLogs, row: dict[int, int], *, verify: Verify | None = None,
                newest: int = 12, onchain: OnChain | None = None) -> tuple[int, list[str]]:
    """Find the published round whose submitted vector the chain now holds, and recompute it."""
    want = {str(u): w for u, w in sorted(row.items())}
    for i in reversed(logs.rounds()[-newest:]):
        vec, status = chain_weights(logs.get(i))
        if status in ON_CHAIN and vec == want:
            rep = recompute_round(logs, i, verify=verify, onchain=onchain)
            return (EXIT_OK if rep.ok else EXIT_MISMATCH), [
                f"on-chain row = round {i}'s submitted u16 ({status})", *rep.lines()]
    return EXIT_INCONCLUSIVE, [
        (f"on-chain row {json.dumps(want, sort_keys=True)} is not the submitted vector of any "
         f"of the newest {newest} published rounds; a newer round may not be published yet "
         "(logs are published 2 tempos late). Retry after the next publication.")]
```

- [ ] **Step 4: The CLI**

```diff
--- a/ledgerline/cli.py
+++ b/ledgerline/cli.py
@@ -387,6 +387,86 @@
     return 0
 
 
+def _read_chain(logs, i: int, *, need_row: bool):
+    """One read-only pass over the chain for `recompute --chain` (no wallet): the commitment of
+    round i's validator, the hotkey holding its uid now, and (`need_row`) its weights row."""
+    from .recompute import InputError, OnChain
+    from .validator.chain import BittensorChain
+
+    s = validator_settings(os.environ)
+    me = logs.get(i)["validator"]
+    if me.get("uid") is None:
+        raise InputError(f"round {i}'s log has no validator uid")
+    chain = BittensorChain(s.network, s.netuid, None)  # read-only
+    try:
+        holder = {n.uid: n.hotkey for n in chain.snapshot().neurons}.get(int(me["uid"]))
+        onchain = OnChain(me["hotkey"], chain.commitment(me["hotkey"]), holder)
+        row = chain.weights_row(int(me["uid"])) if need_row else None
+    finally:
+        chain.close()
+    return onchain, row
+
+
+def cmd_recompute(args: argparse.Namespace) -> int:
+    """Replay published round logs into the same weights (spec §7). Exit 0 match, 1 mismatch,
+    2 input error, 3 inconclusive (--chain: the chain's vector is not published yet).
+    `--chain` also checks step 1 against the validator's on-chain commitment; with `--round`
+    it recomputes that round instead of searching for the on-chain weights row."""
+    import importlib.util
+
+    from .recompute import (
+        EXIT_INPUT,
+        EXIT_MISMATCH,
+        EXIT_OK,
+        InputError,
+        PublishedLogs,
+        match_chain,
+        recompute_round,
+    )
+
+    public = Path(args.public or os.environ.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")
+                  ).expanduser()
+    verify = None
+    if not args.skip_signatures:
+        if sys.platform == "win32" or importlib.util.find_spec("bittensor") is None:
+            print("error: verifying sr25519 signatures needs bittensor (extra 'chain', "
+                  "Linux/macOS); pass --skip-signatures to take them from the log",
+                  file=sys.stderr)
+            return EXIT_INPUT
+        from .protocol.signing import verify_response
+
+        verify = verify_response
+    try:
+        logs = PublishedLogs(public)
+        if not logs.rounds():
+            raise InputError("no published round yet")
+        i = args.round if args.round is not None else logs.rounds()[-1]
+        onchain = None
+        if args.chain:
+            onchain, row = _read_chain(logs, i, need_row=args.round is None)
+            if row is not None:
+                code, lines = match_chain(logs, row, verify=verify, onchain=onchain)
+                print("\n".join(lines))
+                return code
+        rep = recompute_round(logs, i, verify=verify, what_if=args.what_if, onchain=onchain)
+    except InputError as e:
+        print(f"error: {e}", file=sys.stderr)
+        return EXIT_INPUT
+    print("\n".join(rep.lines()))
+    if args.what_if:
+        print(f"(what-if {args.what_if}: computed, not compared)")
+        return EXIT_OK
+    return EXIT_OK if rep.ok else EXIT_MISMATCH
+
+
+def _formula_arg(v: str) -> str:
+    from .score.mechanism import MECHANISMS
+
+    if v not in MECHANISMS:
+        raise argparse.ArgumentTypeError(f"formula must be one of {sorted(MECHANISMS)}")
+    return v
+
+
 def _port(v: str) -> int:
     try:
         n = int(v)
@@ -417,6 +497,17 @@
     sp.set_defaults(fn=cmd_serve_public)
     sub.add_parser("chain-info", help="print hyperparameters and neurons").set_defaults(
         fn=cmd_chain_info)
+    rc = sub.add_parser("recompute", help="replay published round logs into the same weights")
+    rc.add_argument("--public", help="public dir (default $LEDGERLINE_PUBLIC_DIR)")
+    rc.add_argument("--round", type=int, help="round index (default: latest published)")
+    rc.add_argument("--chain", action="store_true",
+                    help="check against the validator's on-chain commitment; without --round, "
+                         "also match the on-chain weights to a published round")
+    rc.add_argument("--what-if", type=_formula_arg, metavar="FORMULA",
+                    help="compute this formula's clusters and weights (no comparison)")
+    rc.add_argument("--skip-signatures", action="store_true",
+                    help="take signature outcomes from the log (no bittensor needed)")
+    rc.set_defaults(fn=cmd_recompute)
     return p
 
 
```

- [ ] **Step 5: Run everything**

Run: `uv run pytest tests/test_mechanism_e2e.py tests/validator/test_randomness.py -q && uv run pytest -q && uv run ruff check ledgerline tests scripts`
Expected: all pass. With the FakeChain read, the only skipped checks in `test_copies_cluster_split_and_recompute` are `images` and, for round 1, `chain_log_hash` (the latest commitment is round 3's, which speaks about rounds 3 and 2 only). If `rescore` differs, print `rep.lines()`: a judging input is not logged (fix the log, never the comparison).

- [ ] **Step 6: Commit**

```bash
git add ledgerline/recompute.py ledgerline/validator/randomness.py ledgerline/cli.py tests/test_mechanism_e2e.py tests/validator/test_randomness.py
git commit -m "feat: ledgerline recompute (published logs -> same clusters and u16; --chain checks the
commitment and the weights row; --what-if); bound the chain index from logs

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

This completes the `v3-syn-hard` mechanism: the code is deployable with the formula unset (no payout change) and switchable by env. Task 10 adds Plan 2's residual fixes before Task 11 deploys it.

---
### Task 10: Plan 2 residual hardening (SDK errors, warning lines, public-port errors, the re-anchor move)

Four minors left by Plan 2's final review. Each is small and independent of the mechanism. They come before the `v3-syn-hard` deploy so that they go live with it (Task 11 Step 3).
- **A** (`judge.py:75-85` with `protocol/signing.py:35-56`): `judge` catches every exception from a reply and scores it 0. A missing bittensor install (`import bittensor` fails) or a changed SDK (no `bt.sp_core.verify_strict`) is therefore caught too, and every miner scores 0 without a word. Fix: `verify_response` raises `VerifierUnavailable` for an `ImportError` or `AttributeError` from the SDK, and `judge` lets it through. The round fails, and the loop counts it toward `max_failures` (Plan 2 `ValidatorStuck`). Anything a reply can trigger still scores that reply 0.
- **B** (`judge.py:83`): the warning logs the full exception text, which a miner's reply can shape (newlines, terminal escapes, megabytes). Fix: `brief(e)` gives one printable line of at most 200 chars.
- **C** (`cli.py:325-327`): `PublicServer.handle_error` logs at DEBUG, so on the public port (0.0.0.0:8100 since D4) a flood or a handler bug is invisible. Fix: WARNING, at most once per 60 s, with the count since the last report and the latest exception class, never the client's address.
- **D** (`deploy/README.md` section 10, "Re-anchor"): `mv data data.<label> && mv public/rounds public/rounds.<label>` stops half-way when `public/rounds/` does not exist (a validator that never published), and moves `data` *into* `data.<label>` when that label was used before. Fix: one line that refuses a used label and then moves whichever of the two exists (`mv -T`, GNU coreutils, as on the VPS).

**Files:**
- Modify: `ledgerline/protocol/signing.py` (`VerifierUnavailable`)
- Modify: `ledgerline/validator/judge.py` (`VerifierUnavailable` propagates; `brief`)
- Modify: `ledgerline/cli.py` (`PUBLIC_ERROR_LOG_S`; `PublicServer.__init__`, `PublicServer.handle_error`)
- Modify: `deploy/README.md` (section 10, "Re-anchor")
- Test: `tests/validator/test_judge.py`, `tests/test_cli.py`, `tests/test_deploy_kit.py` (append)

**Interfaces:**
- Consumes: `verify_response`, `judge` (Plan 2, Minor 3); `PublicServer`, `make_public_server` (Plan 2, review I-2).
- Produces:
  - `VerifierUnavailable(RuntimeError)` in `ledgerline/protocol/signing.py`. `verify_response` raises it when `import bittensor` fails or `bt.sp_core.verify_strict` / `bt.CRYPTO_SR25519` is missing; `judge` re-raises it;
  - `brief(e: BaseException, limit: int = 200) -> str` in `ledgerline/validator/judge.py`: the text on one line, non-printable characters as `?`, cut to `limit` with `...`;
  - `PUBLIC_ERROR_LOG_S = 60.0`; `PublicServer(..., error_log_s=PUBLIC_ERROR_LOG_S)`. `handle_error` logs `public: N connection(s) ended by an error since the last report; latest: <class>` at WARNING, at most once per `error_log_s`;
  - README section 10's second command: refuses a `<label>` already used, then moves whichever of `data/` and `public/rounds/` exists.

- [ ] **Step 1: Write the failing tests**

Append to `tests/validator/test_judge.py`:

```python
# -- Plan 2 residuals: review minors A and B ----------------------------------------------------


@pytest.mark.parametrize("sdk", [None, "no sp_core"])
def test_a_missing_or_changed_sdk_fails_the_round(monkeypatch, sdk):
    """Minor A: the SDK's absence is not this reply's fault. Scored as a failed signature it
    would give every miner 0 without a word, so it is raised instead."""
    import sys
    import types

    from ledgerline.protocol.signing import VerifierUnavailable

    fake = None if sdk is None else types.SimpleNamespace(CRYPTO_SR25519=1)
    monkeypatch.setitem(sys.modules, "bittensor", fake)  # None: `import bittensor` fails
    d = doc()
    r = reply(body(d, copy.deepcopy(d.truth)), sig="0x" + "ab" * 64)
    with pytest.raises(VerifierUnavailable, match="halted" if sdk is None else "sp_core"):
        verify_response("5Grw", RID, r.body, r.sig)
    with pytest.raises(VerifierUnavailable):
        judge(d, "m1", RID, r, verify=verify_response)


def test_a_judge_warning_is_one_short_printable_line(monkeypatch, caplog):
    """Minor B: the exception text can come from what a miner sent."""
    import logging

    import ledgerline.validator.judge as judge_mod

    d = doc()

    def boom(*a, **k):
        raise ValueError("line one\nline two\r\x1b[2J" + "x" * 1000)

    monkeypatch.setattr(judge_mod, "score_document", boom)
    with caplog.at_level(logging.WARNING, logger=judge_mod.log.name):
        j = judge(d, "m1", RID, reply(body(d, copy.deepcopy(d.truth))), verify=ok_verify)
    assert j.reason == "judge_error:ValueError"
    (msg,) = [r.getMessage() for r in caplog.records if r.name == judge_mod.log.name]
    head = f"judge: ValueError on {d.doc_id} from m1: "
    assert msg.startswith(head + "line one line two ?[2Jxxx") and msg.endswith("...")
    assert len(msg) == len(head) + 200 and msg.isprintable()
    assert judge_mod.brief(KeyError("k")) == "'k'"
```

Append to `tests/test_cli.py`:

```python
# -- Plan 2 residuals: review minor C -----------------------------------------------------------


def test_public_server_reports_connection_errors_rate_limited(tmp_path, monkeypatch, caplog):
    """Connection errors are routine on a public port, but a flood or a handler bug must be
    visible: one WARNING per interval, with the count since the last one, no client address."""
    import logging
    from types import SimpleNamespace

    import ledgerline.cli as cli_mod

    clock = [100.0]
    monkeypatch.setattr(cli_mod, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    srv = make_public_server(tmp_path, "127.0.0.1", 0)

    def fail(exc):
        try:
            raise exc
        except OSError:
            srv.handle_error(None, ("203.0.113.9", 4242))

    try:
        with caplog.at_level(logging.WARNING, logger=cli_mod.log.name):
            fail(ConnectionResetError())
            clock[0] += 30
            fail(BrokenPipeError())
            fail(TimeoutError())
            clock[0] += 31  # 61 s after the first report
            fail(ConnectionResetError())
    finally:
        srv.server_close()
    recs = [r for r in caplog.records if r.name == cli_mod.log.name]
    head = "public: {} connection(s) ended by an error since the last report; latest: {}"
    assert [r.getMessage() for r in recs] == [head.format(1, "ConnectionResetError"),
                                              head.format(3, "ConnectionResetError")]
    assert {r.levelno for r in recs} == {logging.WARNING} and "203.0.113.9" not in caplog.text
```

Append to `tests/test_deploy_kit.py` (it runs the README line itself, so the documented command is what is tested):

```python
# -- Plan 2 residuals: review minor D -----------------------------------------------------------


def _reanchor_move() -> str:
    """The documented re-anchor move (README section 10), as the shell runs it on the VPS."""
    text = (ROOT / "deploy" / "README.md").read_text(encoding="utf-8")
    (line,) = [ln for ln in text.splitlines() if ln.startswith("ssh ") and "mv -T" in ln]
    prefix = f"ssh ledgerline-vps 'cd {ROOT_DIR} && "
    assert line.startswith(prefix) and line.endswith("'")
    return line[len(prefix):-1].replace("<label>", "old")


@pytest.mark.skipif(os.name == "nt" or shutil.which("bash") is None,
                    reason="needs a POSIX bash with GNU mv (the VPS has both)")
@pytest.mark.parametrize("have", [("data", "public/rounds"), ("data",), ("data", "data.old")])
def test_reanchor_move_handles_missing_and_taken_dirs(tmp_path, have):
    for d in have:
        (tmp_path / d).mkdir(parents=True)
        (tmp_path / d / "x").write_text(d)
    (tmp_path / "public").mkdir(exist_ok=True)
    r = subprocess.run(["bash", "-c", _reanchor_move()], cwd=tmp_path, capture_output=True,
                       text=True, check=False)
    if "data.old" in have:  # a label already used: nothing moves
        assert r.returncode == 1 and "pick another label" in r.stderr
        assert (tmp_path / "data" / "x").exists() and not (tmp_path / "data.old" / "data").exists()
        return
    assert r.returncode == 0, r.stderr
    for d in have:
        assert not (tmp_path / d).exists() and (tmp_path / f"{d}.old" / "x").read_text() == d
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/validator/test_judge.py tests/test_cli.py tests/test_deploy_kit.py -q`
Expected: FAIL: `ImportError: cannot import name 'VerifierUnavailable'` (both cases of the SDK test), an `AssertionError` on the multi-line warning, an `AssertionError` on the empty list of WARNING records (the server logs at DEBUG), and on Linux/macOS `ValueError: not enough values to unpack` in `_reanchor_move` (no `mv -T` line yet). On Windows the re-anchor test is skipped: it needs a POSIX bash with GNU `mv`.

- [ ] **Step 3: A and B, in the signature check and the judge**

```diff
--- a/ledgerline/protocol/signing.py
+++ b/ledgerline/protocol/signing.py
@@ -15,6 +15,11 @@
 # Logged signatures are permanent evidence, so a lenient parse (uppercase, whitespace, no
 # prefix) would let a strict third-party recompute disagree with the validator (review m1).
 SIG_RE = re.compile(r"0x[0-9a-f]{128}")
+
+
+class VerifierUnavailable(RuntimeError):
+    """The bittensor SDK is missing, or lacks the sr25519 verifier called here. Raised, never
+    scored: as a failed check it would score every miner 0 without a word (review minor A)."""
 
 
 class Signer(Protocol):
@@ -36,7 +41,8 @@
     """True only for a valid sr25519 signature by `hotkey_ss58`. Never raises for a malformed
     signature, body or hotkey: any failure of the check is a failed verification (Minor 3),
     including the Rust binding's PanicException (a BaseException). A missing bittensor
-    install still raises, since it would otherwise zero every miner silently."""
+    install, or one without `sp_core.verify_strict` / `CRYPTO_SR25519`, raises
+    VerifierUnavailable, since it would otherwise zero every miner silently."""
     if not isinstance(sig, str) or not SIG_RE.fullmatch(sig):
         return False
     try:
@@ -44,10 +50,15 @@
     except ValueError:
         return False
     raw = bytes.fromhex(sig[2:])
-    import bittensor as bt
+    try:
+        import bittensor as bt
 
+        verify_strict, scheme = bt.sp_core.verify_strict, bt.CRYPTO_SR25519
+    except (ImportError, AttributeError) as e:
+        raise VerifierUnavailable(f"bittensor sr25519 verifier unavailable: "
+                                  f"{type(e).__name__}: {e}") from e
     try:
-        return bool(bt.sp_core.verify_strict(msg, raw, hotkey_ss58, bt.CRYPTO_SR25519))
+        return bool(verify_strict(msg, raw, hotkey_ss58, scheme))
     except Exception:  # noqa: BLE001 - whatever the binding raises on hostile input
         return False
     except BaseException as e:
```

```diff
--- a/ledgerline/validator/judge.py
+++ b/ledgerline/validator/judge.py
@@ -12,7 +12,7 @@
 from ..gen.round import RenderedDoc
 from ..protocol.caps import check_response
 from ..protocol.models import envelope_problem
-from ..protocol.signing import verify_response
+from ..protocol.signing import VerifierUnavailable, verify_response
 from ..score.document import score_document
 from .query import Reply
 
@@ -62,6 +62,13 @@
                      dict(ds.field_values), flags)
 
 
+def brief(e: BaseException, limit: int = 200) -> str:
+    """An exception's text as one printable line of at most `limit` chars. The text can come
+    from what a miner sent, so it must not flood or forge log lines (review minor B)."""
+    text = "".join(c if c.isprintable() else "?" for c in " ".join(str(e).split()))
+    return text if len(text) <= limit else text[:limit - 3] + "..."
+
+
 def _latency(reply: Reply, timeout_s: float) -> float:
     try:
         lat = float(reply.latency_s)
@@ -74,13 +81,18 @@
 
 def judge(doc: RenderedDoc, hotkey: str, request_id: str, reply: Reply, *,
           verify: Verify = verify_response, timeout_s: float = 20.0) -> Judgement:
-    """Gate and score one miner reply. Never raises (Minor 3): a reply that breaks a step the
-    gates did not anticipate scores this miner 0 for this document, with reason
-    `judge_error:<exception class>`, and the round goes on for everyone else."""
+    """Gate and score one miner reply. A reply that breaks a step the gates did not anticipate
+    scores this miner 0 for this document, with reason `judge_error:<exception class>`, and the
+    round goes on for everyone else (Minor 3). The one exception is VerifierUnavailable: a
+    missing or changed bittensor SDK is the validator's fault, not the reply's, so it fails the
+    round instead of scoring every miner 0 (review minor A)."""
     try:
         return _judge(doc, hotkey, request_id, reply, verify, timeout_s)
+    except VerifierUnavailable:
+        raise
     except Exception as e:  # noqa: BLE001 - one hostile reply must not abort the round
-        log.warning("judge: %s on %s from %s: %s", type(e).__name__, doc.doc_id, hotkey, e)
+        log.warning("judge: %s on %s from %s: %s", type(e).__name__, doc.doc_id, hotkey,
+                    brief(e))
         return _zero(doc, hotkey, request_id, f"judge_error:{type(e).__name__}",
                      _latency(reply, timeout_s))
 
```

- [ ] **Step 4: C, the public server**

```diff
--- a/ledgerline/cli.py
+++ b/ledgerline/cli.py
@@ -266,6 +266,7 @@
 # people's workloads, and every connection costs a thread.
 PUBLIC_MAX_CONNECTIONS = 64  # served at once; one more is closed unread
 PUBLIC_CONN_DEADLINE_S = 20.0  # per connection in total (request + response), not per read
+PUBLIC_ERROR_LOG_S = 60.0  # at most one connection-error warning per interval (review minor C)
 
 
 class PublicServer(ThreadingHTTPServer):
@@ -284,9 +285,13 @@
 
     def __init__(self, address: tuple[str, int], handler, *,
                  max_connections: int = PUBLIC_MAX_CONNECTIONS,
-                 deadline_s: float = PUBLIC_CONN_DEADLINE_S) -> None:
+                 deadline_s: float = PUBLIC_CONN_DEADLINE_S,
+                 error_log_s: float = PUBLIC_ERROR_LOG_S) -> None:
         self.max_connections, self.deadline_s = max_connections, deadline_s
         self.refused = 0
+        self.error_log_s = error_log_s
+        self._errors = 0  # connection errors not yet reported
+        self._next_error_log = -math.inf
         self._slots = threading.BoundedSemaphore(max_connections)
         self._lock = threading.Lock()
         self._open: dict[socket.socket, float] = {}  # served connection -> its deadline
@@ -325,8 +330,18 @@
                         sock.shutdown(socket.SHUT_RDWR)
 
     def handle_error(self, request, client_address) -> None:
-        # A client that resets, or is cut at its deadline, is routine on a public port.
-        log.debug("public: connection ended by %s", type(sys.exception()).__name__)
+        # A client that resets, or is cut at its deadline, is routine on a public port, but a
+        # handler bug or a flood must still be visible: WARNING, at most once per error_log_s,
+        # with the count since the last report (review minor C). Never the client's address.
+        now = time.monotonic()
+        with self._lock:
+            self._errors += 1
+            if now < self._next_error_log:
+                return
+            n, self._errors = self._errors, 0
+            self._next_error_log = now + self.error_log_s
+        log.warning("public: %d connection(s) ended by an error since the last report; latest: "
+                    "%s", n, type(sys.exception()).__name__)
 
 
 def make_public_server(directory: Path, host: str, port: int, *,
```

- [ ] **Step 5: D, the re-anchor move**

````diff
--- a/deploy/README.md
+++ b/deploy/README.md
@@ -337,13 +337,16 @@
 
 ```
 ssh ledgerline-vps '/root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf stop validator'
-ssh ledgerline-vps 'cd /root/ledgerline && mv data data.<label> && mv public/rounds public/rounds.<label>'
+ssh ledgerline-vps 'cd /root/ledgerline && set -e && for d in data public/rounds; do if [ -e "$d.<label>" ]; then echo "$d.<label> exists: pick another label" >&2; exit 1; fi; done; for d in data public/rounds; do if [ -e "$d" ]; then mv -T "$d" "$d.<label>"; fi; done'
 # edit LEDGERLINE_ROUND_DELTA in env/validator.env if Δ changes, then:
 ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline validator init'
 ssh ledgerline-vps '/root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf start validator'
 ```
 
-Keep the moved directories: the old anchor's logs stay verifiable from them. The new anchor's
+The second line moves whichever of `data/` and `public/rounds/` exists (a validator that never
+published has no `public/rounds/`), and refuses a `<label>` already used rather than move a
+directory into an older copy (`mv -T`). Keep the moved directories: the old anchor's logs stay
+verifiable from them. The new anchor's
 round 1 runs at its first drand pulse. The leaderboard page (`public/index.html`,
 `public/leaderboard.json`) keeps the old anchor's last published round until the new anchor's
 first publish, two tempos after its round 1.
````

- [ ] **Step 6: Run everything**

Run: `uv run pytest tests/validator/test_judge.py tests/test_cli.py tests/test_deploy_kit.py tests/protocol/test_signing.py -q && uv run pytest -q && uv run ruff check ledgerline tests scripts`
Expected: all pass. Plan 2's `test_verify_response_treats_any_failure_as_unverified` still passes: a verifier that exists and raises is a failed signature, not a missing SDK. The README line was also run by hand in Git Bash against the three layouts the test builds (both directories, `data/` only, a used label): exit 0, 0 and 1, with nothing moved in the last case.

- [ ] **Step 7: Commit**

```bash
git add ledgerline/protocol/signing.py ledgerline/validator/judge.py ledgerline/cli.py deploy/README.md tests/validator/test_judge.py tests/test_cli.py tests/test_deploy_kit.py
git commit -m "fix: a missing SDK fails the round instead of zeroing every miner; one-line judge
warnings; public-port errors at WARNING (rate-limited); a re-anchor move that survives a
missing public/rounds

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

This ends the `v3-syn-hard` code: Task 11 deploys it.

---
### Task 11: GATED deploy of `v3-syn-hard` on netuid 697, with evidence

The first live increment (D16). The order is chosen so that no step changes two things at once:
1. The code goes out with the formula unset: an `ll-round/3` log under `v1-syn`, same payout.
2. `vlm` and `vlm-b` move to their own coldkeys (D1), still under `v1-syn`.
3. Only after the new hotkeys have ≥ 3 rounds in the window does the formula switch.

Each step marked **GATE** stops for the user's explicit yes: in one message, name the action, the target and any tTAO amount, then wait. Read-only steps need no gate. `docs/mechanism-deploy.md` holds only values copied from real command output. A value not observed yet is written "pending (not yet observed)", never estimated.

Live facts this task relies on (2026-12-10):
- netuid 697, tempo 360, `commit_reveal_period` 2, `weights_rate_limit` 100, `activity_cutoff` 5000;
- Δ = 600 drand rounds (30 min), K = 8;
- the owner hotkey (uid 0) is the validator, and uid 1 `vali` is in `LEDGERLINE_EXCLUDE_HOTKEYS`;
- miners: uid 2 `vlm`, 7 `vlm-b`, 3 `baseline`, 4 `random`, 5 `prior`, 6 `oversize` (all under coldkey `ledgerline`), and 8–9 `copy`, 10 `perturb` (own coldkeys);
- every axon is on 77.216.230.5.

**Files:**
- Modify: `deploy/README.md` (new section 13)
- Modify: `deploy/env/miner.env.example` (wallet table)
- Create: `docs/mechanism-deploy.md`

**Interfaces:**
- Consumes:
  - `ledgerline recompute` (Task 9) and `scripts/check_ordering.py` E1–E5 (Task 7);
  - `BittensorChain.weights_row` and `BittensorChain.commitment` (Task 8);
  - Task 10's fixes, which go out with this deploy;
  - `LEDGERLINE_FORMULA` (Task 6);
  - `scripts/deploy_push.sh` and `deploy/README.md` sections 4, 6, 9 and 10 (Plan 2).
- Produces:
  - netuid 697 running `v3-syn-hard`, with `vlm` and `vlm-b` on their own coldkeys;
  - `docs/mechanism-deploy.md` sections: Code, Subnet limits, Upgrade round, Chain-read probes, Coldkeys (D1), Preview, Switch round, Ordering, Recompute, Leaderboard.

- [ ] **Step 1: Document the formula switch and the new wallets**

In `deploy/env/miner.env.example`, replace the two `vlm` rows of the wallet table:

```text
#   miner-vlm        ledgerline              m-vlm
#   miner-vlm-b      ledgerline              m-vlm-b
```

with:

```text
#   miner-vlm        ll-vlm                  default        (own coldkey, spec 9; Plan 3)
#   miner-vlm-b      ll-vlmb                 default        (own coldkey, spec 9; Plan 3)
```

Append to `deploy/README.md`:

```markdown
## 13. Weight formula (Plan 3)

The validator pays with the formula stored in `data/state.json` (`v1-syn` since Plan 2).
`LEDGERLINE_FORMULA` in `env/validator.env` switches it. The first round after a validator
restart logs `formula_change` and pays under the new formula. Empty keeps the stored formula,
so deploying new code alone changes no payout. Every `ll-round/3` log carries the formula's
constants (`mechanism`), the clusters and the payout, and `ledgerline recompute` reproduces
them from the published logs alone.

Preview a switch first (read-only; `--public /root/ledgerline/data` reads the private logs,
so it includes the latest rounds):

    ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data --what-if v3-syn-hard'

Coldkeys (spec 9): a shared coldkey is a hard link, so demo miners that must stay apart run
under their own coldkeys. `vlm` runs as `ll-vlm/default` and `vlm-b` as `ll-vlmb/default`.
The old `ledgerline/m-vlm` and `ledgerline/m-vlm-b` hotkeys are in `LEDGERLINE_EXCLUDE_HOTKEYS`.
`LEDGERLINE_UPSTREAM_HOTKEY` of `miner-copy-1`, `miner-copy-2` and `miner-perturb` is the
`ll-vlm` hotkey. The floor miners stay under `ledgerline`: they form one cluster at skill ~0.
`LEDGERLINE_COLDKEY_LINK_EXEMPT` is not used here.

Check a live round: `app/scripts/check_ordering.py data roles.json` (latest round) or
`... public roles.json` (latest published). E4 = every copy and perturb miner is in `vlm`'s
cluster with an equal payout weight; E5 = `vlm` and `vlm-b` are never in one cluster.

Roll back the formula: `LEDGERLINE_FORMULA='v1-syn'`, then restart the validator. This is
logged as another `formula_change`.
```

Run: `uv run pytest tests/test_deploy_kit.py -q`
Expected: PASS (the examples still load through the real config code).

```bash
git add deploy/README.md deploy/env/miner.env.example
git commit -m "docs(deploy): weight formula switch; vlm and vlm-b under their own coldkeys

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 2: Preflight (local, read-only)**

```bash
uv run pytest -q && uv run ruff check ledgerline tests scripts && git status --short && git rev-parse HEAD
ssh ledgerline-vps 'cat /root/ledgerline/app/DEPLOYED_SHA; cat /root/ledgerline/data/heartbeat.json; df -h /root | tail -1; free -m | sed -n 2p'
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline chain-info'
```

Expected:
- suite green, `All checks passed!`, a clean tree; record the commit id (`<sha>` below);
- the heartbeat's `last_round` advanced within the last 30 min, with `consecutive_failures` 0;
- `chain-info` prints `max_weights_limit` and `min_allowed_weights`. Spec §6.7: before enabling the 40% pool, check them. The top cluster's members can now hold well over half of the weight, and `chain_u16` (Plan 2) already mirrors the limit. Record both values; if `max_weights_limit` < 65535, check that the preview in Step 7 shows the clipped vector, not a failure.

Copy the published logs and replay them on this machine (read-only on the VPS). `ops/` is gitignored:

```bash
mkdir -p ops/live-public && scp -r ledgerline-vps:/root/ledgerline/public/rounds ops/live-public/
uv run ledgerline recompute --public ops/live-public --skip-signatures
uv run ledgerline recompute --public ops/live-public --skip-signatures --what-if v3-syn-hard
```

Expected:
- the first command recomputes the latest published `ll-round/2` round: every check `ok` except `signatures`, `images`, `registered` and the five `chain_*` checks (`skip`: no chain read before Step 4's probe); `MATCH`; exit 0;
- the what-if shows D1's problem: one cluster holding `vlm`, `vlm-b`, the floor miners and the copies. Copy both outputs into the "Preview" section.

A `MISMATCH` on a live Plan 2 log is a stop: debug with superpowers:systematic-debugging before any GATE.

- [ ] **Step 3: GATE: deploy the code (formula unset) and restart `validator` and `public`**

Ask: "Deploy `<sha>` to /root/ledgerline on ledgerline-vps with `deploy_push.sh`, then restart the `validator` and `public` programs right after the next round finishes. `LEDGERLINE_FORMULA` stays unset, so the payout does not change." On yes:

```bash
LEDGERLINE_DEPLOY_CONFIRM=ledgerline-vps bash scripts/deploy_push.sh ledgerline-vps <sha>
ssh ledgerline-vps 'cat /root/ledgerline/data/heartbeat.json'   # wait until last_round has just advanced
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf restart validator public'
```

Expected: `deployed <sha>`; both programs `RUNNING`. The miners keep running their already-loaded code; Plan 3 changes no miner code.

After the next round (≤ 30 min), read-only:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data'
ssh ledgerline-vps 'tail -50 /root/ledgerline/logs/validator.err.log | grep -i -E "error|formula|window" || true'
```

Expected:
- the latest round recomputes `MATCH` with formula `v1-syn` and signatures verified;
- `pre_state_hash` ok, meaning the chain of state hashes continues across the upgrade (D12);
- no `left out of the cluster window` errors.

Record the round index in "Upgrade round". If the program log file name differs, use the `stderr_logfile` path from `supervisord.conf`.

- [ ] **Step 4: Probe the weights row and the commitment (read-only)**

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/python -c "import os; from ledgerline.config import validator_settings; from ledgerline.validator.chain import BittensorChain; s = validator_settings(os.environ); c = BittensorChain(s.network, s.netuid, None); hk = [n.hotkey for n in c.snapshot().neurons if n.uid == 0][0]; print(c.weights_row(0)); print(c.commitment(hk)); c.close()"'
```

Expected:
- a dict of uid → u16 for uids among 2–10 (uid 0's revealed vector);
- `Commitment(block=..., fields=(('Sha256', b'...'), ('Raw', b'll1;...'), ('Sha256', b'...')))`: the validator's latest round commitment, block within the last 30 min.

If either raises `ValueError: unexpected ...`, print `type(...)` and `repr(...)` of the raw `client.query(bt.storage.SubtensorModule.Weights, [697, 0])` or `client.query(bt.storage.Commitments.CommitmentOf, [697, hk])` value. Then fix `parse_weights_row` / `parse_commitment` test-first in a separate commit, and redeploy through Step 3's GATE. Record both outputs in "Chain-read probes".

Then check the latest round against the chain (read-only):

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && i=$(.venv/bin/python -c "import json; print(json.load(open(\"data/heartbeat.json\"))[\"last_round\"])") && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data --chain --round $i; echo exit=$?'
```

Expected: `chain_validator`, `chain_anchor`, `chain_round`, `chain_link` and `chain_log_hash` (`round i: sha256(prev_log_hash + state_hash)`) all `ok`, then `MATCH` and `exit=0`. The latest commitment is round i's, so field 3 binds that round's two hashes. If a round finished in between, `chain_log_hash` reads round i+1 or is skipped: rerun. Any `FAIL chain_*` is a stop: the live data dir does not match what the validator committed. Record the output in "Chain-read probes".

- [ ] **Step 5: GATE: two coldkeys for `vlm` and `vlm-b` (D1)**

Ask: "Create coldkeys `ll-vlm` and `ll-vlmb`, each with hotkey `default`, under /root/ledgerline/wallets. Mnemonics go to `chmod 600` files in /root/ledgerline/secrets/ and are never printed." On yes, follow `deploy/README.md` section 4 exactly, with these two names.

- [ ] **Step 6: GATE: fund, register, serve (three separate asks)**

Ask each separately, with the numbers. Run `btcli -n test subnets burn-cost --netuid 697` first and state its output.
1. **Fund:** one `btcli wallet transfer` from `ledgerline` to each new coldkey. Amount = current burn + 0.05 tTAO (state both figures).
2. **Register:** `subnets register --netuid 697` with `-w ll-vlm --hotkey default`, then, at least 25 minutes later and after a fresh `burn-cost`, `-w ll-vlmb --hotkey default` (README section 6). Record each new uid and the registration block hash and extrinsic id from btcli's output.
3. **Serve:** `tx serve-axon --netuid 697 --ip 77.216.230.5`, with `--port 8091` for `ll-vlm` and `--port 8092` for `ll-vlmb` (the `miner-vlm` and `miner-vlm-b` ports in `supervisord.conf`; README section 9).

- [ ] **Step 7: GATE: repoint the miners and exclude the old hotkeys**

Ask: "Edit five env files and roles.json under /root/ledgerline, then restart five miners and the validator right after a round finishes." The changes:
- `env/miner-vlm.env`: `LEDGERLINE_WALLET_NAME='ll-vlm'`, `LEDGERLINE_WALLET_HOTKEY='default'`.
- `env/miner-vlm-b.env`: `LEDGERLINE_WALLET_NAME='ll-vlmb'`, `LEDGERLINE_WALLET_HOTKEY='default'`.
- `env/miner-copy-1.env`, `env/miner-copy-2.env`, `env/miner-perturb.env`: `LEDGERLINE_UPSTREAM_HOTKEY='<ll-vlm hotkey ss58>'`.
- `env/validator.env`: append the `m-vlm` and `m-vlm-b` ss58s to `LEDGERLINE_EXCLUDE_HOTKEYS` (comma list, `vali` stays).
- `roles.json`: the new hotkeys get `vlm` / `vlm-b`; remove the two old ones.

Edit with an editor over ssh or `sed -i` on exactly those keys. Never `cat` an env file: they hold API keys. On yes, after the edits:

```bash
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf restart miner-vlm miner-vlm-b && sleep 5 && HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf restart miner-copy-1 miner-copy-2 miner-perturb validator && HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf status'
```

Expected: all 11 programs `RUNNING`.

Wait 3 rounds (90 min). That gives 24 shared documents in the window, more than the 20 an identity link needs. Then, read-only:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/python app/scripts/check_ordering.py data roles.json'
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data --what-if v3-syn-hard'
```

Expected:
- check_ordering prints formula `v1-syn`; the new `vlm` and `vlm-b` have positive skill, and the copies too (they relay the new `vlm`);
- E1–E3 hold. E4 is a violation ("not evaluated": `v1-syn` has no clusters), which is expected before the switch;
- the what-if shows three clusters: {copy, copy, perturb, vlm}, {vlm-b}, {baseline, oversize, prior, random}. The `vlm` cluster is the winner pool.

Copy both outputs into "Coldkeys (D1)" and "Preview". If `vlm-b` joins `vlm`'s cluster, stop. Read the `links` in the what-if round's `clusters` (via `recompute --round <i>` after the switch, or the e2e test locally); do not switch.

- [ ] **Step 8: GATE: switch to `v3-syn-hard`**

Ask: "Set `LEDGERLINE_FORMULA='v3-syn-hard'` in /root/ledgerline/env/validator.env and restart the validator right after a round finishes. Payout changes from the next round: the copies' cluster splits one share." On yes:

```bash
ssh ledgerline-vps "cd /root/ledgerline && grep -q '^LEDGERLINE_FORMULA=' env/validator.env && sed -i \"s/^LEDGERLINE_FORMULA=.*/LEDGERLINE_FORMULA='v3-syn-hard'/\" env/validator.env || echo \"LEDGERLINE_FORMULA='v3-syn-hard'\" >> env/validator.env; grep -c '^LEDGERLINE_FORMULA=' env/validator.env"
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf restart validator'
```

Expected: `1` (exactly one `LEDGERLINE_FORMULA` line); `validator: started`.

- [ ] **Step 9: Verify on chain and in the logs (read-only)**

After the next round:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data'
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/python app/scripts/check_ordering.py data roles.json'
```

Expected:
- recompute: formula `v3-syn-hard`; `formula_change` ok (`v1-syn` → `v3-syn-hard`); `window` ok; the three clusters of Step 7 with the `vlm` cluster as the winner pool; `u16` ok; `MATCH` (the `chain_*` checks are skipped here: no `--chain`);
- check_ordering: E1–E5 hold, and `OK`. The four members of the `vlm` cluster print the same `weight=`. Under `v1-syn` each of them was paid like `vlm` alone (round 15: u16 65535 each). Now they split one share;
- `weights.status` of the round is `set` (shown by the `u16` check's detail).

Two tempos later (≈ 2.4 h), once the switch round is published:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --chain --round <switch round>'
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/python app/scripts/check_ordering.py public roles.json'
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --chain; echo exit=$?'
```

Expected:
- the published switch round recomputes `MATCH` from `public/` and the commitment: `chain_validator`, `chain_anchor`, `chain_round` and `chain_link` ok, `chain_log_hash` skipped (the latest commitment is newer than the switch round + 1);
- check_ordering on `public` prints `OK`;
- `--chain` exits 0 with `on-chain row = round N's submitted u16 (set)`, then the recompute of round N, its `chain_*` checks as above, and `MATCH`.

`--chain` exit 3 means the revealed vector's round is not published yet (D10): rerun every 20 minutes, at most 6 times, and record every attempt. Exit 1 is a real mismatch: stop and debug.

Fetch the leaderboard page from the `public` program (`curl -s http://127.0.0.1:8100/leaderboard` over ssh). The Cluster column shows `#k (n members, winner pool)` for the `vlm` cluster.

- [ ] **Step 10: Write `docs/mechanism-deploy.md` from real outputs only**

Sections, all values copied from the outputs above:
- **Code:** `<sha>` and `DEPLOYED_SHA`.
- **Subnet limits:** `max_weights_limit` and `min_allowed_weights`.
- **Upgrade round:** the first `ll-round/3` round, its `pre_state_hash`, and the previous round's `state_hash` (equal).
- **Chain-read probes:** the printed weights row and commitment, and the `--chain --round` output of the latest round.
- **Coldkeys (D1):** the new uids and public hotkeys, the burns paid, the registration block hashes and extrinsic ids, and the excluded old hotkeys.
- **Preview:** both what-if outputs (Step 2, Step 7), verbatim.
- **Switch round:** the index, `formula_change`, the clusters, the winner pool and the u16.
- **Ordering:** check_ordering on `data` and on `public`, verbatim.
- **Recompute:** `--round` and every `--chain` attempt, with exit codes.
- **Leaderboard:** the Cluster column rows, plus the URL if D4 was approved, else "local only".

- [ ] **Step 11: Commit the evidence**

```bash
git add docs/mechanism-deploy.md
git commit -m "docs: v3-syn-hard live on netuid 697 (copies clustered and split), recompute evidence

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 12: Statistical links (likelihood ratio, rarity, IP evidence)

Spec §6.5 statistical links, as refined by D6 (the rationale is in the decision table). This task builds the evidence and the link rule. τ comes from the simulator (Task 13) and becomes a formula in Task 14. Until then `llr_tau` is `None` in every registered formula, so live behaviour does not change.

The evidence for an ordered pair (source a, candidate copy b) over the window:
- Only documents where both passed the gate count. A field value of a is **wrong** when its per-field error flag is set. It is **informative** when p̂ ≤ `informative_p` (0.5): p̂ = (n + 1)/(M + 2), where M counts the hard-link groups other than a's and b's that passed the gate on the document, and n counts those that gave the same value.
- If b gives the same informative wrong value, the term is `log((φ + (1 − φ)·p̂)/p̂)`; otherwise it is `log(1 − φ)`. φ = `llr_fidelity` = 0.5.
- LLR(a, b) = max(Σ terms a→b, Σ terms b→a) + `ip_bonus` (log 10) when both axon IPs are known and equal. It is summed with `math.fsum` and rounded to 9 decimals (D19).
- A link needs `informative ≥ llr_min_informative` (10 shared informative wrong values: both wrong, same value, p̂ ≤ 0.5) **and** `LLR ≥ llr_tau`.

**Files:**
- Create: `ledgerline/score/llr.py`
- Modify: `ledgerline/score/clusters.py` (`find_clusters` adds `llr` links when `mech.llr_tau` is set)
- Test: `tests/score/test_llr.py`

**Interfaces:**
- Consumes: `DocObs` (Task 1); `Mechanism` (Task 2: `llr_tau`, `llr_min_informative`, `informative_p`, `llr_fidelity`, `ip_bonus`); `components` (Task 2).
- Produces:
  - `@dataclass(frozen=True) PairEvidence(docs: int, informative: int, llr: float)`;
  - `pair_evidence(window, a, b, mech, *, same_ip=False, group=None, said=None) -> PairEvidence`. `group` maps hotkey → group id (hard-link component), defaulting to each hotkey alone. `said` is a per-document cache used by `llr_evidence`. Raises `ValueError` unless 0 < φ < 1;
  - `same_ip(ips: Mapping[str, str | None], a, b) -> bool`: both known and equal;
  - `llr_evidence(window, hotkeys, mech, ips, groups=()) -> dict[(a, b), PairEvidence]`: every pair in different groups, a < b;
  - `is_linked(ev, mech) -> bool`;
  - `find_clusters(...)`: unchanged signature. With `llr_tau` set, its `links` include `Link(a, b, "llr", docs, llr=…, informative=…, same_ip=…)`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/score/test_llr.py
import dataclasses
import math

import pytest

from ledgerline.score.clusters import find_clusters
from ledgerline.score.llr import is_linked, llr_evidence, pair_evidence, same_ip
from ledgerline.score.mechanism import mechanism
from ledgerline.score.window import DocObs

V3 = mechanism("v3-syn-hard")
HONEST = ("c", "d", "e", "f")


def doc(i, **answers):
    """answers[h] = tuple of value tokens; "t" is the true value."""
    n = len(next(iter(answers.values())))
    return DocObs(i, f"d{i}", tuple(f"f{k}" for k in range(n)),
                  {h: sum(v == "t" for v in vs) / n for h, vs in answers.items()},
                  {h: "|".join(vs) for h, vs in answers.items()}, dict(answers),
                  {h: tuple(v != "t" for v in vs) for h, vs in answers.items()})


def shared_error(i):  # a and b both answer the rare wrong "x"; four honest miners are right
    return doc(i, a=("x", "t"), b=("x", "t"), **{h: ("t", "t") for h in HONEST})


def test_shared_rare_wrong_value_is_informative_evidence():
    ev = pair_evidence([shared_error(i) for i in range(10)], "a", "b", V3)
    p = 1 / 6  # (n + 1) / (M + 2): none of the M = 4 OTHER miners gave "x"
    assert (ev.docs, ev.informative) == (10, 10)
    assert ev.llr == round(10 * math.log((0.5 + 0.5 * p) / p), 9)


def test_misses_and_common_errors():
    lone = doc(0, a=("x", "t"), b=("t", "t"), **{h: ("t", "t") for h in HONEST})
    common = doc(1, a=("y", "t"), b=("y", "t"), **{h: ("y", "t") for h in HONEST})
    both = doc(2, a=("x", "t"), b=("z", "t"), **{h: ("t", "t") for h in HONEST})
    ev = pair_evidence([lone, common, both], "a", "b", V3)
    assert ev.informative == 0  # "y" is everyone's mistake: p-hat = 7/8 > 0.5, skipped
    # a -> b: a's two rare mistakes were not repeated (2 log 0.5); b -> a: one (log 0.5)
    assert ev.llr == round(math.log(0.5), 9)


def test_a_copys_own_noise_does_not_hide_it():
    """b repeats a's rare mistakes and adds rare mistakes of its own (perturbation): the
    a -> b direction only tests a's mistakes, so b's noise costs nothing there."""
    w = [shared_error(i) for i in range(10)]
    w += [doc(10 + i, a=("t", "t"), b=("t", f"n{i}"), **{h: ("t", "t") for h in HONEST})
          for i in range(30)]
    ev = pair_evidence(w, "a", "b", V3)
    p = 1 / 6
    assert ev.informative == 10
    assert ev.llr == round(10 * math.log((0.5 + 0.5 * p) / p), 9)  # max(a->b, b->a) = a->b


def test_documents_without_both_responses_are_skipped():
    o = doc(0, a=("x", "t"), **{h: ("t", "t") for h in HONEST})
    assert pair_evidence([o], "a", "b", V3).docs == 0


def test_ip_evidence_alone_never_links():
    """Review Focus 1: every demo miner shares one IP. IP equality adds log 10 but is never a
    link on its own: a link needs >= 10 informative shared errors as well."""
    mech = dataclasses.replace(V3, llr_tau=0.0)
    w = [doc(i, a=("t", "t"), b=("t", "t"), **{h: ("t", "t") for h in HONEST})
         for i in range(400)]
    ips = dict.fromkeys(("a", "b", *HONEST), "77.216.230.5")
    ev = llr_evidence(w, ["a", "b", *HONEST], mech, ips)
    assert ev[("a", "b")].llr == round(math.log(10), 9) and not is_linked(ev[("a", "b")], mech)
    clu = find_clusters(w, ["a", "b", *HONEST], {}, dataclasses.replace(mech, identity_share=2.0),
                        ips=ips)
    assert all(len(c) == 1 for c in clu.clusters) and clu.links == ()


def test_llr_link_needs_both_thresholds():
    mech = dataclasses.replace(V3, llr_tau=5.0, identity_share=2.0)  # identity off
    hks = ["a", "b", *HONEST]
    linked = find_clusters([shared_error(i) for i in range(10)], hks, {}, mech)
    assert linked.cluster_of("a") == ("a", "b")
    (lk,) = linked.links
    assert (lk.kind, lk.informative, lk.docs, lk.same_ip) == ("llr", 10, 10, False)
    nine = find_clusters([shared_error(i) for i in range(9)], hks, {},
                         dataclasses.replace(mech, llr_tau=0.0))
    assert nine.links == ()
    high = find_clusters([shared_error(i) for i in range(10)], hks, {},
                         dataclasses.replace(mech, llr_tau=12.6))  # 10 log 3.5 = 12.53
    assert high.links == ()


def test_rarity_counts_a_hard_linked_group_once():
    """c1 and c2 are exact copies (one hard-link group) that also answer "x": counted as two
    operators they would make "x" look twice as common."""
    w = [doc(i, a=("x", "t"), b=("x", "t"), c1=("x", "t"), c2=("x", "t"), d=("t", "t"),
             e=("t", "t")) for i in range(3)]
    hks = ["a", "b", "c1", "c2", "d", "e"]
    alone = llr_evidence(w, hks, V3, {})[("a", "b")]
    grouped = llr_evidence(w, hks, V3, {}, [("c1", "c2")])
    assert alone.llr == round(3 * math.log(0.75 / 0.5), 9)  # p = (2 + 1) / (4 + 2)
    assert grouped[("a", "b")].llr == round(3 * math.log(0.7 / 0.4), 9)  # p = (1 + 1) / (3 + 2)
    assert ("c1", "c2") not in grouped  # already linked: not tested again


def test_no_tau_means_no_statistical_links():
    w = [shared_error(i) for i in range(30)]
    clu = find_clusters(w, ["a", "b", *HONEST], {}, dataclasses.replace(V3, identity_share=2.0))
    assert clu.links == ()


def test_same_ip_needs_two_known_equal_addresses():
    assert same_ip({"a": "1.2.3.4", "b": "1.2.3.4"}, "a", "b")
    assert not same_ip({"a": None, "b": None}, "a", "b")
    assert not same_ip({"a": "1.2.3.4"}, "a", "b")


@pytest.mark.parametrize("phi", [0.0, 1.0])
def test_fidelity_must_leave_both_hypotheses_possible(phi):
    with pytest.raises(ValueError):
        pair_evidence([shared_error(0)], "a", "b", dataclasses.replace(V3, llr_fidelity=phi))
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/score/test_llr.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.score.llr'`.

- [ ] **Step 3: Implement the evidence**

```python
"""Statistical links (spec §6.5): a log-likelihood ratio over shared wrong values. Pure.

Rarity is measured among the OTHER operators: for a pair (a, b) on one document and field,
p-hat(v) = (n + 1) / (M + 2), where M counts the hard-link groups (coldkey/identity clusters,
each counted once) other than a's and b's that passed the gate on the document, and n of them
gave the canonical value v. Leaving the pair out keeps a's and b's own answers from making
their shared mistake look common; counting a group once keeps exact copies from doing so.
Values with p-hat > informative_p are common mistakes and carry no evidence.

For an ordered pair (source a, copy b), every informative wrong value of a is a test:
- H0, independent models: b repeats it with probability p-hat;
- H1, b copies a: b repeats it with probability phi + (1 - phi) p-hat (phi = llr_fidelity).
A repeat adds log((phi + (1 - phi) p) / p); a miss adds log(1 - phi). L(a -> b) is their sum.
Only the source's mistakes are tested, so noise a copy adds (perturbation) costs it nothing in
the source -> copy direction. The pair's LLR is max(L(a -> b), L(b -> a)), plus ip_bonus when
both axons have the same IP. A pair links when it shares >= llr_min_informative informative
wrong values AND its LLR >= llr_tau, so IP equality alone never links two miners.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations

from .mechanism import Mechanism
from .window import DocObs


@dataclass(frozen=True)
class PairEvidence:
    docs: int  # documents where both passed the gate
    informative: int  # shared wrong values with p-hat <= informative_p
    llr: float  # including the IP bonus


def _who_said(o: DocObs, group: Mapping[str, str]) -> list[dict[str, set[str]]]:
    """Per field: canonical value -> the groups with a member that gave it."""
    out: list[dict[str, set[str]]] = [{} for _ in o.fields]
    for hk, vals in o.values.items():
        for k, v in enumerate(vals):
            out[k].setdefault(v, set()).add(group[hk])
    return out


def pair_evidence(window: Sequence[DocObs], a: str, b: str, mech: Mechanism, *,
                  same_ip: bool = False, group: Mapping[str, str] | None = None,
                  said: Mapping[int, list[dict[str, set[str]]]] | None = None) -> PairEvidence:
    """`group` maps every hotkey in the window to its hard-link group (default: itself);
    `said` is the per-document `_who_said` table, precomputed by `llr_evidence`."""
    phi, cut = mech.llr_fidelity, mech.informative_p
    if not 0.0 < phi < 1.0:
        raise ValueError(f"llr_fidelity must be in (0, 1), got {phi}")
    miss = math.log(1.0 - phi)
    group = group if group is not None else {h: h for o in window for h in o.values}
    pair = {group.get(a, a), group.get(b, b)}
    a_to_b: list[float] = []
    b_to_a: list[float] = []
    docs = informative = 0
    for n, o in enumerate(window):
        if a not in o.values or b not in o.values:
            continue
        docs += 1
        table = said[n] if said is not None else _who_said(o, group)
        m = len({group[h] for h in o.values} - pair)

        def p_hat(k: int, v: str, table: list[dict[str, set[str]]] = table, m: int = m) -> float:
            return (len(table[k].get(v, set()) - pair) + 1) / (m + 2)

        ea, eb, va, vb = o.errors[a], o.errors[b], o.values[a], o.values[b]
        for k in range(len(o.fields)):
            repeat = ea[k] and eb[k] and va[k] == vb[k]
            for wrong, v, terms in ((ea[k], va[k], a_to_b), (eb[k], vb[k], b_to_a)):
                if wrong and (p := p_hat(k, v)) <= cut:
                    terms.append(math.log((phi + (1.0 - phi) * p) / p) if repeat else miss)
            if repeat and p_hat(k, va[k]) <= cut:
                informative += 1
    llr = max(math.fsum(a_to_b), math.fsum(b_to_a)) + (mech.ip_bonus if same_ip else 0.0)
    return PairEvidence(docs, informative, round(llr, 9))


def same_ip(ips: Mapping[str, str | None], a: str, b: str) -> bool:
    ia, ib = ips.get(a), ips.get(b)
    return ia is not None and ia == ib


def llr_evidence(window: Sequence[DocObs], hotkeys: Sequence[str], mech: Mechanism,
                 ips: Mapping[str, str | None],
                 groups: Sequence[Sequence[str]] = ()) -> dict[tuple[str, str], PairEvidence]:
    """Evidence for every pair of `hotkeys` in different `groups` (hard-link components;
    hotkeys not in any group are their own)."""
    group = {h: h for o in window for h in o.values}
    for g in groups:
        for h in g:
            group[h] = min(g)
    hks = sorted(set(hotkeys))
    group.update({h: group.get(h, h) for h in hks})
    said = {n: _who_said(o, group) for n, o in enumerate(window)}
    return {(a, b): pair_evidence(window, a, b, mech, same_ip=same_ip(ips, a, b), group=group,
                                  said=said)
            for a, b in combinations(hks, 2) if group[a] != group[b]}


def is_linked(ev: PairEvidence, mech: Mechanism) -> bool:
    return (mech.llr_tau is not None and ev.informative >= mech.llr_min_informative
            and ev.llr >= mech.llr_tau)
```

- [ ] **Step 4: Add the links to `find_clusters`**

```diff
--- a/ledgerline/score/clusters.py
+++ b/ledgerline/score/clusters.py
@@ -7,6 +7,7 @@
 from itertools import combinations
 from typing import Any
 
+from .llr import is_linked, llr_evidence, same_ip
 from .mechanism import Mechanism
 from .window import DocObs
 
@@ -93,4 +94,9 @@
     hks = sorted(set(hotkeys))
     links = coldkey_links({h: coldkeys.get(h, "") for h in hks}, coldkey_exempt)
     links += identity_links(window, hks, mech.identity_min_docs, mech.identity_share)
+    if mech.llr_tau is not None:  # rarity counts each hard-linked group once
+        evidence = llr_evidence(window, hks, mech, ips or {}, components(hks, links))
+        links += [Link(a, b, "llr", docs=ev.docs, llr=ev.llr, informative=ev.informative,
+                       same_ip=same_ip(ips or {}, a, b))
+                  for (a, b), ev in sorted(evidence.items()) if is_linked(ev, mech)]
     return Clustering(components(hks, links), tuple(links))
```

- [ ] **Step 5: Run the tests**

Run: `uv run pytest tests/score -q && uv run pytest -q && uv run ruff check ledgerline tests`
Expected: all pass. `test_ip_evidence_alone_never_links` is Review Focus 1. `test_rarity_counts_a_hard_linked_group_once` is why k copies cannot make their shared mistake look common.

- [ ] **Step 6: Commit**

```bash
git add ledgerline/score/llr.py ledgerline/score/clusters.py tests/score/test_llr.py
git commit -m "feat(score): statistical links: directional likelihood ratio, leave-pair-out rarity, IP evidence

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 13: The simulator (spec §13) and `ledgerline sim`

D14, D15. A world is a set of miners answering K = 8 documents a round, 8 fields each. The observations are real `DocObs`, and every round goes through the production EMA (`update_round`, `skills`) and `run_mechanism`. So the tables measure the code that runs live, not a model of it.

The rows this task produces (spec §13):
- **LLR null** (`null_llr`): 10 independent honest miners on **one IP**, over a full window (50 rounds × 8 documents), in 200 seeded worlds, give the honest-pair LLRs. τ = max(99.9th percentile, log 1000) (D7).
- **Operator share vs k** (`operator_share`): six honest miners (error 0.04–0.3) plus one operator better than all of them (0.03), running k hotkeys under `exact`, `perturb` or `partition`, each hotkey on its own coldkey and all on one IP. It reports the operator's total weight, mean of the last 10 of 60 rounds. The seed is independent of strategy and k (common random numbers), so the k = 1 row is the fair share.
- **Rank swaps vs δ** (`rank_swaps`): two equal leaders (and a 0.02-better challenger), with the incumbent set from round 1. It reports winner-pool changes per 100 rounds after the window fills, and the first round the challenger holds the pool, for five δ rules.
- **Identity false links** (`identity_false_links`): two independent honest miners with the same per-field error rate; the share of windows in which they are identity-linked.

**Files:**
- Create: `ledgerline/sim/__init__.py` (empty), `ledgerline/sim/model.py`, `ledgerline/sim/experiments.py`
- Modify: `ledgerline/cli.py` (`ledgerline sim calibrate | experiments`)
- Test: `tests/sim/test_model.py`, `tests/sim/test_experiments.py`

**Interfaces:**
- Consumes: `ScoreState`, `update_round`, `skills` (Plan 1); `Mechanism`, `mechanism` (Task 2); `identity_links` (Task 2); `run_mechanism`, `MechResult` (Task 4); `llr_evidence` (Task 12); `DocObs` (Task 1).
- Produces:
  - `model.F, W, K = 8, 6, 8`, `TRUE = "t"`, `BASELINE_ERROR = 0.5`, `UNCERTAIN_H = 1.0`;
  - `@dataclass(frozen=True) Miner(hotkey, error=0.0, kind="honest", source=None, coldkey="", ip=None, index=0, k=1, noise=0.03)` with `.registered`; `kind` ∈ `honest | hidden | exact | perturb | partition`;
  - `wrong_value(r) -> str` (Zipf over W candidates);
  - `simulate_round(r, i, miners, k=K, f=F, noise=None) -> (list[DocObs], baseline scores)`;
  - `WorldRun(results: list[MechResult], skills: list[dict])`;
  - `run_world(miners, formula, seed, *, rounds=60, evaluate_from=1, k=K, mech=None, incumbent=None) -> WorldRun`;
  - `experiments.TAU_QUANTILE = 0.999`, `TAU_FLOOR = log(1000)`, `HONEST_ERRORS`, `OPERATOR_ERROR = 0.03`, `DELTA_SETTINGS`;
  - `null_llr(worlds=200, seed=0, miners=10, rounds=50, k=K, base=None) -> dict`: the calibration record (`formula`, `tau`, `q`, `floor`, `quantile`, `pairs`, …);
  - `operator_world(strategy, k, noise=0.03) -> list[Miner]`;
  - `operator_share(strategy, k, formula, seeds=3, rounds=60, last=10) -> float`;
  - `rank_swaps(floor, se_mult, seeds=3, rounds=150, gap=0.0) -> {"swaps_per_100", "rounds_to_b"}`;
  - `identity_false_links(errors=(0.002, 0.005, 0.01, 0.02, 0.05), seeds=20, rounds=50) -> {rate: share}`;
  - `experiments(quick=False) -> dict` (formulas limited to the registered ones); `markdown(res) -> str`;
  - CLI: `ledgerline sim calibrate [--worlds 200] [--seed 0] [--out ledgerline/score/calibration.json]` and `ledgerline sim experiments [--out docs/sim] [--quick]`. Both write with `atomic_write`, the JSON canonical.

- [ ] **Step 1: Write the failing tests**

```python
# tests/sim/test_model.py
import random

from ledgerline.sim.model import F, K, Miner, run_world, simulate_round, wrong_value


def test_rounds_are_seeded_and_shaped():
    ms = [Miner("a", 0.2), Miner("b", kind="exact", source="a"), Miner("h", 0.1, kind="hidden")]
    d1, b1 = simulate_round(random.Random("s"), 1, ms)
    d2, b2 = simulate_round(random.Random("s"), 1, ms)
    assert d1 == d2 and b1 == b2 and len(d1) == len(b1) == K
    o = d1[0]
    assert set(o.values) == {"a", "b"} and len(o.fields) == F  # hidden miners are not observed
    assert o.values["a"] == o.values["b"] and o.fps["a"] == o.fps["b"]
    assert o.scores["a"] == sum(not e for e in o.errors["a"]) / F


def test_wrong_values_follow_a_zipf_law():
    r = random.Random(0)
    draws = [wrong_value(r) for _ in range(6000)]
    assert draws.count("null") > draws.count("w1") > draws.count("w5") > 0
    assert "t" not in draws


def test_partition_copies_answer_uncertain_fields_in_turn():
    ms = [Miner("src", 0.0, kind="hidden")]
    ms += [Miner(f"p{j}", kind="partition", source="src", index=j, k=2) for j in range(2)]
    docs, _ = simulate_round(random.Random(1), 1, ms)
    for o in docs:
        for a, b in zip(o.values["p0"], o.values["p1"], strict=True):
            assert "null" in (a, b) or a == b == "t"  # never both answer an uncertain field
    assert any(o.values["p0"] != o.values["p1"] for o in docs)


def test_perturb_copies_drift_from_their_source():
    ms = [Miner("a", 0.1), Miner("b", kind="perturb", source="a", noise=0.5)]
    docs, _ = simulate_round(random.Random(2), 1, ms)
    assert any(o.fps["a"] != o.fps["b"] for o in docs)


def test_run_world_uses_the_production_mechanism():
    ms = [Miner("a", 0.05), Miner("b", kind="exact", source="a"), Miner("c", 0.2)]
    run = run_world(ms, "v3-syn-hard", "w", rounds=4, evaluate_from=3)
    assert len(run.results) == 2  # rounds 3 and 4
    last = run.results[-1]
    assert last.clustering.cluster_of("a") == ("a", "b")  # 4 rounds x 8 docs >= 20 shared
    assert last.weights["a"] == last.weights["b"] and last.top == ("a", "b")
```

```python
# tests/sim/test_experiments.py
import math

from ledgerline.sim.experiments import (
    TAU_FLOOR,
    identity_false_links,
    markdown,
    null_llr,
    operator_share,
    operator_world,
    rank_swaps,
)


def test_null_is_seeded_and_floored():
    a = null_llr(worlds=2, rounds=5, miners=4)
    assert a == null_llr(worlds=2, rounds=5, miners=4)
    assert a["pairs"] == 2 * 6 and a["tau"] >= round(TAU_FLOOR, 6)
    assert a["formula"] == "v4-syn-llr" and a["ip_bonus_included"] is True


def test_exact_copies_gain_nothing_once_clustered():
    """Exact copies draw no randomness, so k = 1 and k = 4 see the same world: a cluster is
    paid exactly what its best member alone would be."""
    one = operator_share("exact", 1, "v3-syn-hard", seeds=1, rounds=30, last=3)
    four = operator_share("exact", 4, "v3-syn-hard", seeds=1, rounds=30, last=3)
    assert math.isclose(one, four, rel_tol=0, abs_tol=1e-12)
    assert operator_share("exact", 4, "v1-syn", seeds=1, rounds=30, last=3) > one


def test_partition_pays_less_than_running_one_miner():
    one = operator_share("exact", 1, "v3-syn-hard", seeds=1, rounds=30, last=3)
    assert operator_share("partition", 2, "v3-syn-hard", seeds=1, rounds=30, last=3) < one


def test_operator_world_layout():
    ms = operator_world("partition", 3)
    assert [m.hotkey for m in ms if m.hotkey.startswith("op")] == ["op-src", "op0", "op1", "op2"]
    assert not ms[6].registered and {m.ip for m in ms[7:]} == {"10.9.9.9"}


def test_rank_swaps_and_identity_rows_are_bounded():
    r = rank_swaps(0.01, 2.0, seeds=1, rounds=56)
    assert 0.0 <= r["swaps_per_100"] <= 100.0 and 1 <= r["rounds_to_b"] <= 56
    assert rank_swaps(0.0, 0.0, seeds=1, rounds=20, gap=0.06)["rounds_to_b"] < 20
    fl = identity_false_links(errors=(0.0, 0.3), seeds=2, rounds=3)
    assert fl == {"0": 1.0, "0.3": 0.0}  # perfect miners are indistinguishable from copies


def test_markdown_has_every_row():
    res = {"ks": [1, 2], "formulas": ["v1-syn"], "seeds": 1,
           "operator_share": {f"{s}/{k}/v1-syn": 0.5 for s in ("exact", "perturb", "partition")
                              for k in (1, 2)},
           "rank_swaps_equal": {"x": {"swaps_per_100": 1.0, "rounds_to_b": 2.0}},
           "rank_swaps_gap_0.02": {"x": {"swaps_per_100": 1.0, "rounds_to_b": 2.0}},
           "identity_false_links": {"0.01": 0.25}}
    md = markdown(res)
    assert md.count("| exact |") == 2 and "| partition | 2 | 0.500 |" in md
    assert "| 0.01 | 0.25 |" in md and "do not edit by hand" in md


def test_sim_cli_writes_calibration_and_tables(tmp_path, monkeypatch, capsys):
    import json

    import ledgerline.sim.experiments as ex
    from ledgerline.cli import main

    out = tmp_path / "cal.json"
    assert main(["sim", "calibrate", "--worlds", "1", "--out", str(out)]) == 0
    cal = json.loads(out.read_text())
    assert cal["worlds"] == 1 and cal["tau"] >= round(TAU_FLOOR, 6)
    assert "honest pairs" in capsys.readouterr().out
    fake = {"ks": [1], "formulas": ["v1-syn"], "seeds": 1,
            "operator_share": {f"{s}/1/v1-syn": 0.5 for s in ("exact", "perturb", "partition")},
            "rank_swaps_equal": {}, "rank_swaps_gap_0.02": {}, "identity_false_links": {}}
    monkeypatch.setattr(ex, "experiments", lambda quick: fake)
    assert main(["sim", "experiments", "--quick", "--out", str(tmp_path / "sim")]) == 0
    assert json.loads((tmp_path / "sim" / "results.json").read_text()) == fake
    assert (tmp_path / "sim" / "results.md").read_text().startswith("# Ledgerline mechanism")
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/sim -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.sim'`.

- [ ] **Step 3: The model**

Create the empty `ledgerline/sim/__init__.py`, then:

```python
"""Simulated rounds for the weight mechanism (spec §13). Pure Python, seeded, no I/O.

A world is a list of miners answering K documents per round, F fields per document. Every
(document, field) has a hardness h = 0.25 + 1.5 u^2 (u uniform, so h is in [0.25, 1.75]). An
honest miner with error rate e gets a field wrong with probability min(1, e h) and then picks a
wrong value from a Zipf law over W candidates (candidate 0 is null), so popular confusions are
shared by chance, as real OCR and VLM mistakes are. A document's score is its fraction of
correct fields. The observations are real `DocObs`, so the production clusters, LLR and payout
code runs on them unchanged.

Copy strategies (red-team Evasion 1 and 2), each relaying a `source` miner's answers:
- exact: the same answers (the live copy and perturb miners: canonically identical);
- perturb: each field independently replaced by a fresh wrong value with probability `noise`,
  so whole-document identity drops below 90% while the source's mistakes are still shared;
- partition: certain fields (h < 1) are relayed; uncertain fields (h >= 1) are answered by one
  of the k copies each, in turn, and the others return null.
A miner whose kind starts with "hidden" answers but is not registered (a partition's source).

Only `random.Random.random()` is used: its stream is stable across Python versions for a seed.
Perturbing copies draw from a second stream, so every strategy and k sees the same honest world
(common random numbers): rows of a table differ only by the strategy.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass, field

from ..score.aggregate import ScoreState, skills, update_round
from ..score.mechanism import Mechanism, mechanism
from ..score.payout import MechResult, run_mechanism
from ..score.window import DocObs

F, W, K = 8, 6, 8  # fields per document, wrong-value candidates, documents per round
TRUE = "t"
BASELINE_ERROR = 0.5
_ZIPF = [1.0 / (c + 1) for c in range(W)]
UNCERTAIN_H = 1.0


@dataclass(frozen=True)
class Miner:
    hotkey: str
    error: float = 0.0  # honest/hidden: own per-field error rate
    kind: str = "honest"  # honest | hidden | exact | perturb | partition
    source: str | None = None  # copies: the miner whose answers they relay
    coldkey: str = ""
    ip: str | None = None
    index: int = 0  # partition: this copy's turn
    k: int = 1  # partition: number of copies
    noise: float = 0.03  # perturb: per-field replacement rate

    @property
    def registered(self) -> bool:
        return self.kind != "hidden"


def wrong_value(r: random.Random) -> str:
    u = r.random() * sum(_ZIPF)
    for c, w in enumerate(_ZIPF):
        u -= w
        if u < 0:
            return "null" if c == 0 else f"w{c}"
    return f"w{W - 1}"


def _answers(r: random.Random, noise: random.Random, m: Miner, hard: list[float],
             ans: dict[str, tuple[str, ...]], doc: int) -> tuple[str, ...]:
    if m.kind in ("honest", "hidden"):
        return tuple(TRUE if r.random() >= min(1.0, m.error * h) else wrong_value(r)
                     for h in hard)
    src = ans[m.source or ""]
    if m.kind == "exact":
        return src
    if m.kind == "perturb":  # its own stream: adding copies leaves the honest world unchanged
        return tuple(v if noise.random() >= m.noise else wrong_value(noise) for v in src)
    if m.kind == "partition":
        return tuple(v if h < UNCERTAIN_H or (doc * len(hard) + j) % m.k == m.index else "null"
                     for j, (v, h) in enumerate(zip(src, hard, strict=True)))
    raise ValueError(f"unknown miner kind {m.kind!r}")


def simulate_round(r: random.Random, i: int, miners: Sequence[Miner], k: int = K,
                   f: int = F, noise: random.Random | None = None
                   ) -> tuple[list[DocObs], list[float]]:
    """(observations of the registered miners, the baseline's document scores). Perturbing
    copies draw from `noise` (default: r)."""
    noise = noise if noise is not None else r
    fields = tuple(f"f{j}" for j in range(f))
    docs, base = [], []
    for d in range(k):
        hard = [0.25 + 1.5 * r.random() ** 2 for _ in range(f)]
        ans: dict[str, tuple[str, ...]] = {}
        for m in miners:  # sources come before their copies
            ans[m.hotkey] = _answers(r, noise, m, hard, ans, i * k + d)
        b = sum(r.random() >= min(1.0, BASELINE_ERROR * h) for h in hard)
        base.append(b / f)
        vals = {m.hotkey: ans[m.hotkey] for m in miners if m.registered}
        docs.append(DocObs(
            i, f"r{i}d{d}", fields,
            {hk: sum(v == TRUE for v in vs) / f for hk, vs in vals.items()},
            {hk: "|".join(vs) for hk, vs in vals.items()}, vals,
            {hk: tuple(v != TRUE for v in vs) for hk, vs in vals.items()}))
    return docs, base


@dataclass
class WorldRun:
    results: list[MechResult] = field(default_factory=list)  # one per evaluated round
    skills: list[dict[str, float]] = field(default_factory=list)


def run_world(miners: Sequence[Miner], formula: str, seed: str, *, rounds: int = 60,
              evaluate_from: int = 1, k: int = K, mech: Mechanism | None = None,
              incumbent: str | None = None) -> WorldRun:
    """Rounds 1..rounds through the production EMA and mechanism. The mechanism runs from round
    `evaluate_from` on (earlier rounds only feed the EMA and the window)."""
    mech = mech or mechanism(formula)
    r, noise = random.Random(seed), random.Random(f"{seed}/noise")
    state = ScoreState(formula=formula)
    reg = [m for m in miners if m.registered]
    coldkeys = {m.hotkey: m.coldkey or f"ck-{m.hotkey}" for m in reg}
    ips = {m.hotkey: m.ip for m in reg}
    window: list[list[DocObs]] = []
    out = WorldRun()
    for i in range(1, rounds + 1):
        docs, base = simulate_round(r, i, miners, k, noise=noise)
        update_round(state, {hk: {"syn": [o.scores[hk] for o in docs]} for hk in coldkeys},
                     {hk: [1.0] * len(docs) for hk in coldkeys}, {"syn": base})
        window = [*window, docs][-mech.window:]
        if i < evaluate_from:
            continue
        sk = skills(state)
        res = run_mechanism(formula, sk, coldkeys, [o for rnd in window for o in rnd],
                            incumbent, ips=ips, mech=mech)
        incumbent = res.incumbent
        out.results.append(res)
        out.skills.append(sk)
    return out
```

- [ ] **Step 4: The experiments**

```python
"""The spec §13 simulator rows: the LLR null and tau, operator share vs k, rank swaps vs delta,
and the identity link's false-link rate. Each function is seeded and returns plain dicts."""

from __future__ import annotations

import dataclasses
import itertools
import math
import random
import statistics
from typing import Any

from ..score.clusters import identity_links
from ..score.llr import llr_evidence
from ..score.mechanism import Mechanism, mechanism
from .model import K, Miner, run_world, simulate_round

TAU_QUANTILE = 0.999
TAU_FLOOR = math.log(1000)  # a statistical link always needs >= 1000:1 evidence
HONEST_ERRORS = (0.04, 0.08, 0.12, 0.16, 0.2, 0.3)
OPERATOR_ERROR = 0.03  # a clear leader: better than the best honest miner (0.04)


def _nearest_rank(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return s[max(0, math.ceil(q * len(s)) - 1)]


def null_llr(worlds: int = 200, seed: int = 0, miners: int = 10, rounds: int = 50, k: int = K,
             base: Mechanism | None = None) -> dict[str, Any]:
    """LLR of every pair of independent honest miners, all behind ONE IP (the IP bonus is in
    every sample), over a full window. Honest error rates are uniform in [0.02, 0.40]."""
    mech = dataclasses.replace(base or mechanism("v3-syn-hard"), llr_tau=None)
    llrs: list[float] = []
    informative: list[int] = []
    for w in range(worlds):
        r = random.Random(f"ledgerline-null/{seed}/{w}")
        honest = [Miner(f"h{j}", 0.02 + 0.38 * r.random()) for j in range(miners)]
        obs = [o for i in range(1, rounds + 1) for o in simulate_round(r, i, honest, k)[0]]
        ev = llr_evidence(obs, [m.hotkey for m in honest], mech,
                          {m.hotkey: "10.0.0.1" for m in honest})
        llrs += [e.llr for e in ev.values()]
        informative += [e.informative for e in ev.values()]
    q = _nearest_rank(llrs, TAU_QUANTILE)
    return {
        "formula": "v4-syn-llr", "tau": round(max(q, TAU_FLOOR), 6),
        "quantile": TAU_QUANTILE, "q": q, "floor": round(TAU_FLOOR, 6),
        "pairs": len(llrs), "worlds": worlds, "seed": seed, "miners": miners,
        "rounds": rounds, "docs_per_round": k, "ip_bonus_included": True,
        "llr_max": max(llrs), "llr_median": statistics.median(llrs),
        "informative_median": statistics.median(informative),
        "pairs_with_min_informative": sum(n >= mech.llr_min_informative for n in informative),
    }


def operator_world(strategy: str, k: int, noise: float = 0.03) -> list[Miner]:
    """Six honest miners plus one operator running k hotkeys on its own coldkeys and one IP."""
    honest = [Miner(f"h{j}", e, ip=f"10.0.0.{j + 1}") for j, e in enumerate(HONEST_ERRORS)]
    ip = "10.9.9.9"
    if strategy == "partition":
        ops = [Miner("op-src", OPERATOR_ERROR, kind="hidden")]
        ops += [Miner(f"op{j}", kind="partition", source="op-src", index=j, k=k, ip=ip)
                for j in range(k)]
    else:
        ops = [Miner("op0", OPERATOR_ERROR, ip=ip)]
        ops += [Miner(f"op{j}", kind=strategy, source="op0", noise=noise, ip=ip)
                for j in range(1, k)]
    return honest + ops


def operator_share(strategy: str, k: int, formula: str, seeds: int = 3, rounds: int = 60,
                   last: int = 10) -> float:
    """Mean over seeds and the last `last` rounds of the operator's total weight. The seed does
    not depend on the strategy or k (common random numbers), so rows differ only by them."""
    shares = []
    for s in range(seeds):
        run = run_world(operator_world(strategy, k), formula, f"share/{s}",
                        rounds=rounds, evaluate_from=rounds - last + 1)
        shares += [math.fsum(w for hk, w in res.weights.items() if hk.startswith("op"))
                   for res in run.results]
    return statistics.fmean(shares)


DELTA_SETTINGS = (("no hysteresis", 0.0, 0.0), ("floor 0.01 only", 0.01, 0.0),
                  ("0.01 / 1 SE", 0.01, 1.0), ("0.01 / 2 SE (spec)", 0.01, 2.0),
                  ("0.01 / 3 SE", 0.01, 3.0))


def rank_swaps(floor: float, se_mult: float, seeds: int = 3, rounds: int = 150,
               gap: float = 0.0) -> dict[str, float]:
    """Two leaders, 'a' (error 0.06) and 'b' (0.06 - gap), above four weaker miners, with 'a'
    the incumbent from round 1. Returns winner-pool changes per 100 rounds after the window
    is full (round 51 on) and the first round at which b holds the pool (rounds if never)."""
    mech = dataclasses.replace(mechanism("v3-syn-hard"), delta_floor=floor, se_mult=se_mult)
    swaps, first = [], []
    for s in range(seeds):
        ms = [Miner("a", 0.06), Miner("b", 0.06 - gap)]
        ms += [Miner(f"h{j}", e) for j, e in enumerate(HONEST_ERRORS[2:])]
        run = run_world(ms, "v3-syn-hard", f"swap/{gap}/{s}", rounds=rounds, mech=mech,
                        incumbent="a")
        tops = [res.top for res in run.results]
        late = tops[mech.window:]
        swaps.append(100 * sum(x != y for x, y in itertools.pairwise(late)) / max(1, len(late) - 1))
        first.append(next((n + 1 for n, t in enumerate(tops) if "b" in t), rounds))
    return {"swaps_per_100": statistics.fmean(swaps), "rounds_to_b": statistics.fmean(first)}


def identity_false_links(errors: tuple[float, ...] = (0.002, 0.005, 0.01, 0.02, 0.05),
                         seeds: int = 20, rounds: int = 50) -> dict[str, float]:
    """Share of windows in which two INDEPENDENT honest miners with the same error rate are
    identity-linked (identical on >= 90% of >= 20 shared documents)."""
    mech = mechanism("v3-syn-hard")
    out = {}
    for e in errors:
        hits = 0
        for s in range(seeds):
            r = random.Random(f"identity/{e}/{s}")
            ms = [Miner("a", e), Miner("b", e)]
            obs = [o for i in range(1, rounds + 1) for o in simulate_round(r, i, ms)[0]]
            hits += bool(identity_links(obs, ["a", "b"], mech.identity_min_docs,
                                        mech.identity_share))
        out[f"{e:g}"] = hits / seeds
    return out


def experiments(quick: bool = False) -> dict[str, Any]:
    ks = (1, 2, 4) if quick else (1, 2, 4, 8)
    seeds = 1 if quick else 3
    formulas = [f for f in ("v1-syn", "v3-syn-hard", "v4-syn-llr") if _known(f)]
    share = {f"{st}/{k}/{f}": round(operator_share(st, k, f, seeds=seeds), 4)
             for st in ("exact", "perturb", "partition") for k in ks for f in formulas}
    swaps = {name: rank_swaps(fl, se, seeds=seeds, rounds=110 if quick else 150)
             for name, fl, se in DELTA_SETTINGS}
    catch = {name: rank_swaps(fl, se, seeds=seeds, rounds=110 if quick else 150, gap=0.02)
             for name, fl, se in DELTA_SETTINGS}
    return {"ks": list(ks), "formulas": formulas, "seeds": seeds, "operator_share": share,
            "rank_swaps_equal": swaps, "rank_swaps_gap_0.02": catch,
            "identity_false_links": identity_false_links(seeds=5 if quick else 20)}


def _known(formula: str) -> bool:
    try:
        mechanism(formula)
    except ValueError:
        return False
    return True


def markdown(res: dict[str, Any]) -> str:
    ks, fs = res["ks"], res["formulas"]
    lines = ["# Ledgerline mechanism simulations (spec §13)", "",
             "Generated by `ledgerline sim experiments`; do not edit by hand.", "",
             "## Operator share vs k", "",
             ("Total weight of one operator running k hotkeys (6 honest miners, the operator "
              "better than the best of them; mean of the last 10 of 60 rounds over "
              f"{res['seeds']} seed(s)). Fair share at k = 1 is the k = 1 row."), "",
             "| strategy | k | " + " | ".join(fs) + " |", "|---|---|" + "---|" * len(fs)]
    for st in ("exact", "perturb", "partition"):
        for k in ks:
            cells = " | ".join(f"{res['operator_share'][f'{st}/{k}/{f}']:.3f}" for f in fs)
            lines.append(f"| {st} | {k} | {cells} |")
    for title, key in (("Rank swaps vs delta (equal leaders)", "rank_swaps_equal"),
                       ("A better challenger (error 0.04 vs 0.06)", "rank_swaps_gap_0.02")):
        lines += ["", f"## {title}", "", ("'a' is the incumbent from round 1; swaps are "
                                            "counted once the 50-round window is full."), "",
                  "| delta rule | swaps / 100 rounds | first round b holds the pool |",
                  "|---|---|---|"]
        lines += [f"| {name} | {v['swaps_per_100']:.1f} | {v['rounds_to_b']:.1f} |"
                  for name, v in res[key].items()]
    lines += ["", "## Identity false links between independent honest miners", "",
              "| per-field error rate | share of windows linked |", "|---|---|"]
    lines += [f"| {e} | {v:.2f} |" for e, v in res["identity_false_links"].items()]
    return "\n".join(lines) + "\n"
```

- [ ] **Step 5: The CLI**

```diff
--- a/ledgerline/cli.py
+++ b/ledgerline/cli.py
@@ -472,6 +472,31 @@
         print(f"(what-if {args.what_if}: computed, not compared)")
         return EXIT_OK
     return EXIT_OK if rep.ok else EXIT_MISMATCH
+
+
+def cmd_sim(args: argparse.Namespace) -> int:
+    """Spec §13 simulations. `calibrate` writes the v4-syn-llr tau file; `experiments` writes
+    results.json and results.md (the tables in docs/sim)."""
+    from .canon import canonical_json
+    from .validator.state import atomic_write
+
+    out = Path(args.out)
+    if args.sim_cmd == "calibrate":
+        from .sim.experiments import null_llr
+
+        res = null_llr(worlds=args.worlds, seed=args.seed)
+        atomic_write(out, canonical_json(res) + b"\n")
+        print(f"tau {res['tau']} (99.9th percentile {res['q']:.3f}, floor {res['floor']}) "
+              f"over {res['pairs']} honest pairs -> {out}")
+        return 0
+    from .sim.experiments import experiments, markdown
+
+    res = experiments(quick=args.quick)
+    out.mkdir(parents=True, exist_ok=True)
+    atomic_write(out / "results.json", canonical_json(res) + b"\n")
+    atomic_write(out / "results.md", markdown(res).encode())
+    print(markdown(res))
+    return 0
 
 
 def _formula_arg(v: str) -> str:
@@ -523,6 +548,16 @@
     rc.add_argument("--skip-signatures", action="store_true",
                     help="take signature outcomes from the log (no bittensor needed)")
     rc.set_defaults(fn=cmd_recompute)
+    sim = sub.add_parser("sim", help="mechanism simulations (spec section 13)")
+    ss = sim.add_subparsers(dest="sim_cmd", required=True)
+    cal = ss.add_parser("calibrate", help="honest-pair LLR null -> tau for v4-syn-llr")
+    cal.add_argument("--worlds", type=int, default=200)
+    cal.add_argument("--seed", type=int, default=0)
+    cal.add_argument("--out", default="ledgerline/score/calibration.json")
+    ex = ss.add_parser("experiments", help="operator share vs k, rank swaps, identity links")
+    ex.add_argument("--out", default="docs/sim")
+    ex.add_argument("--quick", action="store_true", help="fewer seeds and k values (tests)")
+    sim.set_defaults(fn=cmd_sim)
     return p
 
 
```

- [ ] **Step 6: Run the tests**

Run: `uv run pytest tests/sim -q && uv run pytest -q && uv run ruff check ledgerline tests`
Expected: all pass, the `tests/sim` files in under a minute. `test_exact_copies_gain_nothing_once_clustered` is the §13 claim for v3: an operator with k exact copies is paid exactly its k = 1 share.

- [ ] **Step 7: Commit**

```bash
git add ledgerline/sim ledgerline/cli.py tests/sim
git commit -m "feat(sim): seeded mechanism simulator (LLR null, operator share vs k, rank swaps, identity links)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 14: Calibrate τ, register `v4-syn-llr`, generate the §13 tables

D7, D8. τ is computed once by the simulator and committed as data (`ledgerline/score/calibration.json`). `mechanism.py` reads it at import, and a test pins it. A different τ is a new formula id, never an edit, so every logged `v4-syn-llr` round keeps its meaning.

Run the calibration **before** registering the formula: once `v4-syn-llr` is registered, `mechanism.py` needs the file at import, and the calibration command imports `mechanism.py`.

**Files:**
- Create: `ledgerline/score/calibration.json` (generated)
- Modify: `ledgerline/score/mechanism.py` (`CALIBRATION`, `calibrated_tau`, `v4-syn-llr`)
- Modify: `ledgerline/score/aggregate.py` (`FORMULAS` gains `v4-syn-llr`)
- Create: `docs/sim/results.json`, `docs/sim/results.md` (generated)
- Test: `tests/score/test_clusters.py`, `tests/score/test_aggregate.py`, `tests/sim/test_experiments.py`, `tests/test_mechanism_e2e.py` (append to each)

**Interfaces:**
- Consumes: `null_llr`, `experiments`, `markdown` and the `ledgerline sim` CLI (Task 13); statistical links (Task 12).
- Produces:
  - `CALIBRATION: Path` (next to `mechanism.py`);
  - `calibrated_tau(path: Path = CALIBRATION) -> float`. Raises `ValueError("<path> is not a v4-syn-llr calibration")` unless the file is an object with `formula == "v4-syn-llr"` and a finite float `tau`;
  - `MECHANISMS["v4-syn-llr"] = Mechanism("v4-syn-llr", clusters=True, llr_tau=calibrated_tau())`, all other constants as in `v3-syn-hard`;
  - `FORMULAS["v4-syn-llr"] = {"syn": 1.0}`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/score/test_clusters.py`:

```python
def test_v4_tau_is_pinned_to_its_calibration():
    """A different tau is a different formula: add v5-..., never edit calibration.json."""
    import json

    from ledgerline.score.mechanism import CALIBRATION

    v4 = mechanism("v4-syn-llr")
    cal = json.loads(CALIBRATION.read_bytes())
    assert v4.llr_tau == cal["tau"] == 6.907755
    assert (cal["formula"], cal["quantile"], cal["ip_bonus_included"]) == ("v4-syn-llr", 0.999,
                                                                           True)
    assert v4.to_dict() | {"formula": "v3-syn-hard", "llr_tau": None} == V3.to_dict()


def test_bad_calibration_is_refused(tmp_path):
    import pytest

    from ledgerline.score.mechanism import calibrated_tau

    for bad in ('{"formula": "v4-syn-llr", "tau": "7"}', '{"formula": "v5", "tau": 7.0}', "[]"):
        p = tmp_path / "c.json"
        p.write_text(bad)
        with pytest.raises(ValueError, match="not a v4-syn-llr calibration"):
            calibrated_tau(p)
```

Append to `tests/score/test_aggregate.py`:

```python
# -- Plan 3: v4 ------------------------------------------------------------------------------


def test_v4_formula_is_known():
    d = to_dict(run(ScoreState(), [0.8]))
    d["formula"] = "v4-syn-llr"
    assert from_dict(d).formula == "v4-syn-llr"
```

Append to `tests/sim/test_experiments.py` (perturbing copies, which identity cannot see, gain nothing under v4):

```python
# -- Plan 3: v4-syn-llr ----------------------------------------------------------------------


def test_v4_perturbing_copies_gain_nothing():
    """The §13 claim behind v4: with common random numbers, an operator adding perturbing
    copies is paid exactly what its single best hotkey earns (they are linked and split)."""
    one = operator_share("exact", 1, "v4-syn-llr", seeds=1, rounds=30, last=3)
    assert operator_share("perturb", 4, "v4-syn-llr", seeds=1, rounds=30, last=3) == one
    assert operator_share("perturb", 4, "v3-syn-hard", seeds=1, rounds=30, last=3) > one
```

Append to `tests/test_mechanism_e2e.py`:

```python
# -- Plan 3: v4-syn-llr ----------------------------------------------------------------------


def test_v4_switch_keeps_the_clusters_and_recomputes(tmp_path):
    """v4 on the live fleet's shape: the same clusters as v3 (the honest vlm-b shares no rare
    mistake with vlm), the switch is logged, and every round recomputes."""
    pub = published(tmp_path, formula="v4-syn-llr")
    logs = PublishedLogs(pub)
    last = logs.get(3)
    assert logs.get(1)["formula_change"] == {"from": "v1-syn", "to": "v4-syn-llr"}
    assert last["mechanism"]["llr_tau"] == 6.907755
    assert last["clusters"]["clusters"] == [["copy", "perturb", "vlm"], ["vlm-b"]]
    assert {lk["kind"] for lk in last["clusters"]["links"]} == {"identity"}
    for i in (1, 2, 3):
        rep = recompute_round(logs, i, verify=verify)
        assert rep.ok, "\n".join(rep.lines())
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/score/test_clusters.py tests/score/test_aggregate.py tests/sim/test_experiments.py tests/test_mechanism_e2e.py -q`
Expected: FAIL: `ImportError: cannot import name 'CALIBRATION'`, `ValueError: no weight mechanism for formula 'v4-syn-llr'`, `ValueError: state: unknown formula 'v4-syn-llr'`.

- [ ] **Step 3: Calibrate τ**

Run: `uv run ledgerline sim calibrate`
Expected (about 2 minutes):

```text
tau 6.907755 (99.9th percentile -17.994, floor 6.907755) over 9000 honest pairs -> ledgerline/score/calibration.json
```

`ledgerline/score/calibration.json`:

```json
{"docs_per_round":8,"floor":6.907755,"formula":"v4-syn-llr","informative_median":19.0,"ip_bonus_included":true,"llr_max":-10.383368592,"llr_median":-165.625828345,"miners":10,"pairs":9000,"pairs_with_min_informative":6593,"q":-17.99405024,"quantile":0.999,"rounds":50,"seed":0,"tau":6.907755,"worlds":200}
```

The 99.9th percentile of the honest null is far below zero. Honest pairs share few rare mistakes and pay `log(1 − φ)` for every one they do not share, so the floor log 1000 sets τ. If you get a different `tau`, stop: the null changed (seed, model or LLR code differs from this plan). Do not edit the test to match.

- [ ] **Step 4: Register the formula**

```diff
--- a/ledgerline/score/mechanism.py
+++ b/ledgerline/score/mechanism.py
@@ -6,9 +6,13 @@
 
 from __future__ import annotations
 
+import json
 import math
 from dataclasses import asdict, dataclass
+from pathlib import Path
 from typing import Any
+
+CALIBRATION = Path(__file__).with_name("calibration.json")
 
 
 @dataclass(frozen=True)
@@ -32,9 +36,20 @@
         return asdict(self)
 
 
+def calibrated_tau(path: Path = CALIBRATION) -> float:
+    """tau for v4-syn-llr, written by `ledgerline sim calibrate` (the honest-pair null's 99.9th
+    percentile, floored at log 1000). A new tau needs a new formula id, never an edit."""
+    cal = json.loads(path.read_bytes())
+    if (not isinstance(cal, dict) or cal.get("formula") != "v4-syn-llr"
+            or not isinstance(cal.get("tau"), float) or not math.isfinite(cal["tau"])):
+        raise ValueError(f"{path} is not a v4-syn-llr calibration")
+    return cal["tau"]
+
+
 MECHANISMS: dict[str, Mechanism] = {
     "v1-syn": Mechanism("v1-syn", clusters=False),
     "v3-syn-hard": Mechanism("v3-syn-hard", clusters=True),
+    "v4-syn-llr": Mechanism("v4-syn-llr", clusters=True, llr_tau=calibrated_tau()),
 }
 
 
```

```diff
--- a/ledgerline/score/aggregate.py
+++ b/ledgerline/score/aggregate.py
@@ -19,6 +19,7 @@
     "v1-syn": {"syn": 1.0},
     "v2-syn-photo": {"syn": 0.7, "photo": 0.3},
     "v3-syn-hard": {"syn": 1.0},
+    "v4-syn-llr": {"syn": 1.0},
 }
 
 
```

- [ ] **Step 5: Run the tests**

Run: `uv run pytest -q && uv run ruff check ledgerline tests scripts`
Expected: all pass.

Check that the calibration ships in the wheel (`deploy_push.sh` installs a built package, not the tree):

```bash
uv build --wheel -o dist && uv run python -m zipfile -l dist/ledgerline-0.1.0-py3-none-any.whl | grep calibration.json
```

Expected: one line starting with `ledgerline/score/calibration.json` (hatchling ships package data by default; checked while writing this plan). If it is missing, the deployed validator would fail at import: add the file to `[tool.hatch.build.targets.wheel]` before going on.

- [ ] **Step 6: Generate the §13 tables**

Run: `uv run ledgerline sim experiments`
Expected (about 3 minutes): it writes `docs/sim/results.json` and `docs/sim/results.md` and prints the markdown. The tables are seeded and must match these digits:

````markdown
# Ledgerline mechanism simulations (spec §13)

Generated by `ledgerline sim experiments`; do not edit by hand.

## Operator share vs k

Total weight of one operator running k hotkeys (6 honest miners, the operator better than the best of them; mean of the last 10 of 60 rounds over 3 seed(s)). Fair share at k = 1 is the k = 1 row.

| strategy | k | v1-syn | v3-syn-hard | v4-syn-llr |
|---|---|---|---|---|
| exact | 1 | 0.258 | 0.421 | 0.421 |
| exact | 2 | 0.410 | 0.421 | 0.421 |
| exact | 4 | 0.582 | 0.421 | 0.421 |
| exact | 8 | 0.735 | 0.421 | 0.421 |
| perturb | 1 | 0.258 | 0.421 | 0.421 |
| perturb | 2 | 0.383 | 0.497 | 0.421 |
| perturb | 4 | 0.534 | 0.587 | 0.421 |
| perturb | 8 | 0.689 | 0.680 | 0.421 |
| partition | 1 | 0.258 | 0.421 | 0.421 |
| partition | 2 | 0.135 | 0.081 | 0.081 |
| partition | 4 | 0.089 | 0.053 | 0.016 |
| partition | 8 | 0.080 | 0.048 | 0.007 |

## Rank swaps vs delta (equal leaders)

'a' is the incumbent from round 1; swaps are counted once the 50-round window is full.

| delta rule | swaps / 100 rounds | first round b holds the pool |
|---|---|---|
| no hysteresis | 2.4 | 2.3 |
| floor 0.01 only | 0.0 | 51.0 |
| 0.01 / 1 SE | 0.0 | 51.7 |
| 0.01 / 2 SE (spec) | 0.3 | 144.3 |
| 0.01 / 3 SE | 0.0 | 150.0 |

## A better challenger (error 0.04 vs 0.06)

'a' is the incumbent from round 1; swaps are counted once the 50-round window is full.

| delta rule | swaps / 100 rounds | first round b holds the pool |
|---|---|---|
| no hysteresis | 0.0 | 1.0 |
| floor 0.01 only | 0.0 | 1.0 |
| 0.01 / 1 SE | 0.0 | 1.0 |
| 0.01 / 2 SE (spec) | 0.0 | 6.0 |
| 0.01 / 3 SE | 0.0 | 39.7 |

## Identity false links between independent honest miners

| per-field error rate | share of windows linked |
|---|---|
| 0.002 | 1.00 |
| 0.005 | 1.00 |
| 0.01 | 0.20 |
| 0.02 | 0.00 |
| 0.05 | 0.00 |
````

What the tables show (the claims Task 15 quotes):
- **Exact copies:** under `v3-syn-hard` and `v4-syn-llr` the operator earns 0.421 whatever k is, its k = 1 share. Under `v1-syn` it rises from 0.258 to 0.735 at k = 8.
- **Perturbing copies** dodge the identity link, so `v3-syn-hard` pays them (0.497–0.680). `v4-syn-llr` links them by their shared rare mistakes: 0.421 at every k.
- **Partition** pays less than one honest hotkey under every formula.
- **δ rule:** with equal leaders the spec's δ = max(0.01, 2·SE) almost never flips the pool. A clearly better challenger (0.04 vs 0.06 error) takes it in about 6 rounds.
- **Identity false links:** two independent near-perfect miners (per-field error ≤ 0.005) are identity-linked in every window, 0.20 of windows at 0.01, none at ≥ 0.02. This is a spec limit, recorded in the report, not fixed here.

- [ ] **Step 7: Commit**

```bash
git add ledgerline/score/calibration.json ledgerline/score/mechanism.py ledgerline/score/aggregate.py docs/sim tests/score/test_clusters.py tests/score/test_aggregate.py tests/sim/test_experiments.py tests/test_mechanism_e2e.py
git commit -m "feat(score): v4-syn-llr with tau calibrated on the seeded honest null; spec 13 tables

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 15: GATED deploy of `v4-syn-llr`, and the recompute evidence

The final increment (D16). Same discipline as Task 11: the code goes out first with the formula unchanged (`v3-syn-hard`), and the switch is a separate GATE. The deciding check comes before the switch: with only three hard-link groups live, rarity estimates are coarse (p̂ ≥ 1/3), so the preview must show **no** statistical link on the live fleet. If one appears, the switch does not happen and the user decides.

**Files:**
- Modify: `docs/mechanism-deploy.md` (new section "v4-syn-llr")

**Interfaces:**
- Consumes: Tasks 11–14 (live `v3-syn-hard`, `v4-syn-llr` registered, `docs/sim/results.md`).
- Produces:
  - netuid 697 on `v4-syn-llr`;
  - the evidence section: preview, switch round, ordering, the recompute of every published Plan 3 round, `--chain`, and the simulator tables' link.

- [ ] **Step 1: Preflight and preview (local, read-only)**

```bash
uv run pytest -q && uv run ruff check ledgerline tests scripts && git status --short && git rev-parse HEAD
rm -rf ops/live-public && mkdir -p ops/live-public && scp -r ledgerline-vps:/root/ledgerline/public/rounds ops/live-public/
uv run ledgerline recompute --public ops/live-public --skip-signatures
uv run ledgerline recompute --public ops/live-public --skip-signatures --what-if v4-syn-llr
```

Expected:
- the latest published round (a `v3-syn-hard` round) is `MATCH`;
- the what-if prints the **same three clusters** as that round: the `vlm` cluster (the winner pool), {vlm-b}, and the four floor miners.

Any other membership means a statistical link fired on honest miners: **stop**. Report the what-if output and the pair to the user. The likely cause is a systematic shared miss, for example both models returning null for the same field, which the coarse live rarity cannot discount.

- [ ] **Step 2: GATE: deploy the code (formula stays `v3-syn-hard`) and restart `validator` and `public`**

Ask: "Deploy `<sha>` with `deploy_push.sh` and restart `validator` and `public` right after a round finishes. The formula stays `v3-syn-hard`." On yes:

```bash
LEDGERLINE_DEPLOY_CONFIRM=ledgerline-vps bash scripts/deploy_push.sh ledgerline-vps <sha>
ssh ledgerline-vps 'cat /root/ledgerline/data/heartbeat.json'   # wait until last_round has just advanced
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf restart validator public'
```

After the next round, read-only:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data'
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data --what-if v4-syn-llr'
```

Expected:
- `MATCH` under `v3-syn-hard`, with `mechanism_params` ok (the v3 constants did not change);
- the what-if on the latest private round shows the three clusters of Step 1. The same stop rule applies.

- [ ] **Step 3: GATE: switch to `v4-syn-llr`**

Ask: "Set `LEDGERLINE_FORMULA='v4-syn-llr'` in /root/ledgerline/env/validator.env and restart the validator right after a round finishes. The clusters stay as previewed; from now on perturbing copies are caught as well." On yes:

```bash
ssh ledgerline-vps "cd /root/ledgerline && sed -i \"s/^LEDGERLINE_FORMULA=.*/LEDGERLINE_FORMULA='v4-syn-llr'/\" env/validator.env && grep -c \"^LEDGERLINE_FORMULA='v4-syn-llr'\" env/validator.env"
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf restart validator'
```

Expected: `1`; `validator: started`. Roll back with `LEDGERLINE_FORMULA='v3-syn-hard'` and a restart (logged as another `formula_change`).

- [ ] **Step 4: Verify (read-only)**

After the next round:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data'
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/python app/scripts/check_ordering.py data roles.json'
```

Expected:
- formula `v4-syn-llr`; `formula_change` ok (`v3-syn-hard` → `v4-syn-llr`); `mechanism_params` ok (`llr_tau` 6.907755); the three clusters; `MATCH`;
- check_ordering `OK` (E1–E5).

Two tempos later (≈ 2.4 h), once the switch round is published, recompute **every published Plan 3 round** from `public/` and the validator's on-chain commitment, then match the chain's weights row:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && export HOME=/root/ledgerline/home && for i in $(seq <first ll-round/3 round> <latest published round>); do printf "%s " $i; .venv/bin/ledgerline recompute --chain --round $i 2>&1 | tail -1; done'
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/python app/scripts/check_ordering.py public roles.json'
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --chain; echo exit=$?'
```

Expected:
- one `MATCH` per round: with `--chain`, each round's s_i hashes to the committed s_0 (`chain_link`) under the committed schedule (`chain_anchor`). `chain_log_hash` is skipped for these rounds, since the latest commitment is newer than round i + 1 (D20). A round the validator missed is not in the index, and its line is `recompute`'s `error: ...` instead: record it as missed;
- check_ordering `OK`;
- `--chain` exit 0 (`on-chain row = round N's submitted u16 (set)`, then round N with `chain_validator`, `chain_anchor`, `chain_round` and `chain_link` ok). Exit 3: retry every 20 minutes, at most 6 times (D10). Exit 1: stop and debug.

- [ ] **Step 5: Record the evidence**

Append a "v4-syn-llr" section to `docs/mechanism-deploy.md`, values copied from the outputs above:
- **Code:** `<sha>`.
- **Preview:** Step 1 and Step 2 what-if outputs, verbatim.
- **Switch round:** index, `formula_change`, clusters, winner pool, u16.
- **Ordering:** check_ordering on `data` and `public`.
- **Recompute:** the per-round `MATCH` list (first and last round, count, and any missed rounds), and every `--chain` attempt with its exit code.
- **Simulator:** a link to `docs/sim/results.md`, with one sentence per table stating what it shows, quoting only numbers that appear in it.

```bash
git add docs/mechanism-deploy.md
git commit -m "docs: v4-syn-llr live on netuid 697; every Plan 3 round recomputes

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
## Deferred (and why it is safe to defer)

| Item | Spec | Why it can wait |
|---|---|---|
| Photo anchors and the two-stratum formula `v2-syn-photo` | §4.4, §6.3 | The mechanism takes skills from any formula. Clusters and payout read `skill_syn` through `run_mechanism` and never look at strata. Adding the photo stratum later is one more formula id, switched and logged the same way (D8). Recompute already reads the formula from each log, so the old rounds stay reproducible. The id `v2-syn-photo` stays reserved. |
| Gateway (customer API) | §10 | It reads the same published logs and leaderboard; neither the incentive nor its recompute depends on it. The leaderboard's Cluster column (Task 7) is the only §10 item the mechanism needs. |
| TLS on miner axons | §10 | The validator reaches the miners on the same host, and iptables admits only the VPS IP on 8091–8099 (README section 9). Every response is sr25519-signed and verified, and the log holds the signature, so integrity never depends on the transport; recompute re-checks it. The leaderboard is plain HTTP too: the deploy template binds `serve-public` to 127.0.0.1, but on 2026-12-10 the live config was rebound to 0.0.0.0:8100 (D4), bounded to 64 connections of 20 s each (Plan 2 review I-2). It serves only public data, and a log altered in transit fails `recompute` (its sha256, then `chain_*` under `--chain`, D20). |
| supervisord auto-start on reboot | — (user decision) | The user chose a manual start. After a reboot, README section 10 starts everything and section 9 re-applies iptables. A restart is lossless for the mechanism: the window is rebuilt from the logs (D2), the journal resumes an interrupted round, and rounds missed while down are logged as `missed` (Review Focus 2). |
| Collateral | V1 | Today the Sybil cost is the registration burn plus clustering. The §13 table shows exact copies earn nothing under `v3`/`v4`, and partitioning earns less than one honest hotkey. Collateral raises the cost of evasions the tables do not cover; it needs a stake design and changes no mechanism code here. |
| Partition, inverter and leak demo miners | V1 | The simulator measures partition (D15) under the production code. The live fleet shows exact and perturb copies, which is the §9 demo. New adversarial backends are miner-side code; they do not touch the mechanism, recompute or the log format. |
| Stake-mode miner auth refresh (Plan 2 ledger T12 L103) | §3.3 | `Authorizer(min_stake=...)`, `Authorizer.update(neurons)` and `BtRequestVerifier.set_trusted(authorizer.trusted())` have no caller. The miner CLI builds `Authorizer(s.allowlist)` with no `min_stake`, so stake mode is off and no trust set can go stale. This is miner-side auth, outside the weight mechanism. Whoever adds a min-stake setting must add the metagraph poll that calls `authorizer.update(snapshot.neurons)` and then `verifier.set_trusted(authorizer.trusted())`, with a test that a validator dropping below the stake is refused after the refresh. |
| Field 3 for older rounds, and logs from before a re-anchor | §7 step 1 | `CommitmentOf` keeps only the latest commitment, so field 3 speaks about the newest round or two (D20), and after a re-anchor the old directory fails `chain_anchor`. Reading the commitment as of round i's commit block needs an archive node. Meanwhile `chain_link` ties every published s_i to the committed s_0, and every log names its predecessor's hash (`prev_log_hash`, checked per round), so the newest bound round (Task 11 Step 4) binds all earlier ones once the rounds between are published. |
| Permutation test instead of the parametric LLR | §6.5 [V1] | The LLR's τ is calibrated on a seeded null (D7) with a 1000:1 floor, and every link logs its evidence (`llr`, `informative`), so a permutation test can later replace the threshold as a new formula id without changing the log. |

---

## Self-review

- [ ] **Spec coverage:**
  - §6.5 coldkey and identity links: Task 2. Statistical links, rarity and IP evidence: Task 12. Components, cluster skill = max and equal split: Tasks 2–4.
  - §6.6 40/60 pool: Task 3. Challenger δ: Task 4. Validators weight 0 and UID 0 no burn: D17, already enforced, kept by `test_loop` and recompute's `u16`.
  - §6.7 quantization mirror: Plan 2's `chain_u16`, compared by recompute (Task 9) and the subnet limits checked in Task 11 Step 2.
  - §6.3 logged, versioned switch: Task 6.
  - §7 recompute steps 1–6: Task 9; images are reported as skipped. Step 1's "against the committed anchor": the commitment read (Task 8) and the five `chain_*` checks (Task 9, D20), probed live in Task 11 Step 4.
  - §9 demo expectations: E4/E5 in Task 7, made live in Tasks 11 and 15, with D1's coldkey fix.
  - §10 cluster column: Task 7.
  - §13 simulator rows: Tasks 13–14.
  - Plan 1 follow-ups: overlapping clusters (Task 3), libm determinism (D19).
  - Plan 2 ledger items this plan owns: T20 L152 (forged self-consistent directory) → Tasks 8–9, D20; T6 L67 (unbounded i, log identity) → Task 9; parked M6 → Task 7, D21; T7 L76 (`_wrap` negative paths) → Task 8; T12 L103 (stake-mode trust refresh) → Deferred; review minors A–D → Task 10, D22.
- [ ] **Interfaces line up:**
  - `obs_from_record` (Task 1) is the only reader of round logs for the mechanism. It is used by `History` (Task 5), the loop (Task 6) and recompute (Task 9).
  - `run_mechanism(formula, skills, coldkeys, window, incumbent, *, ips, coldkey_exempt, mech)` has the same signature in Tasks 4, 6, 9 and 13.
  - `MechResult.log_fields()` keys `clusters` and `payout` are what Task 6 logs, Task 7 reads and Task 9 compares.
  - `Chain.commitment` / `Commitment` (Task 8) are read once by `cli._read_chain` (Task 9) into an `OnChain`, which `recompute_round` and `match_chain` take as `onchain=`. The fields it parses are exactly what `commitment_fields` (Plan 2) writes: s_0, `schedule_bytes` (inverted by `parse_schedule`), sha256(prev_log_hash + state_hash).
  - `last_set_unconfirmed` is written by the loop's not-due plan (Task 7) and read only by `chain_weights` (Task 7), which the leaderboard and `match_chain` (Task 9) share.
- [ ] **No placeholders:** every code step shows the full file or an exact diff against `c226639`. The only `<...>` values are live outputs a GATE step produces (`<sha>`, new ss58s, round indices) and the README's re-anchor `<label>`, which the operator picks.
- [ ] **Tests pin the Review Focus:** 1 → Task 12 + E5; 2 and 3 → Task 6 (+ Task 9's `ll-round/2` replay); 4 → Task 5 + Task 9's forged-directory test; 5 → Task 4.
- [ ] **Every VPS write is a GATE:** Task 11 Steps 3, 5, 6, 7 and 8; Task 15 Steps 2 and 3. All other VPS commands are reads, including the commitment probe and the `--chain` recomputes added to Task 11 Step 4, Task 11 Step 9 and Task 15 Step 4.
- [ ] **Stale facts:** Plan 1 is not merged (PR #1 `feat/core-library` → `main` is open). `serve-public` is live on 0.0.0.0:8100 since 2026-12-10 (D4, 64 connections, 20 s each); only the deploy template still binds 127.0.0.1.
- [ ] **Increments:** after Task 9 (`v3-syn-hard` mechanism), Task 10 (Plan 2 residuals; the `v3-syn-hard` deploy state), Task 13 (simulator, no `v4` yet) and Task 14 (`v4-syn-llr`), the full suite and `ruff check` pass. All four states were run on a scratch copy of `c226639` after the self-review amendment (Task 10's re-anchor test is skipped on Windows; its README line was run by hand in Git Bash).
