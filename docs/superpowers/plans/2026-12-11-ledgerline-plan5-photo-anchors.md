# Ledgerline Plan 5: Photo anchors (real phone photos with exact ground truth) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Score miners on real phone photos of printed documents whose ground truth is exact, so a miner tuned only to our synthetic renders cannot win (spec §8). By the end, the live testnet subnet (netuid 697) should:
- hold a private pool of 40 generated documents, printed by the user and photographed 3 times each (120 photos), committed on chain by a Merkle root when the pool is activated;
- show 2 of those photos in every round (6 synthetic + 2 photo documents), each with a fresh seeded light augmentation, and retire each photo after 20 exposures;
- keep every photo result sealed in the published logs until its document retires, then publish the salt, the ground truth and the sealed results, so `ledgerline recompute` turns "inconclusive" into "match";
- pay with `v5-syn-photo-llr`: `skill = skill_syn^0.7 · skill_photo^0.3` (spec §6.3) on the live `v4-syn-llr` mechanism, switched only after measuring that honest miners beat the floor miners on the photos.

**Architecture:**
- **`ledgerline/anchors/`, a new package**:
  - `pool.py`: the private pool (master seed, per-document seeds and salts, ground truth, manifest);
  - `printing.py`: the A4 print PDF and the photo guide;
  - `photos.py`: ingest (content matching with ORB + homography, EXIF orientation, metadata stripping, caps, contact sheet);
  - `commit.py`: the public leaves (`pool.json`) and their RFC 6962 Merkle root;
  - `schedule.py`: which anchors a round shows (rule `anchor-select/1`), exposure counts, retirement, pool switches;
  - `source.py`: the validator's view of an ingested pool and the round documents it makes;
  - `seal.py`: sealing photo results in the round log, the private sidecar and the reveals;
  - `measure.py`: the honest-miner check;
  - `fakepool.py`: a pool without Chromium, printer or phone, for tests (like `validator/fakechain.py`).
- **The root lives in the score state.** `ScoreState.anchors` holds the pool id, its root and the exposure counts. `state_hash`, and with it commitment field 3 of every round, commits them. The commitment layout does not change.
- **Validator:** round logs become `ll-round/4`. Before rendering, `run_round` applies a logged pool switch (`anchor_pool_change`) and picks the anchors. It scores per stratum, logs each miner's mean photo score (`photo_means`), and seals the photo results before writing the log. After publishing, it writes `pool.json` and the reveals.
- **`ledgerline recompute`** re-picks the anchors from the seed and the pre-state against the published `pool.json`. Sealed rounds are INCONCLUSIVE (exit 3), never MATCH. After the reveal, it checks the salted truth commitment, regenerates the truth, checks each sealed digest and re-scores the photos.
- **Weights:** formula `v5-syn-photo-llr`. It has the same mechanism constants as `v4-syn-llr`. Its stratum powers go through `stratum_pow`, which gives the same float on every machine.

**Tech Stack:**
- Plans 1–3: Python 3.12, uv, pytest, Playwright Chromium (rendering), Pillow, numpy.
- OpenCV (`opencv-python-headless` 5.1.0.95) is already in `uv.lock` as a dependency of the `ocr` extra (rapidocr). The ingest uses it, so there is no new locked dependency.
- HEIC is decoded only when `pi-heif` is installed by hand on the operator's machine (D-HEIC).

**Spec:** `docs/superpowers/specs/2026-12-09-ledgerline-design.md`. Read §4.2 (round flow, "2 photo anchors"), §4.3 (commitments), §6.1–6.3 (strata and the combination rule), §7 (publication: "Photo-anchor ground truth is replaced by its hash until the anchor retires") and §8 (photo anchors) before starting.

**Base:** commit `46bd748` on `feat/network` (Plans 1–3 merged; the live formula is `v4-syn-llr`). Every code block below was run on a scratch worktree of `46bd748`:
- the full suite and `ruff check .` pass at the end of Task 1, Task 4 and Task 7;
- each task's own tests pass at its end;
- Task 1's `ledgerline anchors build` produced a real 40-page `print.pdf` there from a throwaway seed (1 min 34 s).

Diffs are against the state the previous task leaves; for Task 1, against `46bd748`.

**Series:** Plan 5. Plan 4 (the gateway, spec §10) is written in parallel and is out of scope here.

**Order of work.** Task 1 is self-contained: run it as soon as the plan is approved, so the user can print and photograph while Tasks 2–7 are built. Tasks 8–9 are live and GATED; Task 10 records the evidence.

**Timeline (P5 arithmetic).**
- 120 photos × 20 exposures = 2,400 exposures.
- At 2 anchors per round and 48 rounds a day (Δ = 30 min), that is 96 exposures a day, so the pool lasts 2,400 / 96 = **25 days**.
- The 40 documents form 5 cohorts of 8. A cohort is 24 photos × 20 = 480 exposures, so it lasts 5 days. Its documents are revealed then, plus the publication lag of 2 tempos (about 2.5 h).
- If the pool is activated by 2026-12-18, it runs to about 2027-01-12, the hackathon deadline. The first reveal (cohort 0) comes about 5 days after activation.

---

## Plan-time decisions

The brief proposed P1–P8. Each is adopted or refined here; the extra decisions D-* close gaps the brief left open.

| # | Decision | Why |
|---|---|---|
| P1 | **Pool.** `ledgerline anchors build` draws a 32-byte master seed with `secrets.token_bytes`. The seed is never printed; it is written to `master_seed.bin` (0600) beside the manifest. Everything else is derived from it, domain-separated: `derive(master, what, k) = sha256("ledgerline-anchor/1" ‖ what ‖ master ‖ k)`. That gives the pool id (`pool-` + 12 hex), an opaque doc id (16 hex), the document seed and a 32-byte salt per document. 40 documents: families in a seeded order, cycling, give 14/13/13 over the 3 schemas; layout variants 0–2 cycle in a seeded order, so all 9 (family, variant) pairs appear 4–5 times. Defects follow the round rate (`DEFECT_RATE`). Every document is tier `clean`. The manifest (`ll-anchor-manifest/1`, 0600) holds per document: doc id, page, cohort, schema_id, variant, defective, seed, salt, ground truth, `truth_commit` and the sha256 of the rendered page. It pins the generator: `code_sha` (a warning if dirty), ledgerline version, font pack, Chromium, Playwright. `load_manifest` regenerates every ground truth and refuses a pool the running generator does not reproduce. | The brief asks for an even spread over families and tiers. Tiers are image augmentations of a render (`scan`, `camera`). A printed and photographed page is its own real distortion, and printing an already-distorted render would distort it twice. So the spread is over families and layout variants, and the real photo stands in for the tier. Regenerating the truth on load catches a generator change before it scores anyone against a stale truth. |
| P1b | **Where the private pool lives.** Locally: `ops/anchors/<pool id>/` (`ops/` is gitignored). The CLI refuses any output path inside the checkout that is not under `ops/` (`_repo_safe_dir`). On the VPS: `/root/ledgerline/secrets/anchors/<pool id>/` (directory 0700, files 0600), named by `LEDGERLINE_ANCHOR_POOL`. | Seeds, salts and ground truth must never reach git, and a typo in `--out` must not put them in a tracked directory. |
| P2 | **Matching photos to pages by content: ORB features and a RANSAC homography against every rendered page.** A photo matches when its best page has at least 30 inliers and at least 1.4 times the runner-up's. The homography also gives the page's rotation, so the stored image is turned upright whatever EXIF says. A private `contact.html` shows each photo next to its matched page with the evidence, and flags a disagreement with capture order: shooting in page order is the cross-check, and `--assign FILE=PAGE` overrides a match. **No id is printed on the page.** | OpenCV is already locked (rapidocr pulls `opencv-python-headless` into the `ocr` extra), so there is no new dependency. The thresholds were measured on a real 40-page pool rendered at print scale, with 120 simulated phone photos (perspective, coloured table, ±4° tilt, 90°/270° turns, a fold line, a hard shadow, JPEG q85). The best page was right 120/120 times, with at least 37 inliers and at least 1.61× the runner-up. Pages of one family share a layout, so a wrong page reached up to 122 inliers. Real photos are not measured yet, hence the contact sheet. A printed id would let anyone holding one exposure find the other exposures of the same document without effort, and matching does not need it. |
| P3 | **Ingest** (`ledgerline anchors ingest <pool> --photos <dir>`): accepts `.jpg/.jpeg/.heic/.heif` and ignores other files, naming them. For each photo: apply the EXIF orientation, rebuild the pixels as a new image (no EXIF, GPS or ICC survives), turn it upright, cap the long side at 2000 px and the size at 1 MiB (JPEG q90 down to 70), then sha256; the first 16 hex digits are the `image_id`. Each page needs exactly 3 photos. A duplicate file, a duplicate picture or an unmatched photo is refused with a message naming it, and then nothing is stored (only `contact.html`). Re-running with the same photos changes nothing. A different result needs `--replace`, for a pool never activated. | The caps (§3.4, `MAX_IMAGE_BYTES` 3 MiB) leave room for the per-round augmentation. Stripping by rebuilding the pixels removes every metadata block, not just the ones a filter knows. All-or-nothing keeps a half-ingested pool from being activated. |
| P4 | **Commitment.** Leaf = canonical JSON of `{image_id, doc_id, schema_id, cohort, image_sha256, truth_commit}`, with `truth_commit = sha256("ledgerline-anchor-truth/1" ‖ salt ‖ canonical(truth))`. The root is the RFC 6962 Merkle tree hash over the leaves sorted by `image_id` (pinned by the Certificate Transparency test vectors). `pool.json` (all leaves and the root) is published at activation. **The root lives in `ScoreState.anchors`.** So `state_hash`, and with it commitment field 3 (`sha256(prev_log_hash ‖ state_hash)`), commits it from the activation round on, and the activation round logs `anchor_pool_change`. | No commitment layout change: `parse_schedule`, the `chain_*` checks and `recompute --chain` for earlier rounds are untouched. `CommitmentOf` keeps only the latest commitment, but every round after activation carries the same root in its committed state, so the latest commitment always binds it. A fourth field would break `chain_anchor`'s layout check for every reader and use the per-tempo commitment budget for nothing. The salt stops anyone confirming a guessed truth against the published leaf. All leaves are public, so no Merkle proofs are needed at reveal: anyone recomputes the root. |
| P5 | **Rounds.** K stays 8: 6 synthetic + 2 photo documents. Rule `anchor-select/1`: among images with fewer than 20 exposures, take the earliest cohort, fewest exposures first, ties broken by `sha256(seed ‖ image_id)`, at most one image per document. Each exposure: up to 1.5% cropped per edge, ≤ 1.5° rotation, brightness and contrast ±10%, JPEG q80–92, all drawn from the round seed. Its `doc_id` is `sha256(seed ‖ image_id)[:32]`, so request ids differ per round. **Published log:** a photo document shows doc_id, stratum, schema_id, image_id, image_sha256 and `truth_sha256` (= the salted `truth_commit`). Its results are sealed: a miner entry keeps only doc_id, request_id and latency_s, plus `sealed` = `sha256("ledgerline-anchor-seal/1" ‖ doc salt ‖ canonical(full entry))`. The full entries go to `data/sealed/<round>.json` (0600). `photo_means` logs each miner's mean photo score. **Reveal:** once every image of a document has retired and every round that showed it is published, the validator publishes `public/anchors/<pool>/reveal/<doc>.json`: salt, ground truth, generator plan and every sealed entry. | Cohorts bring the first reveal forward to about 5 days instead of 25. The mechanism (clusters, statistical links) reads synthetic documents only (`obs_from_record`), so the published clusters never depend on sealed data. `photo_means` adds nothing new: the published post-state EMAs already determine each round's mean. It lets recompute check the whole state transition while the documents are live. The digest salt stops anyone confirming a guessed entry: the baseline's OCR output, for one, is reproducible by anyone holding the image. |
| P5b | **Recompute.** It re-picks the anchors from the seed and the pre-state against the published `pool.json` (checks `anchor_pool_change`, `anchor_pool_root`, `anchors`). Photo documents are checked against their leaves. While any is sealed, its scores come from `photo_means`, the check `photo_docs` is a skip, and the verdict is **INCONCLUSIVE (exit 3)**, never MATCH. After the reveal it checks `truth_commit(salt, truth)` against the leaf, regenerates the truth from the revealed plan and checks each sealed digest. It then re-scores the photos and compares `photo_means`. | Spec §7: "a skip is never a pass". The INCONCLUSIVE rounds become MATCH by themselves once their documents retire. |
| P6 | **Formula `v5-syn-photo-llr`** = `{syn: 0.7, photo: 0.3}` with `v4-syn-llr`'s mechanism constants and τ (a test pins the equality). The skill is `skill_syn^0.7 · skill_photo^0.3` (spec §6.3). As in every formula, a stratum skill of 0 or a missing photo EMA makes the skill 0, which is why the switch waits for the photo EMAs (Task 9). Every stratum power goes through `stratum_pow`. An integer exponent is a product of floats (w = 1 returns s, so v1–v4 skills are unchanged). Any other exponent is `exp(w·ln s)` in `decimal` at 34 digits (correctly rounded), rounded once to float. `v2-syn-photo` stays reserved and unused. The simulator is unchanged. | Recompute compares skills exactly, and libm's `pow` may differ in the last bit between builds (the Plan 1 note in `skill`). `v2-syn-photo` was reserved before the mechanism existed; giving it the v4 mechanism now would change what the id means. The simulator models synthetic answers; v5's clustering is v4's, so the §13 tables hold for it. |
| P7 | **Live sequence**, each step GATED (Tasks 8–9): copy the pool to the VPS; deploy with the pool unset (the only change is `ll-round/4`); measure (P8); activate; wait for the photo EMAs and preview; switch; post-checks. Then `docs/photo-anchors.md` and the README threat model (Task 10). | One change at a time, each recomputable before the next. |
| P8 | **Honest-miner check** (`ledgerline anchors measure <pool> --backend NAME`, then `--report`): every photo, as one exposure from a fixed seed no round uses, goes to one backend in this process with its own env file, and is scored like a round's. Measured: `vlm` (ll-vlm, Claude Haiku 5.5), `vlm-b` (ll-vlmb, DeepSeek deepseek-flash), `baseline`, `random`, `prior`. The switch needs `min(honest means) > max(floor means)`. **Cost:** 120 photos × 2 VLM backends = 240 calls, about $0.24 at $0.001 a call; at most about $0.48 if every first answer needs a repair call. The floor backends are local and free. | Before any formula pays on the photos, show that the ordering holds on them. The per-photo scores stay private (`<pool>/measure/`), since they hint at which answers were right. |
| D-LOG | **`ll-round/4` in every round**, with `anchor_pool_change`, `anchors` and `photo_means` (null without anchors). Recompute requires them in `ll-round/4` logs; `ll-round/3` logs stay readable. | A key that may be missing is a check that silently vanishes (Plan 3 final review I1). |
| D-STATE | **No `STATE_VERSION` bump.** `ScoreState.anchors` is omitted from `to_dict` while `None`. | The live `state.json` hashes exactly as before, so the first Plan 5 round's `pre_state_hash` continues the chain. |
| D-SWITCH | **A pool switch is an env change plus a restart, logged.** `LEDGERLINE_ANCHOR_POOL` set activates the pool, or resumes it. Unset pauses it (`{"from": id, "to": null}`). Another pool than the state's is refused at start (`DataError`). | The same discipline as `LEDGERLINE_FORMULA`. Rotation to a second pool is deferred (see Deferred). |
| D-HEIC | **HEIC through `pi-heif`, installed by hand on the operator's machine** (`uv pip install pi-heif`), imported lazily. It is not added to `pyproject.toml`. The photo guide asks for JPEG (iPhone: Camera > Formats > Most Compatible). | Re-locking needs the network, which this plan was written without. The licence (pi-heif BSD-3-Clause; its wheels bundle libheif and libde265 under LGPL-3.0) could not be checked offline. Check it on install (`pip show pi-heif`). Only the operator's machine runs it and nothing is redistributed. |
| D-TEST | **`pythonpath = ["."]` in pytest's config**, so `tests/anchors/` can reuse the e2e fleet in `tests/test_mechanism_e2e.py`. | One fleet harness, not a copy that drifts. |

---

## Global Constraints

Copied verbatim from the spec (§4.2, §6.3, §7, §8) and the brief. Where a decision above refines a spec sentence, the decision wins and is named.

**Spec §4.2 Round flow.** "Derive `seed_i` and generate **K = 8** documents: 6 synthetic (stratum `syn`, families and difficulty tiers stratified over a window) and 2 photo anchors (stratum `photo`). Anchors are selected by `seed_i` from the active pool, excluding retired anchors."

**Spec §6.3.** "**Combine strata:** `skill = skill_syn^0.7 · skill_photo^0.3`." "**Bootstrap phase:** until the photo-anchor pool is activated (planned for Dec 23–Jan 2), K = 8 synthetic documents are scored and `skill = skill_syn`." The switch to the two-stratum formula is a logged, versioned config change, and recompute reads the version from the round log. *(Formula id: P6.)*

**Spec §7.** "**Photo-anchor ground truth is replaced by its hash** until the anchor retires, then published. Retired-anchor rounds become fully recomputable after that." *(Refined by P5, P5b: results are sealed too, and a sealed round is INCONCLUSIVE.)*

