# Ledgerline Plan 7: live statistical copy link, and the copy-detection limits stated

Goal: (1) make the statistical (LLR) copy link fire on testnet netuid 697 with a live adversarial
miner, and (2) state the limits of copy detection honestly in code, simulator and docs.
Source: judge-eye review `.superpowers/sdd/2026-12-12-submission/mechanism-review.md`
(attacks A2, A3, A5; improvements 1 and 2; overclaims §5). Spec:
`docs/superpowers/specs/2026-12-09-ledgerline-design.md` (§7 mechanism integrity, §9 demo adversaries,
§13 simulator). User approved "Làm 1 và 2" on 2026-12-12. Branch `feat/llr-live` from
`docs/submission-pitch` (ceaa982).

## Plan-time decisions
- The live adversary is a new demo miner `noisy`: it relays `vlm` like `copy`, and on about 20% of
  documents (decided by the request id, so the validator and recompute see a stable behaviour;
  raised from 15% by a controller ruling, see the ledger)
  blanks exactly one non-empty header field. Identical answers then cover about 80% of shared
  documents, under the 90% identity threshold, while the copy still repeats every wrong value of
  `vlm` on the other fields, which is what the LLR scores. The review's offline replay of rounds
  100-119 linked such a copy by LLR 33.0 with 41 informative values.
- "Blank" means the scorer's missing value (read `ledgerline/score/fields.py` and `score/llr.py`:
  use exactly the representation the scorer and the LLR treat as an abstention, so the blank scores
  0 and is never counted as a wrong value).
- `ProxyBackend` takes `mode: Literal["copy", "perturb", "noisy"]` instead of `perturb: bool`.
- New program `miner-noisy` on port 8102, wallet `ll-noisy` (own coldkey, hotkey `default`), so
  the link must come from behaviour, not ownership. Ops (key creation, funding, registration,
  env file, supervisord, firewall) are USER GATES done by the controller/user after review, not by
  implementers.
- A replay tool makes the offline evidence reproducible by anyone: `scripts/copy_replay.py`.

## Global Constraints
- Python 3.12, `uv run --offline pytest` and `uv run --offline ruff check .` stay green (CI runs both).
  Set `PYTHONUTF8=1` on Windows.
- No change to scoring, mechanism parameters, formulas, generator or recompute behaviour: the
  deployed validator and every published round must recompute exactly as before.
- Determinism: anything keyed on randomness uses `ledgerline.gen.prng.Stream` keyed by
  `sha256(request_id)` with its own domain string.
- Never print or commit secrets, env files, mnemonics, API keys; never open `ops/`; no ssh; no
  chain transactions; never call `/v1/extract`.
- Docs: plain, specific English; every number comes from a file or a command output recorded with
  its command; no marketing words.
- Stage files by name; commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus
- The noisy miner must not be identity-linked (stay < 90% identical over shared documents) and must
  be LLR-linkable; the replay must use the production clustering code unchanged.
- No behaviour change for existing backends (`copy`, `perturb`).
- Docs must not overclaim; the limits must be stated where the claims are.

### Task 1: `noisy` demo miner and the copy replay tool
Files: `ledgerline/miner/backends/adversarial.py`, `ledgerline/miner/backends/__init__.py`,
tests under `tests/miner/` (follow existing test files for the adversarial backends),
`scripts/copy_replay.py` (+ a small test of its pure strategy functions),
`deploy/supervisord.conf.template`, `deploy/README.md`, `docs/evidence/plan7/replay.md`.

