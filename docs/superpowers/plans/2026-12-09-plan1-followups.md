# Plan 1 — carry-forward items for Plans 2 and 3

Collected from the per-task and final whole-branch reviews of `feat/core-library`
(7856523..44b8a38). Everything below was triaged "keep deferred"; none blocks merge.

## Must be handled by Plan 2 (validator / miner wiring)
- Cross-check `quantize_u16` against bittensor 11.3.8 weight conversion (README calls it a mirror until then).
- The validator loop must catch both `ValueError` and `TypeError` from `aggregate` / `weights` and fall back (e.g. reuse the previous weights) instead of skipping an epoch silently.
- Canonicalise miner objects only after `check_response` (it now guarantees valid UTF-8 strings and keys).
- Prove the cross-OS golden claim: green ubuntu CI on `test_golden_truth_unchanged` before merging to main.
- `Renderer`: add a catch-all abort route for non-`ledgerline.invalid` origins and stop the Playwright driver if `__enter__` fails (long-running validator).
- `scripts/fetch_fonts.py`: pin a commit/SHA256 and write atomically (fonts are committed, so low priority).
- Document for miners: amounts are integer minor units (the exported schema still accepts `125000.0`), `country_of_origin` is ISO-2, a leading `#` on ids is ignored.
- Consider `pytest-timeout` so a regex regression fails fast instead of hanging CI.

## Must be handled by Plan 3 (anti-copy / clustering)
- `pool_weights` requires disjoint, transitively merged clusters; overlapping clusters let a copy-set gain extra cubed shares.
- Weight path uses exact integer cubes; revisit libm `pow` determinism if v2 introduces non-integer exponents in `aggregate.skill`.

## Generator fidelity (needs `truth_v2` golden if changed)
- `ma_cqt` draws from the full alphanumeric alphabet (O/0, I/1 confusable on scan/camera tiers).
- VN e-invoice number not zero-padded; no explicit `consumer_sale` view flag.

## Test-hardening nice-to-haves
- Tests for: hoà1 / Ð canon_id, CN/SG/KR tax ids, camera-tier metadata, JPEG quality range, gate-before-`score_rows` for malformed `line_items`, overlapping clusters, per-doc stringy-miner zero.
- `make_golden.py` should write with `newline="\n"`; a single shared projection helper for golden test and script.
- Remove inert `# noqa: TRY004` comments in `aggregate.py` (or enable TRY in ruff).