**Spec §8 Photo anchors.**
- "Generate a private pool of ~100 documents and print them. Take 3 phone photos each (angles, lighting, folds), giving ~300 images." *(The user's decision, 2026-12-11: 40 documents × 3 = 120 photos; more batches can follow.)*
- "Ground truth is the generator's JSON."
- "The pool's Merkle root is committed when the pool is activated." *(P4.)*
- "Each image retires after **20 exposures**."
- "Every exposure applies fresh light augmentation."
- "**Residual risk:** a team could hand-label anchors. This is bounded by the 0.3 exponent and by retirement, and it is stated in the README." *(Task 10.)*

**Carried from Plans 1–3 (unchanged):**
- **Branch:** `feat/anchors`, cut from `feat/network` at `46bd748`. Every commit message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Python** `>=3.12,<3.13`, `uv` for everything local. `bittensor`, `rapidocr`, `onnxruntime`, `playwright`, `anthropic`, and now `cv2` and `pi_heif`, are imported only inside functions (`tests/test_boundaries.py`).
- **Determinism for recompute:** no outcome depends on wall-clock time, dict order or platform floats. Sort before iterating, use `math.fsum`, and use `stratum_pow` for every stratum power.
- **Logs:** canonical JSON, gzip `mtime=0`, H(log) = sha256 of the canonical bytes, published ≥ 2 tempos after the round.
- ruff line length 100; `docs/evidence` is excluded from ruff.
- pytest's `addopts` already passes `-q`. Adding another hides the `N passed` line that the Expected lines quote.

**From the brief (verbatim):**
- "Only real, measured values in the docs; anything not observed is 'not recorded'."
- "Never print or commit mnemonics, API keys, env files, the master seed or ground truth."
- "The VPS is shared: touch only /root/ledgerline; no apt and no global installs."

**User gates (stop and ask; never assume).** Marked **GATE** in Tasks 8 and 9:
- creating hotkeys or coldkeys; tTAO transfers;
- `deploy_push.sh` and every `supervisorctl restart`;
- any VPS env-file change (`LEDGERLINE_ANCHOR_POOL`, `LEDGERLINE_FORMULA`);
- chain writes beyond the validator's normal operation;
- spending the user's API money (the P8 measurement);
- `git push`, opening or merging a PR.

---

## Review Focus

The five failure modes most likely to hurt someone running photo anchors. Each is pinned by a test in the task named.

1. **An anchor leaks before it retires.** A published log, `pool.json` or the leaderboard must show nothing about a live photo document that depends on its ground truth or on a miner's answer. Task 4: `test_an_active_pool_shows_two_sealed_photos_per_round` (only doc_id, request_id, latency_s and a salted digest), `test_retired_documents_are_revealed_once_their_rounds_are_published` (no reveal before the rounds are published). Task 6: the leaderboard counts sealed results apart (`test_v5_rounds_pay_on_photos_and_recompute_from_the_sealed_means`).
2. **A sealed round reported as a pass, or a forged reveal accepted.** Expected: INCONCLUSIVE (exit 3) until the reveal; afterwards MATCH; a reveal whose truth or sealed entries differ is a FAIL. Task 5: `test_a_sealed_round_is_inconclusive_until_the_reveal_then_matches`, `test_a_forged_reveal_or_a_wrong_pick_is_a_mismatch`.
3. **The live upgrade changes a payout.** Deploying with `LEDGERLINE_ANCHOR_POOL` unset must leave weights and state hashes as before; only the log version moves to `ll-round/4`. Task 4: the whole existing suite runs under `ll-round/4`; `test_an_ll_round_3_log_needs_no_plan_5_input`; `ScoreState.anchors` omitted while `None` (D-STATE).
4. **The switch to `v5-syn-photo-llr` pays nobody.** A miner without a photo EMA has skill 0 under v5. Task 6: `test_v5_skill_needs_a_photo_ema`. Task 9 waits for the EMAs and previews with `--what-if` before the GATE.
5. **A photo is filed under the wrong page**, which would score every miner against the wrong truth for 20 exposures. Task 2: `test_ingest_refuses_a_missing_or_unmatched_photo_and_writes_nothing`, `test_assign_overrides_the_match_by_hand`, the measured thresholds (P2) and the contact sheet the user confirms in Task 2 Step 8.

---

## File Structure

```
ledgerline/anchors/__init__.py      package docstring
ledgerline/anchors/pool.py          master seed derivations, plan_pool, build_pool, manifest (P1)
ledgerline/anchors/printing.py      print_pdf (A4, 300 dpi), photo_guide (one page, English)
ledgerline/anchors/commit.py        PoolImage leaf, RFC 6962 merkle_root, PublicPool, pool.json (P4)
ledgerline/anchors/photos.py        open_photo (EXIF, HEIC), normalize, PageIndex (ORB), ingest, contact sheet (P2, P3)
ledgerline/anchors/schedule.py      AnchorState, pick (anchor-select/1), expose, retirement, pool switches (P5)
ledgerline/anchors/source.py        AnchorPool, load_pool, round_docs (exposures) (P5)
ledgerline/anchors/fakepool.py      make_fake_pool: an ingested pool for tests
ledgerline/anchors/seal.py          seal_record, sealed sidecar, publish_pool, publish_reveals (P5)
ledgerline/anchors/measure.py       measure one backend on the photos, report the ordering (P8)
ledgerline/gen/render.py            Renderer(scale=2) for print resolution
ledgerline/gen/augment.py           + photo_exposure (fresh light augmentation)
ledgerline/gen/round.py             RenderedDoc.image_id
ledgerline/score/aggregate.py       ScoreState.anchors, by_stratum, stratum_mean, v5 formula, stratum_pow
ledgerline/score/mechanism.py       + v5-syn-photo-llr
ledgerline/score/window.py          obs_from_record: synthetic documents only
ledgerline/validator/loop.py        anchors in run_round, sealing in _finish, pool.json + reveals in _publish
ledgerline/validator/logs.py        ll-round/4; leaderboard EMA photo column, sealed results counted apart
ledgerline/recompute.py             pool.json, reveals, anchor replay, sealed entries, INCONCLUSIVE
ledgerline/config.py                + LEDGERLINE_ANCHOR_POOL
ledgerline/cli.py                   + `ledgerline anchors build|ingest|measure`; recompute exit 3 when inconclusive
scripts/check_ordering.py           + E6 (honest above floor on photos)
deploy/env/validator.env.example    + LEDGERLINE_ANCHOR_POOL (documented, empty)
deploy/README.md                    + section 14 (photo anchors) (Task 8)
docs/photo-anchors.md               evidence, measured values only (Tasks 8–10)
README.md                           threat model: hand-labelling, anchor leakage (Task 10)
pyproject.toml                      pytest pythonpath (D-TEST)
tests/anchors/test_{pool,photos,commit,schedule,rounds,recompute_photo,formula,measure}.py
tests/test_boundaries.py, tests/test_mechanism_e2e.py, tests/validator/test_loop.py (amended)
```

---
### Task 1: The private pool, the print PDF and the photo guide (run this first)

P1, P1b. This task stands alone: when it is done, the operator runs `ledgerline anchors build` and hands the user `print.pdf` and `PHOTO_GUIDE.md`. Nothing is published and nothing is committed but code.

**Files:**
- Create: `ledgerline/anchors/__init__.py`, `ledgerline/anchors/pool.py`, `ledgerline/anchors/printing.py`
- Modify: `ledgerline/gen/render.py` (`Renderer(scale=...)`), `ledgerline/cli.py` (`ledgerline anchors build`)
- Test: `tests/anchors/test_pool.py`

**Interfaces:**
- Consumes:
  - `ledgerline.gen.round.build_truth(plan) -> TruthDoc`, `DEFECT_RATE`; `ledgerline.gen.doc.DocPlan(seed, doc_idx, schema_id, tier, variant, defective)`;
  - `ledgerline.gen.render.render_html(td)`, `page_width(td)`, `RenderThread(factory=...)`, `Renderer`, `font_pack_hash()`;
  - `ledgerline.gen.prng.Stream(seed, idx, path)` (`.shuffle`, `.chance`); `ledgerline.schemas.SCHEMA_IDS`;
  - `ledgerline.canon.canonical_json`, `sha256_hex`; `ledgerline.validator.state.atomic_write(path, data, mode)`;
  - `ledgerline.cli.code_sha(None)`, `ConfigError`.
- Produces:
  - `derive(master: bytes, what: str, idx: int = 0) -> bytes`, `pool_id(master) -> str`, `truth_commit(salt: bytes, truth: dict) -> str`;
  - `PoolDoc(doc_id, page, cohort, plan, salt)`, `plan_pool(master, n=40) -> list[PoolDoc]`;
  - `build_pool(root, master, renderer, generator, n=40) -> (pool_dir: Path, manifest: dict)`, writing `master_seed.bin`, `manifest.json` (0600), `pages/<doc_id>.png`, `print.pdf`, `PHOTO_GUIDE.md`;
  - `ManifestDoc(doc_id, page, cohort, plan, salt, truth, truth_commit, page_sha256)`, `Manifest(pool_id, generator, docs)` with `.doc(doc_id)`, `load_manifest(pool_dir) -> Manifest` (raises `ValueError`);
  - constants `POOL_DOCS=40`, `COHORT_DOCS=8`, `PRINT_SCALE=2`, file names `SEED_FILE`, `MANIFEST`, `PAGES`, `PDF`, `GUIDE`;
  - `print_pdf(pngs: list[bytes]) -> bytes` (A4 at 300 dpi), `photo_guide(pool: str, n_docs: int) -> str`, `SHOTS=3`;
  - `Renderer(scale: int = 1)`;
  - CLI `ledgerline anchors build [--out ops/anchors] [--docs 40]`.

- [ ] **Step 1: Write the failing tests**

`tests/anchors/test_pool.py` (complete file):

```python
import io
import json
import re
from collections import Counter

import pytest
from PIL import Image

from ledgerline.anchors.pool import (
    COHORT_DOCS,
    GUIDE,
    MANIFEST,
    PAGES,
    PDF,
    SEED_FILE,
    build_pool,
    derive,
    load_manifest,
    plan_pool,
    pool_id,
    truth_commit,
)
from ledgerline.anchors.printing import photo_guide, print_pdf
from ledgerline.gen.round import build_truth
from ledgerline.schemas import SCHEMA_IDS

MASTER = bytes(range(32))  # a throwaway test seed


class FakeRenderer:
    """Stands in for Chromium at the print scale: a white page twice the requested width."""

    def __init__(self) -> None:
        self.widths: list[int] = []

    def render(self, html: str, width: int) -> bytes:
        self.widths.append(width)
        return _png(2 * width, 1600)


def _png(w: int, h: int) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, format="PNG")
    return buf.getvalue()


def _pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b(?!s)", pdf))


def test_pool_is_spread_evenly_over_families_variants_and_cohorts():
    docs = plan_pool(MASTER, 40)
    fam = Counter(d.plan.schema_id for d in docs)
    assert set(fam) == set(SCHEMA_IDS) and max(fam.values()) - min(fam.values()) <= 1
    combo = Counter((d.plan.schema_id, d.plan.variant) for d in docs)
    assert len(combo) == 9 and set(combo.values()) <= {4, 5}
    assert Counter(d.cohort for d in docs) == {c: COHORT_DOCS for c in range(5)}
    for c in range(5):  # every cohort mixes all families
        assert {d.plan.schema_id for d in docs if d.cohort == c} == set(SCHEMA_IDS)
    assert [d.page for d in docs] == list(range(1, 41))
    assert {d.plan.tier for d in docs} == {"clean"}
    assert len({d.doc_id for d in docs}) == 40 and len({d.plan.seed for d in docs}) == 40


def test_pool_is_a_function_of_the_master_seed():
    a = plan_pool(MASTER, 40)
    assert a == plan_pool(MASTER, 40)
    other = plan_pool(bytes(31) + b"\x01", 40)
    assert {d.doc_id for d in a}.isdisjoint({d.doc_id for d in other})
    assert pool_id(MASTER).startswith("pool-") and pool_id(MASTER) != pool_id(bytes(32))
    with pytest.raises(ValueError, match="32 bytes"):
        derive(b"short", "seed")


def test_truth_commit_is_salted_and_binding():
    truth = build_truth(plan_pool(MASTER, 1)[0].plan).truth
    c = truth_commit(b"\x01" * 32, truth)
    assert c == truth_commit(b"\x01" * 32, json.loads(json.dumps(truth)))
    assert c != truth_commit(b"\x02" * 32, truth)  # same truth, other salt: unlinkable
    assert c != truth_commit(b"\x01" * 32, {**truth, "total": -1})


def test_build_pool_writes_the_private_pool(tmp_path):
    r = FakeRenderer()
    out, manifest = build_pool(tmp_path, MASTER, r, {"code_sha": "abc"}, n=4)
    assert out == tmp_path / pool_id(MASTER)
    assert (out / SEED_FILE).read_bytes() == MASTER
    m = json.loads((out / MANIFEST).read_bytes())
    assert m == manifest and m["pool_id"] == pool_id(MASTER)
    assert m["generator"] == {"code_sha": "abc", "print_scale": 2}
    for d, p in zip(m["docs"], plan_pool(MASTER, 4), strict=True):
        assert (d["doc_id"], d["page"], d["cohort"]) == (p.doc_id, p.page, p.cohort)
        assert d["truth"] == build_truth(p.plan).truth
        assert d["truth_commit"] == truth_commit(p.salt, d["truth"])
        assert (out / PAGES / f"{d['doc_id']}.png").is_file()
    assert len(r.widths) == 4
    pdf = (out / PDF).read_bytes()
    assert pdf.startswith(b"%PDF") and _pages(pdf) == 4
    guide = (out / GUIDE).read_text(encoding="utf-8")
    assert pool_id(MASTER) in guide and "12 photos in total" in guide


def test_build_pool_never_overwrites_a_pool(tmp_path):
    build_pool(tmp_path, MASTER, FakeRenderer(), {}, n=1)
    with pytest.raises(FileExistsError, match="never rebuilt"):
        build_pool(tmp_path, MASTER, FakeRenderer(), {}, n=1)


def test_load_manifest_round_trips_and_refuses_a_changed_generator(tmp_path):
    out, manifest = build_pool(tmp_path, MASTER, FakeRenderer(), {"code_sha": "abc"}, n=2)
    m = load_manifest(out)
    assert m.pool_id == manifest["pool_id"] and [d.page for d in m.docs] == [1, 2]
    assert m.doc(m.docs[1].doc_id) is m.docs[1]
    bad = json.loads((out / MANIFEST).read_bytes())
    bad["docs"][0]["truth"]["invoice_number"] = "EDITED"
    (out / MANIFEST).write_bytes(json.dumps(bad).encode())
    with pytest.raises(ValueError, match="does not reproduce its ground truth"):
        load_manifest(out)


def test_print_pdf_is_one_a4_page_per_document_and_fits_tall_pages():
    pdf = print_pdf([_png(2480, 6000), _png(1152, 1400)])
    assert _pages(pdf) == 2
    assert pdf.count(b"/MediaBox [ 0 0 595.2 841.92 ]") == 2  # A4 at 300 dpi
    with pytest.raises(ValueError, match="no pages"):
        print_pdf([])


def test_photo_guide_covers_the_shots_framing_and_hand_over():
    text = photo_guide("pool-x", 40)
    for needle in ("120 photos in total", "Flat and straight on", "20-30 degrees", "Fold the page",
                   "hard shadow", "all four corners", "Only that page in the photo",
                   "`photos/`", ".heic", "Most Compatible", "Do not send them through",
                   "contact.html"):
        assert needle in text, needle
    assert len(text.splitlines()) < 60  # one page


@pytest.mark.render
def test_anchors_build_cli_renders_pages_at_print_scale(tmp_path, capsys):
    from ledgerline.cli import main
    from ledgerline.gen.render import page_width

    assert main(["anchors", "build", "--out", str(tmp_path), "--docs", "2"]) == 0
    printed = capsys.readouterr().out
    (out,) = [p for p in tmp_path.iterdir() if p.is_dir()]
    assert f"pool {out.name}: 2 documents" in printed and "never commit" in printed
    m = load_manifest(out)  # ground truth regenerates under this code
    for d in m.docs:
        td = build_truth(d.plan)
        with Image.open(out / PAGES / f"{d.doc_id}.png") as img:
            assert img.width == 2 * page_width(td)
    assert _pages((out / PDF).read_bytes()) == 2
    assert "seed" not in printed.lower()


def test_anchors_build_refuses_a_tracked_directory(capsys):
    from ledgerline.cli import main

    assert main(["anchors", "build", "--out", "docs/anchors"]) == 2
    assert "must never be committed" in capsys.readouterr().err
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/anchors/test_pool.py`
Expected: collection fails with `ModuleNotFoundError: No module named 'ledgerline.anchors'`.

- [ ] **Step 3: Let the renderer render at print resolution**

A 1240 px page at device scale 2 is 2480 px wide, A4 at 300 dpi. Round documents keep scale 1.

`ledgerline/gen/render.py` (diff):

```diff
--- a/ledgerline/gen/render.py
+++ b/ledgerline/gen/render.py
@@ -57,7 +57,12 @@
 
 
 class Renderer:
-    """One headless Chromium page, reused for every document."""
+    """One headless Chromium page, reused for every document. `scale` is the device pixel
+    ratio: 1 for round documents, 2 for the printed photo-anchor pool (a 1240 px page becomes
+    2480 px, A4 at 300 dpi)."""
+
+    def __init__(self, scale: int = 1) -> None:
+        self.scale = scale
 
     def __enter__(self) -> Self:
         from playwright.sync_api import sync_playwright
@@ -69,7 +74,7 @@
         try:
             self._browser = self._pw.chromium.launch()
             self.browser_version: str = str(self._browser.version)
-            self._page = self._browser.new_page(device_scale_factor=1)
+            self._page = self._browser.new_page(device_scale_factor=self.scale)
             # Playwright consults routes in reverse registration order: the catch-all
             # registered first only sees requests the origin route below does not take.
             self._page.route("**/*", self._block)
```

- [ ] **Step 4: The pool**

`ledgerline/anchors/__init__.py` (complete file):

```python
"""Photo anchors (spec §8): a private pool of printed, photographed documents with exact ground
truth, exposed two per round and published when they retire."""
```

`ledgerline/anchors/pool.py` (complete file):

```python
"""The private photo-anchor pool (spec §8): documents generated from a secret master seed with the
pinned generator, their ground truth, and the pages the operator prints and photographs.

Everything in a pool directory is private until a document retires (spec §7): the master seed,
and per document its seed, salt and ground truth. Before that only `truth_commit` is published,
and it is salted, so a guessed answer cannot be confirmed against it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..canon import canonical_json, sha256_hex
from ..gen.doc import DocPlan
from ..gen.prng import Stream
from ..gen.render import page_width, render_html
from ..gen.round import DEFECT_RATE, build_truth
from ..schemas import SCHEMA_IDS
from ..validator.state import atomic_write
from .printing import photo_guide, print_pdf

MANIFEST_VERSION = "ll-anchor-manifest/1"
POOL_DOCS = 40
COHORT_DOCS = 8  # documents exposed together until they retire (schedule.py)
VARIANTS = 3  # layout variants per family (DocPlan.variant)
PRINT_SCALE = 2  # device pixel ratio: a 1240 px page renders at 2480 px, A4 at 300 dpi
SEED_FILE = "master_seed.bin"
MANIFEST = "manifest.json"
PAGES = "pages"
PDF = "print.pdf"
GUIDE = "PHOTO_GUIDE.md"


def derive(master: bytes, what: str, idx: int = 0) -> bytes:
    """A 32-byte value bound to the master seed, a purpose and a document index."""
    if not isinstance(master, bytes) or len(master) != 32:
        raise ValueError("the master seed must be exactly 32 bytes")
    return hashlib.sha256(b"ledgerline-anchor/1\x00" + what.encode() + b"\x00" + master
                          + idx.to_bytes(4, "big")).digest()


def pool_id(master: bytes) -> str:
    return "pool-" + derive(master, "pool").hex()[:12]


def truth_commit(salt: bytes, truth: dict[str, Any]) -> str:
    """The published commitment to a document's ground truth, salted so it is hiding."""
    return sha256_hex(b"ledgerline-anchor-truth/1" + salt + canonical_json(truth))


@dataclass(frozen=True)
class PoolDoc:
    doc_id: str
    page: int  # 1-based position in print.pdf
    cohort: int
    plan: DocPlan
    salt: bytes


def plan_pool(master: bytes, n: int = POOL_DOCS) -> list[PoolDoc]:
    """n documents spread evenly over the families and layout variants, in cohorts of
    COHORT_DOCS consecutive documents. Document k has family k mod 3 and variant (k div 3) mod 3
    in seeded orders, so any 3 consecutive documents cover every family and any 9 every
    (family, variant). Every document is printed clean: the camera is the photo stratum's
    difficulty."""
    if not 1 <= n <= 1000:
        raise ValueError("a pool holds 1..1000 documents")
    fams = Stream(master, 0, "anchors/families").shuffle(SCHEMA_IDS)
    variants = Stream(master, 0, "anchors/variants").shuffle(range(VARIANTS))
    out = []
    for k in range(n):
        family, variant = fams[k % len(fams)], variants[(k // len(fams)) % VARIANTS]
        seed = derive(master, "seed", k)
        defective = Stream(seed, 0, "anchors/defective").chance(DEFECT_RATE)
        out.append(PoolDoc(derive(master, "doc", k).hex()[:16], k + 1, k // COHORT_DOCS,
                           DocPlan(seed, 0, family, "clean", variant, defective),
                           derive(master, "salt", k)))
    return out


def build_pool(root: Path, master: bytes, renderer, generator: dict[str, Any],
               n: int = POOL_DOCS) -> tuple[Path, dict[str, Any]]:
    """Render the pool into root/<pool_id>/ and return (that directory, the manifest).

    Writes master_seed.bin and manifest.json (mode 600), pages/<doc_id>.png (the rendered
    pages, used to match photos), print.pdf (one document per A4 page, in page order) and
    PHOTO_GUIDE.md. Refuses an existing non-empty directory: a pool is never rebuilt over
    pages that may already be printed. `renderer` renders at PRINT_SCALE."""
    pid = pool_id(master)
    out = Path(root) / pid
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} already holds a pool; a pool is never rebuilt over "
                              "pages that may already be printed")
    docs, pngs = [], []
    for d in plan_pool(master, n):
        td = build_truth(d.plan)
        png = renderer.render(render_html(td), page_width(td))
        atomic_write(out / PAGES / f"{d.doc_id}.png", png)
        pngs.append(png)
        docs.append({"doc_id": d.doc_id, "page": d.page, "cohort": d.cohort,
                     "schema_id": d.plan.schema_id, "variant": d.plan.variant,
                     "defective": d.plan.defective, "seed": d.plan.seed.hex(),
                     "salt": d.salt.hex(), "truth": td.truth,
                     "truth_commit": truth_commit(d.salt, td.truth),
                     "page_sha256": sha256_hex(png)})
    manifest = {"version": MANIFEST_VERSION, "pool_id": pid,
                "generator": {**generator, "print_scale": PRINT_SCALE}, "docs": docs}
    atomic_write(out / SEED_FILE, master, 0o600)
    atomic_write(out / MANIFEST, canonical_json(manifest), 0o600)
    atomic_write(out / PDF, print_pdf(pngs))
    atomic_write(out / GUIDE, photo_guide(pid, n).encode("utf-8"))
    return out, manifest


@dataclass(frozen=True)
class ManifestDoc:
    doc_id: str
    page: int
    cohort: int
    plan: DocPlan
    salt: bytes
    truth: dict[str, Any]
    truth_commit: str
    page_sha256: str


@dataclass(frozen=True)
class Manifest:
    pool_id: str
    generator: dict[str, Any]
    docs: tuple[ManifestDoc, ...]

    def doc(self, doc_id: str) -> ManifestDoc:
        for d in self.docs:
            if d.doc_id == doc_id:
                return d
        raise KeyError(doc_id)


def load_manifest(pool_dir: Path) -> Manifest:
    """Read and check a pool's private manifest. Every document's ground truth is regenerated
    from its seed with the code running now and must equal the stored one, so a pool is never
    used under a generator that would have printed something else. Raises ValueError."""
    p = Path(pool_dir) / MANIFEST
    try:
        m = json.loads(p.read_bytes())
        if m.get("version") != MANIFEST_VERSION:
            raise ValueError(f"unknown manifest version {m.get('version')!r}")
        docs = []
        for e in m["docs"]:
            plan = DocPlan(bytes.fromhex(e["seed"]), 0, e["schema_id"], "clean",
                           int(e["variant"]), bool(e["defective"]))
            salt = bytes.fromhex(e["salt"])
            if build_truth(plan).truth != e["truth"]:
                raise ValueError(f"document {e['doc_id']}: the generator running now does not "
                                 "reproduce its ground truth (pinned generator: "
                                 f"{m['generator'].get('code_sha')})")
            if truth_commit(salt, e["truth"]) != e["truth_commit"]:
                raise ValueError(f"document {e['doc_id']}: truth_commit does not match")
            docs.append(ManifestDoc(e["doc_id"], int(e["page"]), int(e["cohort"]), plan, salt,
                                    e["truth"], e["truth_commit"], e["page_sha256"]))
    except (OSError, KeyError, TypeError, AttributeError) as e:
        raise ValueError(f"{p}: unreadable pool manifest ({type(e).__name__}: {e})") from e
    if len({d.doc_id for d in docs}) != len(docs) or not docs:
        raise ValueError(f"{p}: no documents, or a doc_id twice")
    return Manifest(m["pool_id"], dict(m["generator"]), tuple(docs))
```

- [ ] **Step 5: The print PDF and the photo guide**

`ledgerline/anchors/printing.py` (complete file):

```python
"""The print-ready PDF and the operator's one-page photo guide for a photo-anchor pool."""

from __future__ import annotations

import io

from PIL import Image

A4_PX = (2480, 3508)  # A4 at 300 dpi
MARGIN_PX = 118  # 10 mm at 300 dpi: inside every home printer's printable area
SHOTS = 3


def print_pdf(pngs: list[bytes]) -> bytes:
    """One document per A4 page, in order: each page image is centred horizontally under the
    top margin, at its own size (2x renders are 300 dpi) or shrunk to fit inside the margins.
    Nothing is printed besides the document: no page number, no id (decision P2)."""
    if not pngs:
        raise ValueError("no pages to print")
    box_w, box_h = A4_PX[0] - 2 * MARGIN_PX, A4_PX[1] - 2 * MARGIN_PX
    pages = []
    for png in pngs:
        img = Image.open(io.BytesIO(png)).convert("RGB")
        f = min(1.0, box_w / img.width, box_h / img.height)
        if f < 1.0:
            img = img.resize((max(1, round(img.width * f)), max(1, round(img.height * f))),
                             Image.LANCZOS)
        page = Image.new("RGB", A4_PX, "white")
        page.paste(img, ((A4_PX[0] - img.width) // 2, MARGIN_PX))
        pages.append(page)
    buf = io.BytesIO()
    # Pillow embeds RGB pages as JPEG; quality 95 keeps text edges clean at 300 dpi.
    pages[0].save(buf, format="PDF", save_all=True, append_images=pages[1:], resolution=300.0,
                  quality=95)
    return buf.getvalue()


def photo_guide(pool: str, n_docs: int) -> str:
    """The operator's one-page guide (English; translated for the user when handed over)."""
    return f"""# Photo guide for anchor pool {pool}

`print.pdf` has {n_docs} pages, one document each. You will take {SHOTS} photos of every page:
{SHOTS * n_docs} photos in total. Every miner on the subnet receives these photos (anyone can
run a miner), so keep anything personal out of them.

## Print
- Print `print.pdf` on A4, one side per sheet, at "Actual size" (or "Fit to page"). Colour or
  black and white both work. Check that every page came out complete and in order.

## Before you shoot
- iPhone: Settings > Camera > Formats > "Most Compatible" saves JPEG. HEIC also works.
- Put one page on a plain surface (a table, the floor). Only that page in the photo: keep the
  other pages, screens, faces, ID cards, letters and anything with your address out of frame.
- The whole page must be in the photo: all four corners visible, the page filling most of it.

## The {SHOTS} shots of each page, in this order
1. **Flat and straight on.** Phone held level above the page, even light (daylight or a ceiling
   light), no shadow on the page.
2. **At an angle, other light.** Tilt the phone about 20-30 degrees (stand to the side of the
   page) and change the light: a lamp from one side, or near a window.
3. **Hard.** Fold the page once and open it again, or let it curl, or cast a hard shadow across
   part of it (your hand or the phone). You should still be able to read it yourself.

## Order
Shoot page 1 (3 shots), then page 2, and so on, in printed order, without skipping. The
matching is automatic; the order is the backup. If a shot is blurred, retake it and delete the
blurred one, so every page ends with exactly {SHOTS} photos.

## Copy the photos to the computer
- Copy the original files into `photos/` inside this pool folder, by USB cable or a cloud drive
  set to original quality. Any file names are fine; `.jpg`, `.jpeg` and `.heic` are accepted.
- Do not send them through Zalo, Messenger, Telegram or e-mail: those shrink and recompress
  photos.
- The original files can contain your location (GPS). They stay in this private folder; the
  ingest step strips all metadata from the copies it keeps.

## Then
Say "the photos are in". The ingest step matches every photo to its page and writes
`contact.html`: open it and check that each photo sits next to the right page.
"""
```

- [ ] **Step 6: `ledgerline anchors build`**

`ledgerline/cli.py` (diff):

```diff
--- a/ledgerline/cli.py
+++ b/ledgerline/cli.py
@@ -514,6 +514,49 @@
     atomic_write(out / "results.md", markdown(res).encode())
     print(markdown(res))
     return 0
+
+
+def _repo_safe_dir(path: str) -> Path:
+    """A private operator directory: outside this source checkout, or under its gitignored ops/
+    (a pool's seeds and ground truth must never be committed)."""
+    root = Path(__file__).resolve().parents[1]
+    out = Path(path).expanduser().resolve()
+    ops = root / "ops"
+    if (out == root or root in out.parents) and not (out == ops or ops in out.parents):
+        raise ConfigError(f"{out} is inside the source checkout but not under ops/ (gitignored); "
+                          "a photo-anchor pool must never be committed")
+    return out
+
+
+def cmd_anchors_build(args: argparse.Namespace) -> int:
+    """Generate a private photo-anchor pool: rendered pages, ground truth, print.pdf and the
+    photo guide (Plan 5 Task 1). Nothing is published or committed; the seed is never printed."""
+    import secrets
+    from importlib.metadata import version
+
+    from . import __version__
+    from .anchors.pool import PRINT_SCALE, build_pool
+    from .gen.render import Renderer, RenderThread, font_pack_hash
+
+    root = _repo_safe_dir(args.out)
+    with RenderThread(factory=lambda: Renderer(scale=PRINT_SCALE)) as r:
+        generator = {"code_sha": code_sha(None), "ledgerline": __version__,
+                     "font_pack": font_pack_hash(), "chromium": r.browser_version,
+                     "playwright": version("playwright")}
+        out, manifest = build_pool(root, secrets.token_bytes(32), r, generator, n=args.docs)
+    print(f"pool {manifest['pool_id']}: {len(manifest['docs'])} documents in {out}")
+    print(f"print {out / 'print.pdf'}, then follow {out / 'PHOTO_GUIDE.md'}")
+    print("This directory is private: never commit, upload or share it.")
+    if generator["code_sha"] == "unknown" or generator["code_sha"].endswith("-dirty"):
+        print(f"warning: generator {generator['code_sha']}: commit the code before building the "
+              "pool you print, so the manifest pins a commit", file=sys.stderr)
+    return 0
+
+
+def _docs_arg(v: str) -> int:
+    if not v.isascii() or not v.isdigit() or not 1 <= int(v) <= 1000:
+        raise argparse.ArgumentTypeError("--docs must be an integer in 1..1000")
+    return int(v)
 
 
 def _formula_arg(v: str) -> str:
@@ -587,6 +630,14 @@
     ex.add_argument("--out", default="docs/sim")
     ex.add_argument("--quick", action="store_true", help="fewer seeds and k values (tests)")
     sim.set_defaults(fn=cmd_sim)
+    an = sub.add_parser("anchors", help="photo anchors: operator tools (spec section 8)")
+    ans = an.add_subparsers(dest="anchors_cmd", required=True)
+    ab = ans.add_parser("build", help="generate a private pool: pages, print.pdf, photo guide")
+    ab.add_argument("--out", default="ops/anchors",
+                    help="parent directory (default ops/anchors, gitignored); the pool goes "
+                         "into <out>/<pool id>/")
+    ab.add_argument("--docs", type=_docs_arg, default=40, help="documents (default 40)")
+    ab.set_defaults(fn=cmd_anchors_build)
     return p
 
 
```

- [ ] **Step 7: Run the tests**

Run: `uv run pytest tests/anchors/test_pool.py`
Expected: `10 passed` (the `render` test needs Playwright Chromium).

- [ ] **Step 8: Full suite and lint**

Run: `uv run pytest && uv run ruff check .`
Expected: all pass; `All checks passed!`.

- [ ] **Step 9: Commit (code only)**

```bash
git add ledgerline/anchors ledgerline/gen/render.py ledgerline/cli.py tests/anchors/test_pool.py
git status --short   # nothing under ops/ may appear
git commit -m "feat(anchors): private photo-anchor pool, A4 print PDF and photo guide

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 10: Build the real pool and hand it to the user (operator machine)**

```bash
uv run ledgerline anchors build
```

Expected output, with the real pool id:

```text
pool pool-<12 hex>: 40 documents in <checkout>/ops/anchors/pool-<12 hex>
print <...>/print.pdf, then follow <...>/PHOTO_GUIDE.md
This directory is private: never commit, upload or share it.
```

There is no warning line, because the commit from Step 9 is clean. If a `warning: generator ...-dirty` line appears, delete the new pool directory, commit, and build again.

Checks:
- `git status --short` shows nothing new;
- `print.pdf` has 40 pages; open it and look at page 1 and page 40;
- `PHOTO_GUIDE.md` names the pool id.

Hand the user `print.pdf` and `PHOTO_GUIDE.md`. The controller translates the guide into Vietnamese in chat; the file stays English. Never send `manifest.json`, `master_seed.bin` or `pages/`.

In scratch, this command built a 40-document pool from a throwaway seed in 1 min 34 s, with a 40-page A4 `print.pdf`.

---

### Task 2: Ingest the photos: match them to pages, strip them, publish nothing yet

P2, P3, P4 (the leaves and the root). Runs on the operator's machine once the user has copied the photos into `<pool>/photos/`.

**Files:**
- Create: `ledgerline/anchors/commit.py`, `ledgerline/anchors/photos.py`
- Modify: `ledgerline/cli.py` (`ledgerline anchors ingest`), `tests/test_boundaries.py` (`cv2`, `pi_heif` are lazy)
- Test: `tests/anchors/test_commit.py`, `tests/anchors/test_photos.py`

**Interfaces:**
- Consumes: Task 1's `load_manifest`, `Manifest`, `PAGES`, `SHOTS`; `atomic_write`; `canonical_json`; OpenCV (`cv2`, from the `ocr` extra) inside `PageIndex` only; `pi_heif` inside `open_photo` only.
- Produces:
  - `PoolImage(image_id, doc_id, schema_id, cohort, image_sha256, truth_commit)` with `.leaf() -> bytes`;
  - `merkle_root(leaves: list[bytes]) -> str` (RFC 6962);
  - `PublicPool(pool_id, root, images)` with `.to_dict()`, `.image(image_id)`, `.doc_images(doc_id)`; `make_public_pool(pool_id, images)`; `parse_public_pool(d) -> PublicPool` (raises `ValueError`); `POOL_VERSION = "ll-anchor-pool/1"`;
  - `open_photo(path) -> Image` (raises `PhotoError`), `normalize(img) -> bytes`, `PageIndex(pages).candidates(photo) -> list[Candidate]`;
  - `ingest(pool_dir, photos_dir, assign=None, *, replace=False) -> IngestResult(pool, rows, problems, ignored, changed)`, writing `images/<image_id>.jpg` (0600), `photos.json` (0600), `pool.json` and `contact.html`;
  - constants `MIN_INLIERS=30`, `MIN_RATIO=1.4`, `PHOTO_MAX_SIDE=2000`, `PHOTO_MAX_BYTES=1 MiB`, names `IMAGES`, `POOL_JSON`, `CONTACT`;
  - CLI `ledgerline anchors ingest <pool> --photos <dir> [--assign FILE=PAGE ...] [--replace]` (exit 0 stored or unchanged, 1 problems, 2 unreadable pool).

- [ ] **Step 1: Write the failing tests**

`tests/anchors/test_commit.py` (complete file):

```python
import json

import pytest

from ledgerline.anchors.commit import (
    PoolImage,
    make_public_pool,
    merkle_root,
    parse_public_pool,
)

# RFC 6962 / Certificate Transparency reference leaves and tree heads.
CT_LEAVES = [b"", b"\x00", b"\x10", b"\x20\x21", b"\x30\x31", b"\x40\x41\x42\x43",
             bytes(range(0x50, 0x58)), bytes(range(0x60, 0x70))]
CT_ROOTS = {1: "6e340b9cffb37a989ca544e6bb780a2c78901d3fb33738768511a30617afa01d",
            2: "fac54203e7cc696cf0dfcb42c92a1d9dbaf70ad9e621f4bd8d98662f00e3c125",
            3: "aeb6bcfe274b70a14fb067a5e5578264db0fa9b51af5e0ba159158f329e06e77",
            5: "4e3bbb1f7b478dcfe71fb631631519a3bca12c9aefca1612bfce4c13a86264d4",
            8: "5dc9da79a70659a9ad559cb701ded9a2ab9d823aad2f4960cfe370eff4604328"}


def test_merkle_root_matches_the_rfc6962_reference_vectors():
    for n, root in CT_ROOTS.items():
        assert merkle_root(CT_LEAVES[:n]) == root
    with pytest.raises(ValueError):
        merkle_root([])


def _img(i: int, doc: int = 0) -> PoolImage:
    sha = f"{i:02x}" * 32
    return PoolImage(sha[:16], f"{doc:016x}", "receipt.v1", doc // 2, sha, "ab" * 32)


def test_public_pool_round_trips_and_rejects_any_edit():
    pool = make_public_pool("pool-0123456789ab", [_img(3, 1), _img(1, 0), _img(2, 0)])
    assert [im.image_id for im in pool.images] == sorted(im.image_id for im in pool.images)
    d = json.loads(json.dumps(pool.to_dict()))
    assert parse_public_pool(d) == pool
    edits = [lambda d: d["images"][0].update(truth_commit="cd" * 32),  # root no longer matches
             lambda d: d["images"].reverse(),  # unsorted
             lambda d: d["images"][0].update(image_id="00" * 8),  # id is not the sha prefix
             lambda d: d["images"][0].update(extra=1),
             lambda d: d["images"][0].update(cohort=True),
             lambda d: d["images"][0].update(schema_id="nope"),
             lambda d: d.update(version="ll-anchor-pool/0"),
             lambda d: d.pop("root")]
    for edit in edits:
        bad = json.loads(json.dumps(pool.to_dict()))
        edit(bad)
        with pytest.raises(ValueError):
            parse_public_pool(bad)
    with pytest.raises(ValueError, match="share an image_id"):
        make_public_pool("pool-0123456789ab", [_img(1), _img(1)])
```

`tests/anchors/test_photos.py` (complete file):

```python
import hashlib
import io
import json
import random
import types

import numpy as np
import pytest
from PIL import Image, ImageDraw

from ledgerline.anchors.commit import merkle_root, parse_public_pool
from ledgerline.anchors.photos import (
    CONTACT,
    IMAGES,
    MIN_INLIERS,
    MIN_RATIO,
    PHOTO_MAX_BYTES,
    PHOTO_MAX_SIDE,
    POOL_JSON,
    PhotoError,
    ingest,
    open_photo,
)
from ledgerline.anchors.pool import build_pool, load_manifest

cv2 = pytest.importorskip("cv2")  # opencv-python-headless comes with the `ocr` extra

MASTER = bytes(range(32, 64))  # a throwaway test seed


class TexturedRenderer:
    """A page with document-like texture (boxes, rules, text) drawn from the HTML's hash, so
    every document looks different, as rendered pages do."""

    def render(self, html: str, width: int) -> bytes:
        rng = random.Random(hashlib.sha256(html.encode()).digest())
        w, h = width, int(width * 1.414)  # print scale 1: enough to match, and fast
        img = Image.new("RGB", (w, h), "white")
        d = ImageDraw.Draw(img)
        for _ in range(260):
            x, y = rng.randrange(30, w - 150), rng.randrange(30, h - 40)
            if rng.random() < 0.5:
                d.rectangle((x, y, x + rng.randrange(20, 140), y + rng.randrange(7, 30)),
                            outline=0, fill=rng.choice([None, (230, 230, 230)]), width=2)
            else:
                d.text((x, y), "".join(rng.choice("ABCDEFGH0123456789$.,") for _ in range(10)),
                       fill=0, font_size=rng.choice([14, 18, 22]))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()


def _shoot(page: Image.Image, rng: random.Random) -> Image.Image:
    """A phone-like photo of a page: perspective, a coloured table around it, a tilt."""
    pw, ph = page.size
    cw, ch = int(pw * 1.25), int(ph * 1.2)
    j = lambda m: rng.uniform(0, m * pw / 2480)
    src = np.float32([[0, 0], [pw, 0], [pw, ph], [0, ph]])
    dst = np.float32([[pw * 0.1 + j(60), ph * 0.08 + j(60)], [pw * 1.15 - j(60), ph * 0.1 + j(40)],
                      [pw * 1.12 - j(60), ph * 1.12 - j(60)], [pw * 0.12 + j(60), ph * 1.1 - j(40)]])
    m = cv2.getPerspectiveTransform(src, dst)
    table = tuple(int(c) for c in rng.choice([(120, 90, 60), (70, 80, 95), (160, 150, 130)]))
    out = cv2.warpPerspective(np.asarray(page), m, (cw, ch), borderValue=table)
    return Image.fromarray(out)


@pytest.fixture(scope="module")
def shot_pool(tmp_path_factory):
    """A 4-document pool and 12 photos, 3 per page, named in shooting order."""
    root = tmp_path_factory.mktemp("anchors")
    pool_dir, _ = build_pool(root, MASTER, TexturedRenderer(), {"code_sha": "test"}, n=4)
    m = load_manifest(pool_dir)
    shots = {}
    rng = random.Random(7)
    for d in m.docs:
        page = Image.open(pool_dir / "pages" / f"{d.doc_id}.png").convert("RGB")
        for k in range(3):
            shots[f"IMG_{d.page * 10 + k:04d}.JPG"] = _shoot(page, rng)
    return pool_dir, shots


def _write(photos_dir, shots, special=True):
    photos_dir.mkdir(parents=True, exist_ok=True)
    for name, img in shots.items():
        if special and name == "IMG_0011.JPG":  # held sideways: pixels turned, no EXIF tag
            img.rotate(90, expand=True).save(photos_dir / name, quality=90)
        elif special and name == "IMG_0021.JPG":  # pixels sideways, EXIF says rotate, GPS set
            exif = Image.Exif()
            exif[0x0112] = 6
            exif[0x8825] = {1: "N", 2: (21.0, 1.0, 30.0)}
            img.rotate(90, expand=True).save(photos_dir / name, quality=90, exif=exif)
        else:
            img.save(photos_dir / name, quality=90)


def _copy_pool(pool_dir, tmp_path):
    import shutil

    dst = tmp_path / pool_dir.name
    shutil.copytree(pool_dir, dst)
    return dst


def test_ingest_matches_every_photo_and_stores_clean_upright_jpegs(shot_pool, tmp_path):
    pool_dir = _copy_pool(shot_pool[0], tmp_path)
    _write(tmp_path / "photos", shot_pool[1])
    (tmp_path / "photos" / "notes.txt").write_text("ignored")
    res = ingest(pool_dir, tmp_path / "photos")
    assert res.problems == [] and res.changed and res.ignored == ["notes.txt"]
    m = load_manifest(pool_dir)
    by_file = {r["file"]: r for r in res.rows}
    for name, r in by_file.items():  # every photo went to the page it shows
        assert r["page"] == int(name[4:8]) // 10, (name, r)
        assert r["inliers"] >= MIN_INLIERS and r["inliers"] >= MIN_RATIO * r["runner_up"]
    assert by_file["IMG_0011.JPG"]["rotation"] in (90, 270)
    pool = parse_public_pool(json.loads((pool_dir / POOL_JSON).read_bytes()))
    assert pool.root == merkle_root([im.leaf() for im in pool.images])
    assert sorted(im.doc_id for im in pool.images) == sorted([d.doc_id for d in m.docs] * 3)
    for im in pool.images:
        data = (pool_dir / IMAGES / f"{im.image_id}.jpg").read_bytes()
        assert hashlib.sha256(data).hexdigest() == im.image_sha256 and len(data) <= PHOTO_MAX_BYTES
        img = Image.open(io.BytesIO(data))
        assert max(img.size) <= PHOTO_MAX_SIDE and img.height > img.width  # upright, portrait
        assert not img.getexif() and "icc_profile" not in img.info and "exif" not in img.info
        assert im.truth_commit == m.doc(im.doc_id).truth_commit
    sheet = (pool_dir / CONTACT).read_text(encoding="utf-8")
    assert sheet.count("<tr>") == 12 and "<li>none</li>" in sheet


def test_ingest_refuses_a_missing_or_unmatched_photo_and_writes_nothing(shot_pool, tmp_path):
    pool_dir = _copy_pool(shot_pool[0], tmp_path)
    shots = dict(shot_pool[1])
    del shots["IMG_0032.JPG"]
    noise = np.random.default_rng(1).integers(0, 255, (1400, 1000, 3), dtype=np.uint8)
    shots["IMG_9999.JPG"] = Image.fromarray(noise)
    _write(tmp_path / "photos", shots, special=False)
    res = ingest(pool_dir, tmp_path / "photos")
    assert res.pool is None and not res.changed
    assert any(p.startswith("IMG_9999.JPG: no clear page match") for p in res.problems)
    assert "page 3: 2 photo(s), need 3" in res.problems
    assert not (pool_dir / POOL_JSON).exists() and not (pool_dir / IMAGES).exists()
    assert "NOT MATCHED" in (pool_dir / CONTACT).read_text(encoding="utf-8")


def test_assign_overrides_the_match_by_hand(shot_pool, tmp_path):
    pool_dir = _copy_pool(shot_pool[0], tmp_path)
    shots = dict(shot_pool[1])
    blurred = shots["IMG_0042.JPG"].resize((60, 80)).resize(shots["IMG_0042.JPG"].size)
    shots["IMG_0042.JPG"] = blurred  # too blurred to match by content
    _write(tmp_path / "photos", shots, special=False)
    assert any(p.startswith("IMG_0042.JPG") for p in ingest(pool_dir, tmp_path / "photos").problems)
    res = ingest(pool_dir, tmp_path / "photos", assign={"IMG_0042.JPG": 4})
    assert res.problems == [] and res.changed
    row = next(r for r in res.rows if r["file"] == "IMG_0042.JPG")
    assert row["assigned"] and row["page"] == 4
    assert ingest(pool_dir, tmp_path / "photos", assign={"IMG_0042.JPG": 99}).problems[0] == (
        "--assign IMG_0042.JPG=99: no such photo or page")


def test_reingest_is_a_no_op_and_a_different_ingest_needs_replace(shot_pool, tmp_path):
    pool_dir = _copy_pool(shot_pool[0], tmp_path)
    _write(tmp_path / "photos", shot_pool[1], special=False)
    first = ingest(pool_dir, tmp_path / "photos")
    assert first.changed
    assert ingest(pool_dir, tmp_path / "photos").changed is False
    retake = _shoot(Image.open(pool_dir / "pages" / f"{load_manifest(pool_dir).docs[0].doc_id}.png")
                    .convert("RGB"), random.Random(99))
    retake.save(tmp_path / "photos" / "IMG_0010.JPG", quality=90)
    refused = ingest(pool_dir, tmp_path / "photos")
    assert refused.pool is None and "--replace" in refused.problems[-1]
    old = {p.name for p in (pool_dir / IMAGES).iterdir()}
    replaced = ingest(pool_dir, tmp_path / "photos", replace=True)
    assert replaced.changed
    now = {p.name for p in (pool_dir / IMAGES).iterdir()}
    assert len(now) == 12 and len(old - now) == 1


def test_heic_needs_the_optional_decoder(tmp_path, monkeypatch):
    jpeg = io.BytesIO()
    Image.new("RGB", (40, 30), "white").save(jpeg, format="JPEG")
    (tmp_path / "a.heic").write_bytes(jpeg.getvalue())  # Pillow reads content, not the suffix
    monkeypatch.setitem(__import__("sys").modules, "pi_heif", None)
    with pytest.raises(PhotoError, match="Most Compatible"):
        open_photo(tmp_path / "a.heic")
    calls = []
    fake = types.SimpleNamespace(register_heif_opener=lambda: calls.append(1))
    monkeypatch.setitem(__import__("sys").modules, "pi_heif", fake)
    assert open_photo(tmp_path / "a.heic").size == (40, 30) and calls == [1]


def test_a_broken_file_is_a_photo_error(tmp_path):
    (tmp_path / "x.jpg").write_bytes(b"not a jpeg")
    with pytest.raises(PhotoError, match="not a readable photo"):
        open_photo(tmp_path / "x.jpg")


def test_cli_ingest_reports_problems_and_stores(shot_pool, tmp_path, capsys):
    from ledgerline.cli import main

    pool_dir = _copy_pool(shot_pool[0], tmp_path)
    shots = dict(shot_pool[1])
    _write(tmp_path / "photos", {k: v for k, v in shots.items() if k != "IMG_0010.JPG"},
           special=False)
    assert main(["anchors", "ingest", str(pool_dir), "--photos", str(tmp_path / "photos")]) == 1
    assert "page 1: 2 photo(s), need 3" in capsys.readouterr().err
    _write(tmp_path / "photos", {"IMG_0010.JPG": shots["IMG_0010.JPG"]}, special=False)
    assert main(["anchors", "ingest", str(pool_dir), "--photos", str(tmp_path / "photos")]) == 0
    assert "12 images, root " in capsys.readouterr().out
    assert main(["anchors", "ingest", str(pool_dir), "--photos", str(tmp_path / "photos"),
                 "--assign", "IMG_0010.JPG"]) == 2
```

`tests/test_boundaries.py` (diff):

```diff
--- a/tests/test_boundaries.py
+++ b/tests/test_boundaries.py
@@ -10,7 +10,7 @@
     for m in pkgutil.walk_packages(ledgerline.__path__, "ledgerline."):
         importlib.import_module(m.name)
     heavy = [n for n in ("bittensor", "rapidocr", "onnxruntime", "playwright",
-                                   "anthropic") if n in sys.modules]
+                                   "anthropic", "cv2", "pi_heif") if n in sys.modules]
     print(",".join(heavy))
 """)
 
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/anchors/test_commit.py tests/anchors/test_photos.py`
Expected: `ModuleNotFoundError: No module named 'ledgerline.anchors.commit'`.

- [ ] **Step 3: Leaves and root**

`ledgerline/anchors/commit.py` (complete file):

```python
"""The public side of a photo-anchor pool: one leaf per pool image and their Merkle root.