1. `noisy_result(schema_id, request_id, result, rate=0.20)`: with probability `rate` from a
   `Stream(sha256(request_id).digest(), 0, "miner/noisy")`, pick uniformly one header field (schema
   order) whose value is present and non-empty, and blank it (scorer's missing representation).
   Otherwise return the result unchanged (a deep copy is fine). Non-dict results pass through.
   Tests: determinism per request id; over 2,000 synthetic request ids the blank rate is within
   0.20 ± 0.03; exactly one field changes when it fires; only header fields; empty results untouched.
2. `ProxyBackend(mode=...)` replacing `perturb: bool`; `copy` returns the upstream result,
   `perturb` applies `perturb_result`, `noisy` applies `noisy_result(job.schema_id, job.request_id, …)`.
   `BACKENDS` gains `"noisy"`; `make_backend("noisy", …)` builds the proxy with the same upstream
   env as `copy`. Update existing tests that pass `perturb=`.
3. `scripts/copy_replay.py`: reads published round logs (a local `rounds/` directory as `ledgerline
   serve-public` publishes them, or downloads `index.json` + the newest N `round-NNNNNN.json.gz`
   from a base URL, default `https://ledgerline-subnet.vercel.app/data`), injects one synthetic
   hotkey that copies a chosen source hotkey/uid with a strategy `exact | noisy | typo` (typo = one
   character changed in every non-empty text field), and runs the production clustering over the
   window exactly as the validator does (reuse `ledgerline.score` functions; read
   `ledgerline/validator/loop.py` and `ledgerline/recompute.py` for how observations and the window
   are built from logs). Print: the link kinds for the synthetic pair (identity fraction over shared
   docs, LLR value, informative count, linked yes/no) and the clusters. Start from the reviewer's
   prototype `.superpowers/sdd/2026-12-12-submission/simx/logs_probe.py` (copied there) but make it a
   clean CLI with `--source-uid`, `--strategy`, `--rounds`, `--base-url`/`--dir`, `--seed`.
   Strategy functions are pure and unit-tested; the CLI gets one smoke test on a tiny synthetic
   log set if practical (otherwise document why not).
4. Run it on the newest 50 published rounds with source = `vlm` (uid 11) for `noisy`, `typo` and
   `exact`, and record exact commands, the UTC time, the round range and the outputs in
   `docs/evidence/plan7/replay.md`. Expected from the review: `noisy` links by LLR, `exact` links
   by identity, `typo` does not link.
5. Deploy docs (no ops): `[program:miner-noisy]` in the template (port 8102, backend `noisy`,
   env `miner-noisy.env`), `deploy/README.md`: ports list, wallets section (`ll-noisy`), the
   firewall section (extend the `LEDGERLINE-MINERS` rules to cover 8102 as a separate
   `--dport 8102` rule, with the exact add/remove commands), the env-file list, and the E4-style
   check that `noisy` lands in `vlm`'s cluster by an `llr` link.

### Task 2: simulator rows and docs for the copy-detection limits
Files: `ledgerline/sim/experiments.py`, tests under `tests/sim/`, `docs/sim/results.json`,
`docs/sim/results.md` (regenerated with the existing `ledgerline sim` command in `ledgerline/cli.py`;
document the exact command), `README.md`, `docs/checkpoint2.md` (only if it repeats a claim fixed here).

1. Add near-perfect-operator rows to the operator-share experiment: operator per-field error 0.005
   and 0.002 (keep the existing 0.03 rows unchanged), strategies already supported for copies
   (perturbing copies and blank-one-field copies — read `ledgerline/sim/model.py` for the existing
   strategy names and use them; add a blank-one-field strategy to the model only if none exists),
   k ∈ {1, 4, 8}, under the current formula `v4-syn-llr` (and the older formulas only if the table
   already shows them). Seeded and deterministic like the existing rows; tests cover the new rows'
   shape and determinism (quick mode). Regenerate `docs/sim/results.*`.
2. `docs/sim/results.md`: a section "Limit: copies of a near-perfect miner" explaining in plain
   words why (the LLR scores only the source's wrong values; a near-perfect source makes few) with
   the new numbers, and the live-log replay result from Task 1's `docs/evidence/plan7/replay.md`
   (typo copy not linked; noisy copy linked by LLR).
3. `README.md` honesty fixes, at the place each claim is made:
   - the "8 hotkeys as perturbed copies → 0.421" sentence: add the condition (simulator source error
     0.03) and the near-perfect limit with numbers;
   - wherever README says recompute gets "the same weights the validator set on chain" or that
     `--chain` checks the log against the on-chain commitment and weights: say precisely what is
     checked (seed commitment and hash chain link, drand pulse, the weight row the chain holds now)
     and that `chain_log_hash` is skipped for published rounds (the chain keeps only the latest
     commitment) and images are not re-checked;
   - state plainly that the single validator knows every future seed and could leak one to a miner
     (undetectable until honeypot fields exist), and that "no answer" and latency are logged inputs
     recompute cannot verify;
   - call the validator's own `selfcheck` stamps self-attestation, and name the independent recompute
     runs recorded in `docs/` (find them; do not invent);
   - the live LLR status sentence: after deploy it will change; for now write it so it stays true
     ("the statistical link has not fired live yet; a live `noisy` miner is being added, see
     docs/evidence/plan7/replay.md").
   Keep the README's existing structure and line width.
