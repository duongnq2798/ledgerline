# Ledgerline

## Core library (Plan 1)

Deterministic document generator + scorer, no chain dependency.

```bash
uv sync
uv run python scripts/fetch_fonts.py      # bundled OFL fonts (Vietnamese coverage)
uv run playwright install chromium
uv run pytest                              # unit, property, golden and render tests
uv run python scripts/demo_round.py        # render one round into ./out
```

- `ledgerline.gen`: 32-byte seed → 8 documents (3 families × clean/scan/camera) with exact ground truth. The same seed gives byte-identical ground truth on any OS (`tests/golden/truth_v1.json`).
- `ledgerline.score`: typed field comparators (amounts exact, in minor units), Hungarian line-item F1, `doc_acc = 0.65·H + 0.35·F1_rows`, EMA with warm-up, baseline-relative skill, skill³ pool and a mirror of the SDK's u16 quantization (cross-checked against bittensor 11.3.8 in CI: tests/score/test_weights_sdk.py).
- `ledgerline.protocol.caps`: response size/depth/NaN/string/row caps the size and depth caps run before parsing, the string and row caps run after `json.loads`.