`pool.json` lists every leaf. It is published when the validator activates the pool, and the
root goes into the score state, so the round's state_hash (commitment field 3, spec §4.3)
commits it on chain. A leaf reveals nothing about the ground truth: `truth_commit` is salted.
"""

from __future__ import annotations

import dataclasses
import hashlib
import re
from dataclasses import dataclass
from typing import Any

from ..canon import canonical_json
from ..schemas import SCHEMA_IDS

POOL_VERSION = "ll-anchor-pool/1"
_HEX64 = re.compile(r"[0-9a-f]{64}")
_HEX16 = re.compile(r"[0-9a-f]{16}")
_POOL_ID = re.compile(r"pool-[0-9a-f]{12}")


@dataclass(frozen=True)
class PoolImage:
    image_id: str  # the first 16 hex digits of image_sha256
    doc_id: str
    schema_id: str
    cohort: int
    image_sha256: str  # of the stored, metadata-free JPEG
    truth_commit: str  # pool.truth_commit(salt, ground truth) of the document

    def leaf(self) -> bytes:
        return canonical_json(dataclasses.asdict(self))


def merkle_root(leaves: list[bytes]) -> str:
    """RFC 6962 Merkle tree hash with SHA-256: leaf = H(0x00 || data), node = H(0x01 || l || r),
    split at the largest power of two below the leaf count."""
    if not leaves:
        raise ValueError("a Merkle root needs at least one leaf")

    def mth(xs: list[bytes]) -> bytes:
        if len(xs) == 1:
            return hashlib.sha256(b"\x00" + xs[0]).digest()
        k = 1 << ((len(xs) - 1).bit_length() - 1)
        return hashlib.sha256(b"\x01" + mth(xs[:k]) + mth(xs[k:])).digest()

    return mth(leaves).hex()


@dataclass(frozen=True)
class PublicPool:
    pool_id: str
    root: str
    images: tuple[PoolImage, ...]  # sorted by image_id

    def to_dict(self) -> dict[str, Any]:
        return {"version": POOL_VERSION, "pool_id": self.pool_id, "root": self.root,
                "images": [dataclasses.asdict(im) for im in self.images]}

    def image(self, image_id: str) -> PoolImage:
        for im in self.images:
            if im.image_id == image_id:
                return im
        raise KeyError(image_id)

    def doc_images(self, doc_id: str) -> list[PoolImage]:
        return [im for im in self.images if im.doc_id == doc_id]


def make_public_pool(pool_id: str, images: list[PoolImage]) -> PublicPool:
    ordered = tuple(sorted(images, key=lambda im: im.image_id))
    if len({im.image_id for im in ordered}) != len(ordered):
        raise ValueError("two pool images share an image_id")
    return PublicPool(pool_id, merkle_root([im.leaf() for im in ordered]), ordered)


def parse_public_pool(d: Any) -> PublicPool:
    """A pool.json object, checked field by field; its root is recomputed from its leaves.
    Raises ValueError (the file is published: treat it as untrusted)."""
    try:
        if d["version"] != POOL_VERSION or not _POOL_ID.fullmatch(d["pool_id"]):
            raise ValueError("not an ll-anchor-pool/1 file")
        images = []
        for e in d["images"]:
            im = PoolImage(e["image_id"], e["doc_id"], e["schema_id"], e["cohort"],
                           e["image_sha256"], e["truth_commit"])
            if set(e) != {f.name for f in dataclasses.fields(PoolImage)} \
                    or not _HEX16.fullmatch(im.image_id) or not _HEX16.fullmatch(im.doc_id) \
                    or im.schema_id not in SCHEMA_IDS or type(im.cohort) is not int \
                    or im.cohort < 0 or not _HEX64.fullmatch(im.image_sha256) \
                    or im.image_sha256[:16] != im.image_id \
                    or not _HEX64.fullmatch(im.truth_commit):
                raise ValueError(f"malformed image entry {str(e)[:80]}")
            images.append(im)
        pool = make_public_pool(d["pool_id"], images)
        if [im.image_id for im in pool.images] != [im.image_id for im in images]:
            raise ValueError("pool.json images are not sorted by image_id")
        if pool.root != d["root"] or set(d) != {"version", "pool_id", "root", "images"}:
            raise ValueError("pool.json root does not match its leaves")
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError(f"malformed pool.json ({type(e).__name__}: {e})") from e
    return pool
```

- [ ] **Step 4: Matching and ingest**

The thresholds come from the measurement in P2 (120/120 simulated photos matched, min best 37 inliers, worst best/runner-up ratio 1.61).

`ledgerline/anchors/photos.py` (complete file):

```python
"""Ingest the operator's phone photos into a pool (Plan 5 decisions P2, P3).

Each photo is matched to its printed page by content: ORB features and a RANSAC homography
against every rendered page. A match needs MIN_INLIERS inliers and MIN_RATIO times the next
best page's. The homography also gives the page's orientation in the photo, so the stored
image is turned upright whatever the phone wrote in EXIF. The capture order (shoot in page
order) is a second opinion shown on the contact sheet; `assign` overrides a match by hand.

Stored images are re-encoded JPEGs with no metadata at all (no EXIF, so no GPS; no ICC
profile), at most PHOTO_MAX_SIDE px on the long side and PHOTO_MAX_BYTES bytes. The originals
are never modified. OpenCV (opencv-python-headless, installed with the `ocr` extra) and pi-heif
(HEIC only, installed by hand on the operator's machine) are imported inside functions only.
"""

from __future__ import annotations

import base64
import hashlib
import html
import io
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps

from ..canon import canonical_json
from ..validator.state import atomic_write
from .commit import PoolImage, PublicPool, make_public_pool, parse_public_pool
from .pool import PAGES, Manifest, load_manifest
from .printing import SHOTS

PHOTO_SUFFIXES = (".jpg", ".jpeg", ".heic", ".heif")
PHOTO_MAX_SIDE = 2000
PHOTO_MAX_BYTES = 1 << 20  # 1 MiB, a third of protocol.models.MAX_IMAGE_BYTES
MATCH_SIDE = 1000  # matching runs on copies scaled to this long side
ORB_FEATURES = 4000
MIN_INLIERS = 30  # measured on 120 simulated photos: the correct page had >= 37
MIN_RATIO = 1.4  # and >= 1.61 times the next page (same-family pages share a layout)
IMAGES, POOL_JSON, PHOTOS_JSON, CONTACT = "images", "pool.json", "photos.json", "contact.html"


class PhotoError(ValueError):
    """A photo that cannot be read."""


def open_photo(path: Path) -> Image.Image:
    """The photo as RGB pixels with the EXIF orientation applied and no metadata attached."""
    path = Path(path)
    if path.suffix.lower() in (".heic", ".heif"):
        try:
            import pi_heif
        except ImportError:
            raise PhotoError(f"{path.name}: HEIC needs a decoder on this machine (uv pip "
                             "install pi-heif), or set the iPhone to Camera > Formats > Most "
                             "Compatible and take the photos again") from None
        pi_heif.register_heif_opener()
    try:
        with Image.open(path) as img:
            img.load()
            upright = ImageOps.exif_transpose(img).convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError) as e:
        raise PhotoError(f"{path.name}: not a readable photo ({type(e).__name__})") from None
    return Image.fromarray(np.asarray(upright))  # a fresh image: no info, exif or icc


def capture_time(path: Path) -> str:
    """EXIF DateTimeOriginal (else DateTime), '' if absent: only for the order cross-check."""
    try:
        with Image.open(path) as img:
            exif = img.getexif()
            return str(exif.get_ifd(0x8769).get(0x9003) or exif.get(0x0132) or "")
    except (OSError, ValueError):
        return ""


def normalize(img: Image.Image) -> bytes:
    """A metadata-free JPEG, long side <= PHOTO_MAX_SIDE, at most PHOTO_MAX_BYTES bytes."""
    f = PHOTO_MAX_SIDE / max(img.size)
    if f < 1.0:
        img = img.resize((max(1, round(img.width * f)), max(1, round(img.height * f))),
                         Image.LANCZOS)
    for quality in (90, 85, 80, 75, 70):
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        if buf.tell() <= PHOTO_MAX_BYTES:
            return buf.getvalue()
    raise PhotoError(f"photo does not fit in {PHOTO_MAX_BYTES} bytes even at quality 70")


def _small(img: Image.Image, side: int = MATCH_SIDE) -> Image.Image:
    f = side / max(img.size)
    return img.resize((max(1, round(img.width * f)), max(1, round(img.height * f))),
                      Image.LANCZOS)


def _gray(img: Image.Image) -> np.ndarray:
    return np.asarray(_small(img).convert("L"))


@dataclass(frozen=True)
class Candidate:
    doc_id: str
    inliers: int
    rotation: int  # degrees counter-clockwise that turn the photo upright (0, 90, 180, 270)


class PageIndex:
    """ORB features of every rendered page of a pool, for matching photos by content."""

    def __init__(self, pages: dict[str, Image.Image]) -> None:
        import cv2

        cv2.setRNGSeed(0)  # RANSAC sampling: the same photo always gives the same match
        self._cv2 = cv2
        self._orb = cv2.ORB_create(nfeatures=ORB_FEATURES)
        self._bf = cv2.BFMatcher(cv2.NORM_HAMMING)
        self.pages = {d: self._orb.detectAndCompute(_gray(img), None)
                      for d, img in sorted(pages.items())}

    def candidates(self, photo: Image.Image) -> list[Candidate]:
        """Every page with its RANSAC inlier count, best first (ties: doc_id)."""
        kp, des = self._orb.detectAndCompute(_gray(photo), None)
        out = [self._score(doc, kp, des) for doc in self.pages]
        return sorted(out, key=lambda c: (-c.inliers, c.doc_id))

    def _score(self, doc: str, kp: Any, des: Any) -> Candidate:
        cv2 = self._cv2
        pkp, pdes = self.pages[doc]
        if des is None or pdes is None or len(des) < 2 or len(pdes) < 2:
            return Candidate(doc, 0, 0)
        pairs = self._bf.knnMatch(des, pdes, k=2)
        good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
        if len(good) < 8:
            return Candidate(doc, 0, 0)
        src = np.float32([pkp[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
        dst = np.float32([kp[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
        h, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
        if h is None or mask is None:
            return Candidate(doc, 0, 0)
        return Candidate(doc, int(mask.sum()), _rotation(h))


def _rotation(h: np.ndarray) -> int:
    """How far the page's x axis is turned in the photo, snapped to a multiple of 90 degrees:
    rotating the photo counter-clockwise by this many degrees makes the page upright."""
    p = h @ np.array([[0.0, 100.0], [0.0, 0.0], [1.0, 1.0]])
    (x0, x1), (y0, y1) = p[0] / p[2], p[1] / p[2]
    angle = math.degrees(math.atan2(y1 - y0, x1 - x0))  # image y points down
    return round(angle / 90.0) % 4 * 90


@dataclass
class IngestResult:
    pool: PublicPool | None
    rows: list[dict[str, Any]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    changed: bool = False


def _thumb(img: Image.Image, side: int = 360) -> str:
    t = img.copy()
    t.thumbnail((side, side))
    buf = io.BytesIO()
    t.convert("RGB").save(buf, format="JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def contact_sheet(pool_id: str, rows: list[dict[str, Any]], problems: list[str],
                  page_thumbs: dict[str, str], photo_thumbs: dict[str, str]) -> str:
    """Private HTML: every photo beside the page it was matched to, with the evidence."""
    e = html.escape
    trs = []
    for r in sorted(rows, key=lambda r: (r["page"] or 10**6, r["file"])):
        flags = [f for f, on in (
            ("assigned by hand", r["assigned"]),
            (f"capture order says page {r['order_page']}", r["order_page"] != r["page"]),
            ("NOT MATCHED", r["doc_id"] is None)) if on]
        page = page_thumbs.get(r["doc_id"] or "")
        trs.append(f"<tr><td><img src='{photo_thumbs[r['file']]}'><br>{e(r['file'])}</td>"
                   f"<td>{f'<img src={page!r}>' if page else ''}<br>page {r['page']}</td>"
                   f"<td>{r['inliers']} inliers (next best {r['runner_up']})<br>"
                   f"{e('; '.join(flags))}</td></tr>")
    probs = "".join(f"<li>{e(p)}</li>" for p in problems) or "<li>none</li>"
    return ("<!doctype html><meta charset=utf-8><title>Contact sheet</title>"
            "<style>body{font:14px system-ui;margin:2rem}td{padding:.4rem;vertical-align:top;"
            "border-bottom:1px solid #ddd}img{max-width:360px}</style>"
            f"<h1>Contact sheet: {e(pool_id)}</h1><p>Check that every photo sits next to its "
            "page. Private: this file shows the pool's pages.</p>"
            f"<h2>Problems</h2><ul>{probs}</ul><table>{''.join(trs)}</table>")


def ingest(pool_dir: Path, photos_dir: Path, assign: dict[str, int] | None = None, *,
           replace: bool = False) -> IngestResult:
    """Match, check and store the photos of one pool. Writes images/, pool.json and
    photos.json only when every check passes; contact.html always. Re-running with the same
    photos changes nothing; a different result is refused unless `replace`."""
    pool_dir, photos_dir = Path(pool_dir), Path(photos_dir)
    assign = dict(assign or {})
    manifest = load_manifest(pool_dir)
    by_page = {d.page: d for d in manifest.docs}
    pages = {}
    for d in manifest.docs:
        with Image.open(pool_dir / PAGES / f"{d.doc_id}.png") as img:
            pages[d.doc_id] = _small(img.convert("RGB"))
    res = IngestResult(None)
    files = sorted(p for p in photos_dir.iterdir() if p.is_file()) if photos_dir.is_dir() else []
    res.ignored = [p.name for p in files if p.suffix.lower() not in PHOTO_SUFFIXES]
    files = [p for p in files if p.suffix.lower() in PHOTO_SUFFIXES]
    if not files:
        res.problems.append(f"no photos in {photos_dir}")
    for name, page in sorted(assign.items()):
        if name not in {p.name for p in files} or page not in by_page:
            res.problems.append(f"--assign {name}={page}: no such photo or page")
    index = PageIndex(pages)
    thumbs: dict[str, str] = {}
    stored: dict[str, bytes] = {}
    seen_files: dict[str, str] = {}
    seen_images: dict[str, str] = {}
    order = sorted(files, key=lambda p: (capture_time(p), p.name))
    for p in files:
        row: dict[str, Any] = {"file": p.name, "doc_id": None, "page": None, "inliers": 0,
                               "runner_up": 0, "assigned": p.name in assign,
                               "order_page": order.index(p) // SHOTS + 1}
        res.rows.append(row)
        thumbs[p.name] = _thumb(Image.new("RGB", (8, 8)))
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        if digest in seen_files:
            res.problems.append(f"{p.name} is the same file as {seen_files[digest]}")
            continue
        seen_files[digest] = p.name
        try:
            img = open_photo(p)
        except PhotoError as e:
            res.problems.append(str(e))
            continue
        thumbs[p.name] = _thumb(img)
        cands = index.candidates(img)
        if p.name in assign and assign[p.name] in by_page:
            want = by_page[assign[p.name]].doc_id
            best = next(c for c in cands if c.doc_id == want)
            runner = next((c for c in cands if c.doc_id != want), Candidate("", 0, 0))
        else:
            best = cands[0]
            runner = cands[1] if len(cands) > 1 else Candidate("", 0, 0)
            if best.inliers < MIN_INLIERS or best.inliers < MIN_RATIO * runner.inliers:
                res.problems.append(f"{p.name}: no clear page match ({best.inliers} inliers, "
                                    f"next best {runner.inliers}); retake it or pass --assign "
                                    f"{p.name}=<page>")
                row.update(inliers=best.inliers, runner_up=runner.inliers)
                continue
        upright = img.rotate(best.rotation, expand=True) if best.rotation else img
        thumbs[p.name] = _thumb(upright)
        jpeg = normalize(upright)
        sha = hashlib.sha256(jpeg).hexdigest()
        if sha[:16] in seen_images:
            res.problems.append(f"{p.name}: the same picture as {seen_images[sha[:16]]}")
            continue
        seen_images[sha[:16]] = p.name
        stored[p.name] = jpeg
        row.update(doc_id=best.doc_id, page=manifest.doc(best.doc_id).page,
                   inliers=best.inliers, runner_up=runner.inliers, rotation=best.rotation,
                   image_id=sha[:16], sha256_original=digest)
    counts = {d.doc_id: 0 for d in manifest.docs}
    for r in res.rows:
        if r["doc_id"] is not None:
            counts[r["doc_id"]] += 1
    for d in manifest.docs:
        if counts[d.doc_id] != SHOTS:
            res.problems.append(f"page {d.page}: {counts[d.doc_id]} photo(s), need {SHOTS}")
    page_thumbs = {d: _thumb(img) for d, img in pages.items()}
    atomic_write(pool_dir / CONTACT, contact_sheet(manifest.pool_id, res.rows, res.problems,
                                                   page_thumbs, thumbs).encode(), 0o600)
    if res.problems:
        return res
    res.pool = _pool(manifest, res.rows, stored)
    _store(pool_dir, res, stored, replace)
    return res


def _pool(manifest: Manifest, rows: list[dict[str, Any]], stored: dict[str, bytes]
          ) -> PublicPool:
    images = []
    for r in rows:
        d = manifest.doc(r["doc_id"])
        images.append(PoolImage(r["image_id"], d.doc_id, d.plan.schema_id, d.cohort,
                                hashlib.sha256(stored[r["file"]]).hexdigest(), d.truth_commit))
    return make_public_pool(manifest.pool_id, images)


def _store(pool_dir: Path, res: IngestResult, stored: dict[str, bytes], replace: bool) -> None:
    assert res.pool is not None
    new = canonical_json(res.pool.to_dict())
    old_path = pool_dir / POOL_JSON
    if old_path.exists():
        old = old_path.read_bytes()
        if old == new and all((pool_dir / IMAGES / f"{im.image_id}.jpg").is_file()
                              for im in res.pool.images):
            return  # already ingested: nothing to do
        if not replace:
            res.problems.append(f"{old_path} already holds a different ingest; if this pool was "
                                "never activated, pass --replace")
            res.pool = None
            return
        old_ids = {im.image_id for im in parse_public_pool(json.loads(old)).images}
        for image_id in old_ids - {im.image_id for im in res.pool.images}:
            (pool_dir / IMAGES / f"{image_id}.jpg").unlink(missing_ok=True)
    by_file = {r["file"]: r for r in res.rows}
    for name, jpeg in sorted(stored.items()):
        atomic_write(pool_dir / IMAGES / f"{by_file[name]['image_id']}.jpg", jpeg, 0o600)
    atomic_write(pool_dir / PHOTOS_JSON, canonical_json(res.rows), 0o600)
    atomic_write(old_path, new)
    res.changed = True
```

- [ ] **Step 5: `ledgerline anchors ingest`**

`ledgerline/cli.py` (diff):

```diff
--- a/ledgerline/cli.py
+++ b/ledgerline/cli.py
@@ -551,6 +551,40 @@
         print(f"warning: generator {generator['code_sha']}: commit the code before building the "
               "pool you print, so the manifest pins a commit", file=sys.stderr)
     return 0
+
+
+def cmd_anchors_ingest(args: argparse.Namespace) -> int:
+    """Match the operator's photos to the printed pages and store them in the pool (Plan 5
+    Task 2). Exit 0: stored (or already stored); 1: a problem, see contact.html."""
+    from .anchors.photos import CONTACT, ingest
+
+    pool_dir = _repo_safe_dir(args.pool)
+    assign = {}
+    for a in args.assign:
+        name, _, page = a.rpartition("=")
+        if not name or not page.isdecimal():
+            raise ConfigError(f"--assign {a!r}: expected FILE=PAGE, e.g. IMG_0042.JPG=14")
+        assign[name] = int(page)
+    try:
+        res = ingest(pool_dir, Path(args.photos), assign, replace=args.replace)
+    except (ValueError, OSError) as e:  # an unreadable manifest or pool directory
+        print(f"error: {_err_text(e)}", file=sys.stderr)
+        return 2
+    for name in res.ignored:
+        print(f"ignored {name} (not .jpg, .jpeg, .heic or .heif)")
+    for problem in res.problems:
+        print(f"problem: {problem}", file=sys.stderr)
+    print(f"contact sheet: {pool_dir / CONTACT}")
+    if res.pool is None:
+        print("nothing stored: fix the problems above and run ingest again", file=sys.stderr)
+        return 1
+    print(f"pool {res.pool.pool_id}: {len(res.pool.images)} images, root {res.pool.root}"
+          f" ({'stored' if res.changed else 'already stored, unchanged'})")
+    return 0
+
+
+def _err_text(e: BaseException) -> str:
+    return f"{type(e).__name__}: {e}"
 
 
 def _docs_arg(v: str) -> int:
@@ -638,6 +672,14 @@
                          "into <out>/<pool id>/")
     ab.add_argument("--docs", type=_docs_arg, default=40, help="documents (default 40)")
     ab.set_defaults(fn=cmd_anchors_build)
+    ai = ans.add_parser("ingest", help="match photos to pages; store them and pool.json")
+    ai.add_argument("pool", help="the pool directory (<out>/<pool id>)")
+    ai.add_argument("--photos", required=True, help="the folder the photos were copied into")
+    ai.add_argument("--assign", action="append", default=[], metavar="FILE=PAGE",
+                    help="put a photo on a page by hand (repeatable)")
+    ai.add_argument("--replace", action="store_true",
+                    help="replace an earlier ingest (only for a pool never activated)")
+    ai.set_defaults(fn=cmd_anchors_ingest)
     return p
 
 
```

- [ ] **Step 6: Run the tests**

Run: `uv run --extra ocr pytest tests/anchors/test_commit.py tests/anchors/test_photos.py tests/test_boundaries.py`
Expected: `11 passed`. In scratch, under load from a parallel job, this took about 3 min 40 s: every ingest matches 12 photos against 4 pages.

- [ ] **Step 7: Lint and commit**

```bash
uv run ruff check .
git add ledgerline/anchors/commit.py ledgerline/anchors/photos.py ledgerline/cli.py tests/anchors/test_commit.py tests/anchors/test_photos.py tests/test_boundaries.py
git commit -m "feat(anchors): ingest photos by content match, strip metadata, Merkle root

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 8: Ingest the user's photos (operator machine, once they arrive)**

The user copies all 120 photos into `ops/anchors/<pool>/photos/` (USB cable or AirDrop/Nearby Share, as the guide says).

```bash
uv run --extra ocr ledgerline anchors ingest ops/anchors/<pool> --photos ops/anchors/<pool>/photos
```

- Exit 1 lists the problems. For each one, either have the user retake the named page, or confirm the page on `contact.html` and add `--assign IMG_xxxx.JPG=<page>`. Then run it again.
- HEIC photos without the decoder are a named problem. Install it on this machine only (`uv pip install pi-heif`; check its licence with `uv pip show pi-heif`), or ask the user for JPEG.
- Exit 0 prints `pool <id>: 120 images, root <64 hex> (stored)`.

Then open `contact.html` and confirm every row with the user: the photo, its page, "capture order says page N" flags. Record in `docs/photo-anchors.md` (Task 10) only:
- the count of photos;
- the inlier minimum and median from `photos.json`;
- the number of `--assign` overrides.

Never record a page image or truth.

---

### Task 3: Which anchors a round shows, exposure and retirement

P5's selection rule and per-exposure augmentation, as pure functions that the validator (Task 4) and recompute (Task 5) share.

**Files:**
- Create: `ledgerline/anchors/schedule.py`, `ledgerline/anchors/source.py`, `ledgerline/anchors/fakepool.py`
- Modify: `ledgerline/gen/augment.py` (`photo_exposure`), `ledgerline/gen/round.py` (`RenderedDoc.image_id`)
- Test: `tests/anchors/test_schedule.py`

**Interfaces:**
- Consumes: Task 2's `PoolImage`, `PublicPool`, `parse_public_pool`, `normalize`, `IMAGES`, `POOL_JSON`; Task 1's `load_manifest`, `build_pool`; `Stream`.
- Produces:
  - `AnchorState(pool_id, root, active=True, per_round=2, max_exposures=20, exposures={})` with `.to_dict()`; `anchor_state_from_dict(d)` (raises `ValueError`); `SELECT_RULE = "anchor-select/1"`;
  - `pick(seed, pool, st) -> list[PoolImage]`, `expose(st, picked)`, `exposure_id(seed, image_id) -> str`, `retired_docs(pool, st) -> list[str]`;
  - `pool_change(st, pool) -> dict | None` (raises `ValueError` for another pool), `apply_pool_change(st, change) -> AnchorState | None`;
  - `photo_exposure(jpeg: bytes, s: Stream) -> bytes`, `PHOTO_EXPOSURE_MAX_BYTES`;
  - `RenderedDoc(..., stratum="syn", image_id="")`;
  - `AnchorPool(manifest, public, images)` with `.pool_id`, `.root`, `.doc(image)`, `.round_docs(seed, picked) -> list[RenderedDoc]`; `load_pool(pool_dir) -> AnchorPool` (raises `ValueError`); `STRATUM = "photo"`;
  - `make_fake_pool(root, master, n=4, shots=3) -> Path`.

- [ ] **Step 1: Write the failing tests**

`tests/anchors/test_schedule.py` (complete file):

```python
import hashlib
import io
import json
from collections import Counter

import pytest
from PIL import Image

from ledgerline.anchors.commit import PoolImage, make_public_pool
from ledgerline.anchors.fakepool import make_fake_pool
from ledgerline.anchors.photos import IMAGES
from ledgerline.anchors.schedule import (
    MAX_EXPOSURES,
    PER_ROUND,
    AnchorState,
    anchor_state_from_dict,
    apply_pool_change,
    expose,
    exposure_id,
    pick,
    pool_change,
    retired_docs,
)
from ledgerline.anchors.source import STRATUM, load_pool
from ledgerline.gen.augment import PHOTO_EXPOSURE_MAX_BYTES, photo_exposure
from ledgerline.gen.prng import Stream

MASTER = bytes(range(64, 96))  # a throwaway test seed


def _pool(docs: int = 16, shots: int = 3):
    images = []
    for d in range(docs):
        for k in range(shots):
            sha = hashlib.sha256(f"{d}/{k}".encode()).hexdigest()
            images.append(PoolImage(sha[:16], f"{d:016x}", "receipt.v1", d // 8, sha, "ab" * 32))
    return make_public_pool("pool-0123456789ab", images)


def _seed(i: int) -> bytes:
    return hashlib.sha256(i.to_bytes(4, "big")).digest()


def test_pick_shows_distinct_documents_of_the_earliest_live_cohort_fairly():
    pool = _pool()
    st = AnchorState(pool.pool_id, pool.root)
    seen = Counter()
    for i in range(1, 121):
        got = pick(_seed(i), pool, st)
        assert len(got) == PER_ROUND and len({im.doc_id for im in got}) == PER_ROUND
        assert {im.cohort for im in got} == {0}  # cohort 0 has 24 images x 20 exposures
        assert pick(_seed(i), pool, st) == got  # a pure function of (seed, pool, state)
        expose(st, got)
        seen.update(im.image_id for im in got)
    counts = [seen[im.image_id] for im in pool.images if im.cohort == 0]
    assert max(counts) - min(counts) <= 1  # fewest exposures first: even use
    assert pick(_seed(1), pool, AnchorState(pool.pool_id, pool.root)) != pick(
        _seed(2), pool, AnchorState(pool.pool_id, pool.root))


def test_images_retire_after_max_exposures_then_the_next_cohort_starts():
    pool = _pool()
    st = AnchorState(pool.pool_id, pool.root)
    rounds = 0
    while (got := pick(_seed(rounds), pool, st)) and got[0].cohort == 0:
        expose(st, got)
        rounds += 1
    assert rounds == 8 * 3 * MAX_EXPOSURES // PER_ROUND  # 240 rounds, 5 days at 30 min
    assert sorted(retired_docs(pool, st)) == sorted({im.doc_id for im in pool.images
                                                     if im.cohort == 0})
    assert all(st.exposures[im.image_id] == MAX_EXPOSURES for im in pool.images if im.cohort == 0)
    while got := pick(_seed(rounds), pool, st):
        expose(st, got)
        rounds += 1
    assert rounds == 2 * 240 and len(retired_docs(pool, st)) == 16
    assert pick(_seed(0), pool, st) == []  # exhausted: the round is all synthetic


def test_one_live_document_gives_one_anchor():
    pool = _pool(docs=1)
    assert len(pick(_seed(0), pool, AnchorState(pool.pool_id, pool.root))) == 1


def test_pool_changes_are_logged_and_applied_the_same_way():
    pool = _pool()
    on = pool_change(None, pool)
    assert on == {"from": None, "to": pool.pool_id, "root": pool.root}
    st = apply_pool_change(None, on)
    assert st.active and pool_change(st, pool) is None  # no change while it runs
    off = pool_change(st, None)
    assert off == {"from": pool.pool_id, "to": None}
    st = apply_pool_change(st, off)
    assert not st.active and pool_change(st, None) is None
    assert pick(_seed(0), pool, st) == []
    st = apply_pool_change(st, pool_change(st, pool))  # the same pool again: resumes
    assert st.active
    other = make_public_pool("pool-ba9876543210", list(pool.images))
    with pytest.raises(ValueError, match="cannot replace it"):
        pool_change(st, other)
    with pytest.raises(ValueError, match="does not apply"):
        apply_pool_change(st, on)  # already active


def test_anchor_state_round_trips_and_rejects_malformed():
    st = AnchorState("pool-0123456789ab", "cd" * 32, exposures={"00" * 8: 3})
    assert anchor_state_from_dict(json.loads(json.dumps(st.to_dict()))) == st
    for bad in ({**st.to_dict(), "rule": "anchor-select/0"},
                {**st.to_dict(), "exposures": {"00" * 8: 0}},
                {**st.to_dict(), "exposures": {"00" * 8: MAX_EXPOSURES + 1}},
                {**st.to_dict(), "per_round": True},
                {k: v for k, v in st.to_dict().items() if k != "active"}):
        with pytest.raises(ValueError):
            anchor_state_from_dict(bad)


def test_exposure_ids_differ_per_round_and_image():
    assert exposure_id(_seed(1), "a" * 16) != exposure_id(_seed(2), "a" * 16)
    assert exposure_id(_seed(1), "a" * 16) != exposure_id(_seed(1), "b" * 16)
    assert len(exposure_id(_seed(1), "a" * 16)) == 32


def test_photo_exposure_is_deterministic_light_and_small():
    buf = io.BytesIO()
    Image.radial_gradient("L").resize((1500, 2000)).convert("RGB").save(buf, format="JPEG")
    src = buf.getvalue()
    a = photo_exposure(src, Stream(_seed(1), 0, "anchor/x"))
    assert a == photo_exposure(src, Stream(_seed(1), 0, "anchor/x"))
    assert a != photo_exposure(src, Stream(_seed(2), 0, "anchor/x"))
    img = Image.open(io.BytesIO(a))
    assert len(a) <= PHOTO_EXPOSURE_MAX_BYTES and img.format == "JPEG"
    assert 0.96 * 1500 <= img.width <= 1500 and 0.96 * 2000 <= img.height <= 2000


def test_load_pool_checks_every_image_and_makes_round_documents(tmp_path):
    pool_dir = make_fake_pool(tmp_path, MASTER, n=3)
    ap = load_pool(pool_dir)
    assert len(ap.public.images) == 9 and ap.root == ap.public.root
    st = AnchorState(ap.pool_id, ap.root)
    picked = pick(_seed(5), ap.public, st)
    docs = ap.round_docs(_seed(5), picked)
    for d, im in zip(docs, picked, strict=True):
        md = ap.doc(im)
        assert d.stratum == STRATUM and d.image_id == im.image_id and d.mime == "image/jpeg"
        assert d.doc_id == exposure_id(_seed(5), im.image_id)
        assert d.truth == md.truth and d.truth_sha256 == md.truth_commit == im.truth_commit
        assert d.plan.schema_id == im.schema_id
        assert hashlib.sha256(d.image).hexdigest() == d.image_sha256
    victim = pool_dir / IMAGES / f"{picked[0].image_id}.jpg"
    victim.write_bytes(victim.read_bytes() + b"\0")
    with pytest.raises(ValueError, match="sha256 differs"):
        load_pool(pool_dir)
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/anchors/test_schedule.py`
Expected: `ModuleNotFoundError: No module named 'ledgerline.anchors.fakepool'` (the first missing module it imports).

- [ ] **Step 3: The fresh light augmentation and the exposure's image id**

`ledgerline/gen/augment.py` (diff):

```diff
--- a/ledgerline/gen/augment.py
+++ b/ledgerline/gen/augment.py
@@ -6,7 +6,7 @@
 import math
 
 import numpy as np
-from PIL import Image, ImageFilter
+from PIL import Image, ImageEnhance, ImageFilter, ImageStat
 
 from .prng import Stream
 
@@ -106,3 +106,27 @@
     if tier == "scan":
         return _jpeg(_scan(img, s.child("scan")), s.randint(40, 80)), "image/jpeg"
     return _jpeg(_camera(img, s.child("camera")), s.randint(60, 90)), "image/jpeg"
+
+
+PHOTO_EXPOSURE_MAX_BYTES = 1 << 20  # well under protocol.models.MAX_IMAGE_BYTES (3 MiB)
+
+
+def photo_exposure(jpeg: bytes, s: Stream) -> bytes:
+    """One exposure of a pool photo (spec §8 "fresh light augmentation"): up to 1.5% cropped
+    from each edge, a turn of at most 1.5 degrees, brightness and contrast within 10%, and
+    JPEG quality 80-92, all drawn from `s`. The image stays a photo of the same page; only
+    byte-identical replays are prevented. Deterministic for a given Pillow build."""
+    img = Image.open(io.BytesIO(jpeg)).convert("RGB")
+    w, h = img.size
+    box = (round(w * s.uniform(0, 0.015)), round(h * s.uniform(0, 0.015)),
+           w - round(w * s.uniform(0, 0.015)), h - round(h * s.uniform(0, 0.015)))
+    img = img.crop(box)
+    fill = tuple(int(v) for v in ImageStat.Stat(img).median)
+    img = img.rotate(s.uniform(-1.5, 1.5), resample=Image.BICUBIC, fillcolor=fill)
+    img = ImageEnhance.Brightness(img).enhance(s.uniform(0.9, 1.1))
+    img = ImageEnhance.Contrast(img).enhance(s.uniform(0.9, 1.1))
+    for quality in (s.randint(80, 92), 75, 70):
+        out = _jpeg(img, quality)
+        if len(out) <= PHOTO_EXPOSURE_MAX_BYTES:
+            return out
+    raise ValueError("a photo exposure does not fit in 1 MiB")
```

`ledgerline/gen/round.py` (diff):

```diff
--- a/ledgerline/gen/round.py
+++ b/ledgerline/gen/round.py
@@ -49,8 +49,9 @@
     image: bytes
     mime: str
     image_sha256: str
-    truth_sha256: str
+    truth_sha256: str  # photo anchors: the salted truth_commit (anchors/pool.py)
     stratum: str = "syn"
+    image_id: str = ""  # photo anchors: the pool image this document exposes
 
 
 def render_round(seed: bytes, renderer, k: int = K_DEFAULT) -> list[RenderedDoc]:
```

- [ ] **Step 4: Selection, exposure, retirement and pool switches**

`ledgerline/anchors/schedule.py` (complete file):

```python
"""Which photo anchors a round shows, and when they retire (spec §4.2, §8; Plan 5 P5).

Pure functions of (round seed, public pool, anchor state). The anchor state lives in the score
state, so every round's post_state logs it, its hash is committed on chain (commitment field 3)
and `ledgerline recompute` replays the same choice from the published pool.json.

Rule `anchor-select/1`: up to `per_round` images of distinct documents, taken from the earliest
cohort that still has a live image, fewest exposures first, ties broken by sha256(seed, image
id). An image retires after `max_exposures` exposures. A cohort's images therefore retire
together and the next cohort starts, so documents are revealed in batches while the pool runs.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from .commit import PoolImage, PublicPool

SELECT_RULE = "anchor-select/1"
PER_ROUND = 2
MAX_EXPOSURES = 20
_KEYS = {"pool_id", "root", "active", "rule", "per_round", "max_exposures", "exposures"}


@dataclass
class AnchorState:
    pool_id: str
    root: str
    active: bool = True
    per_round: int = PER_ROUND
    max_exposures: int = MAX_EXPOSURES
    exposures: dict[str, int] = field(default_factory=dict)  # image_id -> times shown

    def to_dict(self) -> dict[str, Any]:
        return {"pool_id": self.pool_id, "root": self.root, "active": self.active,
                "rule": SELECT_RULE, "per_round": self.per_round,
                "max_exposures": self.max_exposures,
                "exposures": dict(sorted(self.exposures.items()))}


def _count(v: Any) -> bool:
    return type(v) is int and v >= 0


def anchor_state_from_dict(d: Any) -> AnchorState:
    if not isinstance(d, dict) or set(d) != _KEYS or d["rule"] != SELECT_RULE:
        raise ValueError("state.anchors: not an anchor-select/1 state")
    ok = (isinstance(d["pool_id"], str) and isinstance(d["root"], str)
          and isinstance(d["active"], bool) and _count(d["per_round"]) and d["per_round"] > 0
          and _count(d["max_exposures"]) and d["max_exposures"] > 0
          and isinstance(d["exposures"], dict)
          and all(isinstance(k, str) and _count(v) and 0 < v <= d["max_exposures"]
                  for k, v in d["exposures"].items()))
    if not ok:
        raise ValueError("state.anchors: malformed")
    return AnchorState(d["pool_id"], d["root"], d["active"], d["per_round"], d["max_exposures"],
                       dict(d["exposures"]))


def _tiebreak(seed: bytes, im: PoolImage) -> bytes:
    return hashlib.sha256(b"ledgerline-anchor-pick/1" + seed + im.image_id.encode()).digest()


def pick(seed: bytes, pool: PublicPool, st: AnchorState) -> list[PoolImage]:
    """This round's anchors under rule anchor-select/1 (module docstring). Empty when the pool
    is inactive or exhausted; one image when only one document has live images."""
    if not st.active:
        return []
    live = sorted((im for im in pool.images if st.exposures.get(im.image_id, 0)
                   < st.max_exposures),
                  key=lambda im: (im.cohort, st.exposures.get(im.image_id, 0),
                                  _tiebreak(seed, im)))
    out: list[PoolImage] = []
    for im in live:
        if im.doc_id not in {o.doc_id for o in out}:
            out.append(im)
            if len(out) == st.per_round:
                break
    return out


def expose(st: AnchorState, picked: list[PoolImage]) -> None:
    for im in picked:
        st.exposures[im.image_id] = st.exposures.get(im.image_id, 0) + 1


def exposure_id(seed: bytes, image_id: str) -> str:
    """The doc_id an exposure carries in its round (and in the request id it seeds)."""
    return hashlib.sha256(b"ledgerline-anchor-exposure/1" + seed + image_id.encode()
                          ).hexdigest()[:32]


def retired_docs(pool: PublicPool, st: AnchorState) -> list[str]:
    """Documents every image of which has retired: they are never shown again."""
    docs = sorted({im.doc_id for im in pool.images})
    return [d for d in docs if all(st.exposures.get(im.image_id, 0) >= st.max_exposures
                                   for im in pool.doc_images(d))]


def pool_change(st: AnchorState | None, pool: PublicPool | None) -> dict[str, Any] | None:
    """What the validator logs as `anchor_pool_change` when it runs with `pool` configured
    (None: LEDGERLINE_ANCHOR_POOL unset). Raises ValueError for a pool the state cannot take."""
    if pool is None:
        return {"from": st.pool_id, "to": None} if st is not None and st.active else None
    if st is not None and (st.pool_id, st.root) != (pool.pool_id, pool.root):
        raise ValueError(f"the score state holds anchor pool {st.pool_id}; another pool "
                         f"({pool.pool_id}) cannot replace it (pool rotation is not "
                         "implemented)")
    if st is not None and st.active:
        return None
    return {"from": None, "to": pool.pool_id, "root": pool.root}


def apply_pool_change(st: AnchorState | None, change: dict[str, Any] | None
                      ) -> AnchorState | None:
    """The state after a logged `anchor_pool_change` (the validator and recompute share it)."""
    if change is None:
        return st
    if change.get("to") is not None:
        if st is None:  # the module constants, read now (tests shorten MAX_EXPOSURES)
            return AnchorState(change["to"], change["root"], True, PER_ROUND, MAX_EXPOSURES)
        if (st.pool_id, st.root, st.active) != (change["to"], change["root"], False):
            raise ValueError(f"anchor_pool_change {change} does not apply to the state")
        st.active = True
        return st
    if st is None or not st.active or st.pool_id != change.get("from"):
        raise ValueError(f"anchor_pool_change {change} does not apply to the state")
    st.active = False
    return st
```

- [ ] **Step 5: The validator's view of the pool, and a fake pool for tests**

`ledgerline/anchors/source.py` (complete file):

```python
"""The validator's view of an ingested pool (private: LEDGERLINE_ANCHOR_POOL) and the round
documents it makes from it."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from ..canon import sha256_hex
from ..gen.augment import photo_exposure
from ..gen.prng import Stream
from ..gen.round import RenderedDoc
from .commit import PoolImage, PublicPool, parse_public_pool
from .photos import IMAGES, POOL_JSON
from .pool import Manifest, ManifestDoc, load_manifest
from .schedule import exposure_id

STRATUM = "photo"


@dataclass(frozen=True)
class AnchorPool:
    manifest: Manifest
    public: PublicPool
    images: dict[str, bytes]  # image_id -> stored JPEG

    @property
    def pool_id(self) -> str:
        return self.public.pool_id

    @property
    def root(self) -> str:
        return self.public.root

    def doc(self, image: PoolImage) -> ManifestDoc:
        return self.manifest.doc(image.doc_id)

    def round_docs(self, seed: bytes, picked: list[PoolImage]) -> list[RenderedDoc]:
        """One document per picked image: a fresh light augmentation drawn from the round's
        seed (spec §8), carrying the document's ground truth for the judge."""
        out = []
        for im in picked:
            d = self.doc(im)
            jpeg = photo_exposure(self.images[im.image_id],
                                  Stream(seed, 0, f"anchor/{im.image_id}"))
            out.append(RenderedDoc(exposure_id(seed, im.image_id), d.plan, d.truth, jpeg,
                                   "image/jpeg", sha256_hex(jpeg), d.truth_commit, STRATUM,
                                   image_id=im.image_id))
        return out


def load_pool(pool_dir: Path) -> AnchorPool:
    """Load and cross-check a private pool directory: manifest (ground truth regenerated),
    pool.json (root recomputed), every image's sha256, and every leaf against the manifest.
    Raises ValueError naming the first problem."""
    pool_dir = Path(pool_dir)
    manifest = load_manifest(pool_dir)
    try:
        public = parse_public_pool(json.loads((pool_dir / POOL_JSON).read_bytes()))
    except OSError as e:
        raise ValueError(f"{pool_dir / POOL_JSON}: not ingested yet ({type(e).__name__})") from e
    if public.pool_id != manifest.pool_id:
        raise ValueError(f"pool.json is {public.pool_id}, the manifest {manifest.pool_id}")
    images = {}
    for im in public.images:
        try:
            d = manifest.doc(im.doc_id)
        except KeyError:
            raise ValueError(f"image {im.image_id}: unknown document {im.doc_id}") from None
        if (im.schema_id, im.cohort, im.truth_commit) != (d.plan.schema_id, d.cohort,
                                                          d.truth_commit):
            raise ValueError(f"image {im.image_id}: its leaf does not match the manifest")
        try:
            data = (pool_dir / IMAGES / f"{im.image_id}.jpg").read_bytes()
        except OSError as e:
            raise ValueError(f"image {im.image_id}: missing ({type(e).__name__})") from e
        if hashlib.sha256(data).hexdigest() != im.image_sha256:
            raise ValueError(f"image {im.image_id}: sha256 differs from pool.json")
        images[im.image_id] = data
    return AnchorPool(manifest, public, images)
```

`ledgerline/anchors/fakepool.py` (complete file):

```python
"""An ingested photo-anchor pool without Chromium, a printer or a phone: for tests and the
simulator, as fakechain.py stands in for the chain. The "photos" are flat colour cards, one
per (document, shot); everything else (manifest, ground truth, pool.json, Merkle root) is the
real thing."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

from PIL import Image, ImageDraw

from ..canon import canonical_json
from ..validator.state import atomic_write
from .commit import PoolImage, make_public_pool
from .photos import IMAGES, POOL_JSON, normalize
from .pool import build_pool, load_manifest
from .printing import SHOTS


class FlatRenderer:
    """A small white page: build_pool needs a PNG per document, nothing reads it here."""

    def render(self, html: str, width: int) -> bytes:
        buf = io.BytesIO()
        Image.new("RGB", (width // 4, width // 3), "white").save(buf, format="PNG")
        return buf.getvalue()


def make_fake_pool(root: Path, master: bytes, n: int = 4, shots: int = SHOTS) -> Path:
    """Build and "ingest" a pool of `n` documents under `root`; returns the pool directory."""
    pool_dir, _ = build_pool(Path(root), master, FlatRenderer(), {"code_sha": "fake"}, n=n)
    images = []
    for d in load_manifest(pool_dir).docs:
        for k in range(shots):
            h = hashlib.sha256(f"{d.doc_id}/{k}".encode()).digest()
            card = Image.new("RGB", (300, 420), tuple(h[:3]))
            ImageDraw.Draw(card).text((20, 20), f"{d.page}/{k}", fill=(0, 0, 0))
            jpeg = normalize(card)
            sha = hashlib.sha256(jpeg).hexdigest()
            atomic_write(pool_dir / IMAGES / f"{sha[:16]}.jpg", jpeg, 0o600)
            images.append(PoolImage(sha[:16], d.doc_id, d.plan.schema_id, d.cohort, sha,
                                    d.truth_commit))
    pool = make_public_pool(load_manifest(pool_dir).pool_id, images)
    atomic_write(pool_dir / POOL_JSON, canonical_json(pool.to_dict()))
    return pool_dir
```

- [ ] **Step 6: Run the tests, lint, commit**

Run: `uv run pytest tests/anchors/test_schedule.py && uv run ruff check .`
Expected: `8 passed`; `All checks passed!`.

```bash
git add ledgerline/anchors ledgerline/gen/augment.py ledgerline/gen/round.py tests/anchors/test_schedule.py
git commit -m "feat(anchors): anchor-select/1, exposures, retirement and pool switches

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: The validator shows anchors, seals their results and reveals retired documents

P4 (the root in the state), P5, D-LOG, D-STATE, D-SWITCH, D-TEST. With `LEDGERLINE_ANCHOR_POOL` unset, a round differs from today's only by `"version": "ll-round/4"` and three null fields.

**Files:**
- Create: `ledgerline/anchors/seal.py`
- Modify:
  - `ledgerline/score/aggregate.py` (`ScoreState.anchors`, `by_stratum`, `stratum_mean`);
  - `ledgerline/score/window.py` (syn documents only);
  - `ledgerline/validator/loop.py`;
  - `ledgerline/validator/logs.py` (`ll-round/4`);
  - `ledgerline/recompute.py` (accept `ll-round/4`);
  - `ledgerline/config.py`, `ledgerline/cli.py` (`LEDGERLINE_ANCHOR_POOL`, `make_docs(seed, k)`);
  - `pyproject.toml` (D-TEST);
  - `tests/test_mechanism_e2e.py`, `tests/validator/test_loop.py`.
- Test: `tests/anchors/test_rounds.py`

**Interfaces:**
- Consumes: Task 3 (`pick`, `expose`, `pool_change`, `apply_pool_change`, `anchor_state_from_dict`, `retired_docs`, `load_pool`, `AnchorPool.round_docs`); `write_log`, `publish_due`, `load_index`; the e2e fleet in `tests/test_mechanism_e2e.py`.
- Produces:
  - `ScoreState.anchors: dict | None` (omitted from `to_dict` while `None`); `by_stratum([(stratum, value)]) -> {stratum: [values]}`; `stratum_mean(xs)`;
  - `ValidatorConfig.anchor_pool: Path | None`, `ValidatorSettings.anchor_pool` (`LEDGERLINE_ANCHOR_POOL`); `Validator.anchors: AnchorPool | None`; `Validator.make_docs(seed, k=8)`;
  - log fields `anchor_pool_change`, `anchors` (`{pool_id, root, images}`), `photo_means` (`{baseline, miners}`); `LOG_VERSION = "ll-round/4"`;
  - `seal_digest(salt, entry)`, `seal_record(record, salts) -> (public_record, sealed | None)`, `write_sealed(data_dir, sealed)`, `publish_pool(public_dir, pool)`, `reveal_doc(manifest, doc_id, exposures)`, `publish_reveals(data_dir, public_dir, pool, st, published) -> list[str]`; `SEALED_DIR = "sealed"`, `PUBLIC_DIR = "anchors"`, `REVEAL_VERSION = "ll-anchor-reveal/1"`, `KEEP_MINER`;
  - the journal's private `seal_salts` (`{exposure doc_id: salt hex}`);
  - recompute: `PLAN5_KEYS`, `CLUSTERED_LOGS = ("ll-round/3", "ll-round/4")`.

- [ ] **Step 1: Write the failing tests**

`tests/anchors/test_rounds.py` (complete file):

```python
"""Photo anchors in validator rounds (Plan 5 Tasks 4-6), on the e2e fleet of
tests/test_mechanism_e2e.py: real miner servers, FakeChain, a fake pool."""

import dataclasses
import json

import pytest

from ledgerline.anchors.fakepool import make_fake_pool
from ledgerline.anchors.pool import truth_commit
from ledgerline.anchors.seal import SEALED_DIR, seal_digest
from ledgerline.anchors.source import AnchorPool, load_pool
from ledgerline.gen.round import K_DEFAULT
from ledgerline.score.window import obs_from_record
from ledgerline.validator.logs import publish_due
from ledgerline.validator.loop import DataError, Validator
from ledgerline.validator.randomness import DELTA
from tests.test_mechanism_e2e import TRUTH, KeyedSigner, fleet, make_docs, verify

MASTER = bytes(range(96, 128))  # a throwaway test seed


@dataclasses.dataclass(frozen=True)
class Peeking(AnchorPool):
    """Lets the test miners (Oracle, Sloppy) read a photo's ground truth, as a perfect model of
    the photo would."""

    def round_docs(self, seed, picked):
        docs = super().round_docs(seed, picked)
        for d in docs:
            TRUTH[d.image] = d.truth
        return docs


def anchored(tmp_path, n=4, shots=3, formula="v3-syn-hard"):
    pool_dir = make_fake_pool(tmp_path / "pool", MASTER, n=n, shots=shots)
    v, chain, cfg = fleet(tmp_path, formula)
    cfg = dataclasses.replace(cfg, anchor_pool=pool_dir)
    v = restart(cfg, chain, v.transport)
    return v, chain, cfg


def restart(cfg, chain, transport):
    v = Validator(cfg, chain, KeyedSigner("vali"), lambda seed, k=K_DEFAULT: make_docs(seed)[:k],
                  lambda img, sid: {}, verify=verify, transport=transport)
    if v.anchors is not None:
        v.anchors = Peeking(v.anchors.manifest, v.anchors.public, v.anchors.images)
    return v


def test_an_active_pool_shows_two_sealed_photos_per_round(tmp_path):
    v, _chain, cfg = anchored(tmp_path)
    rec = v.run_round()
    pool = load_pool(cfg.anchor_pool)
    assert rec["anchor_pool_change"] == {"from": None, "to": pool.pool_id, "root": pool.root}
    photo = [d for d in rec["docs"] if d["stratum"] == "photo"]
    assert len(rec["docs"]) == K_DEFAULT and len(photo) == 2
    assert rec["anchors"] == {"pool_id": pool.pool_id, "root": pool.root,
                              "images": [d["image_id"] for d in photo]}
    for d in photo:  # the document's plan stays private until it is revealed
        assert set(d) == {"doc_id", "stratum", "schema_id", "image_id", "image_sha256",
                          "truth_sha256"}
        assert d["truth_sha256"] == pool.public.image(d["image_id"]).truth_commit
    sealed = json.loads((cfg.data_dir / SEALED_DIR / "1.json").read_bytes())
    assert sealed["docs"] == {d["doc_id"]: d["image_id"] for d in photo}
    salt = {d["doc_id"]: pool.doc(pool.public.image(d["image_id"])).salt for d in photo}
    for m in rec["miners"]:
        for r in m["results"]:
            if r["doc_id"] in salt:
                assert set(r) == {"doc_id", "request_id", "latency_s", "sealed"}
                full = sealed["miners"][m["hotkey"]][r["doc_id"]]
                assert r["sealed"] == seal_digest(salt[r["doc_id"]], full)
                assert full["score"] == 1.0 or m["hotkey"] != "vlm"  # the Oracle reads it
            else:
                assert "body_b64" in r and "score" in r
    for b in rec["baseline"]:
        if b["doc_id"] in salt:
            assert b == {"doc_id": b["doc_id"],
                         "sealed": seal_digest(salt[b["doc_id"]],
                                               sealed["baseline"][b["doc_id"]])}
    assert set(rec["photo_means"]["miners"]) == {"vlm", "copy", "perturb", "vlm-b"}
    assert rec["photo_means"]["miners"]["vlm"] == 1.0 and rec["photo_means"]["baseline"] < 0.1
    st = rec["post_state"]
    assert st["anchors"]["exposures"] == {i: 1 for i in rec["anchors"]["images"]}
    assert st["miners"]["vlm"]["ema"]["photo"] == 1.0
    assert len(obs_from_record(rec)) == K_DEFAULT - 2  # the mechanism sees syn documents only
    # the payout formula (v3-syn-hard) reads syn only: the photo stratum changes no weight
    assert rec["skills"]["vlm"] == rec["skills"]["copy"]


def test_unsetting_the_pool_pauses_it_and_setting_it_again_resumes(tmp_path):
    v, chain, cfg = anchored(tmp_path)
    v.run_round()
    chain.advance(DELTA)
    paused = restart(dataclasses.replace(cfg, anchor_pool=None), chain, v.transport)
    rec = paused.run_round()
    pool_id = rec["post_state"]["anchors"]["pool_id"]
    assert rec["anchor_pool_change"] == {"from": pool_id, "to": None}
    assert rec["anchors"]["images"] == [] and rec["photo_means"] is None
    assert all(d["stratum"] == "syn" for d in rec["docs"]) and len(rec["docs"]) == K_DEFAULT
    assert rec["post_state"]["anchors"]["active"] is False
    chain.advance(DELTA)
    rec = restart(cfg, chain, v.transport).run_round()
    assert rec["anchor_pool_change"]["to"] == pool_id and len(rec["anchors"]["images"]) == 2


def test_another_pool_cannot_replace_the_committed_one(tmp_path):
    v, chain, cfg = anchored(tmp_path)
    v.run_round()
    other = make_fake_pool(tmp_path / "other", bytes(32), n=2)
    with pytest.raises(DataError, match="cannot replace it"):
        restart(dataclasses.replace(cfg, anchor_pool=other), chain, v.transport)


def test_retired_documents_are_revealed_once_their_rounds_are_published(tmp_path, monkeypatch):
    monkeypatch.setattr("ledgerline.anchors.schedule.MAX_EXPOSURES", 1)
    v, chain, cfg = anchored(tmp_path, n=2, shots=1)  # round 1 shows both images: both retire
    rec = v.run_round()
    assert rec["post_state"]["anchors"]["max_exposures"] == 1
    pool = load_pool(cfg.anchor_pool)
    pub = cfg.public_dir / "anchors" / pool.pool_id
    assert json.loads((pub / "pool.json").read_bytes()) == pool.public.to_dict()
    v._publish_anchors()
    assert not (pub / "reveal").exists()  # round 1 is not published yet
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    v._publish_anchors()
    revealed = sorted(p.stem for p in (pub / "reveal").iterdir())
    assert revealed == sorted(d.doc_id for d in pool.manifest.docs)
    for doc_id in revealed:
        r = json.loads((pub / "reveal" / f"{doc_id}.json").read_bytes())
        d = pool.manifest.doc(doc_id)
        assert (r["salt"], r["truth"]) == (d.salt.hex(), d.truth)
        assert truth_commit(bytes.fromhex(r["salt"]), r["truth"]) == d.truth_commit
        [e] = r["exposures"]
        assert e["round"] == 1 and set(e["miners"]) == {"vlm", "copy", "perturb", "vlm-b"}
        assert e["baseline"]["doc_id"] == e["doc_id"]
    chain.advance(DELTA)
    assert all(d["stratum"] == "syn" for d in v.run_round()["docs"])  # the pool is used up
```

`tests/test_mechanism_e2e.py` (diff):

```diff
--- a/tests/test_mechanism_e2e.py
+++ b/tests/test_mechanism_e2e.py
@@ -768,14 +768,33 @@
 
 @pytest.mark.parametrize("key", ["registered", "window_rounds", "clusters", "payout",
                                  "mechanism", "mechanism_error", "coldkey_exempt",
-                                 "formula_change"])
-def test_an_ll_round_3_log_without_a_plan_3_input_is_an_input_error(tmp_path, key):
-    """Final review I1: the ll-round/3 expectations are keyed on `version`, so a missing input
-    is exit 2, never a check that silently vanishes (D13)."""
+                                 "formula_change", "anchor_pool_change", "anchors",
+                                 "photo_means"])
+def test_an_ll_round_4_log_without_a_plan_3_or_5_input_is_an_input_error(tmp_path, key):
+    """Final review I1: the ll-round/3 and /4 expectations are keyed on `version`, so a missing
+    input is exit 2, never a check that silently vanishes (D13)."""
     pub = published(tmp_path)
     rewrite(pub, 3, lambda lg: lg.pop(key))
-    with pytest.raises(InputError, match=f"ll-round/3 log without {key}"):
+    with pytest.raises(InputError, match=f"ll-round/4 log without {key}"):
         recompute_round(PublishedLogs(pub), 3, verify=verify)
+
+
+def test_an_ll_round_3_log_needs_no_plan_5_input(tmp_path):
+    def as_plan_3(lg):
+        for k in ("anchor_pool_change", "anchors", "photo_means"):
+            del lg[k]
+        lg["version"] = "ll-round/3"
+
+    pub = published(tmp_path)
+    for i in (1, 2, 3):  # the prev_log_hash chain is rebuilt with each rewrite
+        rewrite(pub, i, as_plan_3)
+    rewrite(pub, 2, lambda lg: lg.update(prev_log_hash=index_hash(pub, 1)))
+    rewrite(pub, 3, lambda lg: lg.update(prev_log_hash=index_hash(pub, 2)))
+    assert recompute_round(PublishedLogs(pub), 3, verify=verify).ok
+
+
+def index_hash(pub, i):
+    return json.loads((pub / "rounds" / "index.json").read_bytes())[str(i)]["sha256"]
 
 
 def test_an_ll_round_3_log_with_a_null_mechanism_for_a_clustered_formula(tmp_path):
@@ -784,7 +803,7 @@
     with pytest.raises(InputError, match="malformed log: mechanism"):
         recompute_round(PublishedLogs(pub), 3, verify=verify)
     rewrite(pub, 3, lambda lg: [m.pop("axon") for m in lg["miners"]])
-    with pytest.raises(InputError, match="ll-round/3 log without miners' axon"):
+    with pytest.raises(InputError, match="ll-round/4 log without miners' axon"):
         recompute_round(PublishedLogs(pub), 3, verify=verify)
 
 
```

`tests/validator/test_loop.py` (diff):

```diff
--- a/tests/validator/test_loop.py
+++ b/tests/validator/test_loop.py
@@ -581,7 +581,7 @@
     v.cfg = dataclasses.replace(v.cfg, exclude_hotkeys=frozenset({"zz-excluded"}))
     snap_block = chain.block()
     rec = v.run_round()
-    assert rec["version"] == "ll-round/3"
+    assert rec["version"] == "ll-round/4"
     assert rec["hyper"] == dataclasses.asdict(chain.hyper)
     assert rec["validator"] == {"hotkey": "vali", "uid": 1}
     assert rec["exclude_hotkeys"] == ["zz-excluded"]
```

`pyproject.toml` (diff):

```diff
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -52,6 +52,7 @@
 
 [tool.pytest.ini_options]
 testpaths = ["tests"]
+pythonpath = ["."]  # tests/anchors reuse the e2e fleet in tests/test_mechanism_e2e.py
 addopts = "--import-mode=importlib -q"
 timeout = 300
 markers = [
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/anchors/test_rounds.py`
Expected: `ModuleNotFoundError: No module named 'ledgerline.anchors.seal'`.

- [ ] **Step 3: The anchor state in the score state, and scores per stratum**

`ledgerline/score/aggregate.py` (diff):

```diff
--- a/ledgerline/score/aggregate.py
+++ b/ledgerline/score/aggregate.py
@@ -48,6 +48,10 @@
     # Representative hotkey of the cluster holding the winner pool (spec §6.6); None until a
     # clustered formula picks one. Omitted from to_dict when None, so v1-syn hashes are unchanged.
     incumbent: str | None = None
+    # Plan 5: the photo-anchor pool's root and exposure counts (anchors.schedule.AnchorState
+    # as a dict), so state_hash, and with it commitment field 3, commits them. None until a
+    # pool is first activated; omitted from to_dict when None, so earlier hashes are unchanged.
+    anchors: dict[str, Any] | None = None
 
 
 def _num(x: Any) -> bool:
@@ -89,6 +93,19 @@
             track.latencies.append([float(x) for x in miner_latency[hk]])
             del track.latencies[:-LAT_WINDOW]
     return state
+
+
+def by_stratum(values: list[tuple[str, float]]) -> dict[str, list[float]]:
+    """[(stratum, value)] in document order -> {stratum: [values]}: update_round's input."""
+    out: dict[str, list[float]] = {}
+    for stratum, v in values:
+        out.setdefault(stratum, []).append(v)
+    return out
+
+
+def stratum_mean(xs: list[float]) -> float:
+    """The mean update_round feeds a stratum's EMA (logged as `photo_means`)."""
+    return _mean(xs)
 
 
 def stratum_skill(a: float, ref: float) -> float:
@@ -171,6 +188,8 @@
                          "miners": {hk: _track_dict(t) for hk, t in sorted(state.miners.items())}}
     if state.incumbent is not None:
         d["incumbent"] = state.incumbent
+    if state.anchors is not None:
+        d["anchors"] = state.anchors
     return d
 
 
@@ -188,9 +207,14 @@
     incumbent = d.get("incumbent")  # absent in v1-syn state files: None
     if incumbent is not None and (not isinstance(incumbent, str) or not incumbent):
         raise ValueError("state: incumbent must be a non-empty string when present")
+    anchors = d.get("anchors")  # absent before Plan 5 and until a pool is activated
+    if anchors is not None:
+        from ..anchors.schedule import anchor_state_from_dict
+
+        anchors = anchor_state_from_dict(anchors).to_dict()
     return ScoreState(formula=formula, baseline=_track_from(baseline, "baseline"),
                       miners={hk: _track_from(t, f"miner {hk}") for hk, t in miners.items()},
-                      incumbent=incumbent)
+                      incumbent=incumbent, anchors=anchors)
 
 
 def state_hash(state: ScoreState) -> str:
```

- [ ] **Step 4: The mechanism reads synthetic documents only**

`ledgerline/score/window.py` (diff):

```diff
--- a/ledgerline/score/window.py
+++ b/ledgerline/score/window.py
@@ -54,11 +54,14 @@
 
 
 def obs_from_record(record: Mapping[str, Any]) -> list[DocObs]:
-    """One DocObs per logged document, in log order. Raises ValueError on a malformed record."""
+    """One DocObs per logged synthetic document, in log order. Photo anchors are left out: their
+    results are sealed in the published log (anchors/seal.py), and the mechanism must be
+    replayable from published logs. Raises ValueError on a malformed record."""
     try:
         i = int(record["round"])
-        docs = [(d["doc_id"], d["schema_id"]) for d in record["docs"]]
-        known = {did for did, _ in docs}
+        known = {d["doc_id"] for d in record["docs"]}
+        docs = [(d["doc_id"], d["schema_id"]) for d in record["docs"]
+                if d.get("stratum", "syn") == "syn"]
         for m in record["miners"]:
             for r in m["results"]:
                 if r["doc_id"] not in known:
```

- [ ] **Step 5: Sealing and reveals**

`ledgerline/anchors/seal.py` (complete file):

```python
"""Photo-anchor results stay sealed until their document retires (Plan 5 P5).

A published round log must not show, for a photo document, anything that depends on its
ground truth or on what a miner answered: a later exposure of the same document would leak.
So the log keeps, per result, only doc_id, request_id, latency_s and a salted digest of the
full entry; the full entries go to a private sidecar, data/sealed/<round>.json. Each round
also logs the per-miner mean photo score (`photo_means`), which the published post_state's
EMAs already determine, so the state transition stays checkable while the documents are live.

Once every image of a document has retired and every round that showed it is published, the
validator publishes public/anchors/<pool id>/reveal/<doc id>.json: the salt, the ground truth
and generator plan, and every sealed entry of every exposure. Recompute then checks the salted
truth_commit and each digest, and re-scores the photo documents like any other.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..canon import canonical_json, sha256_hex
from ..validator.state import atomic_write
from .pool import Manifest
from .schedule import AnchorState, retired_docs
from .source import AnchorPool

SEALED_DIR = "sealed"  # under the validator's data dir: private
PUBLIC_DIR = "anchors"  # under the public dir: pool.json, reveal/<doc_id>.json
REVEAL_VERSION = "ll-anchor-reveal/1"
KEEP_MINER = ("doc_id", "request_id", "latency_s")


def seal_digest(salt: bytes, entry: dict[str, Any]) -> str:
    """Salted with the document's secret salt, so a digest cannot be confirmed by guessing the
    entry (the baseline's output, for one, is reproducible by anyone holding the image)."""
    return sha256_hex(b"ledgerline-anchor-seal/1" + salt + canonical_json(entry))


def seal_record(record: dict[str, Any], salts: dict[str, bytes]
                ) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """(the publishable record, the sealed sidecar or None). `salts` maps each photo document
    of the round (its exposure doc_id) to its document's salt."""
    if not salts:
        return record, None
    pub = json.loads(canonical_json(record))
    sealed: dict[str, Any] = {
        "round": record["round"],
        "docs": {d["doc_id"]: d["image_id"] for d in record["docs"] if d["doc_id"] in salts},
        "miners": {}, "baseline": {}}
    for m in pub["miners"]:
        for k, r in enumerate(m["results"]):
            if r["doc_id"] in salts:
                sealed["miners"].setdefault(m["hotkey"], {})[r["doc_id"]] = r
                m["results"][k] = {**{x: r[x] for x in KEEP_MINER},
                                   "sealed": seal_digest(salts[r["doc_id"]], r)}
    for k, b in enumerate(pub["baseline"]):
        if b["doc_id"] in salts:
            sealed["baseline"][b["doc_id"]] = b
            pub["baseline"][k] = {"doc_id": b["doc_id"],
                                  "sealed": seal_digest(salts[b["doc_id"]], b)}
    return pub, sealed


def write_sealed(data_dir: Path, sealed: dict[str, Any]) -> None:
    atomic_write(Path(data_dir) / SEALED_DIR / f"{sealed['round']}.json",
                 canonical_json(sealed), 0o600)


def _reveal_dir(public_dir: Path, pool_id: str) -> Path:
    return Path(public_dir) / PUBLIC_DIR / pool_id / "reveal"


def publish_pool(public_dir: Path, pool: AnchorPool) -> None:
    """public/anchors/<pool id>/pool.json: the leaves whose root the state commits."""
    p = Path(public_dir) / PUBLIC_DIR / pool.pool_id / "pool.json"
    data = canonical_json(pool.public.to_dict())
    if not p.exists() or p.read_bytes() != data:
        atomic_write(p, data)


def reveal_doc(manifest: Manifest, doc_id: str, exposures: list[dict[str, Any]]
               ) -> dict[str, Any]:
    d = manifest.doc(doc_id)
    return {"version": REVEAL_VERSION, "pool_id": manifest.pool_id, "doc_id": doc_id,
            "salt": d.salt.hex(), "truth": d.truth,
            "plan": {"seed": d.plan.seed.hex(), "schema_id": d.plan.schema_id,
                     "tier": d.plan.tier, "variant": d.plan.variant,
                     "defective": d.plan.defective},
            "exposures": sorted(exposures, key=lambda e: (e["round"], e["doc_id"]))}


def publish_reveals(data_dir: Path, public_dir: Path, pool: AnchorPool, st: AnchorState,
                    published: set[int]) -> list[str]:
    """Reveal every retired document whose exposures are all in published rounds and that is
    not revealed yet. Returns the doc_ids revealed now."""
    out_dir = _reveal_dir(public_dir, pool.pool_id)
    todo = [d for d in retired_docs(pool.public, st) if not (out_dir / f"{d}.json").exists()]
    if not todo:
        return []
    exposures: dict[str, list[dict[str, Any]]] = {d: [] for d in todo}
    for p in sorted((Path(data_dir) / SEALED_DIR).glob("*.json")):
        sealed = json.loads(p.read_bytes())
        for exp_id, image_id in sealed["docs"].items():
            doc = pool.public.image(image_id).doc_id
            if doc in exposures:
                exposures[doc].append({
                    "round": sealed["round"], "doc_id": exp_id, "image_id": image_id,
                    "miners": {hk: r[exp_id] for hk, r in sorted(sealed["miners"].items())
                               if exp_id in r},
                    "baseline": sealed["baseline"].get(exp_id)})
    done = []
    for doc, exps in exposures.items():
        if all(e["round"] in published for e in exps):
            atomic_write(out_dir / f"{doc}.json",
                         canonical_json(reveal_doc(pool.manifest, doc, exps)))
            done.append(doc)
    return done
```

- [ ] **Step 6: The validator**

`run_round` computes `pre_state_hash` first, then applies the pool switch and picks the anchors, all before rendering. `_finish` seals the record before writing the log, and writes the sidecar first: a published digest always has its entry. `_publish` writes `pool.json` and the reveals after publishing due rounds.

`ledgerline/validator/loop.py` (diff):

```diff
--- a/ledgerline/validator/loop.py
+++ b/ledgerline/validator/loop.py
@@ -23,13 +23,31 @@
 
 import httpx
 
+from ..anchors.schedule import (
+    anchor_state_from_dict,
+    apply_pool_change,
+    expose,
+    pick,
+    pool_change,
+)
+from ..anchors.seal import publish_pool, publish_reveals, seal_record, write_sealed
+from ..anchors.source import STRATUM as PHOTO
+from ..anchors.source import AnchorPool, load_pool
 from ..canon import canonical_json
 from ..config import ROUND_DELTA_ENV
-from ..gen.round import RenderedDoc
+from ..gen.round import K_DEFAULT, RenderedDoc
 from ..protocol.auth import RequestSigner
 from ..protocol.models import build_request, to_body
 from ..protocol.signing import verify_response
-from ..score.aggregate import forget, skills, state_hash, to_dict, update_round
+from ..score.aggregate import (
+    by_stratum,
+    forget,
+    skills,
+    state_hash,
+    stratum_mean,
+    to_dict,
+    update_round,
+)
 from ..score.mechanism import MECHANISMS, mechanism
 from ..score.payout import run_mechanism
 from ..score.weights import U16_MAX, chain_u16
@@ -76,7 +94,6 @@
 )
 
 log = logging.getLogger("ledgerline.validator")
-STRATUM = "syn"
 ANCHOR_COMMIT = "anchor_commit.json"
 JOURNAL_VERSION = 1
 _PENDING_RE = re.compile(r"pending-([1-9][0-9]*)\.json")
@@ -102,6 +119,9 @@
     # shared-coldkey hard link is waived. Both are logged in every round.
     formula: str | None = None
     coldkey_exempt: frozenset[str] = frozenset()
+    # Plan 5: the private photo-anchor pool directory (LEDGERLINE_ANCHOR_POOL). Set: the pool
+    # is active and every round shows up to 2 of its photos; unset: it pauses (logged).
+    anchor_pool: Path | None = None
 
     @property
     def state_path(self) -> Path:
@@ -366,6 +386,11 @@
                 self._check_stored_formula()
             self._anchor_ref = anchor_ref(self.anchor)
             self._bind_anchor()
+            self.anchors: AnchorPool | None = (None if cfg.anchor_pool is None
+                                               else load_pool(cfg.anchor_pool))
+            st = self.state.score.anchors
+            pool_change(None if st is None else anchor_state_from_dict(st),
+                        None if self.anchors is None else self.anchors.public)  # another pool?
             # The cluster window (spec §6.5) is rebuilt from this data dir's own round logs; an
             # unreadable log is left out and named in the error log, never fatal. An unusable
             # index.json is a DataError like any other (final review M3).
@@ -462,11 +487,26 @@
         missed = list(range(work.last_round + 1, i))
         s_i = chain_value(self._x, i, self.anchor.n)
         seed = derive_seed(s_i, randomness)
-        docs = self.make_docs(seed)
+        pre_hash = state_hash(work.score)  # before any change: the previous post_state
+        # Plan 5: the pool switch, then this round's anchors (anchors.schedule, rule
+        # anchor-select/1), both replayed by recompute from the published pool.json.
+        st = None if work.score.anchors is None else anchor_state_from_dict(work.score.anchors)
+        anchor_change = pool_change(st, None if self.anchors is None else self.anchors.public)
+        if anchor_change is not None:
+            log.warning("round %d: anchor pool %s", i, anchor_change)
+        st = apply_pool_change(st, anchor_change)
+        picked = pick(seed, self.anchors.public, st) if self.anchors and st else []
+        if st is not None:
+            expose(st, picked)
+            work.score.anchors = st.to_dict()
+        if picked:
+            docs = (self.make_docs(seed, K_DEFAULT - len(picked))
+                    + self.anchors.round_docs(seed, picked))
+        else:
+            docs = self.make_docs(seed)
         judgements, evidence = self._query_and_judge(seed, docs, snap)
         base_runs = [self._baseline(d) for d in docs]
         base = [j for j, _ in base_runs]
-        pre_hash = state_hash(work.score)  # before a formula switch: the previous post_state
         formula_change = None
         if self.cfg.formula is not None and self.cfg.formula != work.score.formula:
             formula_change = {"from": work.score.formula, "to": self.cfg.formula}
@@ -475,12 +515,18 @@
             if not mechanism(self.cfg.formula).clusters:
                 work.score.incumbent = None
 
+        strata = {d.doc_id: d.stratum for d in docs}
+        miner_scores = {hk: by_stratum([(strata[j.doc_id], j.score) for j in js])
+                        for hk, js in judgements.items()}
+        base_scores = by_stratum([(strata[b.doc_id], b.score) for b in base])
+        photo_means = None if not picked else {
+            "baseline": stratum_mean(base_scores[PHOTO]),
+            "miners": {hk: stratum_mean(s[PHOTO]) for hk, s in sorted(miner_scores.items())}}
         agg_error = ""
         try:
-            update_round(work.score,
-                         {hk: {STRATUM: [j.score for j in js]} for hk, js in judgements.items()},
+            update_round(work.score, miner_scores,
                          {hk: [j.latency_s for j in js] for hk, js in judgements.items()},
-                         {STRATUM: [b.score for b in base]})
+                         base_scores)
         except (ValueError, TypeError) as e:
             agg_error = _err(e)
             log.error("aggregate failed: %s", agg_error)
@@ -500,6 +546,10 @@
         docs_rec = [{"doc_id": d.doc_id, "stratum": d.stratum, "schema_id": d.plan.schema_id,
                      "tier": d.plan.tier, "variant": d.plan.variant,
                      "defective": d.plan.defective, "image_sha256": d.image_sha256,
+                     "truth_sha256": d.truth_sha256} if d.stratum != PHOTO else
+                    # a photo anchor: its plan stays private until the document is revealed
+                    {"doc_id": d.doc_id, "stratum": PHOTO, "schema_id": d.plan.schema_id,
+                     "image_id": d.image_id, "image_sha256": d.image_sha256,
                      "truth_sha256": d.truth_sha256} for d in docs]
         window_rounds, prior = self.history.window(i)
         mech_out, mech_error = None, ""
@@ -557,11 +607,21 @@
             "aggregate_error": agg_error, "mechanism_error": mech_error, "skills": sk,
             **(mech_out.log_fields() if mech_out is not None
                else {"clusters": None, "payout": None}),
+            # ll-round/4 (Plan 5): the pool switch, this round's anchors, and the mean photo
+            # score per miner and for the baseline (sealed results: anchors/seal.py).
+            "anchor_pool_change": anchor_change,
+            "anchors": None if st is None else {"pool_id": st.pool_id, "root": st.root,
+                                               "images": [im.image_id for im in picked]},
+            "photo_means": photo_means,
             "pre_state_hash": pre_hash, "post_state": to_dict(work.score), "state_hash": sh,
         }
         journal = {"journal": JOURNAL_VERSION, "round": i, "base_last_round": self.state.last_round,
                    "tempo": hyper.tempo, "weights_version": hyper.weights_version,
-                   "record": record, "state": state_to_dict(work), "weights_plan": plan}
+                   "record": record, "state": state_to_dict(work), "weights_plan": plan,
+                   # private: each photo document's salt, which seals its results in the log
+                   "seal_salts": {d.doc_id: self.anchors.doc(
+                       self.anchors.public.image(d.image_id)).salt.hex()
+                                  for d in docs if d.stratum == PHOTO}}
         # Round-trip through JSON so a fresh run and a resumed run finish from identical data.
         journal = json.loads(canonical_json(journal))
         self._write_journal(journal)
@@ -615,6 +675,10 @@
             self._write_journal(journal)
         publish_error = journal["publish_error"]
         record.update(commit=commit, weights=weights, publish_error=publish_error)
+        record, sealed = seal_record(record, {k: bytes.fromhex(v) for k, v in
+                                              journal.get("seal_salts", {}).items()})
+        if sealed is not None:  # before the log: a published digest always has its entry
+            write_sealed(self.cfg.data_dir, sealed)
         h = write_log(self.cfg.rounds_dir, record)
         work.last_log_hash = h
         work.last_round = i
@@ -708,6 +772,7 @@
             if published:
                 write_leaderboard(self.cfg.public_dir)
                 log.info("published rounds %s", published)
+            self._publish_anchors()
         except PublishConflict as e:
             raise DataDirMismatch(f"{e}. Move {self.cfg.public_dir / 'rounds'} aside and start "
                                   "the validator again (deploy/README.md section 10).") from None
@@ -715,6 +780,21 @@
             log.error("publish failed: %s", _err(e))
             return _err(e)
         return ""
+
+    def _publish_anchors(self) -> None:
+        """pool.json once a pool is configured; then the reveal of every retired document
+        whose rounds are all published (anchors/seal.py)."""
+        if self.anchors is None:
+            return
+        publish_pool(self.cfg.public_dir, self.anchors)
+        st = self.state.score.anchors
+        if st is None or st["pool_id"] != self.anchors.pool_id:
+            return
+        published = {int(k) for k in load_index(self.cfg.public_dir / "rounds")}
+        revealed = publish_reveals(self.cfg.data_dir, self.cfg.public_dir, self.anchors,
+                                   anchor_state_from_dict(st), published)
+        if revealed:
+            log.info("revealed photo-anchor documents %s", revealed)
 
     def _plan_weights(self, work: ValidatorState, snap: Snapshot, hyper: Hyper, block: int,
                       error: str, weights: dict[str, float] | None) -> dict[str, Any]:
```

`ledgerline/validator/logs.py` (diff):

```diff
--- a/ledgerline/validator/logs.py
+++ b/ledgerline/validator/logs.py
@@ -2,6 +2,15 @@
 
 The index.json files assume a single writer: `ledgerline validator init|run` hold an exclusive
 lock on the data dir for their lifetime (validator.lock), so a second process exits instead.
+
+Log format `ll-round/4` adds, for photo anchors (Plan 5; anchors/seal.py):
+- anchor_pool_change ({"from", "to", "root"} or null), anchors ({"pool_id", "root", "images":
+  the image_ids shown this round} or null), photo_means ({"baseline", "miners": {hotkey: mean
+  photo score}} or null);
+- docs[] of stratum "photo": doc_id, stratum, schema_id, image_id, image_sha256, truth_sha256
+  (the salted truth_commit); their miners[].results[] and baseline[] entries are sealed: only
+  doc_id (+ request_id, latency_s for miners) and `sealed`, the salted digest of the full entry.
+`ll-round/3` logs remain readable.
 
 Log format `ll-round/3` adds, for clusters and the winner pool (Plan 3):
 - registered (sorted metagraph hotkeys at snapshot_block: which state entries were forgotten),
@@ -48,7 +57,7 @@
 from ..canon import canonical_json, sha256_hex
 from .state import atomic_write
 
-LOG_VERSION = "ll-round/3"
+LOG_VERSION = "ll-round/4"
 PUBLISH_TEMPOS = 2
 
 
```

`ledgerline/config.py` (diff):

```diff
--- a/ledgerline/config.py
+++ b/ledgerline/config.py
@@ -216,6 +216,7 @@
     poll_deadline_s: int = 900
     formula: str | None = None
     coldkey_exempt: frozenset[str] = frozenset()
+    anchor_pool: Path | None = None
 
 
 def _formula(env: Mapping[str, str]) -> str | None:
@@ -273,6 +274,9 @@
         formula=_formula(env),
         coldkey_exempt=frozenset(_ss58_list(env, "LEDGERLINE_COLDKEY_LINK_EXEMPT",
                                             required=False)),
+        # Plan 5: the private photo-anchor pool directory; unset or empty: no photo anchors.
+        anchor_pool=(Path(v).expanduser() if (v := env.get("LEDGERLINE_ANCHOR_POOL", "")
+                                              .strip()) else None),
     )
 
 
```

`ledgerline/cli.py` (diff):

```diff
--- a/ledgerline/cli.py
+++ b/ledgerline/cli.py
@@ -100,7 +100,7 @@
                           exclude_hotkeys=s.exclude_hotkeys, poll_s=s.poll_s,
                           max_failures=s.max_failures,
                           poll_deadline_s=float(s.poll_deadline_s), formula=s.formula,
-                          coldkey_exempt=s.coldkey_exempt)
+                          coldkey_exempt=s.coldkey_exempt, anchor_pool=s.anchor_pool)
     return wallet, chain, cfg
 
 
@@ -174,7 +174,7 @@
 
     from . import __version__
     from .gen.render import RenderThread, font_pack_hash
-    from .gen.round import render_round
+    from .gen.round import K_DEFAULT, render_round
     from .validator.loop import Validator
 
     def not_ready(*_a):
@@ -191,7 +191,7 @@
         baseline(warm.image, warm.plan.schema_id)  # first OCR call takes 10-20 s
         v.doc_meta = {"font_pack": font_pack_hash(), "ledgerline": __version__, "code_sha": sha,
                       "chromium": renderer.browser_version, "playwright": version("playwright")}
-        v.make_docs = lambda seed: render_round(seed, renderer)
+        v.make_docs = lambda seed, k=K_DEFAULT: render_round(seed, renderer, k)
         v.baseline = baseline
         yield v
 
```

- [ ] **Step 7: Recompute accepts `ll-round/4`**

`ledgerline/recompute.py` (diff):

```diff
--- a/ledgerline/recompute.py
+++ b/ledgerline/recompute.py
@@ -77,6 +77,9 @@
 # ll-round/2 fields. Keyed on `version`: in an ll-round/3 log a missing one is an InputError.
 PLAN3_KEYS = ("registered", "formula_change", "mechanism", "coldkey_exempt", "window_rounds",
               "mechanism_error", "clusters", "payout")
+# ll-round/4 (Plan 5) adds the photo-anchor fields, also in rounds without anchors.
+PLAN5_KEYS = ("anchor_pool_change", "anchors", "photo_means")
+CLUSTERED_LOGS = ("ll-round/3", "ll-round/4")  # logs written by a validator with Plan 3
 COMMITMENT_CHECKS = ("chain_validator", "chain_anchor", "chain_round", "chain_link",
                      "chain_log_hash")
 # What only the chain can say (`--chain`); without a chain read each is a printed skip.
@@ -234,16 +237,18 @@
     miners, docs = lg.get("miners"), lg.get("docs")
     wr = lg.get("window_rounds")
     change = lg.get("formula_change")
-    if lg.get("version") == "ll-round/3":  # final review I1: never a check that vanishes
+    if lg.get("version") in CLUSTERED_LOGS:  # final review I1: never a check that vanishes
         missing = [k for k in PLAN3_KEYS if k not in lg]
+        if lg["version"] == "ll-round/4":
+            missing += [k for k in PLAN5_KEYS if k not in lg]
         if isinstance(miners, list) and any(isinstance(m, dict) and "axon" not in m
                                             for m in miners):
             missing.append("miners' axon")
         if missing:
-            raise InputError(f"round {i}: an ll-round/3 log without {', '.join(missing)} "
+            raise InputError(f"round {i}: an {lg['version']} log without {', '.join(missing)} "
                              "(the validator writes them in every round)")
     bad = [k for k in ("coldkey_exempt", "registered") if k in lg and not _str_list(lg[k])]
-    if lg.get("version") == "ll-round/3" and mechanism(lg["formula"]).clusters \
+    if lg.get("version") in CLUSTERED_LOGS and mechanism(lg["formula"]).clusters \
             and not isinstance(lg["mechanism"], dict):
         bad.append("mechanism")
     if not _str_list(lg.get("exclude_hotkeys")):
@@ -308,7 +313,7 @@
                 bad.append(f"{name}: {what} {[d[:8] for d in ids]}")
     covered = f"{len(who)} miners x {len(docs)} documents"
     undecided = ""
-    if lg.get("version") != "ll-round/3":
+    if lg.get("version") not in CLUSTERED_LOGS:
         undecided = f"{lg.get('version')} logs do not list the registered hotkeys"
     else:
         me, excluded = lg["validator"]["hotkey"], frozenset(lg["exclude_hotkeys"])
```

- [ ] **Step 8: Run the tests**

Run: `uv run pytest tests/anchors/test_rounds.py tests/validator tests/test_recompute.py tests/test_mechanism_e2e.py tests/score`
Expected: all pass (the anchors file has `4 passed`).

- [ ] **Step 9: Full suite and lint**

Run: `uv run pytest && uv run ruff check .`
Expected: all pass; `All checks passed!`.

- [ ] **Step 10: Commit**

```bash
git add -A ledgerline tests pyproject.toml
git commit -m "feat(validator): photo anchors in rounds, ll-round/4, sealed results and reveals

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 5: `ledgerline recompute` with photo anchors: INCONCLUSIVE until the reveal

P5b. Spec §7: "a skip is never a pass"; "Retired-anchor rounds become fully recomputable after that."

**Files:**
- Modify: `ledgerline/recompute.py`, `ledgerline/cli.py` (exit 3), `ledgerline/validator/loop.py` (`pool.json` in the data dir too)
- Test: `tests/anchors/test_recompute_photo.py`

**Interfaces:**
- Consumes: Task 3's `pick`, `expose`, `apply_pool_change`, `anchor_state_from_dict`, `exposure_id`; Task 2's `parse_public_pool`, `PublicPool`; Task 1's `truth_commit`; Task 4's `seal_digest`, `KEEP_MINER`, `PUBLIC_DIR`, `REVEAL_VERSION`, `stratum_mean`.
- Produces:
  - `PublishedLogs.pool(pool_id) -> PublicPool`, `PublishedLogs.reveal(pool, doc_id) -> dict | None` (both raise `InputError` on a malformed file);
  - `Report.inconclusive` (a `photo_docs` skip), and the verdict line `INCONCLUSIVE: ...`;
  - checks `photo_docs`, `photo_means`, `anchor_pool_change`, `anchor_pool_root`, `anchors`;
  - `ledgerline recompute` exit 3 for an inconclusive round; `match_chain` exit 3 when the matched round is inconclusive.

- [ ] **Step 1: Write the failing tests**

`tests/anchors/test_recompute_photo.py` (complete file):

```python
"""`ledgerline recompute` on rounds with photo anchors (Plan 5 Task 5)."""

import json

from ledgerline.cli import main
from ledgerline.recompute import EXIT_INCONCLUSIVE, EXIT_OK, PublishedLogs, recompute_round
from ledgerline.validator.logs import publish_due
from ledgerline.validator.randomness import DELTA
from tests.anchors.test_rounds import anchored
from tests.test_mechanism_e2e import rewrite, verify


def checks(rep):
    return {c.name: c.ok for c in rep.checks}


def short_pool(tmp_path, monkeypatch):
    """Two documents, one photo each, retired after one exposure: round 1 shows both, and
    both can be revealed as soon as round 1 is published (here, before any reveal)."""
    monkeypatch.setattr("ledgerline.anchors.schedule.MAX_EXPOSURES", 1)
    v, chain, cfg = anchored(tmp_path, n=2, shots=1)
    v.run_round()
    chain.advance(DELTA)
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    return v, chain, cfg


def test_a_sealed_round_is_inconclusive_until_the_reveal_then_matches(tmp_path, monkeypatch):
    v, _chain, cfg = short_pool(tmp_path, monkeypatch)
    rep = recompute_round(PublishedLogs(cfg.public_dir), 1, verify=verify)
    c = checks(rep)
    assert rep.ok and rep.inconclusive and rep.lines()[-1].startswith("INCONCLUSIVE")
    assert c["photo_docs"] is None and c["anchors"] and c["anchor_pool_change"]
    assert c["anchor_pool_root"] and c["post_state"] and c["skills"] and c["u16"] is not False
    pub = ["recompute", "--public", str(cfg.public_dir), "--skip-signatures"]
    assert main([*pub, "--round", "1"]) == EXIT_INCONCLUSIVE
    v._publish_anchors()  # both documents retired and round 1 is published: reveal them
    logs = PublishedLogs(cfg.public_dir)
    rep = recompute_round(logs, 1, verify=verify)
    c = checks(rep)
    assert rep.ok and not rep.inconclusive and rep.lines()[-1] == "MATCH", "\n".join(rep.lines())
    assert c["photo_docs"] and c["photo_means"] and c["rescore"] and c["baseline"]
    assert main([*pub, "--round", "1"]) == EXIT_OK
    assert all(d["stratum"] == "syn" for d in v.run_round()["docs"])  # the pool is used up
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    rep2 = recompute_round(PublishedLogs(cfg.public_dir), 2, verify=verify)
    assert rep2.ok and checks(rep2)["anchors"] and "photo_docs" not in checks(rep2)


def test_a_forged_reveal_or_a_wrong_pick_is_a_mismatch(tmp_path, monkeypatch):
    v, _chain, cfg = short_pool(tmp_path, monkeypatch)
    v._publish_anchors()
    reveal_dir = next((cfg.public_dir / "anchors").iterdir()) / "reveal"
    p = min(reveal_dir.iterdir())
    r = json.loads(p.read_bytes())
    key = next(k for k, val in r["truth"].items() if isinstance(val, str))
    r["truth"][key] += "x"
    p.write_text(json.dumps(r))
    c = checks(recompute_round(PublishedLogs(cfg.public_dir), 1, verify=verify))
    assert c["ground_truth"] is False
    r["truth"][key] = r["truth"][key][:-1]
    e = r["exposures"][0]
    next(iter(e["miners"].values()))["score"] = 0.5  # a sealed entry that was not logged
    p.write_text(json.dumps(r))
    c = checks(recompute_round(PublishedLogs(cfg.public_dir), 1, verify=verify))
    assert c["ground_truth"] and c["rescore"] is False
    p.unlink()
    rewrite(cfg.public_dir, 1, lambda lg: lg["anchors"]["images"].reverse())
    c = checks(recompute_round(PublishedLogs(cfg.public_dir), 1, verify=verify))
    assert c["anchors"] is False


def test_a_live_pool_recomputes_everything_but_the_sealed_scores(tmp_path):
    v, chain, cfg = anchored(tmp_path)
    for _ in range(3):
        v.run_round()
        chain.advance(DELTA)
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    logs = PublishedLogs(cfg.public_dir)
    for i in (1, 2, 3):
        rep = recompute_round(logs, i, verify=verify)
        assert rep.ok and rep.inconclusive, "\n".join(rep.lines())
        assert [n for n, ok in checks(rep).items() if ok is None] == [
            "chain_validator", "chain_anchor", "chain_round", "chain_link", "chain_log_hash",
            "chain_drand", "photo_docs", "images", "completeness"]
    # The private data dir holds pool.json too, so its newest rounds can be checked before
    # they are published (deploy/README.md section 14).
    rep = recompute_round(PublishedLogs(cfg.data_dir), 3, verify=verify)
    assert rep.ok and rep.inconclusive
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/anchors/test_recompute_photo.py`
Expected: all 3 fail. Task 4's recompute reads `ll-round/4` but neither replays the anchors nor knows sealed entries, and `Report` has no `inconclusive` yet.

- [ ] **Step 3: Recompute**

`ledgerline/recompute.py` (diff):

```diff
--- a/ledgerline/recompute.py
+++ b/ledgerline/recompute.py
@@ -14,6 +14,14 @@
 5. the weight mechanism over the logged window_rounds (clusters, challenger, payout);
 6. the u16 vector the validator submitted, through the SDK quantization mirror.
 
+Photo anchors (ll-round/4, Plan 5): the anchors are re-picked from the seed and the pre-state
+under rule anchor-select/1 against the published pool.json. A photo document's results are
+sealed in the log until it retires; then its reveal (public/anchors/<pool>/reveal/<doc>.json)
+gives the salt, the ground truth (checked against the leaf's truth_commit and regenerated) and
+every sealed entry (checked against its digest), and the round re-scores in full. Before the
+reveal, the photo stratum's means are taken from the log and the verdict is INCONCLUSIVE
+(exit 3), never MATCH: a skip is never a pass (§7).
+
 Each step is a named check; any mismatch exits 1. `--chain` adds what only the chain can say.
 Step 1 is checked against the validator's on-chain commitment, not only against the log's own
 anchor: a forged directory can be self-consistent, but its chain values cannot hash to the
@@ -43,6 +51,19 @@
 from pathlib import Path
 from typing import Any
 
+from .anchors.commit import PublicPool, parse_public_pool
+from .anchors.pool import truth_commit
+from .anchors.schedule import (
+    anchor_state_from_dict,
+    apply_pool_change,
+    expose,
+    exposure_id,
+    pick,
+)
+from .anchors.seal import KEEP_MINER, PUBLIC_DIR, REVEAL_VERSION, seal_digest
+from .anchors.source import STRATUM as PHOTO
+from .gen.doc import DocPlan
+from .gen.families import BUILDERS
 from .gen.round import RenderedDoc, build_truth, doc_id, plan_round, truth_sha256
 from .score.aggregate import (
     ScoreState,
@@ -50,6 +71,7 @@
     from_dict,
     skills,
     state_hash,
+    stratum_mean,
     to_dict,
     update_round,
 )
@@ -119,6 +141,11 @@
     def ok(self) -> bool:
         return all(c.ok is not False for c in self.checks)
 
+    @property
+    def inconclusive(self) -> bool:
+        """Plan 5: a photo document is still sealed, so its scores were taken from the log."""
+        return any(c.name == "photo_docs" and c.ok is None for c in self.checks)
+
     def add(self, name: str, ok: bool | None, detail: str = "") -> None:
         self.checks.append(Check(name, ok, detail))
 
@@ -134,7 +161,10 @@
         if self.u16 is not None:
             out.append(f"  u16 {json.dumps(self.u16, sort_keys=True)}")
         out += [f"  {n}" for n in self.notes]
-        if self.what_if is None:
+        if self.what_if is None and self.ok and self.inconclusive:
+            out.append("INCONCLUSIVE: everything checked matches, but the photo documents are "
+                       "sealed until they retire (photo_docs); recompute again after the reveal")
+        elif self.what_if is None:
             out.append("MATCH" if self.ok else "MISMATCH")
         elif self.ok:
             out.append(f"WHAT-IF {self.what_if}: computed from the logged inputs, not compared")
@@ -171,6 +201,8 @@
             raise InputError(f"{p} has a key that is not a round index")
         self.index = index
         self._cache: dict[int, dict[str, Any]] = {}
+        self.anchors_dir = Path(public_dir) / PUBLIC_DIR
+        self._pools: dict[str, PublicPool] = {}
 
     def rounds(self) -> list[int]:
         return sorted(int(i) for i in self.index)
@@ -190,6 +222,43 @@
                 raise InputError(f"round {i}: the published file holds round {lg.get('round')!r}")
             self._cache[i] = lg
         return self._cache[i]
+
+    def pool(self, pool_id: Any) -> PublicPool:
+        """The published pool.json of an anchor pool (its root recomputed from its leaves)."""
+        if not isinstance(pool_id, str) or "/" in pool_id or "\\" in pool_id:
+            raise InputError(f"malformed anchor pool id {pool_id!r}")
+        if pool_id not in self._pools:
+            p = self.anchors_dir / pool_id / "pool.json"
+            try:
+                pool = parse_public_pool(json.loads(p.read_bytes()))
+            except (OSError, ValueError) as e:
+                raise InputError(f"anchor pool {pool_id}: no usable {p} "
+                                 f"({type(e).__name__}: {e})") from e
+            if pool.pool_id != pool_id:
+                raise InputError(f"{p} holds pool {pool.pool_id}")
+            self._pools[pool_id] = pool
+        return self._pools[pool_id]
+
+    def reveal(self, pool: PublicPool, doc: str) -> dict[str, Any] | None:
+        """A pool document's published reveal, shape-checked; None while it is not published.
+        Whether it matches the committed leaf is a check of the round (`ground_truth`)."""
+        p = self.anchors_dir / pool.pool_id / "reveal" / f"{doc}.json"
+        if not p.exists():
+            return None
+        try:
+            r = json.loads(p.read_bytes())
+            plan = r["plan"]
+            ok = (r["version"] == REVEAL_VERSION and r["pool_id"] == pool.pool_id
+                  and r["doc_id"] == doc and len(bytes.fromhex(r["salt"])) == 32
+                  and isinstance(r["truth"], dict) and len(bytes.fromhex(plan["seed"])) == 32
+                  and isinstance(plan["schema_id"], str) and isinstance(plan["tier"], str)
+                  and type(plan["variant"]) is int and type(plan["defective"]) is bool
+                  and isinstance(r["exposures"], list))
+        except (OSError, ValueError, KeyError, TypeError) as e:
+            raise InputError(f"{p}: unreadable reveal ({type(e).__name__}: {e})") from e
+        if not ok:
+            raise InputError(f"{p}: not an {REVEAL_VERSION} file for {pool.pool_id}/{doc}")
+        return r
 
     def previous(self, i: int, anchor: dict[str, Any]) -> int | None:
         """The last published round before i under the same anchor."""
@@ -348,9 +417,20 @@
     return lambda _hk, _rid, _body, _sig: reason != "bad_signature"
 
 
-def _docs(lg: dict[str, Any], seed: bytes, rep: Report) -> dict[str, RenderedDoc]:
+@dataclass
+class Photos:
+    """This round's photo documents: the sealed ones (exposure doc_ids), and for the revealed
+    ones their salt and the reveal's entry for this exposure."""
+
+    sealed: set[str] = field(default_factory=set)
+    revealed: dict[str, tuple[bytes, dict[str, Any] | None]] = field(default_factory=dict)
+
+
+def _docs(logs: PublishedLogs, lg: dict[str, Any], seed: bytes, rep: Report
+          ) -> tuple[dict[str, RenderedDoc], Photos]:
     docs, bad = {}, []
-    for p, d in zip(plan_round(seed, len(lg["docs"])), lg["docs"], strict=True):
+    syn = [d for d in lg["docs"] if d.get("stratum", "syn") != PHOTO]
+    for p, d in zip(plan_round(seed, len(syn)), syn, strict=True):
         truth = build_truth(p).truth
         did = doc_id(seed, p.doc_idx)
         if (did, p.schema_id, p.tier, truth_sha256(truth)) != (
@@ -359,13 +439,71 @@
         docs[d["doc_id"]] = RenderedDoc(d["doc_id"], p, truth, b"", "image/png",
                                         d["image_sha256"], truth_sha256(truth),
                                         d.get("stratum", "syn"))
+    photo = [d for d in lg["docs"] if d.get("stratum", "syn") == PHOTO]
+    ph = Photos()
+    if photo:
+        pool = logs.pool((lg.get("anchors") or {}).get("pool_id"))
+        for d in photo:
+            r = _photo_doc(logs, pool, lg["round"], seed, d, docs, ph)
+            if r:
+                bad.append(f"{d['doc_id']} ({r})")
     rep.add("ground_truth", not bad, f"differs for {bad}" if bad else f"{len(docs)} documents")
+    if photo:
+        n = len(photo)
+        rep.add("photo_docs", None if ph.sealed else True,
+                f"{len(ph.sealed)} of {n} photo documents sealed until they retire"
+                if ph.sealed else f"{n} photo documents revealed and checked")
     rep.add("images", None, "not re-rendered (needs the logged Chromium build)")
-    return docs
+    return docs, ph
+
+
+def _photo_doc(logs: PublishedLogs, pool: PublicPool, i: int, seed: bytes, d: dict[str, Any],
+               docs: dict[str, RenderedDoc], ph: Photos) -> str:
+    """Add one logged photo document to `docs`; returns what is wrong with it, or ""."""
+    try:
+        im = pool.image(d["image_id"])
+    except KeyError:
+        return "image not in pool.json"
+    if (d["doc_id"], d["schema_id"], d["truth_sha256"]) != (
+            exposure_id(seed, im.image_id), im.schema_id, im.truth_commit):
+        return "doc_id, schema_id or truth_sha256 is not the pool leaf's"
+    r = logs.reveal(pool, im.doc_id)
+    if r is None:
+        ph.sealed.add(d["doc_id"])
+        docs[d["doc_id"]] = RenderedDoc(d["doc_id"], DocPlan(b"", 0, im.schema_id, "", 0, False),
+                                        {}, b"", "image/jpeg", d["image_sha256"],
+                                        im.truth_commit, PHOTO, im.image_id)
+        return ""
+    plan = DocPlan(bytes.fromhex(r["plan"]["seed"]), 0, r["plan"]["schema_id"],
+                   r["plan"]["tier"], r["plan"]["variant"], r["plan"]["defective"])
+    docs[d["doc_id"]] = RenderedDoc(d["doc_id"], plan, r["truth"], b"", "image/jpeg",
+                                    d["image_sha256"], im.truth_commit, PHOTO, im.image_id)
+    exp = [e for e in r["exposures"] if isinstance(e, dict) and e.get("round") == i
+           and e.get("doc_id") == d["doc_id"]]
+    ph.revealed[d["doc_id"]] = (bytes.fromhex(r["salt"]), exp[0] if len(exp) == 1 else None)
+    if truth_commit(bytes.fromhex(r["salt"]), r["truth"]) != im.truth_commit:
+        return "revealed truth does not match the leaf's truth_commit"
+    if plan.schema_id != im.schema_id or plan.schema_id not in BUILDERS \
+            or build_truth(plan).truth != r["truth"]:
+        return "revealed truth is not what the generator makes from the revealed plan"
+    if len(exp) != 1:
+        return "the reveal does not hold this exposure"
+    return ""
+
+
+def _unseal(entry: dict[str, Any], full: Any, salt: bytes, keep: tuple[str, ...]
+            ) -> dict[str, Any] | None:
+    """The revealed full entry if its salted digest is the logged one and it agrees with the
+    fields the log kept in the clear; None otherwise."""
+    if not isinstance(full, dict) or seal_digest(salt, full) != entry["sealed"] \
+            or any(full.get(k) != entry.get(k) for k in keep):
+        return None
+    return full
 
 
 def _rejudge(lg: dict[str, Any], seed: bytes, docs: dict[str, RenderedDoc],
-             verify: Verify | None, rep: Report) -> dict[str, list[Judgement]]:
+             verify: Verify | None, rep: Report, ph: Photos | None = None
+             ) -> dict[str, list[Judgement]]:
     timeout = float((lg.get("query") or {}).get("timeout_s", 20.0))
     out: dict[str, list[Judgement]] = {}
     bad: list[str] = []
@@ -377,6 +515,20 @@
                 continue
             d = docs[r["doc_id"]]
             rid = derive_request_id(seed, d.doc_id, hk)
+            if "sealed" in r and ph is not None and d.doc_id in ph.sealed:
+                # Before the reveal only the request id and the latency are public.
+                if rid != r["request_id"]:
+                    bad.append(f"{hk}/{d.doc_id[:8]}")
+                js.append(Judgement(d.doc_id, hk, r["request_id"], 0.0, False, "sealed",
+                                    float(r["latency_s"])))
+                continue
+            if "sealed" in r:
+                salt, exp = ph.revealed.get(d.doc_id, (b"", None)) if ph else (b"", None)
+                full = _unseal(r, (exp or {}).get("miners", {}).get(hk), salt, KEEP_MINER)
+                if full is None:
+                    bad.append(f"{hk}/{d.doc_id[:8]} (sealed entry)")
+                    continue
+                r = full
             body = (None if r.get("body_b64") is None
                     else base64.b64decode(r["body_b64"], validate=True))
             reply = Reply(body, r.get("sig"), r.get("status"), float(r["latency_s"]),
@@ -399,12 +551,22 @@
     return out
 
 
-def _baseline(lg: dict[str, Any], docs: dict[str, RenderedDoc], rep: Report) -> list[Judgement]:
+def _baseline(lg: dict[str, Any], docs: dict[str, RenderedDoc], rep: Report,
+              ph: Photos | None = None) -> list[Judgement]:
     out, bad = [], []
     for b in lg["baseline"]:
         if b["doc_id"] not in docs:  # an unknown document: a `completeness` FAIL
             continue
         d = docs[b["doc_id"]]
+        if "sealed" in b and ph is not None and d.doc_id in ph.sealed:
+            continue  # its score comes from photo_means until the reveal
+        if "sealed" in b:
+            salt, exp = ph.revealed.get(d.doc_id, (b"", None)) if ph else (b"", None)
+            full = _unseal(b, (exp or {}).get("baseline"), salt, ("doc_id",))
+            if full is None:
+                bad.append(f"{d.doc_id[:8]} (sealed entry)")
+                continue
+            b = full
         if b["reason"] == "baseline_error":
             j = dataclasses.replace(judge_result(d, "baseline", "", None), reason="baseline_error")
         else:
@@ -486,14 +648,16 @@
                                                      logs.index[str(prev)]["sha256"]))
     rep.add("missed", lg["missed"] == list(range((prev or 0) + 1, i)))
 
-    docs = _docs(lg, seed, rep)
+    docs, ph = _docs(logs, lg, seed, rep)
     rep.add("completeness", *completeness(lg))
-    judged = _rejudge(lg, seed, docs, verify, rep)
-    base = _baseline(lg, docs, rep)
+    judged = _rejudge(lg, seed, docs, verify, rep, ph)
+    base = _baseline(lg, docs, rep, ph)
 
     # Step 4, in the validator's order (loop.Validator.run_round).
     state = ScoreState() if prev is None else from_dict(logs.get(prev)["post_state"])
     rep.add("pre_state_hash", state_hash(state) == lg["pre_state_hash"])
+    if lg.get("version") == "ll-round/4":
+        _replay_anchors(logs, lg, seed, state, rep)
     change = lg.get("formula_change")
     if change:
         rep.add("formula_change", change["from"] == state.formula, f"{change}")
@@ -507,9 +671,20 @@
 
     strata = {d: docs[d].stratum for d in docs}
     # Built outside the try: only update_round's own failure is an aggregate_error.
-    miner_scores = {hk: _by_stratum(js, strata, lambda j: j.score) for hk, js in judged.items()}
+    miner_scores = {hk: _by_stratum([j for j in js if j.doc_id not in ph.sealed], strata,
+                                    lambda j: j.score) for hk, js in judged.items()}
     latencies = {hk: [j.latency_s for j in js] for hk, js in judged.items()}
     base_scores = _by_stratum(base, strata, lambda j: j.score)
+    means = lg.get("photo_means")
+    if ph.sealed:  # until the reveal, the photo stratum's means come from the log
+        for hk, s in miner_scores.items():
+            s[PHOTO] = [means["miners"][hk]]
+        base_scores[PHOTO] = [means["baseline"]]
+    elif PHOTO in strata.values():
+        got = {"baseline": stratum_mean(base_scores.get(PHOTO, [])),
+               "miners": {hk: stratum_mean(s.get(PHOTO, []))
+                          for hk, s in sorted(miner_scores.items())}}
+        rep.add("photo_means", got == means, "re-scored from the reveals")
     agg_error = ""
     try:
         update_round(state, miner_scores, latencies, base_scores)
@@ -577,6 +752,35 @@
     return rep
 
 
+def _replay_anchors(logs: PublishedLogs, lg: dict[str, Any], seed: bytes, state: ScoreState,
+                    rep: Report) -> None:
+    """The validator's pool switch and anchor pick (loop.Validator.run_round), replayed from
+    the pre-state and the published pool.json; leaves the exposures in `state`."""
+    st = None if state.anchors is None else anchor_state_from_dict(state.anchors)
+    change = lg["anchor_pool_change"]
+    try:
+        st = apply_pool_change(st, change)
+    except (ValueError, KeyError, TypeError) as e:
+        rep.add("anchor_pool_change", False, f"{change}: {e}")
+        return
+    if change is not None:
+        rep.add("anchor_pool_change", True, f"{change}")
+    picked = []
+    if st is not None and st.active:
+        pool = logs.pool(st.pool_id)
+        rep.add("anchor_pool_root", pool.root == st.root,
+                f"{st.pool_id}: pool.json root = the committed root")
+        picked = pick(seed, pool, st)
+    if st is not None or lg["anchors"] is not None:
+        want = None if st is None else {"pool_id": st.pool_id, "root": st.root,
+                                        "images": [im.image_id for im in picked]}
+        rep.add("anchors", lg["anchors"] == want,
+                f"{len(picked)} picked by anchor-select/1 from the seed and the pre-state")
+    if st is not None:
+        expose(st, picked)
+        state.anchors = st.to_dict()
+
+
 def _chain_checks(logs: PublishedLogs, i: int, lg: dict[str, Any], anchor: Anchor, s_i: bytes,
                   onchain: OnChain | None, rep: Report) -> None:
     """Spec §7 step 1 against the chain (review T20 L152), as named checks:
@@ -788,7 +992,7 @@
         if not rep.ok:
             return EXIT_MISMATCH, [*lines, *out]
         if [c.ok for c in rep.checks if c.name == "u16"] == [True]:
-            return EXIT_OK, [*lines, *out]
+            return EXIT_INCONCLUSIVE if rep.inconclusive else EXIT_OK, [*lines, *out]
         fallback = fallback or (i, status)
         lines += [*out[:-1], (f"round {i} recomputes; its {status} vector is not recomputed "
                               "(it re-submits an earlier vector from validator state that is "
```

- [ ] **Step 4: Exit 3 for an inconclusive round, and `pool.json` in the data dir**

`ledgerline/cli.py` (diff):

```diff
--- a/ledgerline/cli.py
+++ b/ledgerline/cli.py
@@ -431,6 +431,7 @@
 
     from .protocol.signing import VerifierUnavailable
     from .recompute import (
+        EXIT_INCONCLUSIVE,
         EXIT_INPUT,
         EXIT_MISMATCH,
         EXIT_OK,
@@ -488,7 +489,9 @@
               "(uv sync --extra chain, Linux/macOS)", file=sys.stderr)
         return EXIT_INPUT
     print("\n".join(rep.lines()))  # --what-if: a WHAT-IF verdict, exit 1 on the log's own FAILs
-    return EXIT_OK if rep.ok else EXIT_MISMATCH
+    if not rep.ok:
+        return EXIT_MISMATCH
+    return EXIT_INCONCLUSIVE if rep.inconclusive and args.what_if is None else EXIT_OK
 
 
 def cmd_sim(args: argparse.Namespace) -> int:
```

`ledgerline/validator/loop.py` (diff):

```diff
--- a/ledgerline/validator/loop.py
+++ b/ledgerline/validator/loop.py
@@ -786,7 +786,9 @@
         whose rounds are all published (anchors/seal.py)."""
         if self.anchors is None:
             return
-        publish_pool(self.cfg.public_dir, self.anchors)
+        # In data/ too: `recompute --public data` checks the private, not yet published rounds.
+        for d in (self.cfg.public_dir, self.cfg.data_dir):
+            publish_pool(d, self.anchors)
         st = self.state.score.anchors
         if st is None or st["pool_id"] != self.anchors.pool_id:
             return
```

- [ ] **Step 5: Run the tests, lint, commit**

Run: `uv run pytest tests/anchors tests/test_recompute.py tests/test_mechanism_e2e.py && uv run ruff check .`
Expected: all pass; `All checks passed!`.

```bash
git add ledgerline/recompute.py ledgerline/cli.py ledgerline/validator/loop.py tests/anchors/test_recompute_photo.py
git commit -m "feat(recompute): photo anchors replayed; sealed rounds are inconclusive until revealed

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Formula `v5-syn-photo-llr`, the leaderboard's photo column, check_ordering E6

P6. The formula exists after this task, but nothing uses it until Task 9's GATE.

**Files:**
- Modify:
  - `ledgerline/score/aggregate.py` (`v5-syn-photo-llr`, `stratum_pow`);
  - `ledgerline/score/mechanism.py`;
  - `ledgerline/validator/logs.py` (leaderboard);
  - `scripts/check_ordering.py` (E6);
  - `deploy/env/validator.env.example`.
- Test: `tests/anchors/test_formula.py`

**Interfaces:**
- Consumes: Task 4's leaderboard rows and logs; Task 5's recompute.
- Produces:
  - `FORMULAS["v5-syn-photo-llr"] = {"syn": 0.7, "photo": 0.3}`, `MECHANISMS["v5-syn-photo-llr"]`;
  - `stratum_pow(s, w) -> float`;
  - leaderboard row keys `ema_photo` (`None` before any photo score), `photo_rounds`, `sealed_docs`. `docs` and `valid_docs` now count unsealed results only;
  - `check_ordering._e6(log, roles) -> list[str]`, run by `check()`.

- [ ] **Step 1: Write the failing tests**

`tests/anchors/test_formula.py` (complete file):

```python
"""Formula v5-syn-photo-llr, the leaderboard's photo column and check_ordering E6 (Plan 5
Task 6)."""

import importlib.util
import math
from pathlib import Path

from ledgerline.recompute import PublishedLogs, recompute_round
from ledgerline.score.aggregate import FORMULAS, ScoreState, Track, skill, stratum_pow
from ledgerline.score.mechanism import mechanism
from ledgerline.validator.logs import leaderboard_rows, publish_due
from ledgerline.validator.randomness import DELTA
from tests.anchors.test_rounds import anchored
from tests.test_mechanism_e2e import verify

spec = importlib.util.spec_from_file_location(
    "check_ordering", Path(__file__).resolve().parents[2] / "scripts" / "check_ordering.py")
check_ordering = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_ordering)


def test_v5_weighs_syn_0_7_and_photo_0_3_with_the_v4_mechanism():
    assert FORMULAS["v5-syn-photo-llr"] == {"syn": 0.7, "photo": 0.3}
    v4, v5 = mechanism("v4-syn-llr").to_dict(), mechanism("v5-syn-photo-llr").to_dict()
    assert v5 == {**v4, "formula": "v5-syn-photo-llr"}


def test_stratum_pow_is_exact_for_integers_and_platform_free_otherwise():
    for s in (0.03, 0.25, 0.5, 0.987654321):
        assert stratum_pow(s, 1.0) == s and stratum_pow(s, 3.0) == s * s * s
        for w in (0.7, 0.3):
            assert math.isclose(stratum_pow(s, w), s**w, rel_tol=1e-15)
    assert stratum_pow(0.25, 0.5) == 0.5  # exact: correctly rounded, unlike some libm pows
    assert stratum_pow(0.5, 0.3) == 0.8122523963562356  # pinned: the same on every machine


def test_v5_skill_needs_a_photo_ema():
    st = ScoreState(formula="v5-syn-photo-llr",
                    baseline=Track(n={"syn": 1, "photo": 1}, ema={"syn": 0.5, "photo": 0.2}))
    st.miners["a"] = Track(n={"syn": 1}, ema={"syn": 0.9})
    assert skill(st, "a") == 0.0  # switch only once every honest miner has a photo EMA
    st.miners["a"] = Track(n={"syn": 1, "photo": 1}, ema={"syn": 0.9, "photo": 0.6})
    want = stratum_pow((0.9 - 0.5) / 0.5, 0.7) * stratum_pow((0.6 - 0.2) / 0.8, 0.3)
    assert skill(st, "a") == want


def test_v5_rounds_pay_on_photos_and_recompute_from_the_sealed_means(tmp_path):
    v, chain, cfg = anchored(tmp_path, formula="v5-syn-photo-llr")
    recs = []
    for _ in range(3):
        recs.append(v.run_round())
        chain.advance(DELTA)
    assert recs[0]["formula_change"] == {"from": "v1-syn", "to": "v5-syn-photo-llr"}
    last = recs[-1]
    assert last["skills"]["vlm"] > last["skills"]["vlm-b"] > 0  # Sloppy misses on photos too
    rows = {r["hotkey"]: r for r in leaderboard_rows(last)}
    assert rows["vlm"]["ema_photo"] == 1.0 and rows["vlm"]["photo_rounds"] == 3
    assert rows["vlm"]["docs"] == 6 and rows["vlm"]["sealed_docs"] == 2
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    for i in (1, 2, 3):
        rep = recompute_round(PublishedLogs(cfg.public_dir), i, verify=verify)
        assert rep.ok and rep.inconclusive, "\n".join(rep.lines())


ROLES = {"a": "vlm", "b": "vlm-b", "c": "baseline", "d": "random"}


def _log(**photo):
    miners = {hk: {"ema": {"syn": 0.5, **({"photo": p} if p is not None else {})}}
              for hk, p in photo.items()}
    return {"round": 9, "post_state": {"miners": miners}}


def test_e6_floor_miners_stay_below_honest_ones_on_photos():
    assert check_ordering._e6(_log(a=0.8, b=0.6, c=0.3, d=0.0), ROLES) == []
    assert check_ordering._e6(_log(a=0.8, b=0.3, c=0.4, d=0.0), ROLES) == [
        "E6: baseline c photo EMA 0.4000 >= lowest honest 0.3000"]
    assert check_ordering._e6(_log(a=None, b=None, c=None, d=None), ROLES) == []
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/anchors/test_formula.py`
Expected: `ImportError: cannot import name 'stratum_pow'`.

- [ ] **Step 3: The formula and its deterministic powers**

`ledgerline/score/aggregate.py` (diff):

```diff
--- a/ledgerline/score/aggregate.py
+++ b/ledgerline/score/aggregate.py
@@ -5,6 +5,7 @@
 import math
 import statistics
 from dataclasses import dataclass, field
+from decimal import Context, Decimal
 from typing import Any
 
 from ..canon import canonical_json, sha256_hex
@@ -20,7 +21,10 @@
     "v2-syn-photo": {"syn": 0.7, "photo": 0.3},
     "v3-syn-hard": {"syn": 1.0},
     "v4-syn-llr": {"syn": 1.0},
+    # Plan 5 (spec §6.3): skill = skill_syn^0.7 · skill_photo^0.3, with v4-syn-llr's mechanism.
+    "v5-syn-photo-llr": {"syn": 0.7, "photo": 0.3},
 }
+_POW = Context(prec=34)
 
 
 def _mean(xs: list[float]) -> float:
@@ -108,6 +112,21 @@
     return _mean(xs)
 
 
+def stratum_pow(s: float, w: float) -> float:
+    """s**w for 0 < s <= 1, the same float on every machine: libm's pow may differ in the last
+    bit between builds, and recompute compares skills exactly. An integer w is a product of
+    floats (IEEE multiplication is exact to the bit everywhere; w = 1 returns s). Otherwise
+    exp(w·ln s) in decimal at 34 digits, whose ln and exp are correctly rounded (libmpdec), then
+    one rounding to float."""
+    if w == int(w):
+        out = 1.0
+        for _ in range(int(w)):
+            out *= s
+        return out
+    # Every step in _POW, never the thread's current decimal context.
+    return float(_POW.exp(_POW.multiply(_POW.ln(Decimal(s)), Decimal(w))))
+
+
 def stratum_skill(a: float, ref: float) -> float:
     if ref >= 1.0:
         return 0.0
@@ -138,8 +157,7 @@
         s = stratum_skill(track.ema[stratum], state.baseline.ema[stratum])
         if s == 0.0:
             return 0.0
-        # NOTE: float exponent uses libm pow; revisit determinism if w is ever non-integer.
-        out *= s**w
+        out *= stratum_pow(s, w)
     result = out * latency_multiplier(track)
     return result if math.isfinite(result) else 0.0
 
```

`ledgerline/score/mechanism.py` (diff):

```diff
--- a/ledgerline/score/mechanism.py
+++ b/ledgerline/score/mechanism.py
@@ -55,6 +55,8 @@
     "v1-syn": Mechanism("v1-syn", clusters=False),
     "v3-syn-hard": Mechanism("v3-syn-hard", clusters=True),
     "v4-syn-llr": Mechanism("v4-syn-llr", clusters=True, llr_tau=calibrated_tau()),
+    # Plan 5: v4-syn-llr's constants (the same tau file); only the skill adds the photo stratum.
+    "v5-syn-photo-llr": Mechanism("v5-syn-photo-llr", clusters=True, llr_tau=calibrated_tau()),
 }
 
 
```

- [ ] **Step 4: The leaderboard's photo column; sealed results counted apart**

`ledgerline/validator/logs.py` (diff):

```diff
--- a/ledgerline/validator/logs.py
+++ b/ledgerline/validator/logs.py
@@ -205,15 +205,21 @@
         hk = m["hotkey"]
         track = state.get(hk, {})
         lats = [x for rnd in track.get("latencies", []) for x in rnd]
-        results = m.get("results", [])
+        # Plan 5: a sealed photo result shows no score until its document retires.
+        results = [r for r in m.get("results", []) if "sealed" not in r]
+        ema = track.get("ema", {})
         rows.append(
             {
                 "uid": m["uid"],
                 "hotkey": hk,
                 "coldkey": m.get("coldkey", ""),
                 "skill": float(log.get("skills", {}).get(hk, 0.0)),
-                "ema_syn": float(track.get("ema", {}).get("syn", 0.0)),
+                "ema_syn": float(ema.get("syn", 0.0)),
                 "rounds": int(track.get("n", {}).get("syn", 0)),
+                # None: no photo anchor scored yet (Plan 5)
+                "ema_photo": float(ema["photo"]) if "photo" in ema else None,
+                "photo_rounds": int(track.get("n", {}).get("photo", 0)),
+                "sealed_docs": len(m.get("results", [])) - len(results),
                 "median_latency_s": statistics.median(lats) if lats else None,
                 # None: no vector reached the chain this round (see chain_weights)
                 "weight_u16": None if u16 is None else int(u16.get(str(m["uid"]), 0)),
@@ -266,13 +272,18 @@
         return (f"#{r['cluster']} ({size} member{'s' if size != 1 else ''}"
                 f"{', winner pool' if r['winner_pool'] else ''})")
 
+    def sealed_note(r: dict[str, Any]) -> str:
+        return f" (+{r['sealed_docs']} sealed)" if r["sealed_docs"] else ""
+
     trs = "".join(
         f"<tr><td>{e(str(r['uid']))}</td><td><code>{e(r['hotkey'])}</code></td>"
         f"<td>{cluster_cell(r)}</td>"
-        f"<td>{r['skill']:.4f}</td><td>{r['ema_syn']:.4f}</td><td>{r['rounds']}</td>"
+        f"<td>{r['skill']:.4f}</td><td>{r['ema_syn']:.4f}</td>"
+        f"<td>{'&mdash;' if r['ema_photo'] is None else format(r['ema_photo'], '.4f')}</td>"
+        f"<td>{r['rounds']}</td>"
         f"<td>{'' if r['median_latency_s'] is None else format(r['median_latency_s'], '.1f')}</td>"
         f"<td>{'not set' if r['weight_u16'] is None else r['weight_u16']}</td>"
-        f"<td>{r['valid_docs']}/{r['docs']}</td>"
+        f"<td>{r['valid_docs']}/{r['docs']}{sealed_note(r)}</td>"
         f"<td>{e(', '.join(f'{k}×{v}' for k, v in sorted(r['reasons'].items())))}</td></tr>"
         for r in rows
     )
@@ -289,8 +300,10 @@
         f"<p>Formula <b>{e(str(log.get('formula', '?')))}</b>. A cluster is a set of hotkeys "
         "linked by a shared coldkey or by their answers; it is paid as one miner and its "
         "members split that weight equally.</p>"
+        "<p>EMA photo is the score on real phone photos of printed documents (photo anchors); "
+        "their per-document results stay sealed until each document retires.</p>"
         "<table><tr><th>UID</th><th>Hotkey</th><th>Cluster</th><th>Skill</th><th>EMA syn</th>"
-        "<th>Rounds</th>"
+        "<th>EMA photo</th><th>Rounds</th>"
         "<th>Median latency (s)</th><th>Submitted weight (u16; revealed after commit-reveal)</th>"
         "<th>Valid docs</th><th>Reasons</th>"
         f"</tr>{trs}</table><h2>Round logs</h2><p>{links}</p>"
```

- [ ] **Step 5: check_ordering E6**

`scripts/check_ordering.py` (diff):

```diff
--- a/scripts/check_ordering.py
+++ b/scripts/check_ordering.py
@@ -119,7 +119,23 @@
     if any(s != 0.0 for s in by_role.get("oversize", [])):
         out.append("E3: oversize has non-zero skill")
     out.extend(_e4_e5(log, roles))
+    out.extend(_e6(log, roles))
     return out
+
+
+def _e6(log: dict, roles: dict[str, str]) -> list[str]:
+    """E6 (Plan 5): on photo anchors too, every floor miner stays below the lowest honest one.
+    Not evaluated (no violation) while no miner has a photo EMA: anchors are optional."""
+    miners = (log.get("post_state") or {}).get("miners") or {}
+    photo = {hk: t["ema"]["photo"] for hk, t in miners.items()
+             if isinstance(t, dict) and isinstance(t.get("ema"), dict)
+             and isinstance(t["ema"].get("photo"), (int, float))}
+    honest = [photo[hk] for hk, r in roles.items() if r in HONEST and hk in photo]
+    if not photo or not honest:
+        return []
+    low = min(honest)
+    return [f"E6: {r} {_s(hk)} photo EMA {photo[hk]:.4f} >= lowest honest {low:.4f}"
+            for hk, r in sorted(roles.items()) if r in FLOOR and hk in photo and photo[hk] >= low]
 
 
 def _clusters(log: dict) -> list[list[str]] | None:
```

- [ ] **Step 6: Document `LEDGERLINE_ANCHOR_POOL`**

`deploy/env/validator.env.example` (diff):

```diff
--- a/deploy/env/validator.env.example
+++ b/deploy/env/validator.env.example
@@ -39,6 +39,14 @@
 #                             Empty keeps the formula in state.json. A change takes effect on the
 #                             next round after a restart and is logged as formula_change; preview
 #                             it first with `ledgerline recompute --what-if <formula>`.
+#   LEDGERLINE_ANCHOR_POOL    optional private photo-anchor pool directory (Plan 5), made by
+#                             `ledgerline anchors build` + `ingest` and copied to
+#                             /root/ledgerline/secrets/anchors/<pool id> (chmod 700, files 600).
+#                             Set: the pool is activated on the next round after a restart (its
+#                             root enters state.json, so commitment field 3 commits it) and every
+#                             round shows 2 of its photos. Empty again: the pool pauses (logged).
+#                             The formula v5-syn-photo-llr pays on it; switch only after the
+#                             honest-miner check (docs/photo-anchors.md).
 #   LEDGERLINE_COLDKEY_LINK_EXEMPT  optional comma list of coldkey ss58s that do NOT hard-link
 #                             their hotkeys (logged per round as coldkey_exempt). Leave empty:
 #                             spec 9 wants demo miners that must not be linked on own coldkeys.
@@ -56,4 +64,5 @@
 LEDGERLINE_CODE_SHA_FILE='/root/ledgerline/app/DEPLOYED_SHA'
 LEDGERLINE_ROUND_DELTA='600'
 LEDGERLINE_FORMULA=''
+LEDGERLINE_ANCHOR_POOL=''
 LEDGERLINE_COLDKEY_LINK_EXEMPT=''
```

- [ ] **Step 7: Run the tests, lint, commit**

Run: `uv run pytest tests/anchors tests/score tests/test_check_ordering.py tests/validator tests/test_deploy_kit.py tests/test_config.py && uv run ruff check .`
Expected: all pass; `All checks passed!`.

```bash
git add ledgerline/score ledgerline/validator/logs.py scripts/check_ordering.py deploy/env/validator.env.example tests/anchors/test_formula.py
git commit -m "feat(score): v5-syn-photo-llr (syn^0.7 photo^0.3), photo column, E6

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: `ledgerline anchors measure`: the honest-miner check

P8. The tool only; Task 8 runs it live (GATE: it spends API credit).

**Files:**
- Create: `ledgerline/anchors/measure.py`
- Modify: `ledgerline/cli.py`
- Test: `tests/anchors/test_measure.py`

**Interfaces:**
- Consumes: Task 3's `load_pool`, `AnchorPool.round_docs`; `ledgerline.miner.backends.make_backend(name, env)`, `Job(request_id, schema_id, image, mime, deadline_s)`; `ledgerline.validator.judge.judge_result`; `stratum_mean`.
- Produces:
  - `MEASURE_SEED`, `MEASURE_DIR = "measure"`, `HONEST = ("vlm", "vlm-b")`, `FLOOR = ("baseline", "random", "prior")`;
  - `measure(pool_dir, pool, backend, *, concurrency=4, deadline_s=60.0) -> dict`, writing `<pool>/measure/<backend>.json` (0600);
  - `report(pool_dir) -> (lines, ok)`;
  - CLI `ledgerline anchors measure <pool> --backend NAME [--concurrency N]` and `... --report` (exit 0 only when the ordering holds).

- [ ] **Step 1: Write the failing tests**

`tests/anchors/test_measure.py` (complete file):

```python
"""The honest-miner check on the pool photos (Plan 5 Task 7)."""

import json

from ledgerline.anchors.fakepool import make_fake_pool
from ledgerline.anchors.measure import MEASURE_DIR, MEASURE_SEED, measure, report
from ledgerline.anchors.source import load_pool
from ledgerline.cli import main
from ledgerline.miner.backends import make_backend

MASTER = bytes(range(128, 160))  # a throwaway test seed


class Oracle:
    """A perfect reader of the photos: it knows each exposure's ground truth."""

    name = "vlm"

    def __init__(self, pool):
        docs = pool.round_docs(MEASURE_SEED, list(pool.public.images))
        self.truth = {d.image: d.truth for d in docs}

    async def extract(self, job):
        return self.truth[job.image]


def test_measure_scores_every_photo_and_report_checks_the_ordering(tmp_path):
    pool_dir = make_fake_pool(tmp_path, MASTER, n=3, shots=2)
    pool = load_pool(pool_dir)
    res = measure(pool_dir, pool, Oracle(pool))
    assert res["scores"] == {im.image_id: 1.0 for im in pool.public.images}
    assert json.loads((pool_dir / MEASURE_DIR / "vlm.json").read_bytes()) == res
    floor = measure(pool_dir, pool, make_backend("random", {}))
    assert len(floor["scores"]) == 6 and max(floor["scores"].values()) < 1.0
    lines, ok = report(pool_dir)
    assert ok and lines[-1].startswith("ordering holds: lowest honest 1.0000")
    (pool_dir / MEASURE_DIR / "vlm.json").unlink()
    lines, ok = report(pool_dir)
    assert not ok and lines[-1].startswith("not evaluated")


def test_cli_measure_runs_one_backend_and_reports(tmp_path, capsys):
    pool_dir = make_fake_pool(tmp_path, MASTER, n=2, shots=1)
    assert main(["anchors", "measure", str(pool_dir), "--backend", "prior"]) == 0
    assert "prior: mean " in capsys.readouterr().out
    assert main(["anchors", "measure", str(pool_dir), "--report"]) == 1  # no honest miner yet
    assert main(["anchors", "measure", str(pool_dir)]) == 2
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/anchors/test_measure.py`
Expected: `ModuleNotFoundError: No module named 'ledgerline.anchors.measure'`.

- [ ] **Step 3: The measurement**

`ledgerline/anchors/measure.py` (complete file):

```python
"""The honest-miner check on the real photos, before any formula pays on them (Plan 5 P8).

`ledgerline anchors measure <pool> --backend NAME` sends every pool image, as one exposure
drawn from a fixed seed that no round uses, to one miner backend in this process, and scores
each answer against the ground truth the way a round does (validator.judge.judge_result). The
per-image scores go to <pool>/measure/<NAME>.json: private, like the pool. `--report` reads
them all and checks the ordering: the lower honest mean (vlm, vlm-b) must be above every floor
mean (baseline, random, prior).

One backend per run, because each reads its own env file (API keys, model). A VLM backend
makes one paid API call per image, plus a repair call when its first answer is not valid JSON.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from ..canon import canonical_json
from ..miner.backends import Backend, Job
from ..score.aggregate import stratum_mean
from ..validator.judge import judge_result
from ..validator.state import atomic_write
from .source import AnchorPool

log = logging.getLogger("ledgerline.anchors")
MEASURE_SEED = hashlib.sha256(b"ledgerline-anchor-measure/1").digest()
MEASURE_DIR = "measure"
HONEST = ("vlm", "vlm-b")
FLOOR = ("baseline", "random", "prior")
DEADLINE_S = 60.0


async def _measure(pool: AnchorPool, backend: Backend, concurrency: int,
                   deadline_s: float) -> dict[str, Any]:
    docs = pool.round_docs(MEASURE_SEED, list(pool.public.images))
    sem = asyncio.Semaphore(concurrency)

    async def one(d) -> tuple[str, float, str]:
        async with sem:
            try:
                out = await asyncio.wait_for(backend.extract(Job(
                    d.doc_id, d.plan.schema_id, d.image, d.mime, deadline_s)), deadline_s)
            except Exception as e:  # noqa: BLE001 - a failed answer scores 0, like a round's
                log.warning("%s on %s: %s", backend.name, d.image_id, type(e).__name__)
                return d.image_id, 0.0, f"error:{type(e).__name__}"
        j = judge_result(d, backend.name, "", out if isinstance(out, dict) else None)
        return d.image_id, j.score, j.reason

    rows = await asyncio.gather(*(one(d) for d in docs))
    return {"pool_id": pool.pool_id, "backend": backend.name,
            "scores": {i: s for i, s, _ in sorted(rows)},
            "reasons": {i: r for i, _, r in sorted(rows) if r}}


def measure(pool_dir: Path, pool: AnchorPool, backend: Backend, *, concurrency: int = 4,
            deadline_s: float = DEADLINE_S) -> dict[str, Any]:
    res = asyncio.run(_measure(pool, backend, concurrency, deadline_s))
    atomic_write(Path(pool_dir) / MEASURE_DIR / f"{backend.name}.json", canonical_json(res),
                 0o600)
    return res


def report(pool_dir: Path) -> tuple[list[str], bool]:
    """The table of means and the ordering verdict (True: honest above floor)."""
    means: dict[str, tuple[float, int]] = {}
    for p in sorted((Path(pool_dir) / MEASURE_DIR).glob("*.json")):
        r = json.loads(p.read_bytes())
        scores = list(r["scores"].values())
        means[r["backend"]] = (stratum_mean(scores) if scores else 0.0, len(scores))
    lines = [f"{name:9s} mean {m:.4f} over {n} photos"
             for name, (m, n) in sorted(means.items(), key=lambda kv: -kv[1][0])]
    honest = [means[n][0] for n in HONEST if n in means]
    floor = [means[n][0] for n in FLOOR if n in means]
    if not honest or not floor:
        lines.append(f"not evaluated: need at least one of {HONEST} and one of {FLOOR}")
        return lines, False
    ok = min(honest) > max(floor)
    lines.append(f"ordering {'holds' if ok else 'does NOT hold'}: lowest honest "
                 f"{min(honest):.4f} vs highest floor {max(floor):.4f}")
    return lines, ok
```

`ledgerline/cli.py` (diff):

```diff
--- a/ledgerline/cli.py
+++ b/ledgerline/cli.py
@@ -583,6 +583,34 @@
         return 1
     print(f"pool {res.pool.pool_id}: {len(res.pool.images)} images, root {res.pool.root}"
           f" ({'stored' if res.changed else 'already stored, unchanged'})")
+    return 0
+
+
+def cmd_anchors_measure(args: argparse.Namespace) -> int:
+    """The honest-miner check on the pool photos (Plan 5 P8): one backend per run, in this
+    process, with that backend's env; `--report` compares all measured backends. Exit 0: done
+    (report: the ordering holds); 1: the ordering does not hold or was not evaluated."""
+    from .anchors.measure import MEASURE_DIR, measure, report
+    from .anchors.source import load_pool
+    from .miner.backends import make_backend
+
+    pool_dir = _repo_safe_dir(args.pool)
+    if args.report:
+        lines, ok = report(pool_dir)
+        print("\n".join(lines))
+        return 0 if ok else 1
+    if args.backend is None:
+        raise ConfigError("pass --backend NAME (one run per backend) or --report")
+    try:
+        pool = load_pool(pool_dir)
+    except (ValueError, OSError) as e:
+        print(f"error: {_err_text(e)}", file=sys.stderr)
+        return 2
+    res = measure(pool_dir, pool, make_backend(args.backend, os.environ),
+                  concurrency=args.concurrency)
+    scores = list(res["scores"].values())
+    print(f"{args.backend}: mean {sum(scores) / len(scores):.4f} over {len(scores)} photos "
+          f"({len(res['reasons'])} not valid) -> {pool_dir / MEASURE_DIR / args.backend}.json")
     return 0
 
 
@@ -683,6 +711,15 @@
     ai.add_argument("--replace", action="store_true",
                     help="replace an earlier ingest (only for a pool never activated)")
     ai.set_defaults(fn=cmd_anchors_ingest)
+    am = ans.add_parser("measure", help="score miner backends on the pool photos (private)")
+    am.add_argument("pool", help="the ingested pool directory")
+    am.add_argument("--backend", choices=("vlm", "vlm-b", "baseline", "random", "prior"),
+                    help="one backend per run, configured by its own env (API keys, model)")
+    am.add_argument("--concurrency", type=int, default=4, choices=range(1, 17),
+                    metavar="1..16", help="requests in flight (default 4)")
+    am.add_argument("--report", action="store_true",
+                    help="compare every measured backend: honest above floor?")
+    am.set_defaults(fn=cmd_anchors_measure)
     return p
 
 
```

- [ ] **Step 4: Run the tests, the full suite and lint**

Run: `uv run pytest && uv run ruff check .`
Expected: all pass; `All checks passed!`.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/anchors/measure.py ledgerline/cli.py tests/anchors/test_measure.py
git commit -m "feat(anchors): measure miner backends on the pool photos before the switch

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 8: GATED: deploy with the pool unset, copy the pool to the VPS, measure the miners

P7 steps 1–2 and P8. The order is chosen so that no step changes two things at once:
1. The code goes out with `LEDGERLINE_ANCHOR_POOL` unset and the formula unchanged (`v4-syn-llr`). The only visible change is `ll-round/4`.
2. The pool goes to the VPS but is not used yet.
3. The measurement spends API credit, but changes nothing on chain.

Each step marked **GATE** stops for the user's explicit yes. In one message, name the action, the target and any cost, then wait. Read-only steps need no gate. `docs/photo-anchors.md` holds only values copied from real command output. A value not observed yet is written "not recorded", never estimated.

Live facts this task relies on (from the brief, 2026-12-11):
- netuid 697, Δ = 30 min (48 rounds a day), weights every third round, publication about 2.5 h after a round, commit-reveal period 2;
- honest miners `ll-vlm` (uid 11, program `miner-vlm`, Claude Haiku 5.5) and `ll-vlmb` (uid 12, program `miner-vlm-b`, DeepSeek deepseek-flash);
- floor miners baseline (3), random (4), prior (5), oversize (6); copies and perturb (8, 9, 10) forward to `ll-vlm`;
- the app is at `/root/ledgerline/app`, the venv at `/root/ledgerline/.venv`, env files in `/root/ledgerline/env/` (`validator.env`, `miner-<program>.env`).

**Files:**
- Modify: `deploy/README.md` (new section 14)
- Create: `docs/photo-anchors.md`

**Interfaces:**
- Consumes:
  - Tasks 1–7;
  - `scripts/deploy_push.sh`; `deploy/README.md` sections 4, 9, 10 and 13; `ledgerline recompute`;
  - Task 2 Step 8's ingested pool in `ops/anchors/<pool>/`.
- Produces:
  - netuid 697 on `ll-round/4`, payout unchanged;
  - the pool at `/root/ledgerline/secrets/anchors/<pool>/`: `manifest.json`, `pool.json` and `images/`. The master seed never leaves the operator's machine;
  - `<pool>/measure/*.json` on the VPS (private);
  - `docs/photo-anchors.md` sections Pool, Deploy, Measurement.

- [ ] **Step 1: Document photo anchors for operators**

Append to `deploy/README.md`:

```markdown
## 14. Photo anchors (Plan 5)

A photo-anchor pool is made on the operator's machine (`ledgerline anchors build`, printed and
photographed, `ledgerline anchors ingest`) and copied here without its master seed:

    /root/ledgerline/secrets/anchors/<pool id>/   manifest.json  pool.json  images/   (0700 / 0600)

`LEDGERLINE_ANCHOR_POOL` in `env/validator.env` names that directory. The first round after a
validator restart with it set logs `anchor_pool_change` and puts the pool's Merkle root into
`state.json`, so commitment field 3 commits it from then on. Every round then shows 2 of its
photos (6 synthetic + 2 photo documents); a photo retires after 20 exposures. Emptying the
variable pauses the pool (logged); another pool than the one in `state.json` is refused at
start (rotation is not implemented). The formula `v5-syn-photo-llr` pays on the photos
(skill_syn^0.7 · skill_photo^0.3); switch to it only after section 13's preview and the
measurement in `docs/photo-anchors.md`.

What is private and what is published:
- private: the pool directory; `data/sealed/<round>.json` (each round's full photo results);
  `<pool>/measure/` (per-photo scores of the honest-miner check);
- published at activation: `public/anchors/<pool id>/pool.json` (the leaves and the root);
- published per round, 2 tempos later: the round log, in which a photo document's results are
  sealed (doc_id, request_id, latency_s and a salted digest only);
- published when a document's photos have all retired and its rounds are published:
  `public/anchors/<pool id>/reveal/<doc id>.json` (salt, ground truth, every sealed entry).

`ledgerline recompute` on a round whose photo documents are still sealed prints INCONCLUSIVE
and exits 3; once they are revealed, the same command prints MATCH. The private data dir holds
`anchors/<pool id>/pool.json` too, so `recompute --public /root/ledgerline/data` works on the
newest rounds.

Check the photo ordering: `app/scripts/check_ordering.py data roles.json` adds E6 (every
floor miner's photo EMA below the lowest honest one) once photo EMAs exist.
```

Create `docs/photo-anchors.md`:

```markdown
# Photo anchors on netuid 697 (Plan 5)

Every value below is copied from command output. A value not observed is "not recorded".

## Pool
- Pool id: not recorded
- Generator (manifest `generator.code_sha`): not recorded
- Documents / photos: not recorded
- Ingest: inlier minimum and median (`photos.json`), `--assign` overrides: not recorded
- Merkle root (`pool.json`): not recorded

## Deploy
## Measurement
## Activation
## Switch
## Reveals
## Recompute
```

```bash
git add deploy/README.md docs/photo-anchors.md
git commit -m "docs: photo anchors for operators; evidence skeleton

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 2: Preflight (local, read-only)**

```bash
uv run pytest && uv run ruff check . && git status --short && git rev-parse HEAD
ssh ledgerline-vps 'cat /root/ledgerline/app/DEPLOYED_SHA; grep -c "^LEDGERLINE_ANCHOR_POOL=" /root/ledgerline/env/validator.env; grep "^LEDGERLINE_FORMULA=" /root/ledgerline/env/validator.env'
```

Expected:
- all tests pass and the tree is clean;
- the deployed sha is Plan 3's;
- `0` (the variable is absent);
- `LEDGERLINE_FORMULA='v4-syn-llr'`.

Record the pool facts in `docs/photo-anchors.md` § Pool from `ops/anchors/<pool>/manifest.json` (`pool_id`, `generator.code_sha`, document count) and `pool.json` (image count, root). Never record seeds, salts or truth.

- [ ] **Step 3: GATE: deploy `<sha>` and restart `validator` and `public` (pool unset, formula unchanged)**

Ask: "Deploy `<sha>` with `deploy_push.sh` and restart `validator` and `public` right after a round finishes. The pool stays unset and the formula stays `v4-syn-llr`; logs become `ll-round/4`." On yes:

```bash
LEDGERLINE_DEPLOY_CONFIRM=ledgerline-vps bash scripts/deploy_push.sh ledgerline-vps <sha>
ssh ledgerline-vps 'cat /root/ledgerline/data/heartbeat.json'   # wait until last_round has just advanced
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf restart validator public'
```

After the next round, read-only:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data; echo exit=$?'
```

Expected:
- `MATCH`, `exit=0`;
- `pre_state_hash` ok (the first Plan 5 round continues the chain: D-STATE);
- no `photo_docs` or `anchors` line.

Roll back (only before Task 9 activates a pool): `deploy_push.sh` with the Plan 3 sha and the same restart. While no pool was ever set, `state.json` is byte-for-byte what Plan 3 writes. After activation, roll forward instead: Plan 3 code would silently drop `anchors`, and with it the committed root, from the state.

- [ ] **Step 4: GATE: copy the pool to the VPS (no master seed)**

Ask: "Copy pool `<pool>` (manifest.json, pool.json, images/; not master_seed.bin) to /root/ledgerline/secrets/anchors/<pool>/ with directory 0700 and files 0600. Nothing reads it until the activation GATE." On yes:

```bash
tar -C ops/anchors/<pool> -czf - manifest.json pool.json images | ssh ledgerline-vps 'umask 077 && mkdir -p /root/ledgerline/secrets/anchors/<pool> && tar -xzf - -C /root/ledgerline/secrets/anchors/<pool> && chmod 700 /root/ledgerline/secrets/anchors /root/ledgerline/secrets/anchors/<pool> && find /root/ledgerline/secrets/anchors/<pool> -type f -exec chmod 600 {} + && ls -la /root/ledgerline/secrets/anchors/<pool> | head -5'
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/python -c "from ledgerline.anchors.source import load_pool; p = load_pool(\"/root/ledgerline/secrets/anchors/<pool>\"); print(p.pool_id, p.root, len(p.public.images))"'
```

Expected:
- the listing shows `drwx------` and `-rw-------`;
- the second command prints the pool id, the root recorded in Step 2 and `120`.

`load_pool` regenerated every ground truth with the deployed generator, re-hashed every image and checked every leaf against the manifest. A `ValueError` names the first mismatch: stop and report it.

- [ ] **Step 5: GATE: measure the honest and floor miners on the photos (spends API credit)**

Ask: "Run `ledgerline anchors measure` on the VPS for `vlm` and `vlm-b` with their own env files. That is 120 photos × 2 = 240 API calls, about $0.24 at $0.001 a call (at most about $0.48 with repair calls). Then `baseline`, `random` and `prior`, which are local and free. Concurrency 4, next to the live miners' traffic on the same keys." On yes:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && for m in vlm vlm-b; do (set -a && . env/miner-$m.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline anchors measure /root/ledgerline/secrets/anchors/<pool> --backend $m --concurrency 4); done'
ssh ledgerline-vps 'cd /root/ledgerline && for m in baseline random prior; do HOME=/root/ledgerline/home .venv/bin/ledgerline anchors measure /root/ledgerline/secrets/anchors/<pool> --backend $m; done'
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/ledgerline anchors measure /root/ledgerline/secrets/anchors/<pool> --report; echo exit=$?'
```

Expected:
- one line per backend (`<name>: mean <m> over 120 photos (<k> not valid) -> ...`);
- the report ends `ordering holds: lowest honest <a> vs highest floor <b>`, `exit=0`.

If it says `does NOT hold`: **stop**. Report the table to the user. Do not activate the pool. The likely causes are a photo the VLMs cannot read (check `reasons` in `<pool>/measure/vlm.json` with the user) or a baseline that reads clean photos well.

Record in `docs/photo-anchors.md` § Deploy (sha, the recompute line) and § Measurement:
- the report verbatim;
- the API spend if the provider consoles show it, else "not recorded".

```bash
git add docs/photo-anchors.md
git commit -m "docs: photo anchors deployed (pool unset) and the honest-miner check

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: GATED: activate the pool, let the photo EMAs warm up, switch to `v5-syn-photo-llr`

P7 steps 3–6, D-SWITCH. The deciding checks come before the switch:
- every honest miner has a photo EMA;
- E6 holds;
- the `--what-if v5-syn-photo-llr` preview pays honest above floor.

**Files:** none (evidence goes to `docs/photo-anchors.md` in Task 10).

**Interfaces:**
- Consumes: Task 8 (deployed code, the pool on the VPS, an "ordering holds" report).
- Produces: netuid 697 with the pool active and the formula `v5-syn-photo-llr`.

- [ ] **Step 1: GATE: activate the pool (its root enters the committed state)**

Ask: "Set `LEDGERLINE_ANCHOR_POOL='/root/ledgerline/secrets/anchors/<pool>'` in /root/ledgerline/env/validator.env and restart the validator right after a round finishes. The next round logs `anchor_pool_change`, and its commitment (field 3, the validator's normal commitment) commits the root. From then on each round has 6 synthetic and 2 photo documents. The formula stays `v4-syn-llr`, so no payout depends on photos yet." On yes:

```bash
ssh ledgerline-vps "cd /root/ledgerline && grep -q '^LEDGERLINE_ANCHOR_POOL=' env/validator.env && sed -i \"s|^LEDGERLINE_ANCHOR_POOL=.*|LEDGERLINE_ANCHOR_POOL='/root/ledgerline/secrets/anchors/<pool>'|\" env/validator.env || echo \"LEDGERLINE_ANCHOR_POOL='/root/ledgerline/secrets/anchors/<pool>'\" >> env/validator.env; grep -c \"^LEDGERLINE_ANCHOR_POOL='/root/ledgerline/secrets/anchors/<pool>'\" env/validator.env"
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf restart validator'
```

Expected: `1`; `validator: started`. Roll back: empty the variable and restart; the next round logs `{"from": "<pool>", "to": null}`.

- [ ] **Step 2: Verify the activation (read-only, within 30 minutes of that round)**

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data --chain --round <activation round>; echo exit=$?'
ssh ledgerline-vps 'sha256sum /root/ledgerline/secrets/anchors/<pool>/pool.json /root/ledgerline/public/anchors/<pool>/pool.json'
ssh ledgerline-vps 'curl -s http://127.0.0.1:8100/anchors/<pool>/pool.json | sha256sum'   # serve-public, as the public sees it
```

Expected:
- `anchor_pool_change` ok, `anchor_pool_root` ok, `anchors` ok (2 picked), `ground_truth` ok;
- `photo_docs` skip, then `INCONCLUSIVE ...`, `exit=3`. That is the expected verdict for a sealed round, never a pass;
- `chain_log_hash` ok, while the latest commitment is still this round's. Field 3 then binds this round's state, which holds the root. If a newer round has committed meanwhile, `chain_log_hash` prints skip: repeat on the newest round, whose state holds the same root;
- the three sha256 sums are equal.

- [ ] **Step 3: Warm-up and preview (read-only, at least 24 rounds after activation)**

24 rounds is 12 hours: 48 photo documents per miner.

```bash
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/python -c "import json; s = json.load(open(\"data/state.json\"))[\"score\"]; print({hk: round(t[\"ema\"].get(\"photo\", -1), 4) for hk, t in sorted(s[\"miners\"].items())}, round(s[\"baseline\"][\"ema\"].get(\"photo\", -1), 4))"'
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/python app/scripts/check_ordering.py data roles.json'
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data --what-if v5-syn-photo-llr'
```

Expected:
- every hotkey has a photo EMA (no `-1`), and so does the baseline;
- check_ordering `OK` (E1–E6);
- the what-if prints the same clusters as the live round, with both honest miners at positive skill above every floor miner.

Otherwise: **stop** and report the EMAs and the what-if to the user. A `-1` means a miner was not scored on photos: wait more rounds, or find out why.

- [ ] **Step 4: GATE: switch to `v5-syn-photo-llr`**

Ask: "Set `LEDGERLINE_FORMULA='v5-syn-photo-llr'` in /root/ledgerline/env/validator.env and restart the validator right after a round finishes. From then on skill = skill_syn^0.7 · skill_photo^0.3, with the same clusters and payout rule as `v4-syn-llr`." On yes:

```bash
ssh ledgerline-vps "cd /root/ledgerline && sed -i \"s/^LEDGERLINE_FORMULA=.*/LEDGERLINE_FORMULA='v5-syn-photo-llr'/\" env/validator.env && grep -c \"^LEDGERLINE_FORMULA='v5-syn-photo-llr'\" env/validator.env"
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf restart validator'
```

Expected: `1`; `validator: started`. Roll back with `LEDGERLINE_FORMULA='v4-syn-llr'` and a restart (logged as another `formula_change`).

- [ ] **Step 5: Post-checks (read-only)**

After the next round:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/data; echo exit=$?'
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/python app/scripts/check_ordering.py data roles.json'
```

Expected:
- `formula_change` ok (`v4-syn-llr` → `v5-syn-photo-llr`), `mechanism_params` ok, `skills` ok, `post_state` ok;
- `INCONCLUSIVE`, `exit=3`;
- check_ordering `OK` (E1–E6).

About 2.5 h after the switch round, once it is published:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/public --chain --netuid 697; echo exit=$?'
ssh ledgerline-vps 'curl -s http://127.0.0.1:8100/ | grep -c "EMA photo"'
```

Expected:
- `on-chain row = round N's submitted u16 (set)`, every `chain_*` ok, then `INCONCLUSIVE`, `exit=3` (the matched round has sealed photos);
- `1`.

Exit 1: stop and debug.

About 5 days after activation, when cohort 0 has retired and its rounds are published:

```bash
ssh ledgerline-vps 'ls /root/ledgerline/public/anchors/<pool>/reveal/ | wc -l'
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/ledgerline recompute --public /root/ledgerline/public --round <the activation round>; echo exit=$?'
```

Expected:
- `8` reveals;
- every photo document of the activation round is in cohort 0, so the round prints `photo_docs` ok, `photo_means` ok, `MATCH`, `exit=0`.

---

### Task 10: The evidence and the threat model

P7 steps 7–8.

**Files:**
- Modify: `docs/photo-anchors.md`, `README.md`

**Interfaces:**
- Consumes: the outputs of Tasks 8–9.
- Produces: the evidence document and the README threat model.

- [ ] **Step 1: Fill `docs/photo-anchors.md`**

Copy each value from the outputs above. Write "not recorded" for anything not observed.
- **Activation:** round index, `anchor_pool_change`, the Step 2 recompute lines (`anchors`, `anchor_pool_root`, `chain_log_hash`, verdict), the three sha256 sums.
- **Switch:** round index, `formula_change`, the Step 3 EMAs, check_ordering and the what-if verbatim, the Step 5 lines.
- **Reveals:** the date of the first reveal and the count, and the MATCH of the activation round.
- **Recompute:** every published Plan 5 round with its verdict (MATCH or INCONCLUSIVE), first and last index, counts.

- [ ] **Step 2: The README threat model**

Append to `README.md`:

```markdown
## Photo anchors: what they guarantee and what they do not

Every round shows 2 real phone photos of printed documents from a private pool (spec §8),
scored like the synthetic documents, as the `photo` stratum: skill = skill_syn^0.7 ·
skill_photo^0.3 (`v5-syn-photo-llr`). The pool's Merkle root is committed on chain through
the validator's state, and every photo's ground truth and every miner's answer on it are
sealed in the published logs until the document retires, then revealed; `ledgerline
recompute` says INCONCLUSIVE for a sealed round and MATCH after the reveal.

Residual risks:
- **Hand-labelling.** A team that reads an anchor photo by hand and answers it perfectly
  raises only its photo stratum, and only on the 2 anchors of each round: the 0.3 exponent
  bounds the gain, and each photo retires after 20 exposures, so a label is worth at most 20
  documents. The 120-photo pool is small; refreshing it in batches is the mitigation (not
  implemented: pool rotation is deferred).
- **Anchor leakage through the score.** The published per-round mean photo score (and the
  EMA in the post-state) tells a miner how well it did on that round's 2 anchors together. A
  miner varying its answers across exposures can learn its own accuracy on a document before
  it retires. Two documents share each mean, and each photo is shown at most 20 times with
  fresh augmentation; per-field results stay sealed.
- **Leakage through the image.** Every exposure of a photo is the same page. A miner can
  recognise repeats and reuse its own earlier answer; that saves work but earns nothing it
  could not earn by answering again.
- **The operator.** The validator's operator holds the ground truth. A validator that leaked
  it to a miner is not detectable from the logs; the reveal only proves that the truth used
  was the one committed at activation.
```

- [ ] **Step 3: Commit**

```bash
git add docs/photo-anchors.md README.md
git commit -m "docs: photo anchors live on netuid 697; evidence and threat model

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Deferred (and why it is safe to defer)

| Item | Spec | Why it can wait |
|---|---|---|
| Pool rotation (a second batch of photos) | §8 "refreshed in batches" | One 120-photo pool lasts 25 days at 2 per round, past the 2027-01-12 deadline if activated by 2026-12-18. `pool_change` refuses another pool today, by design: rotation needs a rule for retiring the old root in the state and a test that recompute replays the switch. When it comes, it is a new `anchor_pool_change` shape, logged like the first. |
| HEIC in the lock | §8 (phone photos) | The guide asks for JPEG. `pi-heif` installs by hand on the one machine that ingests (D-HEIC). |
| Re-rendering or re-augmenting exposure images in recompute | §7 step 2 | Synthetic images are not re-rendered either (the `images` check is a skip). `image_sha256` of each exposure is logged. The pool images are not published (the public server serves only .json, .gz and .html), so the exposure cannot be rebuilt from public data. Publishing the retired images is a later change to `publish_reveals` and the served suffixes. |
| Hidden-template stratum | §6.3 [V1] | `syn^0.4 · hidden^0.3 · photo^0.3` is a new formula id on the same `stratum_pow`. |
| The simulator with a photo stratum | §13 | v5's mechanism is v4's (pinned by a test), so the §13 clustering tables hold. A photo stratum only changes the skill each cluster gets. |

---

## Self-review

- [ ] **Spec coverage:**
  - §4.2 "6 synthetic and 2 photo anchors", "selected by `seed_i` from the active pool, excluding retired anchors": Tasks 3–4.
  - §4.3 commitments, P4: the root in the committed state (Task 4), checked live in Task 9 Step 2.
  - §6.1–6.3 per-stratum EMA, `skill_syn^0.7 · skill_photo^0.3`, the bootstrap phase (`v4-syn-llr` until the switch): Tasks 4 and 6, switched in Task 9.
  - §7 "ground truth replaced by its hash until the anchor retires, then published", "fully recomputable after that": Tasks 4–5 (sealed results, reveals, INCONCLUSIVE then MATCH).
  - §8 pool, print, 3 photos, Merkle root at activation, 20 exposures, fresh light augmentation, residual risk in the README: Tasks 1–4 and 10.
  - The brief's P1–P8: the decision table; Task 1 runnable alone; the photo guide (3 shots, framing, no other documents, naming and copying).
- [ ] **Interfaces line up:**
  - `apply_pool_change`, `pick(seed, pool, st)` and `expose` are called in that order by `Validator.run_round` (Task 4) and by `_replay_anchors` (Task 5).
  - `exposure_id(seed, image_id)` makes the doc id in `AnchorPool.round_docs` (Task 3) and is checked in `_photo_doc` (Task 5).
  - `seal_digest(salt, entry)` is written by `seal_record` (Task 4) and checked by `_unseal` (Task 5).
  - `truth_commit(salt, truth)` is the leaf's (Task 2), the logged `truth_sha256` (Task 4) and the reveal check (Task 5).
  - `stratum_mean` is `update_round`'s mean, used for `photo_means` (Task 4) and its recompute (Task 5).
- [ ] **No placeholders:** every code step shows the full file or an exact diff against the previous task's state. The only `<...>` values are live outputs a GATE step produces (`<sha>`, `<pool>`, round indices). "not recorded" in the evidence skeleton is the brief's rule for unobserved values.
- [ ] **Tests pin the Review Focus:** 1 → Tasks 4 and 6; 2 → Task 5; 3 → Task 4 (+ the full suite under `ll-round/4`); 4 → Task 6 (+ Task 9 Step 3); 5 → Task 2.
- [ ] **Every VPS write is a GATE:** Task 8 Steps 3, 4 and 5 (Step 5 spends API credit); Task 9 Steps 1 and 4. All other VPS commands are reads.
- [ ] **Increments:** after Task 1, Task 4 and Task 7, the full suite and `ruff check .` pass (run on the scratch worktree of `46bd748`). After Tasks 2, 3, 5 and 6, the task's own tests and the suites they touch pass, and ruff is clean.
