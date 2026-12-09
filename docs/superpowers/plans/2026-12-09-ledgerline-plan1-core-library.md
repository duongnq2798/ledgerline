# Ledgerline Plan 1: Core Library (generator + scorer + weights) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the chain-independent core of Ledgerline as a pure-Python package:
- a deterministic, seed-driven document generator (3 families × 3 difficulty tiers, rendered to images);
- a scorer that turns a miner's JSON into a per-document score;
- the scores-to-weights pipeline, including the exact u16 quantization the Bittensor SDK uses.

**Architecture:**
- `ledgerline/gen` turns a 32-byte round seed into documents.
  - Every random draw comes from a SHAKE256 counter stream keyed by (seed, document index, field path), so ground truth is reproducible anywhere.
  - Documents are Jinja2 HTML rendered by headless Chromium (Playwright), then degraded with Pillow.
- `ledgerline/score` holds pure functions: typed field comparators, Hungarian line-item matching, document score, EMA aggregation, baseline-relative skill, and weights.
- Nothing in this plan imports `bittensor`. Chain code is Plan 2.

**Tech Stack:** Python 3.12, uv, pytest + hypothesis, numpy, scipy, jsonschema, Jinja2, rapidfuzz, Pillow, Playwright (Chromium).

**Spec:** `docs/superpowers/specs/2026-12-09-ledgerline-design.md`. Read §1, §2, §5, §6 and §8 before starting.

**Series:** this is Plan 1 of 3.
- **Plan 2 (network to Checkpoint #2):** protocol models + response signing, miners (baseline / VLM / adversarial), validator loop, drand + commitments, round logs, testnet deployment.
- **Plan 3 (trust & product):** clusters + 40% winner pool, recompute CLI, photo anchors, simulator, gateway + leaderboard, ANLS\* reporting.

Each later plan is written after the previous one lands, against real interfaces.

## Global Constraints

- **Python** `>=3.12,<3.13`. It must match the VPS runtime (Python 3.12.3). Use `uv` (installed locally: uv 0.11.8).
- **No `bittensor` imports** anywhere under `ledgerline/gen`, `ledgerline/score` or `ledgerline/protocol`.
- **Amounts** are JSON integers in currency minor units: VND exponent 0; USD/EUR/SGD exponent 2. **Exact match, no tolerance.** A float or string in an amount field makes the whole document invalid.
- **Randomness:**
  - Ground-truth randomness comes only from `ledgerline.gen.prng.Stream`: SHAKE256 over `"ledgerline-prng/1" ‖ seed(32 B) ‖ doc_idx(u64 BE) ‖ len(path)(u32 BE) ‖ path ‖ block(u64 BE)`.
  - The `random` module, Faker and the global numpy RNG are never used.
  - Image noise may use `numpy.random.default_rng(seed_int)` with `seed_int` drawn from a `Stream`.
- **Families:** `commercial_invoice.v1`, `receipt.v1`, `vn_einvoice.v1`. **Tiers:** `clean`, `scan`, `camera`. **K = 8** documents per round. The defective-document rate is 0.10.
- **Field values:**

  | Case | Value |
  |---|---|
  | GT null, prediction null | +1 |
  | GT null, prediction non-null | −1 |
  | GT non-null, prediction null | 0 |
  | Exact match | +1 |
  | Wrong | −1 |
  | Wrong on a critical field | −3 |
  | Text | `2·s − 1`, where `s = max(0, 1 − 2·CER)` |

  Critical fields: `invoice_number`, `issue_date`, `seller.tax_id`, `tax_total`, `total`. Header weight is 2 for critical fields and 1 otherwise.
- **Document score:** `doc_acc = 0.65·H + 0.35·F1_rows`, with `H = max(0, Σw·v / Σw)`. Line items use Hungarian matching with a minimum row similarity of 0.5.
- **Caps:**
  - body ≤ 256 KB;
  - JSON depth ≤ 8;
  - each string ≤ 1024 characters;
  - rows ≤ min(200, 2·n_gt + 10);
  - NaN / Infinity rejected.
- **Aggregation:**
  - `α_n = max(0.1, 1/n)`;
  - `skill_s = max(0, (A_s − A_ref,s)/(1 − A_ref,s))`, and a value ≤ 0.02 becomes 0;
  - formula `v1-syn` is `skill_syn`; `v2-syn-photo` is `syn^0.7 · photo^0.3`;
  - latency multiplier: median over the last 20 rounds; ≤ 8 s → 1.0, linear to 0.95 at 20 s.
- **Weights:** this plan builds only the pool component, `∝ cluster_max_skill³` split equally within each cluster. **u16 quantization must mirror bittensor 11.3.8 `intents/weights.py::normalize`:** max-upscale, Python `round`, drop zeros.
- **Fonts** are bundled OFL fonts under `ledgerline/gen/assets/fonts/` together with their `OFL.txt` files.
- **Git:**
  - Never commit `.env`, `secrets/`, `wallets/` or `ops/` (already in `.gitignore`).
  - Work on branch `feat/core-library`.
  - Every commit message ends with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

The five input classes most likely to bite someone using this library. Each one is pinned by a test in the task named.

1. **A miner returns numbers as strings or floats** (`"1.250.000"`, `1250000.0`). Expected: the document is invalid (score 0) and nothing crashes. Pinned in Task 3 (`test_amount_float_rejected`) and Task 14 (`test_string_amount_invalidates_document`).
2. **Vietnamese text in NFD or old-style tone placement** (`hoà` vs `hòa`, `thuỷ` vs `thủy`), or an empty string meaning "absent". Expected: scored as identical, and an empty string treated as null. Pinned in Task 11 (`test_tone_placement_*`) and Task 12 (`test_empty_string_is_null`).
3. **Hostile response bodies** (50 MB, 100k-deep nesting, `NaN`, 10k rows). Expected: rejected with a reason, with no `RecursionError` escaping and no CPU blow-up. Pinned in Task 15.
4. **A ground-truth value that is not actually printed on the document.** That would make the task impossible and punish honest miners. Expected: every text/id GT field, every line description, and the formatted total and date appear in the rendered HTML. Pinned in Task 8 (`test_ground_truth_is_printed`, all families, 200 seeds).
5. **Line items returned in a different order, or with padding rows.** Expected: order-invariant scoring, with padding lowering precision. Pinned in Task 13 (`test_order_invariant`, `test_spam_rows_lower_precision`).

---

## File Structure

```
pyproject.toml                      project + deps (uv), pytest config
uv.lock                             committed lockfile
.github/workflows/ci.yml            CI: uv sync, playwright install, pytest
ledgerline/__init__.py              __version__
ledgerline/canon.py                 canonical_json, sha256_hex
ledgerline/schemas/__init__.py      re-exports
ledgerline/schemas/registry.py      FieldSpec/SchemaSpec, 3 schemas, json_schema(), validate(), get_path()
ledgerline/gen/__init__.py
ledgerline/gen/prng.py              Stream (SHAKE256 counter stream)
ledgerline/gen/vocab.py             word lists and country data (no randomness)
ledgerline/gen/fmt.py               amount/quantity/date printing styles
ledgerline/gen/entities.py          names, companies, addresses, tax ids, invoice numbers, dates
ledgerline/gen/doc.py               DocPlan, TruthDoc dataclasses
ledgerline/gen/lines.py             line_amount, pct, defect_delta
ledgerline/gen/families/__init__.py BUILDERS registry
ledgerline/gen/families/commercial_invoice.py
ledgerline/gen/families/receipt.py
ledgerline/gen/families/vn_einvoice.py
ledgerline/gen/templates/base.css
ledgerline/gen/templates/commercial_invoice.html.j2
ledgerline/gen/templates/receipt.html.j2
ledgerline/gen/templates/vn_einvoice.html.j2
ledgerline/gen/assets/fonts/        4 .ttf + OFL texts (fetched by script)
ledgerline/gen/render.py            render_html(), Renderer (Playwright), font_pack_hash()
ledgerline/gen/augment.py           augment(png, tier, stream) -> (bytes, mime)
ledgerline/gen/round.py             plan_round(), build_truth(), render_round(), RenderedDoc
ledgerline/score/__init__.py
ledgerline/score/normalize.py       canon_text, canon_id
ledgerline/score/fields.py          field_value, cer
ledgerline/score/lineitems.py       score_rows, RowsResult
ledgerline/score/document.py        score_document, DocScore
ledgerline/score/aggregate.py       ScoreState, update_round, skills, latency_multiplier, state_hash
ledgerline/score/weights.py         pool_weights, quantize_u16
ledgerline/protocol/__init__.py
ledgerline/protocol/caps.py         check_response, CapResult, max_rows
scripts/fetch_fonts.py              download OFL fonts into assets
scripts/make_golden.py              write tests/golden/truth_v1.json
scripts/demo_round.py               render one round to ./out for eyeballing
tests/conftest.py                   renderer fixture, hypothesis profile
tests/test_smoke.py
tests/gen/test_prng.py  test_fmt.py  test_entities.py  test_families.py  test_render.py  test_augment.py  test_round.py
tests/score/test_normalize.py  test_fields.py  test_lineitems.py  test_document.py  test_aggregate.py  test_weights.py
tests/protocol/test_caps.py
tests/test_end_to_end.py            generator -> caps -> scorer -> weights, scripted miners
tests/golden/truth_v1.json
```

---

### Task 1: Project scaffold, CI, canonical JSON

**Files:**
- Create: `pyproject.toml`, `ledgerline/__init__.py`, `ledgerline/canon.py`, `tests/conftest.py`, `tests/test_smoke.py`, `.github/workflows/ci.yml`

**Interfaces:**
- Produces:
  - `ledgerline.__version__: str == "0.1.0"`;
  - `ledgerline.canon.canonical_json(obj) -> bytes`, which gives sorted keys, `ensure_ascii=False`, separators `(",", ":")`, UTF-8, and **raises `ValueError` on NaN or Infinity**;
  - `ledgerline.canon.sha256_hex(data: bytes) -> str`.

- [ ] **Step 1: Create the branch and pin Python**

```bash
git checkout -b feat/core-library
uv python pin 3.12
```

- [ ] **Step 2: Write `pyproject.toml`**

```toml
[project]
name = "ledgerline"
version = "0.1.0"
description = "Ledgerline: a Bittensor subnet for audited document-to-JSON extraction"
readme = "README.md"
requires-python = ">=3.12,<3.13"
license = { text = "MIT" }
dependencies = [
  "numpy>=2.0",
  "scipy>=1.13",
  "jsonschema>=4.23",
  "jinja2>=3.1",
  "rapidfuzz>=3.9",
  "pillow>=10.4",
  "playwright>=1.45",
]

[dependency-groups]
dev = ["pytest>=8.0", "hypothesis>=6.100", "ruff>=0.6"]

[build-system]
requires = ["hatchling>=1.25"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["ledgerline"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "--import-mode=importlib -q"
markers = ["render: needs Playwright Chromium (uv run playwright install chromium)"]

[tool.ruff]
line-length = 100
target-version = "py312"
```

Also create an empty `README.md` containing the single line `# Ledgerline`, because hatchling needs the readme file to exist.

- [ ] **Step 3: Write the failing tests**

`tests/test_smoke.py`:

```python
import math

import pytest

import ledgerline
from ledgerline.canon import canonical_json, sha256_hex


def test_version():
    assert ledgerline.__version__ == "0.1.0"


def test_canonical_json_is_sorted_compact_utf8():
    assert canonical_json({"b": 1, "a": "Đ"}) == '{"a":"Đ","b":1}'.encode("utf-8")


def test_canonical_json_rejects_nan():
    with pytest.raises(ValueError):
        canonical_json({"x": math.nan})


def test_sha256_hex():
    assert sha256_hex(b"") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
```

`tests/conftest.py`:

```python
import pytest
from hypothesis import settings

settings.register_profile("ledgerline", deadline=None, max_examples=60)
settings.load_profile("ledgerline")


@pytest.fixture(scope="session")
def renderer():
    from ledgerline.gen.render import Renderer

    with Renderer() as r:
        yield r
```

- [ ] **Step 4: Install and run the tests to verify they fail**

Run: `uv sync` then `uv run pytest tests/test_smoke.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline'` (or an import error for `canon`).

- [ ] **Step 5: Implement**

`ledgerline/__init__.py`:

```python
"""Ledgerline: a Bittensor subnet for audited document-to-JSON extraction."""

__version__ = "0.1.0"
```

`ledgerline/canon.py`:

```python
"""Canonical serialization shared by the generator, scorer and logs."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(obj: Any) -> bytes:
    """Deterministic JSON bytes: sorted keys, compact, UTF-8, no NaN/Infinity."""
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
```

- [ ] **Step 6: Write CI**

`.github/workflows/ci.yml`:

```yaml
name: ci
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - run: uv python install 3.12
      - run: uv sync --locked
      - run: uv run playwright install --with-deps chromium
      - run: uv run pytest
```

- [ ] **Step 7: Run the tests to verify they pass**

Run: `uv run pytest tests/test_smoke.py -v`
Expected: 4 passed.

- [ ] **Step 8: Commit**

```bash
git add pyproject.toml uv.lock .python-version README.md ledgerline tests .github
git commit -m "chore: project scaffold, CI and canonical JSON" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Deterministic PRNG stream

**Files:**
- Create: `ledgerline/gen/__init__.py` (empty), `ledgerline/gen/prng.py`
- Test: `tests/gen/test_prng.py`

**Interfaces:**
- Produces: `Stream(seed: bytes, doc_idx: int, path: str)` with these methods:
  - `.bytes(n) -> bytes`;
  - `.uint(bound) -> int`, in [0, bound);
  - `.randint(lo, hi) -> int`, inclusive at both ends;
  - `.uniform(lo=0.0, hi=1.0) -> float`;
  - `.chance(p) -> bool`;
  - `.choice(seq)`;
  - `.shuffle(seq) -> list`;
  - `.child(name) -> Stream`, whose path is `f"{path}/{name}"`.

  `Stream` raises `ValueError` unless `len(seed) == 32`.

- [ ] **Step 1: Write the failing tests**

`tests/gen/test_prng.py`:

```python
import hashlib
import struct
from collections import Counter

import pytest

from ledgerline.gen.prng import Stream

SEED = bytes(range(32))


def test_pinned_construction():
    prefix = b"ledgerline-prng/1" + SEED + struct.pack(">Q", 0) + struct.pack(">I", 1) + b"a"
    expected = hashlib.shake_256(prefix + struct.pack(">Q", 0)).digest(64)[:16]
    assert Stream(SEED, 0, "a").bytes(16) == expected


def test_chunked_reads_equal_one_read():
    s = Stream(SEED, 0, "a")
    assert s.bytes(10) + s.bytes(150) == Stream(SEED, 0, "a").bytes(160)


def test_independent_by_doc_and_path():
    base = Stream(SEED, 0, "x").bytes(32)
    assert Stream(SEED, 1, "x").bytes(32) != base
    assert Stream(SEED, 0, "y").bytes(32) != base
    assert Stream(bytes(32), 0, "x").bytes(32) != base


def test_child_path():
    assert Stream(SEED, 3, "a").child("b").bytes(8) == Stream(SEED, 3, "a/b").bytes(8)


def test_uint_range_and_uniformity():
    s = Stream(SEED, 0, "u")
    counts = Counter(s.uint(6) for _ in range(6000))
    assert set(counts) == set(range(6))
    assert all(850 < c < 1150 for c in counts.values())


def test_randint_inclusive():
    s = Stream(SEED, 0, "r")
    values = {s.randint(3, 5) for _ in range(300)}
    assert values == {3, 4, 5}


def test_uniform_bounds():
    s = Stream(SEED, 0, "f")
    xs = [s.uniform(-2.0, 3.0) for _ in range(2000)]
    assert min(xs) >= -2.0 and max(xs) < 3.0


def test_shuffle_is_permutation_and_deterministic():
    a = Stream(SEED, 0, "s").shuffle(list(range(20)))
    b = Stream(SEED, 0, "s").shuffle(list(range(20)))
    assert a == b and sorted(a) == list(range(20)) and a != list(range(20))


def test_rejects_bad_seed():
    with pytest.raises(ValueError):
        Stream(b"short", 0, "a")


def test_uint_rejects_nonpositive():
    with pytest.raises(ValueError):
        Stream(SEED, 0, "a").uint(0)
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/gen/test_prng.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.gen.prng'`.

- [ ] **Step 3: Implement `ledgerline/gen/prng.py`**

```python
"""SHAKE256 counter streams: the only source of randomness for ground truth.

Each (seed, doc_idx, path) names an independent stream, so recomputing one field
never depends on how many draws other fields made. There is no stateful PRNG
across fields, which closes MT19937-style state recovery.
"""

from __future__ import annotations

import hashlib
import struct
from typing import Sequence, TypeVar

T = TypeVar("T")
_DOMAIN = b"ledgerline-prng/1"
_BLOCK = 64


class Stream:
    __slots__ = ("_seed", "_doc_idx", "_path", "_prefix", "_block", "_buf")

    def __init__(self, seed: bytes, doc_idx: int, path: str) -> None:
        if not isinstance(seed, (bytes, bytearray)) or len(seed) != 32:
            raise ValueError("seed must be exactly 32 bytes")
        if doc_idx < 0:
            raise ValueError("doc_idx must be >= 0")
        raw_path = path.encode("utf-8")
        self._seed = bytes(seed)
        self._doc_idx = doc_idx
        self._path = path
        self._prefix = (
            _DOMAIN
            + self._seed
            + struct.pack(">Q", doc_idx)
            + struct.pack(">I", len(raw_path))
            + raw_path
        )
        self._block = 0
        self._buf = b""

    def bytes(self, n: int) -> bytes:
        while len(self._buf) < n:
            block = struct.pack(">Q", self._block)
            self._buf += hashlib.shake_256(self._prefix + block).digest(_BLOCK)
            self._block += 1
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def uint(self, bound: int) -> int:
        """Uniform integer in [0, bound), unbiased (rejection sampling)."""
        if bound <= 0:
            raise ValueError("bound must be > 0")
        nbytes = (bound.bit_length() + 7) // 8 + 1
        space = 256**nbytes
        limit = space - (space % bound)
        while True:
            x = int.from_bytes(self.bytes(nbytes), "big")
            if x < limit:
                return x % bound

    def randint(self, lo: int, hi: int) -> int:
        """Uniform integer in [lo, hi] (inclusive)."""
        if hi < lo:
            raise ValueError("hi < lo")
        return lo + self.uint(hi - lo + 1)

    def uniform(self, lo: float = 0.0, hi: float = 1.0) -> float:
        x = int.from_bytes(self.bytes(7), "big") >> 3  # 53 random bits
        return lo + (hi - lo) * (x / float(1 << 53))

    def chance(self, p: float) -> bool:
        return self.uniform() < p

    def choice(self, seq: Sequence[T]) -> T:
        if len(seq) == 0:
            raise ValueError("choice from empty sequence")
        return seq[self.uint(len(seq))]

    def shuffle(self, seq: Sequence[T]) -> list[T]:
        out = list(seq)
        for i in range(len(out) - 1, 0, -1):
            j = self.uint(i + 1)
            out[i], out[j] = out[j], out[i]
        return out

    def child(self, name: str) -> "Stream":
        return Stream(self._seed, self._doc_idx, f"{self._path}/{name}")
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/gen/test_prng.py -v`
Expected: 10 passed.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/gen tests/gen/test_prng.py
git commit -m "feat(gen): SHAKE256 counter streams for deterministic ground truth" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Schemas registry, JSON Schema and strict validation

**Files:**
- Create: `ledgerline/schemas/__init__.py`, `ledgerline/schemas/registry.py`
- Test: `tests/schemas/test_registry.py`

**Interfaces:**
- Produces:
  - `FieldSpec(path: str, type: FieldType, critical: bool = False, enum: tuple[str, ...] = (), casefold: bool = False)`, frozen.
  - `SchemaSpec(schema_id: str, header: tuple[FieldSpec, ...], line: tuple[FieldSpec, ...])`, frozen.
  - `SCHEMA_IDS: tuple[str, ...]` = `("commercial_invoice.v1", "receipt.v1", "vn_einvoice.v1")`.
  - `get_schema(schema_id) -> SchemaSpec`; an unknown id raises `KeyError`.
  - `json_schema(schema_id) -> dict` (draft 2020-12).
  - `validate(schema_id, obj) -> list[str]`; an empty list means valid.
  - `get_path(obj, "seller.name") -> Any | None`.
  - Constants: `INCOTERMS`, `PAYMENT_METHODS`, `VN_TAX_RATES`, `CURRENCY_EXP` (`{"VND": 0, "USD": 2, "EUR": 2, "SGD": 2}`).
- Line field paths are flat keys inside each row. Header paths use a dot for nesting (`seller.name` → `{"seller": {"name": ...}}`).
- Missing keys are allowed and mean null. Unknown keys are **not** allowed.

- [ ] **Step 1: Write the failing tests**

`tests/schemas/test_registry.py`:

```python
import pytest

from ledgerline.schemas import SCHEMA_IDS, get_path, get_schema, json_schema, validate

GOOD_CI = {
    "invoice_number": "CI-2026-00042",
    "issue_date": "2026-03-05",
    "currency": "USD",
    "seller": {"name": "Pacific Trading Ltd.", "address": "1 Robinson Road", "tax_id": "201912345K"},
    "buyer": {"name": "Atlas Foods LLC", "address": "9 Pine St", "tax_id": None},
    "incoterms": "FOB",
    "port_of_loading": "Singapore",
    "port_of_discharge": "Los Angeles",
    "country_of_origin": "SG",
    "subtotal": 125000,
    "tax_total": 0,
    "total": 125000,
    "arithmetic_consistent": True,
    "line_items": [
        {"description": "Cotton T-shirts, knitted", "hs_code": "6109.10", "quantity": 500,
         "unit_price": 250, "amount": 125000}
    ],
}


def test_three_schemas_registered():
    assert SCHEMA_IDS == ("commercial_invoice.v1", "receipt.v1", "vn_einvoice.v1")
    for sid in SCHEMA_IDS:
        spec = get_schema(sid)
        assert spec.schema_id == sid
        crit = {f.path for f in spec.header if f.critical}
        assert {"invoice_number", "issue_date", "seller.tax_id", "tax_total", "total"} <= crit


def test_unknown_schema():
    with pytest.raises(KeyError):
        get_schema("nope.v1")


def test_good_document_validates():
    assert validate("commercial_invoice.v1", GOOD_CI) == []


def test_missing_keys_are_allowed():
    assert validate("commercial_invoice.v1", {"total": 5}) == []


def test_unknown_key_rejected():
    errs = validate("commercial_invoice.v1", {**GOOD_CI, "notes": "hi"})
    assert errs and "notes" in errs[0]


def test_amount_float_rejected():
    errs = validate("commercial_invoice.v1", {**GOOD_CI, "total": 125000.0})
    assert any("total" in e and "integer" in e for e in errs)


def test_amount_string_rejected():
    assert validate("commercial_invoice.v1", {**GOOD_CI, "total": "125000"})


def test_amount_bool_rejected():
    assert validate("commercial_invoice.v1", {**GOOD_CI, "subtotal": True})


def test_line_amount_float_rejected():
    bad = {**GOOD_CI, "line_items": [{**GOOD_CI["line_items"][0], "amount": 1.5}]}
    assert any("line_items/0/amount" in e for e in validate("commercial_invoice.v1", bad))


def test_bad_date_pattern_rejected():
    assert validate("commercial_invoice.v1", {**GOOD_CI, "issue_date": "05/03/2026"})


def test_enum_rejected():
    assert validate("commercial_invoice.v1", {**GOOD_CI, "incoterms": "XYZ"})


def test_too_many_rows_rejected():
    rows = [GOOD_CI["line_items"][0]] * 201
    assert validate("commercial_invoice.v1", {**GOOD_CI, "line_items": rows})


def test_non_object_rejected():
    assert validate("receipt.v1", ["not", "an", "object"])


def test_get_path():
    assert get_path(GOOD_CI, "seller.name") == "Pacific Trading Ltd."
    assert get_path(GOOD_CI, "buyer.tax_id") is None
    assert get_path(GOOD_CI, "nothing.here") is None
    assert get_path({"seller": None}, "seller.name") is None


def test_json_schema_shape():
    js = json_schema("vn_einvoice.v1")
    assert js["$schema"].endswith("2020-12/schema")
    assert js["properties"]["seller"]["properties"]["tax_id"]["type"] == ["string", "null"]
    assert js["properties"]["line_items"]["items"]["properties"]["tax_rate"]["enum"][-1] is None
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/schemas -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.schemas'`.

- [ ] **Step 3: Implement `ledgerline/schemas/registry.py`**

```python
"""Field-level schema definitions: the single source of truth for gen, score and miners."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal

from jsonschema import Draft202012Validator

FieldType = Literal["amount", "quantity", "date", "id", "enum", "text", "bool"]

INCOTERMS = ("EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP")
PAYMENT_METHODS = ("cash", "card", "bank_transfer", "e_wallet")
VN_TAX_RATES = ("0", "5", "8", "10", "KCT", "KKKNT")
CURRENCY_EXP = {"VND": 0, "USD": 2, "EUR": 2, "SGD": 2}
MAX_ROWS = 200
MAX_STR = 1024


@dataclass(frozen=True)
class FieldSpec:
    path: str
    type: FieldType
    critical: bool = False
    enum: tuple[str, ...] = ()
    casefold: bool = False


@dataclass(frozen=True)
class SchemaSpec:
    schema_id: str
    header: tuple[FieldSpec, ...]
    line: tuple[FieldSpec, ...]


def _party(prefix: str) -> tuple[FieldSpec, ...]:
    return (
        FieldSpec(f"{prefix}.name", "text", casefold=True),
        FieldSpec(f"{prefix}.tax_id", "id", critical=(prefix == "seller")),
        FieldSpec(f"{prefix}.address", "text"),
    )


_DOC_ID = (
    FieldSpec("invoice_number", "id", critical=True),
    FieldSpec("issue_date", "date", critical=True),
    FieldSpec("currency", "id"),
)
_TOTALS = (
    FieldSpec("subtotal", "amount"),
    FieldSpec("tax_total", "amount", critical=True),
    FieldSpec("total", "amount", critical=True),
    FieldSpec("arithmetic_consistent", "bool"),
)

_SCHEMAS: dict[str, SchemaSpec] = {
    "commercial_invoice.v1": SchemaSpec(
        "commercial_invoice.v1",
        header=_DOC_ID
        + _party("seller")
        + _party("buyer")
        + (
            FieldSpec("incoterms", "enum", enum=INCOTERMS),
            FieldSpec("port_of_loading", "text"),
            FieldSpec("port_of_discharge", "text"),
            FieldSpec("country_of_origin", "id"),
        )
        + _TOTALS,
        line=(
            FieldSpec("description", "text"),
            FieldSpec("hs_code", "id"),
            FieldSpec("quantity", "quantity"),
            FieldSpec("unit_price", "amount"),
            FieldSpec("amount", "amount"),
        ),
    ),
    "receipt.v1": SchemaSpec(
        "receipt.v1",
        header=_DOC_ID
        + _party("seller")
        + (FieldSpec("payment_method", "enum", enum=PAYMENT_METHODS),)
        + _TOTALS,
        line=(
            FieldSpec("description", "text"),
            FieldSpec("quantity", "quantity"),
            FieldSpec("unit_price", "amount"),
            FieldSpec("amount", "amount"),
        ),
    ),
    "vn_einvoice.v1": SchemaSpec(
        "vn_einvoice.v1",
        header=(FieldSpec("ky_hieu", "id"),)
        + _DOC_ID
        + (FieldSpec("ma_cqt", "id"),)
        + _party("seller")
        + _party("buyer")
        + _TOTALS,
        line=(
            FieldSpec("description", "text"),
            FieldSpec("unit", "text"),
            FieldSpec("quantity", "quantity"),
            FieldSpec("unit_price", "amount"),
            FieldSpec("amount", "amount"),
            FieldSpec("tax_rate", "enum", enum=VN_TAX_RATES),
        ),
    ),
}
SCHEMA_IDS: tuple[str, ...] = tuple(_SCHEMAS)


def get_schema(schema_id: str) -> SchemaSpec:
    return _SCHEMAS[schema_id]


_TYPE_SCHEMA: dict[str, dict[str, Any]] = {
    "amount": {"type": ["integer", "null"]},
    "quantity": {"type": ["number", "null"]},
    "date": {"type": ["string", "null"], "pattern": r"^\d{4}-\d{2}-\d{2}$"},
    "id": {"type": ["string", "null"], "maxLength": MAX_STR},
    "text": {"type": ["string", "null"], "maxLength": MAX_STR},
    "bool": {"type": ["boolean", "null"]},
}


def _prop(f: FieldSpec) -> dict[str, Any]:
    if f.type == "enum":
        return {"enum": [*f.enum, None]}
    return dict(_TYPE_SCHEMA[f.type])


@lru_cache(maxsize=None)
def _json_schema_cached(schema_id: str) -> dict[str, Any]:
    spec = get_schema(schema_id)
    root: dict[str, Any] = {"type": "object", "additionalProperties": False, "properties": {}}
    for f in spec.header:
        node = root
        *parents, leaf = f.path.split(".")
        for p in parents:
            node = node["properties"].setdefault(
                p, {"type": ["object", "null"], "additionalProperties": False, "properties": {}}
            )
        node["properties"][leaf] = _prop(f)
    root["properties"]["line_items"] = {
        "type": ["array", "null"],
        "maxItems": MAX_ROWS,
        "items": {
            "type": "object",
            "additionalProperties": False,
            "properties": {f.path: _prop(f) for f in spec.line},
        },
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"urn:ledgerline:schema:{schema_id}",
        **root,
    }


def json_schema(schema_id: str) -> dict[str, Any]:
    import copy

    return copy.deepcopy(_json_schema_cached(schema_id))


@lru_cache(maxsize=None)
def _validator(schema_id: str) -> Draft202012Validator:
    return Draft202012Validator(_json_schema_cached(schema_id))


def get_path(obj: Any, path: str) -> Any:
    node = obj
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _strict(f: FieldSpec, value: Any, where: str) -> list[str]:
    if value is None:
        return []
    if f.type == "amount" and (isinstance(value, bool) or not isinstance(value, int)):
        return [f"{where}: amount must be a JSON integer in minor units"]
    if f.type == "quantity" and (isinstance(value, bool) or not isinstance(value, (int, float))):
        return [f"{where}: quantity must be a JSON number"]
    return []


def validate(schema_id: str, obj: Any) -> list[str]:
    spec = get_schema(schema_id)
    errors = [
        f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
        for e in _validator(schema_id).iter_errors(obj)
    ]
    if errors:
        return errors
    for f in spec.header:
        errors += _strict(f, get_path(obj, f.path), f.path)
    for i, row in enumerate(obj.get("line_items") or []):
        for f in spec.line:
            errors += _strict(f, row.get(f.path), f"line_items/{i}/{f.path}")
    return errors
```

`ledgerline/schemas/__init__.py`:

```python
from .registry import (
    CURRENCY_EXP,
    INCOTERMS,
    PAYMENT_METHODS,
    SCHEMA_IDS,
    VN_TAX_RATES,
    FieldSpec,
    SchemaSpec,
    get_path,
    get_schema,
    json_schema,
    validate,
)

__all__ = [
    "CURRENCY_EXP", "INCOTERMS", "PAYMENT_METHODS", "SCHEMA_IDS", "VN_TAX_RATES",
    "FieldSpec", "SchemaSpec", "get_path", "get_schema", "json_schema", "validate",
]
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/schemas -v`
Expected: 15 passed.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/schemas tests/schemas
git commit -m "feat(schemas): field registry, JSON Schema and strict validation" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Vocabulary, formatting styles and entity generators

**Files:**
- Create: `ledgerline/gen/vocab.py`, `ledgerline/gen/fmt.py`, `ledgerline/gen/entities.py`
- Test: `tests/gen/test_fmt.py`, `tests/gen/test_entities.py`

**Interfaces:**
- Consumes: `Stream` (Task 2) and `CURRENCY_EXP` (Task 3).
- Produces, in `fmt`:
  - `format_amount(minor: int, currency: str, style: str) -> str`, with styles `vn_dot`, `vn_comma`, `en`, `eu`, `plain`;
  - `format_qty(q_milli: int, style: str) -> str`, with styles `en` and `vn`;
  - `qty_value(q_milli: int) -> int | float`;
  - `format_date(d: date, style: str) -> str`, with styles `iso`, `dmy_slash`, `mdy_slash`, `vn_long`, `en_long`, `dmy_mon`.
- Produces, in `entities`:
  - `random_date(s) -> date` (2025-01-01 … 2026-12-31);
  - `vn_person(s)`, `vn_company(s)`, `vn_address(s)`, `vn_tax_id(s)`;
  - `en_company(s)`, `en_address(s, cc)`, `foreign_tax_id(s, cc)`;
  - `tax_label(cc)`, `country_name(cc)`, `port_of(cc)`;
  - `invoice_no(s, kind: str, year: int) -> str`, with kinds `ci`, `rc_vn`, `rc_en`, `saas`.

  Each takes a `Stream` and returns `str`. Country codes are `VN CN SG KR JP US DE`.

- [ ] **Step 1: Write the failing tests**

`tests/gen/test_fmt.py`:

```python
from datetime import date

import pytest

from ledgerline.gen.fmt import format_amount, format_date, format_qty, qty_value


@pytest.mark.parametrize(
    "minor,cur,style,out",
    [
        (1250000, "VND", "vn_dot", "1.250.000"),
        (1250000, "VND", "vn_comma", "1,250,000"),
        (999, "VND", "vn_dot", "999"),
        (123456, "USD", "en", "1,234.56"),
        (123456, "USD", "eu", "1.234,56"),
        (123456, "USD", "plain", "1234.56"),
        (5, "USD", "en", "0.05"),
        (0, "EUR", "en", "0.00"),
        (100000000, "SGD", "en", "1,000,000.00"),
    ],
)
def test_format_amount(minor, cur, style, out):
    assert format_amount(minor, cur, style) == out


@pytest.mark.parametrize(
    "q,style,out",
    [(2500, "en", "2.5"), (3000, "en", "3"), (1250, "vn", "1,25"), (12345678, "en", "12345.678")],
)
def test_format_qty(q, style, out):
    assert format_qty(q, style) == out


def test_qty_value():
    assert qty_value(3000) == 3 and isinstance(qty_value(3000), int)
    assert qty_value(2500) == 2.5


@pytest.mark.parametrize(
    "style,out",
    [
        ("iso", "2026-03-05"),
        ("dmy_slash", "05/03/2026"),
        ("mdy_slash", "03/05/2026"),
        ("vn_long", "Ngày 05 tháng 03 năm 2026"),
        ("en_long", "March 5, 2026"),
        ("dmy_mon", "05-Mar-2026"),
    ],
)
def test_format_date(style, out):
    assert format_date(date(2026, 3, 5), style) == out


def test_unknown_styles_raise():
    with pytest.raises(ValueError):
        format_amount(1, "USD", "weird")
    with pytest.raises(ValueError):
        format_date(date(2026, 1, 1), "weird")
```

`tests/gen/test_entities.py`:

```python
import re
import unicodedata

from ledgerline.gen import entities as E
from ledgerline.gen.prng import Stream

SEED = bytes(range(32))


def S(p):
    return Stream(SEED, 0, p)


def test_deterministic():
    assert E.vn_company(S("a")) == E.vn_company(S("a"))
    assert E.en_address(S("b"), "SG") == E.en_address(S("b"), "SG")


def test_vn_text_is_nfc():
    for i in range(50):
        s = Stream(SEED, i, "vn")
        for value in (E.vn_person(s), E.vn_company(s), E.vn_address(s)):
            assert unicodedata.is_normalized("NFC", value)


def test_tax_id_formats():
    for i in range(50):
        assert re.fullmatch(r"\d{10}(-\d{3})?", E.vn_tax_id(Stream(SEED, i, "t")))
        assert re.fullmatch(r"DE\d{9}", E.foreign_tax_id(Stream(SEED, i, "d"), "DE"))
        assert re.fullmatch(r"\d{2}-\d{7}", E.foreign_tax_id(Stream(SEED, i, "u"), "US"))
        assert re.fullmatch(r"T\d{13}", E.foreign_tax_id(Stream(SEED, i, "j"), "JP"))


def test_random_date_range():
    for i in range(200):
        d = E.random_date(Stream(SEED, i, "date"))
        assert 2025 <= d.year <= 2026


def test_invoice_no_kinds():
    for kind in ("ci", "rc_vn", "rc_en", "saas"):
        assert E.invoice_no(S(kind), kind, 2026)


def test_country_helpers():
    assert E.country_name("VN") == "Vietnam"
    assert E.port_of("SG") == "Singapore"
    assert E.tax_label("US") == "EIN"
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/gen/test_fmt.py tests/gen/test_entities.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `ledgerline/gen/vocab.py`**

```python
"""Static vocabulary. No randomness here: entities.py draws from these lists."""

VN_SURNAMES = ("Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng",
               "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý")
VN_MIDDLE = ("Văn", "Thị", "Hữu", "Đức", "Minh", "Thanh", "Ngọc", "Quang", "Thu", "Hoàng")
VN_GIVEN = ("An", "Bình", "Châu", "Dũng", "Giang", "Hà", "Hải", "Hạnh", "Hiếu", "Hòa", "Hùng",
            "Hương", "Khánh", "Lan", "Linh", "Long", "Mai", "Nam", "Nga", "Phong", "Phúc", "Quân",
            "Sơn", "Tâm", "Thảo", "Trang", "Tuấn", "Việt", "Yến", "Thủy")
VN_COMPANY_FORMS = ("Công ty TNHH", "Công ty Cổ phần", "Công ty TNHH MTV", "Doanh nghiệp tư nhân")
VN_INDUSTRIES = ("Thương mại", "Dịch vụ", "Xây dựng", "Thực phẩm", "Logistics", "Công nghệ",
                 "Vận tải", "Xuất nhập khẩu", "Dược phẩm", "May mặc")
VN_BRANDS = ("Thành Đạt", "Phú Hưng", "Minh Long", "Sao Việt", "Hòa Bình", "Đại Phát", "An Khang",
             "Tân Tiến", "Hưng Thịnh", "Kim Long", "Việt Hoàng", "Nam Á", "Thuỷ Tiên")
VN_SHOP_PREFIX = ("Cửa hàng", "Tạp hóa", "Quán", "Siêu thị mini", "Nhà thuốc")
VN_STREETS = ("Lê Lợi", "Nguyễn Huệ", "Trần Hưng Đạo", "Hai Bà Trưng", "Lý Thường Kiệt",
              "Điện Biên Phủ", "Cách Mạng Tháng Tám", "Võ Văn Tần", "Nguyễn Trãi", "Phan Đình Phùng",
              "Lê Duẩn", "Hoàng Diệu")
VN_WARDS = ("Phường Bến Thành", "Phường Sài Gòn", "Phường Tân Định", "Phường Hoàn Kiếm",
            "Phường Ba Đình", "Phường Hải Châu", "Phường Ninh Kiều", "Xã Bình Chánh",
            "Phường Thủ Dầu Một", "Phường Biên Hòa")
VN_PROVINCES = ("TP. Hồ Chí Minh", "TP. Hà Nội", "TP. Đà Nẵng", "TP. Hải Phòng", "TP. Cần Thơ",
                "Tỉnh Đồng Nai", "Tỉnh Bắc Ninh")

EN_BRAND_A = ("Pacific", "Golden", "Northern", "Silverline", "Harbor", "Atlas", "Evergreen",
              "Summit", "Bluewater", "Crescent", "Redwood", "Orion")
EN_BRAND_B = ("Trading", "Logistics", "Textiles", "Electronics", "Industries", "Foods",
              "Components", "Supply", "Manufacturing", "Commodities")
EN_SUFFIX = ("Ltd.", "LLC", "Co., Ltd.", "Inc.", "Pte. Ltd.", "GmbH")
EN_SHOP_PREFIX = ("Corner", "Daily", "Metro", "Main Street", "Parkside")

COUNTRIES = {
    "VN": {"name": "Vietnam", "port": "Ho Chi Minh City (Cat Lai)", "tax_label": "Tax code",
           "cities": (("Ho Chi Minh City", "700000"), ("Hanoi", "100000"), ("Haiphong", "180000")),
           "streets": ("Nguyen Hue Blvd", "Le Loi St", "Tran Hung Dao St", "Vo Van Kiet Ave")},
    "CN": {"name": "China", "port": "Shenzhen (Yantian)", "tax_label": "USCC",
           "cities": (("Shenzhen, Guangdong", "518000"), ("Ningbo, Zhejiang", "315000"),
                      ("Guangzhou, Guangdong", "510000")),
           "streets": ("Shennan Road", "Zhongshan Road", "Jiefang Road", "Huangpu Avenue")},
    "SG": {"name": "Singapore", "port": "Singapore", "tax_label": "UEN",
           "cities": (("Singapore", "049315"), ("Singapore", "228208")),
           "streets": ("Robinson Road", "Orchard Road", "Tanjong Pagar Road", "Jurong Port Road")},
    "KR": {"name": "South Korea", "port": "Busan", "tax_label": "BRN",
           "cities": (("Busan", "48939"), ("Seoul", "04524")),
           "streets": ("Jungang-daero", "Teheran-ro", "Haeun-daero")},
    "JP": {"name": "Japan", "port": "Yokohama", "tax_label": "Registration No.",
           "cities": (("Osaka", "530-0001"), ("Yokohama", "231-0002")),
           "streets": ("Umeda 2-chome", "Minatomirai 3-chome", "Honcho 4-chome")},
    "US": {"name": "United States", "port": "Los Angeles", "tax_label": "EIN",
           "cities": (("Los Angeles, CA", "90012"), ("Long Beach, CA", "90802"),
                      ("Seattle, WA", "98104")),
           "streets": ("W 7th St", "Ocean Blvd", "Pine St", "Harbor Ave")},
    "DE": {"name": "Germany", "port": "Hamburg", "tax_label": "VAT ID",
           "cities": (("Hamburg", "20457"), ("Bremen", "28195")),
           "streets": ("Am Sandtorkai", "Hafenstrasse", "Steinstrasse")},
}

# (description, HS code, unit, (min unit price, max unit price) in minor units)
TRADE_GOODS = (
    ("Cotton T-shirts, knitted", "6109.10", "pcs", (180, 650)),
    ("Men's denim trousers", "6203.42", "pcs", (600, 1800)),
    ("Frozen shrimp, peeled and deveined", "0306.17", "kg", (700, 1600)),
    ("Robusta coffee beans, green", "0901.11", "kg", (250, 520)),
    ("Cashew nuts, shelled W320", "0801.32", "kg", (600, 1100)),
    ("Wooden dining chairs", "9401.61", "pcs", (2500, 8000)),
    ("LED panel lights 40W", "9405.11", "pcs", (450, 1500)),
    ("Lithium-ion battery packs 48V", "8507.60", "sets", (9000, 30000)),
    ("Nitrile examination gloves", "4015.19", "cartons", (1800, 4200)),
    ("Stainless steel kitchen sinks", "7324.10", "pcs", (2200, 7500)),
    ("Jasmine rice, 5% broken", "1006.30", "MT", (48000, 72000)),
    ("Polyester filament yarn 150D", "5402.33", "kg", (120, 260)),
    ("Ceramic floor tiles 60x60 cm", "6907.21", "cartons", (700, 1600)),
    ("Bicycle tires 26 inch", "4011.50", "pcs", (250, 900)),
    ("Phone cases, TPU", "3926.90", "pcs", (40, 180)),
)

VN_RECEIPT_ITEMS = (
    ("Cà phê sữa đá", 29000), ("Bạc xỉu", 32000), ("Trà đào cam sả", 45000),
    ("Bánh mì thịt nướng", 25000), ("Phở bò tái", 55000), ("Cơm tấm sườn bì chả", 50000),
    ("Nước suối 500ml", 8000), ("Sữa tươi tiệt trùng 1L", 32000),
    ("Giấy in A4 70gsm (ram)", 68000), ("Bút bi xanh (hộp 20 cây)", 60000),
    ("Nước rửa chén 750ml", 38000), ("Gạo ST25 túi 5kg", 180000),
    ("Trứng gà (vỉ 10 quả)", 35000), ("Khăn giấy hộp", 22000), ("Pin AA (vỉ 4 viên)", 48000),
)
EN_RECEIPT_ITEMS = (
    ("Americano", 450), ("Latte, oat milk", 575), ("Bagel with cream cheese", 395),
    ("Turkey sandwich", 895), ("Bottled water", 199), ("Printer paper, letter (ream)", 1299),
    ("USB-C cable, 1 m", 1499), ("Ballpoint pens (12-pack)", 649), ("AA batteries (4-pack)", 799),
    ("Paper towels", 499),
)
SAAS_ITEMS = (
    ("Team plan - monthly subscription", 4900), ("Additional seats", 1200),
    ("Cloud storage add-on, 1 TB", 999), ("API usage overage (per 1,000 calls)", 150),
    ("Premium support - monthly", 19900), ("Domain renewal, 1 year", 1599),
)
# (description, unit, unit price VND)
VN_EINVOICE_GOODS = (
    ("Thép cuộn cán nóng", "tấn", 15500000), ("Xi măng PCB40", "bao", 92000),
    ("Dịch vụ vận chuyển nội địa", "chuyến", 3500000), ("Máy in laser đen trắng", "cái", 4250000),
    ("Giấy A4 70gsm", "ram", 68000), ("Dịch vụ tư vấn kế toán", "tháng", 5000000),
    ("Bàn làm việc gỗ công nghiệp", "cái", 1850000), ("Dầu nhớt động cơ 4L", "can", 420000),
    ("Phần mềm quản lý bán hàng (bản quyền 1 năm)", "gói", 6000000),
    ("Ống nhựa PVC D90", "mét", 56000),
)
```

- [ ] **Step 4: Implement `ledgerline/gen/fmt.py`**

```python
"""How values are *printed* on documents. Ground truth never depends on these strings."""

from __future__ import annotations

from datetime import date

from ..schemas import CURRENCY_EXP

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")
_SEPS = {
    "vn_dot": (".", ","),
    "vn_comma": (",", "."),
    "en": (",", "."),
    "eu": (".", ","),
    "plain": ("", "."),
}


def _group(digits: str, sep: str) -> str:
    if not sep:
        return digits
    parts = []
    while len(digits) > 3:
        parts.insert(0, digits[-3:])
        digits = digits[:-3]
    parts.insert(0, digits)
    return sep.join(parts)


def format_amount(minor: int, currency: str, style: str) -> str:
    if style not in _SEPS:
        raise ValueError(f"unknown amount style {style!r}")
    thousands, decimal = _SEPS[style]
    exp = CURRENCY_EXP[currency]
    sign = "-" if minor < 0 else ""
    minor = abs(minor)
    if exp == 0:
        return sign + _group(str(minor), thousands)
    whole, frac = divmod(minor, 10**exp)
    return sign + _group(str(whole), thousands) + decimal + str(frac).zfill(exp)


def format_qty(q_milli: int, style: str) -> str:
    if style not in ("en", "vn"):
        raise ValueError(f"unknown quantity style {style!r}")
    whole, frac = divmod(q_milli, 1000)
    frac_s = str(frac).zfill(3).rstrip("0")
    return str(whole) + (("," if style == "vn" else ".") + frac_s if frac_s else "")


def qty_value(q_milli: int) -> int | float:
    return q_milli // 1000 if q_milli % 1000 == 0 else q_milli / 1000


def format_date(d: date, style: str) -> str:
    if style == "iso":
        return d.isoformat()
    if style == "dmy_slash":
        return f"{d.day:02d}/{d.month:02d}/{d.year}"
    if style == "mdy_slash":
        return f"{d.month:02d}/{d.day:02d}/{d.year}"
    if style == "vn_long":
        return f"Ngày {d.day:02d} tháng {d.month:02d} năm {d.year}"
    if style == "en_long":
        return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"
    if style == "dmy_mon":
        return f"{d.day:02d}-{MONTHS[d.month - 1][:3]}-{d.year}"
    raise ValueError(f"unknown date style {style!r}")
```

- [ ] **Step 5: Implement `ledgerline/gen/entities.py`**

```python
"""Fake but plausible entities, drawn only from Stream (deterministic)."""

from __future__ import annotations

from datetime import date, timedelta

from . import vocab as V
from .prng import Stream

_UPPER_NO_IOSVZ = "ABCDEFGHJKLMNPQRTUWXY"
_UPPER = "ABCDEFGHJKLMNPQRSTUVWXY"


def _digits(s: Stream, n: int) -> str:
    return "".join(str(s.uint(10)) for _ in range(n))


def random_date(s: Stream) -> date:
    return date(2025, 1, 1) + timedelta(days=s.uint(730))


def vn_person(s: Stream) -> str:
    return f"{s.choice(V.VN_SURNAMES)} {s.choice(V.VN_MIDDLE)} {s.choice(V.VN_GIVEN)}"


def vn_company(s: Stream) -> str:
    return f"{s.choice(V.VN_COMPANY_FORMS)} {s.choice(V.VN_INDUSTRIES)} {s.choice(V.VN_BRANDS)}"


def vn_address(s: Stream) -> str:
    return (f"Số {s.randint(1, 499)} {s.choice(V.VN_STREETS)}, "
            f"{s.choice(V.VN_WARDS)}, {s.choice(V.VN_PROVINCES)}")


def vn_tax_id(s: Stream) -> str:
    base = _digits(s, 10)
    return f"{base}-{_digits(s, 3)}" if s.chance(0.2) else base


def en_company(s: Stream) -> str:
    return f"{s.choice(V.EN_BRAND_A)} {s.choice(V.EN_BRAND_B)} {s.choice(V.EN_SUFFIX)}"


def en_address(s: Stream, cc: str) -> str:
    c = V.COUNTRIES[cc]
    city, post = s.choice(c["cities"])
    return f"{s.randint(1, 980)} {s.choice(c['streets'])}, {city} {post}, {c['name']}"


def foreign_tax_id(s: Stream, cc: str) -> str:
    if cc == "VN":
        return vn_tax_id(s)
    if cc == "CN":
        return "91" + "".join(s.choice("0123456789" + _UPPER_NO_IOSVZ) for _ in range(16))
    if cc == "SG":
        return f"20{_digits(s, 2)}{_digits(s, 5)}{s.choice(_UPPER)}"
    if cc == "KR":
        return f"{_digits(s, 3)}-{_digits(s, 2)}-{_digits(s, 5)}"
    if cc == "JP":
        return f"T{_digits(s, 13)}"
    if cc == "US":
        return f"{_digits(s, 2)}-{_digits(s, 7)}"
    if cc == "DE":
        return f"DE{_digits(s, 9)}"
    raise KeyError(cc)


def tax_label(cc: str) -> str:
    return V.COUNTRIES[cc]["tax_label"]


def country_name(cc: str) -> str:
    return V.COUNTRIES[cc]["name"]


def port_of(cc: str) -> str:
    return V.COUNTRIES[cc]["port"]


def invoice_no(s: Stream, kind: str, year: int) -> str:
    yy = year % 100
    if kind == "ci":
        fmt = s.uint(3)
        n = s.randint(1, 99999)
        return (f"CI-{year}-{n:05d}", f"INV/{yy:02d}/{n:04d}", f"{year}-EXP-{n:05d}")[fmt]
    if kind == "rc_vn":
        n = s.randint(1, 999999)
        return f"HD{n:06d}" if s.chance(0.6) else f"#{n}"
    if kind == "rc_en":
        n = s.randint(1, 99999)
        return f"#{n}" if s.chance(0.5) else f"R-{yy:02d}-{n:05d}"
    if kind == "saas":
        return f"INV-{s.randint(1, 999999):06d}"
    raise KeyError(kind)
```

- [ ] **Step 6: Run to verify they pass**

Run: `uv run pytest tests/gen/test_fmt.py tests/gen/test_entities.py -v`
Expected: 27 passed.

- [ ] **Step 7: Commit**

```bash
git add ledgerline/gen/vocab.py ledgerline/gen/fmt.py ledgerline/gen/entities.py tests/gen/test_fmt.py tests/gen/test_entities.py
git commit -m "feat(gen): vocabulary, print styles and entity generators" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 5: Document model, line arithmetic, commercial invoice family

**Files:**
- Create: `ledgerline/gen/doc.py`, `ledgerline/gen/lines.py`, `ledgerline/gen/families/__init__.py`, `ledgerline/gen/families/commercial_invoice.py`
- Test: `tests/gen/test_families.py`

**Interfaces:**
- Consumes: `Stream`, `vocab`, `fmt`, `entities`, `validate`, `INCOTERMS`.
- Produces:
  - `DocPlan(seed: bytes, doc_idx: int, schema_id: str, tier: str, variant: int, defective: bool)`, frozen.
  - `TruthDoc(plan: DocPlan, truth: dict, view: dict)`, frozen.
    - `truth` is schema-valid ground truth.
    - `view` holds the printed strings for the template. It always contains `amount_style`, `date_style`, `currency` and `lines`, a list of dicts.
  - `line_amount(q_milli, unit_price) -> int` = `(q_milli*unit_price + 500)//1000`.
  - `pct(amount, rate_pct) -> int` = `(amount*rate_pct + 50)//100`.
  - `defect_delta(s, total) -> int`, which is never 0 and never makes the total negative.
  - `BUILDERS: dict[str, Callable[[DocPlan], TruthDoc]]`.
- A family's streams use the path prefix `ci/` (commercial invoice), `rc/` (receipt) or `vn/` (VN e-invoice).

- [ ] **Step 1: Write the failing tests**

`tests/gen/test_families.py`:

```python
import re
import unicodedata

from hypothesis import given
from hypothesis import strategies as st

from ledgerline.gen.doc import DocPlan
from ledgerline.gen.families import BUILDERS
from ledgerline.gen.lines import pct
from ledgerline.schemas import validate

SEED = bytes(range(32))


def plan(schema_id, idx=0, defective=False, seed=SEED):
    return DocPlan(seed=seed, doc_idx=idx, schema_id=schema_id, tier="clean", variant=0,
                   defective=defective)


def assert_arithmetic(truth):
    rows = truth["line_items"]
    for r in rows:
        assert r["amount"] == (round(r["quantity"] * 1000) * r["unit_price"] + 500) // 1000
    assert truth["subtotal"] == sum(r["amount"] for r in rows)
    expected = truth["subtotal"] + (truth["tax_total"] or 0)
    if truth["arithmetic_consistent"]:
        assert truth["total"] == expected
    else:
        assert truth["total"] != expected and truth["total"] >= 0


def assert_nfc(obj):
    if isinstance(obj, str):
        assert unicodedata.is_normalized("NFC", obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            assert_nfc(v)
    elif isinstance(obj, list):
        for v in obj:
            assert_nfc(v)


seeds = st.binary(min_size=32, max_size=32)


@given(seed=seeds, idx=st.integers(0, 50), defective=st.booleans())
def test_commercial_invoice_valid_and_consistent(seed, idx, defective):
    td = BUILDERS["commercial_invoice.v1"](plan("commercial_invoice.v1", idx, defective, seed))
    assert validate("commercial_invoice.v1", td.truth) == []
    assert_arithmetic(td.truth)
    assert td.truth["arithmetic_consistent"] is (not defective)
    assert 1 <= len(td.truth["line_items"]) <= 12
    assert td.truth["country_of_origin"] in {"VN", "CN", "SG", "KR", "JP"}
    assert {"amount_style", "date_style", "currency", "lines"} <= td.view.keys()


def test_commercial_invoice_deterministic():
    a = BUILDERS["commercial_invoice.v1"](plan("commercial_invoice.v1", 3))
    b = BUILDERS["commercial_invoice.v1"](plan("commercial_invoice.v1", 3))
    assert a.truth == b.truth and a.view == b.view


def test_commercial_invoice_varies_by_doc():
    a = BUILDERS["commercial_invoice.v1"](plan("commercial_invoice.v1", 1))
    b = BUILDERS["commercial_invoice.v1"](plan("commercial_invoice.v1", 2))
    assert a.truth != b.truth
```

(`re` and `pct` are imported now because Task 7 appends tests that use them.)

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/gen/test_families.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.gen.doc'`.

- [ ] **Step 3: Implement `ledgerline/gen/doc.py` and `ledgerline/gen/lines.py`**

```python
# ledgerline/gen/doc.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DocPlan:
    seed: bytes
    doc_idx: int
    schema_id: str
    tier: str
    variant: int
    defective: bool


@dataclass(frozen=True)
class TruthDoc:
    plan: DocPlan
    truth: dict[str, Any]
    view: dict[str, Any]
```

```python
# ledgerline/gen/lines.py
from __future__ import annotations

from .prng import Stream


def line_amount(q_milli: int, unit_price: int) -> int:
    """quantity (in thousandths) x unit price, rounded half-up to whole minor units."""
    return (q_milli * unit_price + 500) // 1000


def pct(amount: int, rate_pct: int) -> int:
    return (amount * rate_pct + 50) // 100


def defect_delta(s: Stream, total: int) -> int:
    """A non-zero printing error for defective documents; never makes the total negative."""
    step = max(1, total // 100)
    delta = step * s.randint(1, 9)
    if s.chance(0.5) and total - delta >= 0:
        return -delta
    return delta
```

- [ ] **Step 4: Implement `ledgerline/gen/families/commercial_invoice.py` and the registry**

```python
# ledgerline/gen/families/commercial_invoice.py
from __future__ import annotations

from ...schemas import INCOTERMS
from .. import vocab as V
from ..doc import DocPlan, TruthDoc
from ..entities import (country_name, en_address, en_company, foreign_tax_id, invoice_no, port_of,
                        random_date, tax_label)
from ..fmt import format_amount, format_date, format_qty, qty_value
from ..lines import defect_delta, line_amount, pct
from ..prng import Stream

SCHEMA_ID = "commercial_invoice.v1"
SELLER_COUNTRIES = ("VN", "CN", "SG", "KR", "JP")
BUYER_COUNTRIES = ("US", "DE", "SG", "JP", "KR", "VN")


def build(plan: DocPlan) -> TruthDoc:
    def S(name: str) -> Stream:
        return Stream(plan.seed, plan.doc_idx, f"ci/{name}")

    sc = S("seller.country").choice(SELLER_COUNTRIES)
    bc = S("buyer.country").choice(tuple(c for c in BUYER_COUNTRIES if c != sc))
    if bc == "DE" and S("currency.eur").chance(0.6):
        currency = "EUR"
    else:
        currency = S("currency").choice(("USD", "USD", "USD", "SGD"))
    seller = {
        "name": en_company(S("seller.name")),
        "address": en_address(S("seller.address"), sc),
        "tax_id": foreign_tax_id(S("seller.tax_id"), sc),
    }
    buyer_tax = foreign_tax_id(S("buyer.tax_id"), bc) if S("buyer.has_tax").chance(0.6) else None
    buyer = {
        "name": en_company(S("buyer.name")),
        "address": en_address(S("buyer.address"), bc),
        "tax_id": buyer_tax,
    }
    issue = random_date(S("issue_date"))
    number = invoice_no(S("invoice_number"), "ci", issue.year)
    incoterm = S("incoterms").choice(INCOTERMS)

    style = S("style")
    amount_style = style.choice(("en", "en", "eu", "plain"))
    date_style = style.choice(("en_long", "dmy_mon", "iso", "dmy_slash"))
    qty_style = "vn" if amount_style == "eu" else "en"
    fa = lambda v: format_amount(v, currency, amount_style)  # noqa: E731

    ls = S("lines")
    rows, vrows = [], []
    for _ in range(ls.randint(1, 12)):
        desc, hs, unit, (lo, hi) = ls.choice(V.TRADE_GOODS)
        if unit == "kg":
            q_milli = ls.randint(50_000, 20_000_000)
        elif unit == "MT":
            q_milli = ls.randint(1_000, 500_000)
        else:
            q_milli = ls.randint(10, 20_000) * 1000
        price = ls.randint(lo, hi)
        amt = line_amount(q_milli, price)
        rows.append({"description": desc, "hs_code": hs, "quantity": qty_value(q_milli),
                     "unit_price": price, "amount": amt})
        vrows.append({"description": desc, "hs_code": hs, "unit": unit,
                      "quantity": format_qty(q_milli, qty_style),
                      "unit_price": fa(price), "amount": fa(amt)})

    subtotal = sum(r["amount"] for r in rows)
    rate = 10 if S("tax").chance(0.2) else 0
    tax_total = pct(subtotal, rate)
    total = subtotal + tax_total
    if plan.defective:
        total += defect_delta(S("defect"), total)

    truth = {
        "invoice_number": number,
        "issue_date": issue.isoformat(),
        "currency": currency,
        "seller": seller,
        "buyer": buyer,
        "incoterms": incoterm,
        "port_of_loading": port_of(sc),
        "port_of_discharge": port_of(bc),
        "country_of_origin": sc,
        "subtotal": subtotal,
        "tax_total": tax_total,
        "total": total,
        "arithmetic_consistent": not plan.defective,
        "line_items": rows,
    }
    view = {
        "seller_name": seller["name"], "seller_address": seller["address"],
        "seller_tax_id": seller["tax_id"], "tax_label": tax_label(sc),
        "buyer_name": buyer["name"], "buyer_address": buyer["address"],
        "buyer_tax_id": buyer_tax, "tax_label_buyer": tax_label(bc),
        "invoice_number": number, "issue_date": format_date(issue, date_style),
        "incoterms": incoterm, "currency": currency,
        "port_of_loading": port_of(sc), "port_of_discharge": port_of(bc),
        "country_of_origin": country_name(sc),
        "lines": vrows,
        "subtotal": fa(subtotal), "tax_label_line": f"VAT ({rate}%)", "tax_total": fa(tax_total),
        "total": fa(total),
        "amount_style": amount_style, "date_style": date_style,
    }
    return TruthDoc(plan=plan, truth=truth, view=view)
```

```python
# ledgerline/gen/families/__init__.py
from __future__ import annotations

from typing import Callable

from ..doc import DocPlan, TruthDoc
from . import commercial_invoice

BUILDERS: dict[str, Callable[[DocPlan], TruthDoc]] = {
    commercial_invoice.SCHEMA_ID: commercial_invoice.build,
}
```

- [ ] **Step 5: Run to verify they pass**

Run: `uv run pytest tests/gen/test_families.py -v`
Expected: 3 passed.

- [ ] **Step 6: Commit**

```bash
git add ledgerline/gen/doc.py ledgerline/gen/lines.py ledgerline/gen/families tests/gen/test_families.py
git commit -m "feat(gen): document model and commercial invoice family" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Receipt family (VN receipt, US receipt, foreign SaaS invoice)

**Files:**
- Create: `ledgerline/gen/families/receipt.py`
- Modify: `ledgerline/gen/families/__init__.py` (register it)
- Test: `tests/gen/test_families.py` (append)

**Interfaces:**
- Consumes: the same helpers as Task 5, plus `PAYMENT_METHODS`.
- Produces: `receipt.build(plan) -> TruthDoc`.
  - `view["saas"]: bool`, which the renderer uses to pick the page width.
  - `view["lang"]` ∈ {`vi`, `en`}.
  - `tax_total` is `None` when the receipt prints no tax.
  - `payment_method` is `None` when the receipt doesn't print it.

- [ ] **Step 1: Append the failing tests to `tests/gen/test_families.py`**

```python
@given(seed=seeds, idx=st.integers(0, 50), defective=st.booleans())
def test_receipt_valid_and_consistent(seed, idx, defective):
    td = BUILDERS["receipt.v1"](plan("receipt.v1", idx, defective, seed))
    assert validate("receipt.v1", td.truth) == []
    assert_arithmetic(td.truth)
    assert_nfc(td.truth)
    assert td.truth["currency"] in {"VND", "USD"}
    assert (td.truth["currency"] == "VND") == (td.view["lang"] == "vi")


def test_receipt_covers_all_kinds():
    kinds = set()
    for i in range(200):
        v = BUILDERS["receipt.v1"](plan("receipt.v1", i)).view
        kinds.add("saas" if v["saas"] else v["lang"])
    assert kinds == {"vi", "en", "saas"}


def test_receipt_null_fields_occur():
    truths = [BUILDERS["receipt.v1"](plan("receipt.v1", i)).truth for i in range(200)]
    assert any(t["tax_total"] is None for t in truths)
    assert any(t["payment_method"] is None for t in truths)
    assert any(t["seller"]["tax_id"] is None for t in truths)
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/gen/test_families.py -v -k receipt`
Expected: FAIL with `KeyError: 'receipt.v1'`.

- [ ] **Step 3: Implement `ledgerline/gen/families/receipt.py`**

```python
from __future__ import annotations

from ...schemas import PAYMENT_METHODS
from .. import vocab as V
from ..doc import DocPlan, TruthDoc
from ..entities import (en_address, en_company, foreign_tax_id, invoice_no, random_date, tax_label,
                        vn_address, vn_company, vn_tax_id)
from ..fmt import format_amount, format_date, format_qty, qty_value
from ..lines import defect_delta, line_amount, pct
from ..prng import Stream

SCHEMA_ID = "receipt.v1"
PAY_LABEL = {
    "vi": {"cash": "Tiền mặt", "card": "Thẻ", "bank_transfer": "Chuyển khoản",
           "e_wallet": "Ví điện tử"},
    "en": {"cash": "Cash", "card": "Card", "bank_transfer": "Bank transfer",
           "e_wallet": "E-wallet"},
}
LABELS = {
    "vn": {"title": "HÓA ĐƠN BÁN LẺ", "no": "Số HĐ", "date": "Ngày", "subtotal": "Tạm tính",
           "tax": "Thuế GTGT ({rate}%)", "total": "Tổng cộng (VND)", "payment": "Thanh toán",
           "thanks": "Cảm ơn quý khách!"},
    "en": {"title": "RECEIPT", "no": "Receipt No.", "date": "Date", "subtotal": "Subtotal",
           "tax": "Sales tax ({rate}%)", "total": "TOTAL (USD)", "payment": "Paid by",
           "thanks": "Thank you!"},
    "saas": {"title": "INVOICE", "no": "Invoice No.", "date": "Invoice date",
             "subtotal": "Subtotal", "tax": "Tax ({rate}%)", "total": "Amount due (USD)",
             "payment": "Payment method", "thanks": "Thank you for your business."},
}


def build(plan: DocPlan) -> TruthDoc:
    def S(name: str) -> Stream:
        return Stream(plan.seed, plan.doc_idx, f"rc/{name}")

    kind = S("kind").choice(("vn", "vn", "vn", "en", "saas"))
    issue = random_date(S("issue_date"))
    if kind == "vn":
        currency, qty_style = "VND", "vn"
        if S("seller.form").chance(0.5):
            seller_name = vn_company(S("seller.name"))
        else:
            prefix = S("seller.shop").choice(V.VN_SHOP_PREFIX)
            seller_name = f"{prefix} {S('seller.brand').choice(V.VN_BRANDS)}"
        seller_address = vn_address(S("seller.address"))
        seller_tax = vn_tax_id(S("seller.tax_id")) if S("seller.has_tax").chance(0.6) else None
        tax_lbl, items = "MST", V.VN_RECEIPT_ITEMS
        number = invoice_no(S("number"), "rc_vn", issue.year)
        amount_style = S("style.amount").choice(("vn_dot", "vn_comma"))
        date_style = S("style.date").choice(("dmy_slash", "dmy_slash", "iso"))
        rate = S("tax").choice((0, 8, 10))
    elif kind == "en":
        currency, qty_style = "USD", "en"
        prefix = S("seller.shop").choice(V.EN_SHOP_PREFIX)
        seller_name = f"{prefix} {S('seller.brand').choice(V.EN_BRAND_A)} Market"
        seller_address = en_address(S("seller.address"), "US")
        has_tax = S("seller.has_tax").chance(0.2)
        seller_tax = foreign_tax_id(S("seller.tax_id"), "US") if has_tax else None
        tax_lbl, items = "EIN", V.EN_RECEIPT_ITEMS
        number = invoice_no(S("number"), "rc_en", issue.year)
        amount_style = "en"
        date_style = S("style.date").choice(("mdy_slash", "en_long"))
        rate = S("tax").choice((0, 6, 7, 8, 9, 10))
    else:
        currency, qty_style = "USD", "en"
        cc = S("seller.country").choice(("US", "SG"))
        seller_name = en_company(S("seller.name"))
        seller_address = en_address(S("seller.address"), cc)
        seller_tax = foreign_tax_id(S("seller.tax_id"), cc)
        tax_lbl, items = tax_label(cc), V.SAAS_ITEMS
        number = invoice_no(S("number"), "saas", issue.year)
        amount_style = "en"
        date_style = S("style.date").choice(("en_long", "dmy_mon", "iso"))
        rate = S("tax").choice((0, 9, 10))

    fa = lambda v: format_amount(v, currency, amount_style)  # noqa: E731
    ls = S("lines")
    rows, vrows = [], []
    for _ in range(ls.randint(1, 8)):
        desc, price = ls.choice(items)
        q_milli = ls.randint(1, 20) * 1000 if kind == "saas" else ls.randint(1, 4) * 1000
        amt = line_amount(q_milli, price)
        rows.append({"description": desc, "quantity": qty_value(q_milli), "unit_price": price,
                     "amount": amt})
        vrows.append({"description": desc, "quantity": format_qty(q_milli, qty_style),
                      "unit_price": fa(price), "amount": fa(amt)})

    subtotal = sum(r["amount"] for r in rows)
    tax_total = pct(subtotal, rate) if rate else None
    total = subtotal + (tax_total or 0)
    if plan.defective:
        total += defect_delta(S("defect"), total)
    pay = S("pay").choice(PAYMENT_METHODS) if S("pay.shown").chance(0.8) else None
    lang = "vi" if kind == "vn" else "en"
    L = LABELS[kind]

    truth = {
        "invoice_number": number,
        "issue_date": issue.isoformat(),
        "currency": currency,
        "seller": {"name": seller_name, "address": seller_address, "tax_id": seller_tax},
        "payment_method": pay,
        "subtotal": subtotal,
        "tax_total": tax_total,
        "total": total,
        "arithmetic_consistent": not plan.defective,
        "line_items": rows,
    }
    view = {
        "lang": lang, "saas": kind == "saas", "currency": currency,
        "seller_name": seller_name, "seller_address": seller_address,
        "seller_tax_id": seller_tax, "tax_label": tax_lbl,
        "title": L["title"], "no_label": L["no"], "invoice_number": number,
        "date_label": L["date"], "issue_date": format_date(issue, date_style),
        "lines": vrows,
        "subtotal_label": L["subtotal"], "subtotal": fa(subtotal),
        "tax_label_line": L["tax"].format(rate=rate),
        "tax_total": None if tax_total is None else fa(tax_total),
        "total_label": L["total"], "total": fa(total),
        "payment_label": L["payment"],
        "payment_method": PAY_LABEL[lang][pay] if pay else None,
        "thanks": L["thanks"],
        "amount_style": amount_style, "date_style": date_style,
    }
    return TruthDoc(plan=plan, truth=truth, view=view)
```

Replace `ledgerline/gen/families/__init__.py` with:

```python
from __future__ import annotations

from typing import Callable

from ..doc import DocPlan, TruthDoc
from . import commercial_invoice, receipt

BUILDERS: dict[str, Callable[[DocPlan], TruthDoc]] = {
    commercial_invoice.SCHEMA_ID: commercial_invoice.build,
    receipt.SCHEMA_ID: receipt.build,
}
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/gen/test_families.py -v`
Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/gen/families tests/gen/test_families.py
git commit -m "feat(gen): receipt family (VN, US, SaaS invoice)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: VN VAT e-invoice family (benchmark)

**Files:**
- Create: `ledgerline/gen/families/vn_einvoice.py`
- Modify: `ledgerline/gen/families/__init__.py`
- Test: `tests/gen/test_families.py` (append)

**Interfaces:**
- Produces: `vn_einvoice.build(plan) -> TruthDoc`.
  - `ky_hieu` matches `^1[CK]\d{2}[TDLMNBGH][A-Z]{2}$`, and its two digits are the issue year.
  - `ma_cqt` is 23 uppercase alphanumerics when `ky_hieu[1] == "C"`, else `None`. **The format is approximated; spec open item V3 verifies it against Circular 91/2026.**
  - Consumer sales ("Người mua không lấy hóa đơn") have every `buyer.*` field null.
  - `tax_total` = Σ per-line `pct(amount, rate)` over numeric rates.

- [ ] **Step 1: Append the failing tests**

```python
@given(seed=seeds, idx=st.integers(0, 50), defective=st.booleans())
def test_vn_einvoice_valid_and_consistent(seed, idx, defective):
    td = BUILDERS["vn_einvoice.v1"](plan("vn_einvoice.v1", idx, defective, seed))
    t = td.truth
    assert validate("vn_einvoice.v1", t) == []
    assert_arithmetic(t)
    assert_nfc(t)
    assert re.fullmatch(r"1[CK]\d{2}[TDLMNBGH][A-Z]{2}", t["ky_hieu"])
    assert t["ky_hieu"][2:4] == t["issue_date"][2:4]
    assert (t["ma_cqt"] is not None) == (t["ky_hieu"][1] == "C")
    assert t["currency"] == "VND"
    assert t["tax_total"] == sum(
        pct(r["amount"], int(r["tax_rate"])) for r in t["line_items"] if r["tax_rate"].isdigit()
    )


def test_vn_einvoice_consumer_sale_occurs():
    truths = [BUILDERS["vn_einvoice.v1"](plan("vn_einvoice.v1", i)).truth for i in range(200)]
    consumer = [t for t in truths if t["buyer"]["name"] is None]
    assert consumer and all(
        t["buyer"] == {"name": None, "tax_id": None, "address": None} for t in consumer
    )
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/gen/test_families.py -v -k vn_einvoice`
Expected: FAIL with `KeyError: 'vn_einvoice.v1'`.

- [ ] **Step 3: Implement `ledgerline/gen/families/vn_einvoice.py`**

```python
from __future__ import annotations

from .. import vocab as V
from ..doc import DocPlan, TruthDoc
from ..entities import random_date, vn_address, vn_company, vn_person, vn_tax_id
from ..fmt import format_amount, format_date, format_qty, qty_value
from ..lines import defect_delta, line_amount, pct
from ..prng import Stream

SCHEMA_ID = "vn_einvoice.v1"
_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXY"
_ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_RATES = ("10", "10", "8", "5", "0", "KCT", "KKKNT")


def build(plan: DocPlan) -> TruthDoc:
    def S(name: str) -> Stream:
        return Stream(plan.seed, plan.doc_idx, f"vn/{name}")

    issue = random_date(S("issue_date"))
    has_code = S("has_code").chance(0.85)
    ky_hieu = ("1" + ("C" if has_code else "K") + f"{issue.year % 100:02d}"
               + S("kh.type").choice("TDLMNBGH") + S("kh.a").choice(_LETTERS)
               + S("kh.b").choice(_LETTERS))
    number = str(S("number").randint(1, 9_999_999))
    # Format approximated (23 uppercase alphanumerics); verify against Circular 91/2026 (spec V3).
    mc = S("ma_cqt")
    ma_cqt = "".join(mc.choice(_ALNUM) for _ in range(23)) if has_code else None

    seller = {"name": vn_company(S("seller.name")), "tax_id": vn_tax_id(S("seller.tax_id")),
              "address": vn_address(S("seller.address"))}
    if S("buyer.consumer").chance(0.15):
        buyer = {"name": None, "tax_id": None, "address": None}
    elif S("buyer.individual").chance(0.2):
        buyer = {"name": vn_person(S("buyer.name")), "tax_id": None,
                 "address": vn_address(S("buyer.address"))}
    else:
        buyer = {"name": vn_company(S("buyer.name")), "tax_id": vn_tax_id(S("buyer.tax_id")),
                 "address": vn_address(S("buyer.address"))}

    amount_style = S("style.amount").choice(("vn_dot", "vn_dot", "vn_comma"))
    date_style = "vn_long" if S("style.date").chance(0.8) else "dmy_slash"
    fa = lambda v: format_amount(v, "VND", amount_style)  # noqa: E731
    mixed = S("rates.mixed").chance(0.2)
    main_rate = S("rates.main").choice(_RATES)

    ls = S("lines")
    rows, vrows = [], []
    tax_total = 0
    for _ in range(ls.randint(1, 15)):
        desc, unit, price = ls.choice(V.VN_EINVOICE_GOODS)
        q_milli = ls.randint(500, 80_000) if unit == "tấn" else ls.randint(1, 50) * 1000
        rate = ls.choice(_RATES) if mixed else main_rate
        amt = line_amount(q_milli, price)
        if rate.isdigit():
            tax_total += pct(amt, int(rate))
        rows.append({"description": desc, "unit": unit, "quantity": qty_value(q_milli),
                     "unit_price": price, "amount": amt, "tax_rate": rate})
        vrows.append({"description": desc, "unit": unit, "quantity": format_qty(q_milli, "vn"),
                      "unit_price": fa(price), "amount": fa(amt),
                      "tax_rate": f"{rate}%" if rate.isdigit() else rate})

    subtotal = sum(r["amount"] for r in rows)
    total = subtotal + tax_total
    if plan.defective:
        total += defect_delta(S("defect"), total)

    truth = {
        "ky_hieu": ky_hieu,
        "invoice_number": number,
        "issue_date": issue.isoformat(),
        "ma_cqt": ma_cqt,
        "currency": "VND",
        "seller": seller,
        "buyer": buyer,
        "subtotal": subtotal,
        "tax_total": tax_total,
        "total": total,
        "arithmetic_consistent": not plan.defective,
        "line_items": rows,
    }
    view = {
        "currency": "VND", "ky_hieu": ky_hieu, "invoice_number": number, "ma_cqt": ma_cqt,
        "issue_date": format_date(issue, date_style),
        "seller_name": seller["name"], "seller_tax_id": seller["tax_id"],
        "seller_address": seller["address"],
        "buyer_name": buyer["name"], "buyer_tax_id": buyer["tax_id"],
        "buyer_address": buyer["address"],
        "lines": vrows,
        "subtotal": fa(subtotal), "tax_total": fa(tax_total), "total": fa(total),
        "amount_style": amount_style, "date_style": date_style,
    }
    return TruthDoc(plan=plan, truth=truth, view=view)
```

Replace `ledgerline/gen/families/__init__.py` with:

```python
from __future__ import annotations

from typing import Callable

from ..doc import DocPlan, TruthDoc
from . import commercial_invoice, receipt, vn_einvoice

BUILDERS: dict[str, Callable[[DocPlan], TruthDoc]] = {
    commercial_invoice.SCHEMA_ID: commercial_invoice.build,
    receipt.SCHEMA_ID: receipt.build,
    vn_einvoice.SCHEMA_ID: vn_einvoice.build,
}
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/gen/test_families.py -v`
Expected: 8 passed.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/gen/families tests/gen/test_families.py
git commit -m "feat(gen): Vietnamese VAT e-invoice benchmark family" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 8: Templates, bundled fonts and the Playwright renderer

**Files:**
- Create:
  - `scripts/fetch_fonts.py`;
  - `ledgerline/gen/assets/fonts/*` (written by the script and committed);
  - `ledgerline/gen/templates/base.css`, `commercial_invoice.html.j2`, `receipt.html.j2`, `vn_einvoice.html.j2`;
  - `ledgerline/gen/render.py`.
- Test: `tests/gen/test_render.py`

**Interfaces:**
- Consumes: `TruthDoc`, `BUILDERS`.
- Produces:
  - `render_html(td: TruthDoc) -> str`, autoescaped;
  - `page_width(td) -> int`: 576 for a non-SaaS receipt, otherwise 1240;
  - `font_pack_hash() -> str`;
  - `FONT_FILES: tuple[str, ...]`;
  - `Renderer`, a context manager:
    - `.render(html: str, width: int) -> bytes` returns a PNG;
    - `.fonts_loaded() -> bool` checks the fonts.

  The renderer serves the document and fonts from the origin `https://ledgerline.invalid` through Playwright request routing. **No network access is needed at render time.**

- [ ] **Step 1: Write and run the font fetch script**

`scripts/fetch_fonts.py`:

```python
"""Download bundled OFL fonts (Vietnamese coverage) from github.com/google/fonts."""

import pathlib
import sys
import urllib.request

BASE = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FILES = {
    "BeVietnamPro-Regular.ttf": "bevietnampro/BeVietnamPro-Regular.ttf",
    "BeVietnamPro-Bold.ttf": "bevietnampro/BeVietnamPro-Bold.ttf",
    "RobotoMono-wght.ttf": "robotomono/RobotoMono%5Bwght%5D.ttf",
    "NotoSerif-wdth-wght.ttf": "notoserif/NotoSerif%5Bwdth,wght%5D.ttf",
    "OFL-BeVietnamPro.txt": "bevietnampro/OFL.txt",
    "OFL-RobotoMono.txt": "robotomono/OFL.txt",
    "OFL-NotoSerif.txt": "notoserif/OFL.txt",
}
DEST = pathlib.Path(__file__).resolve().parents[1] / "ledgerline" / "gen" / "assets" / "fonts"


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)
    for name, rel in FILES.items():
        target = DEST / name
        if target.exists():
            print(f"skip {name}")
            continue
        with urllib.request.urlopen(BASE + rel, timeout=60) as r:
            data = r.read()
        target.write_bytes(data)
        print(f"wrote {name} ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

Run: `uv run python scripts/fetch_fonts.py`
Expected: 7 `wrote ...` lines. NotoSerif is about 1.9 MB. (All 7 paths existed in google/fonts on 2026-12-09.)

If one returns 404, list the folder with `gh api repos/google/fonts/contents/ofl/<family> --jq '.[].name'` and fix the path.

- [ ] **Step 2: Install Chromium for Playwright**

Run: `uv run playwright install chromium`
Expected: Chromium downloads to the user's Playwright cache.

On the shared VPS this happens in Plan 2, with `PLAYWRIGHT_BROWSERS_PATH` under `~/ledgerline`. Do **not** install system packages there without asking the user.

- [ ] **Step 3: Write the failing tests**

`tests/gen/test_render.py`:

```python
import dataclasses
import html as htmlmod
import io
import unicodedata
from datetime import date

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from PIL import Image

from ledgerline.gen.doc import DocPlan
from ledgerline.gen.families import BUILDERS
from ledgerline.gen.fmt import format_amount, format_date
from ledgerline.gen.render import font_pack_hash, page_width, render_html
from ledgerline.schemas import SCHEMA_IDS, get_path, get_schema

SEED = bytes(range(32))
NOT_LITERAL = {"country_of_origin"}  # printed as a country name; GT is the ISO code


def norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFC", s).split())


@settings(max_examples=200)
@given(
    seed=st.binary(min_size=32, max_size=32),
    idx=st.integers(0, 7),
    fam=st.sampled_from(SCHEMA_IDS),
    defective=st.booleans(),
    variant=st.integers(0, 2),
)
def test_ground_truth_is_printed(seed, idx, fam, defective, variant):
    td = BUILDERS[fam](DocPlan(seed, idx, fam, "clean", variant, defective))
    page = norm(htmlmod.unescape(render_html(td)))
    for f in get_schema(fam).header:
        gt = get_path(td.truth, f.path)
        if gt is None or f.path in NOT_LITERAL or f.type not in ("text", "id"):
            continue
        assert norm(gt) in page, f.path
    for row in td.truth["line_items"]:
        assert norm(row["description"]) in page
    cur, style = td.truth["currency"], td.view["amount_style"]
    for key in ("subtotal", "tax_total", "total"):
        if td.truth[key] is not None:
            assert format_amount(td.truth[key], cur, style) in page, key
    issued = date.fromisoformat(td.truth["issue_date"])
    assert format_date(issued, td.view["date_style"]) in page


def test_html_escapes_markup():
    fam = "commercial_invoice.v1"
    td = BUILDERS[fam](DocPlan(SEED, 0, fam, "clean", 0, False))
    evil = dataclasses.replace(td, view={**td.view, "seller_name": "<script>alert(1)</script>"})
    out = render_html(evil)
    assert "<script>alert(1)</script>" not in out and "&lt;script&gt;" in out


def test_page_width():
    rc = [BUILDERS["receipt.v1"](DocPlan(SEED, i, "receipt.v1", "clean", 0, False))
          for i in range(60)]
    assert {page_width(t) for t in rc if not t.view["saas"]} == {576}
    assert {page_width(t) for t in rc if t.view["saas"]} == {1240}


def test_font_pack_hash_stable():
    assert font_pack_hash() == font_pack_hash() and len(font_pack_hash()) == 64


@pytest.mark.render
def test_render_png(renderer):
    td = BUILDERS["vn_einvoice.v1"](DocPlan(SEED, 0, "vn_einvoice.v1", "clean", 0, False))
    png = renderer.render(render_html(td), page_width(td))
    img = Image.open(io.BytesIO(png))
    assert img.format == "PNG" and img.width == 1240 and img.height > 400
    assert renderer.fonts_loaded()


@pytest.mark.render
def test_render_deterministic_on_one_machine(renderer):
    td = BUILDERS["receipt.v1"](DocPlan(SEED, 1, "receipt.v1", "clean", 1, False))
    html = render_html(td)
    assert renderer.render(html, page_width(td)) == renderer.render(html, page_width(td))
```

- [ ] **Step 4: Run to verify they fail**

Run: `uv run pytest tests/gen/test_render.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.gen.render'`.

- [ ] **Step 5: Write the templates**

`ledgerline/gen/templates/base.css`:

```css
@font-face { font-family: "BVP"; src: url("/fonts/BeVietnamPro-Regular.ttf"); font-weight: 400; }
@font-face { font-family: "BVP"; src: url("/fonts/BeVietnamPro-Bold.ttf"); font-weight: 700; }
@font-face { font-family: "Mono"; src: url("/fonts/RobotoMono-wght.ttf"); font-weight: 100 900; }
@font-face { font-family: "Serif"; src: url("/fonts/NotoSerif-wdth-wght.ttf"); font-weight: 100 900; }
html.v0 body { font-family: "BVP"; }
html.v1 body { font-family: "Serif"; }
html.v2 body { font-family: "BVP"; letter-spacing: 0.2px; }
body { margin: 0; color: #111; background: #fff; font-size: 15px; line-height: 1.35; }
.page { padding: 48px 56px; box-sizing: border-box; }
.a4 { width: 1240px; }
.thermal { width: 576px; padding: 24px 28px; font-family: "Mono" !important; font-size: 17px; }
table { border-collapse: collapse; width: 100%; }
.items { margin-top: 16px; }
.items th, .items td { padding: 6px 8px; border: 1px solid #333; vertical-align: top; }
html.v1 .items th, html.v1 .items td { border: none; border-bottom: 1px solid #999; }
html.v2 .items thead { background: #e8e8e8; }
.num { text-align: right; white-space: nowrap; }
.head { display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; margin-bottom: 24px; }
html.v1 .head { flex-direction: row-reverse; }
html.v2 .head { flex-direction: column; align-items: center; text-align: center; }
.title { font-size: 28px; font-weight: 700; letter-spacing: 2px; }
.title-sm { font-size: 20px; font-weight: 700; }
.name { font-weight: 700; }
.meta th { text-align: left; font-weight: 700; padding: 3px 8px 3px 0; width: 18%; }
.meta td { padding: 3px 12px 3px 0; }
.party { margin: 18px 0; }
.totals { width: 45%; margin-left: auto; margin-top: 12px; }
.totals th { text-align: left; padding: 4px; }
.totals td { text-align: right; padding: 4px; }
.grand { font-weight: 700; border-top: 2px solid #111; }
.sign { margin-top: 64px; text-align: right; color: #444; }
.center { text-align: center; }
.dash { border-top: 1px dashed #333; margin: 10px 0; }
.rcpt td { padding: 2px 0; }
```

`ledgerline/gen/templates/commercial_invoice.html.j2`:

```html
<!doctype html>
<html lang="en" class="v{{ variant }}"><head><meta charset="utf-8"><style>{% include "base.css" %}</style></head>
<body class="page a4">
<div class="head">
  <div>
    <div class="name">{{ v.seller_name }}</div>
    <div>{{ v.seller_address }}</div>
    {% if v.seller_tax_id %}<div>{{ v.tax_label }}: {{ v.seller_tax_id }}</div>{% endif %}
  </div>
  <div class="title">COMMERCIAL INVOICE</div>
</div>
<table class="meta">
  <tr><th>Invoice No.</th><td>{{ v.invoice_number }}</td><th>Date</th><td>{{ v.issue_date }}</td></tr>
  <tr><th>Incoterms</th><td>{{ v.incoterms }}</td><th>Currency</th><td>{{ v.currency }}</td></tr>
  <tr><th>Port of Loading</th><td>{{ v.port_of_loading }}</td><th>Port of Discharge</th><td>{{ v.port_of_discharge }}</td></tr>
  <tr><th>Country of Origin</th><td>{{ v.country_of_origin }}</td><th></th><td></td></tr>
</table>
<div class="party">
  <div><b>Consignee / Buyer</b></div>
  <div class="name">{{ v.buyer_name }}</div>
  <div>{{ v.buyer_address }}</div>
  {% if v.buyer_tax_id %}<div>{{ v.tax_label_buyer }}: {{ v.buyer_tax_id }}</div>{% endif %}
</div>
<table class="items">
  <thead><tr><th>#</th><th>Description of Goods</th><th>HS Code</th><th>Quantity</th><th>Unit Price</th><th>Amount</th></tr></thead>
  <tbody>
  {% for r in v.lines %}<tr><td>{{ loop.index }}</td><td>{{ r.description }}</td><td>{{ r.hs_code }}</td><td class="num">{{ r.quantity }} {{ r.unit }}</td><td class="num">{{ r.unit_price }}</td><td class="num">{{ r.amount }}</td></tr>
  {% endfor %}</tbody>
</table>
<table class="totals">
  <tr><th>Subtotal</th><td>{{ v.subtotal }}</td></tr>
  <tr><th>{{ v.tax_label_line }}</th><td>{{ v.tax_total }}</td></tr>
  <tr class="grand"><th>TOTAL ({{ v.currency }})</th><td>{{ v.total }}</td></tr>
</table>
<div class="sign">Authorized signature</div>
</body></html>
```

`ledgerline/gen/templates/receipt.html.j2`:

```html
<!doctype html>
<html lang="{{ v.lang }}" class="v{{ variant }}"><head><meta charset="utf-8"><style>{% include "base.css" %}</style></head>
<body class="page {{ 'a4' if v.saas else 'thermal' }}">
<div class="center name">{{ v.seller_name }}</div>
<div class="center">{{ v.seller_address }}</div>
{% if v.seller_tax_id %}<div class="center">{{ v.tax_label }}: {{ v.seller_tax_id }}</div>{% endif %}
<div class="dash"></div>
<div class="center title-sm">{{ v.title }}</div>
<div>{{ v.no_label }}: {{ v.invoice_number }}</div>
<div>{{ v.date_label }}: {{ v.issue_date }}</div>
<div class="dash"></div>
<table class="rcpt">
{% for r in v.lines %}<tr><td colspan="3">{{ r.description }}</td></tr>
<tr><td class="num">{{ r.quantity }} x</td><td class="num">{{ r.unit_price }}</td><td class="num">{{ r.amount }}</td></tr>
{% endfor %}</table>
<div class="dash"></div>
<table class="rcpt">
  <tr><td>{{ v.subtotal_label }}</td><td class="num">{{ v.subtotal }}</td></tr>
  {% if v.tax_total is not none %}<tr><td>{{ v.tax_label_line }}</td><td class="num">{{ v.tax_total }}</td></tr>{% endif %}
  <tr class="grand"><td>{{ v.total_label }}</td><td class="num">{{ v.total }}</td></tr>
  {% if v.payment_method %}<tr><td>{{ v.payment_label }}</td><td class="num">{{ v.payment_method }}</td></tr>{% endif %}
</table>
<div class="dash"></div>
<div class="center">{{ v.thanks }}</div>
</body></html>
```

`ledgerline/gen/templates/vn_einvoice.html.j2`:

```html
<!doctype html>
<html lang="vi" class="v{{ variant }}"><head><meta charset="utf-8"><style>{% include "base.css" %}</style></head>
<body class="page a4">
<div class="head">
  <div>
    <div class="name">{{ v.seller_name }}</div>
    <div>Mã số thuế: {{ v.seller_tax_id }}</div>
    <div>Địa chỉ: {{ v.seller_address }}</div>
  </div>
  <div class="center">
    <div class="title">HÓA ĐƠN GIÁ TRỊ GIA TĂNG</div>
    <div>{{ v.issue_date }}</div>
    {% if v.ma_cqt %}<div>Mã của cơ quan thuế: {{ v.ma_cqt }}</div>{% endif %}
  </div>
  <div>
    <div>Ký hiệu: <b>{{ v.ky_hieu }}</b></div>
    <div>Số: <b>{{ v.invoice_number }}</b></div>
  </div>
</div>
<div class="party">
  {% if v.buyer_name %}
  <div>Tên người mua: {{ v.buyer_name }}</div>
  {% if v.buyer_tax_id %}<div>Mã số thuế: {{ v.buyer_tax_id }}</div>{% endif %}
  <div>Địa chỉ: {{ v.buyer_address }}</div>
  {% else %}
  <div>Người mua không lấy hóa đơn</div>
  {% endif %}
  <div>Đơn vị tiền tệ: {{ v.currency }}</div>
</div>
<table class="items">
  <thead><tr><th>STT</th><th>Tên hàng hóa, dịch vụ</th><th>Đơn vị tính</th><th>Số lượng</th><th>Đơn giá</th><th>Thuế suất</th><th>Thành tiền</th></tr></thead>
  <tbody>
  {% for r in v.lines %}<tr><td>{{ loop.index }}</td><td>{{ r.description }}</td><td>{{ r.unit }}</td><td class="num">{{ r.quantity }}</td><td class="num">{{ r.unit_price }}</td><td class="num">{{ r.tax_rate }}</td><td class="num">{{ r.amount }}</td></tr>
  {% endfor %}</tbody>
</table>
<table class="totals">
  <tr><th>Cộng tiền hàng</th><td>{{ v.subtotal }}</td></tr>
  <tr><th>Tiền thuế GTGT</th><td>{{ v.tax_total }}</td></tr>
  <tr class="grand"><th>Tổng tiền thanh toán</th><td>{{ v.total }}</td></tr>
</table>
<div class="sign">Người bán hàng<br>(Ký điện tử)</div>
</body></html>
```

- [ ] **Step 6: Implement `ledgerline/gen/render.py`**

```python
"""HTML rendering (Jinja2) and rasterization (Playwright Chromium)."""

from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .doc import TruthDoc

_HERE = Path(__file__).parent
FONT_DIR = _HERE / "assets" / "fonts"
FONT_FILES = ("BeVietnamPro-Regular.ttf", "BeVietnamPro-Bold.ttf", "RobotoMono-wght.ttf",
              "NotoSerif-wdth-wght.ttf")
ORIGIN = "https://ledgerline.invalid"
_ENV = Environment(
    loader=FileSystemLoader(_HERE / "templates"),
    autoescape=select_autoescape(enabled_extensions=("html", "j2"), default_for_string=True),
)
_FACES = "['16px BVP', 'bold 16px BVP', '16px Mono', '16px Serif']"
_FONT_LOAD_JS = (f"async () => {{ await Promise.all({_FACES}.map(f => document.fonts.load(f)));"
                 " await document.fonts.ready; return true; }")
_FONT_CHECK_JS = f"() => {_FACES}.every(f => document.fonts.check(f))"


def page_width(td: TruthDoc) -> int:
    if td.plan.schema_id == "receipt.v1" and not td.view.get("saas"):
        return 576
    return 1240


def render_html(td: TruthDoc) -> str:
    name = td.plan.schema_id.split(".")[0] + ".html.j2"
    return _ENV.get_template(name).render(v=td.view, variant=td.plan.variant)


def _font_bytes() -> dict[str, bytes]:
    missing = [n for n in FONT_FILES if not (FONT_DIR / n).exists()]
    if missing:
        raise RuntimeError(f"fonts missing {missing}: run `uv run python scripts/fetch_fonts.py`")
    return {n: (FONT_DIR / n).read_bytes() for n in FONT_FILES}


def font_pack_hash() -> str:
    h = hashlib.sha256()
    for name, data in _font_bytes().items():
        h.update(name.encode())
        h.update(hashlib.sha256(data).digest())
    return h.hexdigest()


class Renderer:
    """One headless Chromium page, reused for every document."""

    def __enter__(self) -> "Renderer":
        from playwright.sync_api import sync_playwright

        self._fonts = _font_bytes()
        self._html = ""
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch()
        self._page = self._browser.new_page(device_scale_factor=1)
        self._page.route(f"{ORIGIN}/**", self._serve)
        return self

    def _serve(self, route) -> None:
        path = urlparse(route.request.url).path
        font = path[len("/fonts/"):] if path.startswith("/fonts/") else None
        if path == "/doc":
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=self._html)
        elif font in self._fonts:
            route.fulfill(status=200, content_type="font/ttf", body=self._fonts[font])
        else:
            route.fulfill(status=404, body="")

    def render(self, html: str, width: int) -> bytes:
        self._html = html
        self._page.set_viewport_size({"width": width, "height": 800})
        self._page.goto(f"{ORIGIN}/doc", wait_until="load")
        self._page.evaluate(_FONT_LOAD_JS)
        return self._page.screenshot(full_page=True, type="png", animations="disabled")

    def fonts_loaded(self) -> bool:
        return bool(self._page.evaluate(_FONT_CHECK_JS))

    def __exit__(self, *exc) -> None:
        self._browser.close()
        self._pw.stop()
```

- [ ] **Step 7: Run to verify they pass**

Run: `uv run pytest tests/gen/test_render.py -v`
Expected: 6 passed.

If `test_ground_truth_is_printed` fails, the assertion message names the field path that the template does not print. Fix the template or the view; **never weaken the test**.

- [ ] **Step 8: Commit**

```bash
git add scripts/fetch_fonts.py ledgerline/gen/assets ledgerline/gen/templates ledgerline/gen/render.py tests/gen/test_render.py
git commit -m "feat(gen): HTML templates, bundled OFL fonts and Playwright renderer" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Difficulty tiers (scan, camera)

**Files:**
- Create: `ledgerline/gen/augment.py`
- Test: `tests/gen/test_augment.py`

**Interfaces:**
- Consumes: `Stream`.
- Produces:
  - `TIERS = ("clean", "scan", "camera")`;
  - `augment(png: bytes, tier: str, s: Stream) -> tuple[bytes, str]`, returning `(image_bytes, mime)`. `clean` produces `image/png`; `scan` and `camera` produce `image/jpeg`.
- **No metadata is written:** no EXIF and no PNG text chunks.

- [ ] **Step 1: Write the failing tests**

`tests/gen/test_augment.py`:

```python
import io

import pytest
from PIL import Image, ImageDraw

from ledgerline.gen.augment import TIERS, augment
from ledgerline.gen.prng import Stream

SEED = bytes(range(32))


def sample_png() -> bytes:
    img = Image.new("RGB", (600, 400), "white")
    d = ImageDraw.Draw(img)
    for y in range(40, 380, 30):
        d.rectangle([40, y, 560, y + 12], fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.parametrize("tier", TIERS)
def test_deterministic_and_decodable(tier):
    png = sample_png()
    a, mime = augment(png, tier, Stream(SEED, 0, "aug"))
    b, _ = augment(png, tier, Stream(SEED, 0, "aug"))
    assert a == b
    assert mime == ("image/png" if tier == "clean" else "image/jpeg")
    img = Image.open(io.BytesIO(a))
    img.load()
    assert img.width >= 500 and img.height >= 300


def test_tiers_differ():
    png = sample_png()
    assert len({augment(png, t, Stream(SEED, 0, "aug"))[0] for t in TIERS}) == 3


def test_seed_changes_output():
    png = sample_png()
    a = augment(png, "camera", Stream(SEED, 0, "aug"))[0]
    b = augment(png, "camera", Stream(SEED, 1, "aug"))[0]
    assert a != b


def test_no_metadata():
    png = sample_png()
    clean = Image.open(io.BytesIO(augment(png, "clean", Stream(SEED, 0, "aug"))[0]))
    assert clean.text == {}
    jpg = Image.open(io.BytesIO(augment(png, "scan", Stream(SEED, 0, "aug"))[0]))
    assert "exif" not in jpg.info and "comment" not in jpg.info


def test_unknown_tier():
    with pytest.raises(ValueError):
        augment(sample_png(), "fax", Stream(SEED, 0, "aug"))
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/gen/test_augment.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.gen.augment'`.

- [ ] **Step 3: Implement `ledgerline/gen/augment.py`**

```python
"""Difficulty tiers. Image-only: ground truth never changes."""

from __future__ import annotations

import io
import math

import numpy as np
from PIL import Image, ImageFilter

from .prng import Stream

TIERS = ("clean", "scan", "camera")


def _rng(s: Stream) -> np.random.Generator:
    return np.random.default_rng(int.from_bytes(s.bytes(8), "big"))


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _jpeg(img: Image.Image, quality: int) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _scan(img: Image.Image, s: Stream) -> Image.Image:
    img = img.rotate(s.uniform(-3.0, 3.0), resample=Image.BICUBIC, expand=True,
                     fillcolor=(255, 255, 255))
    radius = s.uniform(0.0, 1.2)
    if radius > 0.15:
        img = img.filter(ImageFilter.GaussianBlur(radius))
    arr = np.asarray(img, dtype=np.int16).copy()
    rng = _rng(s)
    mask = rng.random(arr.shape[:2]) < s.uniform(0.0005, 0.004)
    arr[mask] = rng.choice(np.array([0, 255], dtype=np.int16), size=(int(mask.sum()), 1))
    arr += rng.normal(0.0, s.uniform(2.0, 8.0), size=arr.shape).astype(np.int16)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def _perspective_coeffs(dst, src) -> list[float]:
    """PIL PERSPECTIVE coefficients mapping output points (dst) to input points (src)."""
    a, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b.append(v)
    return np.linalg.solve(np.asarray(a, dtype=np.float64),
                           np.asarray(b, dtype=np.float64)).tolist()


def _camera(img: Image.Image, s: Stream) -> Image.Image:
    w, h = img.size
    m = 0.06
    dst = [(w * s.uniform(0, m), h * s.uniform(0, m)),
           (w * (1 - s.uniform(0, m)), h * s.uniform(0, m)),
           (w * (1 - s.uniform(0, m)), h * (1 - s.uniform(0, m))),
           (w * s.uniform(0, m), h * (1 - s.uniform(0, m)))]
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    bg = (s.randint(70, 140), s.randint(60, 120), s.randint(50, 100))
    img = img.transform((w, h), Image.PERSPECTIVE, _perspective_coeffs(dst, src),
                        resample=Image.BICUBIC, fillcolor=bg)
    arr = np.asarray(img, dtype=np.float32).copy()
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    theta = s.uniform(0.0, 2 * math.pi)
    g = math.cos(theta) * xx / w + math.sin(theta) * yy / h
    g = (g - g.min()) / max(1e-6, float(g.max() - g.min()))
    lo, hi = s.uniform(0.72, 0.9), s.uniform(0.98, 1.06)
    arr *= (lo + (hi - lo) * g)[..., None]

    if s.chance(0.6):
        x0, slope, width = s.uniform(0, w), s.uniform(-0.5, 0.5), s.uniform(0.1, 0.3) * w
        band = np.abs(xx - (x0 + slope * yy)) < width
        shade = np.where(band, s.uniform(0.65, 0.85), 1.0).astype(np.float32)
        shade_img = Image.fromarray((shade * 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(25))
        arr *= (np.asarray(shade_img, dtype=np.float32) / 255.0)[..., None]

    rng = _rng(s)
    small = rng.normal(1.0, 0.04, size=(max(1, h // 16), max(1, w // 16)))
    tex_img = Image.fromarray(np.clip((small - 0.8) / 0.4 * 255, 0, 255).astype(np.uint8))
    tex = np.asarray(tex_img.resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0 * 0.4 + 0.8
    arr *= tex[..., None]

    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    if s.chance(0.4):  # hand-shake motion blur: horizontal or vertical 5-tap kernel
        line = [0.0] * 10 + [1.0] * 5 + [0.0] * 10
        kernel = line if s.chance(0.5) else [line[5 * c + r] for r in range(5) for c in range(5)]
        out = out.filter(ImageFilter.Kernel((5, 5), kernel, scale=5))
    return out


def augment(png: bytes, tier: str, s: Stream) -> tuple[bytes, str]:
    if tier not in TIERS:
        raise ValueError(f"unknown tier {tier!r}")
    img = Image.open(io.BytesIO(png)).convert("RGB")
    if tier == "clean":
        return _png(img), "image/png"
    if tier == "scan":
        return _jpeg(_scan(img, s.child("scan")), s.randint(40, 80)), "image/jpeg"
    return _jpeg(_camera(img, s.child("camera")), s.randint(60, 90)), "image/jpeg"
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/gen/test_augment.py -v`
Expected: 7 passed.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/gen/augment.py tests/gen/test_augment.py
git commit -m "feat(gen): scan and camera difficulty tiers" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Round builder and golden ground truth

**Files:**
- Create: `ledgerline/gen/round.py`, `scripts/make_golden.py`, `tests/golden/truth_v1.json` (written by the script)
- Test: `tests/gen/test_round.py`

**Interfaces:**
- Consumes: `BUILDERS`, `render_html`, `page_width`, `Renderer`, `augment`, `TIERS`, `canonical_json`, `sha256_hex`, `SCHEMA_IDS`.
- Produces:
  - `K_DEFAULT = 8` and `DEFECT_RATE = 0.10`;
  - `plan_round(seed: bytes, k: int = 8) -> list[DocPlan]`. The 9 (family, tier) combinations are shuffled per seed and the first k taken, cycling when k > 9;
  - `build_truth(plan) -> TruthDoc`;
  - `doc_id(seed, idx) -> str`, a 32-hex-character id;
  - `truth_sha256(truth) -> str`;
  - `RenderedDoc(doc_id, plan, truth, image, mime, image_sha256, truth_sha256, stratum="syn")`, frozen;
  - `render_round(seed: bytes, renderer, k: int = 8) -> list[RenderedDoc]`, where augmentation uses `Stream(seed, doc_idx, "augment")`.

- [ ] **Step 1: Write the failing tests**

`tests/gen/test_round.py`:

```python
import io
import json
import pathlib
from collections import Counter

import pytest
from PIL import Image

from ledgerline.canon import sha256_hex
from ledgerline.gen.round import (DEFECT_RATE, build_truth, doc_id, plan_round, render_round,
                                  truth_sha256)

SEED = bytes(range(32))
GOLDEN = pathlib.Path(__file__).parents[1] / "golden" / "truth_v1.json"


def test_plan_round_deterministic_and_stratified():
    plans = plan_round(SEED)
    assert plans == plan_round(SEED)
    assert len(plans) == 8
    fams = Counter(p.schema_id for p in plans)
    tiers = Counter(p.tier for p in plans)
    assert len(fams) == 3 and min(fams.values()) >= 2
    assert len(tiers) == 3 and min(tiers.values()) >= 2
    assert [p.doc_idx for p in plans] == list(range(8))


def test_plan_round_cycles_when_k_exceeds_combos():
    assert len(plan_round(SEED, 12)) == 12


def test_defect_rate():
    plans = [p for i in range(300) for p in plan_round(i.to_bytes(2, "big") + bytes(30))]
    rate = sum(p.defective for p in plans) / len(plans)
    assert abs(rate - DEFECT_RATE) < 0.04


def test_doc_id_and_hash():
    assert len(doc_id(SEED, 0)) == 32 and doc_id(SEED, 0) != doc_id(SEED, 1)
    t = build_truth(plan_round(SEED)[0]).truth
    assert truth_sha256(t) == truth_sha256(json.loads(json.dumps(t)))


def test_golden_truth_unchanged():
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    for entry in golden:
        seed = bytes.fromhex(entry["seed"])
        got = [
            {"schema_id": p.schema_id, "tier": p.tier, "variant": p.variant,
             "defective": p.defective, "truth_sha256": truth_sha256(build_truth(p).truth)}
            for p in plan_round(seed, 8)
        ]
        assert got == entry["docs"]


@pytest.mark.render
def test_render_round(renderer):
    docs = render_round(SEED, renderer, k=3)
    assert len(docs) == 3
    for d in docs:
        assert d.image_sha256 == sha256_hex(d.image)
        assert d.mime == ("image/png" if d.plan.tier == "clean" else "image/jpeg")
        Image.open(io.BytesIO(d.image)).load()
        assert d.stratum == "syn"
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/gen/test_round.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.gen.round'`.

- [ ] **Step 3: Implement `ledgerline/gen/round.py`**

```python
"""One round of documents: plan (cheap), truth (cheap), render (needs Chromium)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from ..canon import canonical_json, sha256_hex
from ..schemas import SCHEMA_IDS
from .augment import TIERS, augment
from .doc import DocPlan, TruthDoc
from .families import BUILDERS
from .prng import Stream
from .render import page_width, render_html

K_DEFAULT = 8
DEFECT_RATE = 0.10


def plan_round(seed: bytes, k: int = K_DEFAULT) -> list[DocPlan]:
    combos = Stream(seed, 0, "round/plan").shuffle([(f, t) for f in SCHEMA_IDS for t in TIERS])
    plans = []
    for i in range(k):
        family, tier = combos[i % len(combos)]
        meta = Stream(seed, i, "doc/meta")
        plans.append(DocPlan(seed=seed, doc_idx=i, schema_id=family, tier=tier,
                             variant=meta.uint(3), defective=meta.chance(DEFECT_RATE)))
    return plans


def build_truth(plan: DocPlan) -> TruthDoc:
    return BUILDERS[plan.schema_id](plan)


def doc_id(seed: bytes, idx: int) -> str:
    return hashlib.sha256(b"ledgerline-doc/1" + seed + idx.to_bytes(8, "big")).hexdigest()[:32]


def truth_sha256(truth: dict[str, Any]) -> str:
    return sha256_hex(canonical_json(truth))


@dataclass(frozen=True)
class RenderedDoc:
    doc_id: str
    plan: DocPlan
    truth: dict[str, Any]
    image: bytes
    mime: str
    image_sha256: str
    truth_sha256: str
    stratum: str = "syn"


def render_round(seed: bytes, renderer, k: int = K_DEFAULT) -> list[RenderedDoc]:
    out = []
    for plan in plan_round(seed, k):
        td = build_truth(plan)
        png = renderer.render(render_html(td), page_width(td))
        image, mime = augment(png, plan.tier, Stream(seed, plan.doc_idx, "augment"))
        out.append(RenderedDoc(doc_id(seed, plan.doc_idx), plan, td.truth, image, mime,
                               sha256_hex(image), truth_sha256(td.truth)))
    return out
```

- [ ] **Step 4: Write `scripts/make_golden.py` and generate the golden file**

```python
"""Freeze ground-truth hashes for fixed seeds.

Re-run ONLY for an intentional generator change, and then write truth_v2.json instead of
overwriting v1 (logs record the generator version).
"""

import json
import pathlib

from ledgerline.gen.round import build_truth, plan_round, truth_sha256

SEEDS = [bytes([i]) * 32 for i in range(3)]
OUT = pathlib.Path(__file__).resolve().parents[1] / "tests" / "golden" / "truth_v1.json"

data = [
    {
        "seed": seed.hex(),
        "docs": [
            {"schema_id": p.schema_id, "tier": p.tier, "variant": p.variant,
             "defective": p.defective, "truth_sha256": truth_sha256(build_truth(p).truth)}
            for p in plan_round(seed, 8)
        ],
    }
    for seed in SEEDS
]
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(f"wrote {OUT}")
```

Run: `uv run python scripts/make_golden.py`
Expected: `wrote ...tests/golden/truth_v1.json`. Open the file and confirm it has 3 seeds × 8 docs.

- [ ] **Step 5: Run to verify they pass**

Run: `uv run pytest tests/gen/test_round.py -v`
Expected: 6 passed.

- [ ] **Step 6: Commit**

```bash
git add ledgerline/gen/round.py scripts/make_golden.py tests/golden tests/gen/test_round.py
git commit -m "feat(gen): stratified round builder and golden ground-truth hashes" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

CI (ubuntu) runs `test_golden_truth_unchanged` on every push. That is the cross-platform proof that ground truth generated on Windows equals ground truth on Linux.

---
### Task 11: Text and id normalization

**Files:**
- Create: `ledgerline/score/__init__.py` (empty), `ledgerline/score/normalize.py`
- Test: `tests/score/test_normalize.py`

**Interfaces:**
- Produces:
  - `canon_text(s: str, casefold: bool = False) -> str`. It applies, in order:
    1. the confusable map (`Ð` U+00D0 / `Ɖ` U+0189 → `Đ` U+0110; `ð` U+00F0 / `ɖ` U+0256 → `đ` U+0111);
    2. Vietnamese tone placement: on word-final `oa`, `oe` and `uy` (not after `q`) the tone moves to the first vowel, so `hoà`→`hòa`, `khoẻ`→`khỏe`, `thuỷ`→`thủy`;
    3. NFC;
    4. whitespace collapse;
    5. optional casefold.
  - `canon_id(s: str) -> str`: NFKC, the confusable map, all whitespace removed, uppercase.
- Enum and date values need no normalizer: schema validation already restricts them, and they compare exactly.

- [ ] **Step 1: Write the failing tests**

`tests/score/test_normalize.py`:

```python
import unicodedata

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ledgerline.score.normalize import canon_id, canon_text

TONES = "̣̀́̃̉"


@pytest.mark.parametrize(
    "old,new",
    [("hoà", "hòa"), ("khoẻ", "khỏe"), ("thuỷ", "thủy"), ("tuỳ", "tùy"), ("hoạ", "họa"),
     ("Hoà Bình", "Hòa Bình"), ("HOÀ", "HÒA"), ("Phường Hoà Khánh", "Phường Hòa Khánh")],
)
def test_tone_placement_equivalent(old, new):
    assert canon_text(old) == canon_text(new) == unicodedata.normalize("NFC", new)


def test_tone_placement_only_word_final():
    assert canon_text("hoàng") == "hoàng"
    assert canon_text("Huỳnh") == "Huỳnh"
    assert canon_text("toán") == "toán"


def test_tone_placement_not_after_q():
    assert canon_text("quý") == "quý"


def test_nfd_input_equals_nfc():
    s = "Nguyễn Văn Đức, Thành phố Hồ Chí Minh"
    assert canon_text(unicodedata.normalize("NFD", s)) == s


def test_confusable_d():
    assert canon_text("Ðức") == "Đức"
    assert canon_text("Ɖð") == "Đđ"


def test_whitespace_collapse():
    assert canon_text("  Công  ty\tTNHH\n An ") == "Công ty TNHH An"


def test_casefold_flag():
    assert canon_text("CÔNG TY ĐẠI PHÁT", casefold=True) == canon_text("Công ty Đại Phát", casefold=True)
    assert canon_text("CÔNG TY") != canon_text("Công ty")


def test_canon_id():
    assert canon_id(" ci - 2026 - 00012 ") == "CI-2026-00012"
    assert canon_id("ＣＩ２０２６") == "CI2026"
    assert canon_id("0101234567 - 001") == "0101234567-001"
    assert canon_id("1c26tAA") == "1C26TAA"


@given(st.text(alphabet="aoeuyqhnAOEUYQ ĐđÐ" + TONES, max_size=16), st.booleans())
def test_idempotent_and_nfc(s, fold):
    once = canon_text(s, fold)
    assert canon_text(once, fold) == once
    assert unicodedata.is_normalized("NFC", once)
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/score/test_normalize.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.score'`.

- [ ] **Step 3: Implement `ledgerline/score/normalize.py`**

```python
"""Normalization applied to both ground truth and prediction before comparing them."""

from __future__ import annotations

import re
import unicodedata

_CONFUSABLES = str.maketrans({"Ð": "Đ", "Ɖ": "Đ",
                              "ð": "đ", "ɖ": "đ"})
_TONES = "̣̀́̃̉"  # huyền, sắc, ngã, hỏi, nặng (NFD combining marks)
_END = r"(?![\ẁ-ͯ])"  # end of word: no letter and no further combining mark
# "hoà" / "khoẻ" / "thuỷ" (tone on the 2nd vowel) -> "hòa" / "khỏe" / "thủy" (tone on the 1st).
_OA_OE = re.compile(rf"([oO])([aAeE])([{_TONES}]){_END}")
_UY = re.compile(rf"(?<![qQ])([uU])([yY])([{_TONES}]){_END}")


def canon_text(s: str, casefold: bool = False) -> str:
    s = unicodedata.normalize("NFD", s.translate(_CONFUSABLES))
    s = _UY.sub(r"\1\3\2", _OA_OE.sub(r"\1\3\2", s))
    s = " ".join(unicodedata.normalize("NFC", s).split())
    return unicodedata.normalize("NFC", s.casefold()) if casefold else s


def canon_id(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).translate(_CONFUSABLES)
    return "".join(s.split()).upper()
```

`ledgerline/score/__init__.py`: an empty file.

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/score/test_normalize.py -v`
Expected: 16 passed.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/score tests/score/test_normalize.py
git commit -m "feat(score): Vietnamese-aware text and id normalization" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: Typed field comparators

**Files:**
- Create: `ledgerline/score/fields.py`
- Test: `tests/score/test_fields.py`

**Interfaces:**
- Consumes: `FieldSpec` (Task 3), `canon_text` and `canon_id` (Task 11).
- Produces:
  - `cer(gt: str, pred: str) -> float`: Levenshtein distance / len(gt).
  - `field_value(f: FieldSpec, gt, pred) -> float` ∈ [−3, +1], following the Global Constraints table.
    - A blank or whitespace-only string prediction counts as null.
    - A value of the wrong JSON type counts as wrong, never as a crash.

- [ ] **Step 1: Write the failing tests**

`tests/score/test_fields.py`:

```python
import unicodedata

import pytest

from ledgerline.schemas import VN_TAX_RATES, FieldSpec
from ledgerline.score.fields import cer, field_value

TOTAL = FieldSpec("total", "amount", critical=True)
SUB = FieldSpec("subtotal", "amount")
NAME = FieldSpec("seller.name", "text", casefold=True)
ADDR = FieldSpec("seller.address", "text")
INV = FieldSpec("invoice_number", "id", critical=True)
QTY = FieldSpec("quantity", "quantity")
DATE = FieldSpec("issue_date", "date", critical=True)
FLAG = FieldSpec("arithmetic_consistent", "bool")
RATE = FieldSpec("tax_rate", "enum", enum=VN_TAX_RATES)


@pytest.mark.parametrize("gt,pred,v", [(None, None, 1.0), (None, 5, -1.0), (5, None, 0.0)])
def test_null_table(gt, pred, v):
    assert field_value(SUB, gt, pred) == v


def test_empty_string_is_null():
    assert field_value(ADDR, None, "") == 1.0
    assert field_value(ADDR, "Số 1 Lê Lợi", "   ") == 0.0
    assert field_value(INV, None, " ") == 1.0


@pytest.mark.parametrize(
    "f,gt,pred,v",
    [
        (TOTAL, 1250000, 1250000, 1.0),
        (TOTAL, 1250000, 1250001, -3.0),
        (SUB, 100, 101, -1.0),
        (TOTAL, 100, 100.0, -3.0),
        (TOTAL, 1, True, -3.0),
        (TOTAL, 100, "100", -3.0),
    ],
)
def test_amount_exact(f, gt, pred, v):
    assert field_value(f, gt, pred) == v


@pytest.mark.parametrize("gt,pred,v", [(2.5, 2.5, 1.0), (3, 3.0, 1.0), (2.5, 2.501, -1.0),
                                       (2.5, 2.5000001, 1.0), (3, float("nan"), -1.0)])
def test_quantity(gt, pred, v):
    assert field_value(QTY, gt, pred) == v


def test_id_normalized():
    assert field_value(INV, "CI-2026-00012", " ci-2026-00012 ") == 1.0
    assert field_value(INV, "CI-2026-00012", "CI-2026-00013") == -3.0


def test_text_cer():
    assert cer("abcdefghij", "abcdefghiX") == pytest.approx(0.1)
    assert field_value(ADDR, "abcdefghij", "abcdefghij") == 1.0
    assert field_value(ADDR, "abcdefghij", "abcdefghiX") == pytest.approx(0.6)
    assert field_value(ADDR, "abcdefghij", "xxxxxxxxxx") == -1.0
    assert field_value(ADDR, "abc", 123) == -1.0


def test_casefold_only_for_names():
    assert field_value(NAME, "Công ty TNHH Đại Phát", "CÔNG TY TNHH ĐẠI PHÁT") == 1.0
    assert field_value(ADDR, "Số 1 Lê Lợi", "SỐ 1 LÊ LỢI") < 1.0


def test_vietnamese_variants_score_as_identical():
    gt = "Phường Hòa Khánh, TP. Đà Nẵng"
    assert field_value(ADDR, gt, unicodedata.normalize("NFD", gt)) == 1.0
    assert field_value(ADDR, gt, "Phường Hoà Khánh, TP. Ðà Nẵng") == 1.0


def test_date_bool_enum():
    assert field_value(DATE, "2026-03-05", "2026-03-05") == 1.0
    assert field_value(DATE, "2026-03-05", "2026-05-03") == -3.0
    assert field_value(FLAG, True, True) == 1.0
    assert field_value(FLAG, False, True) == -1.0
    assert field_value(FLAG, True, 1) == -1.0
    assert field_value(RATE, "KCT", "KCT") == 1.0
    assert field_value(RATE, "10", "8") == -1.0


def test_cer_edge():
    assert cer("", "") == 0.0
    assert cer("", "x") == 1.0
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/score/test_fields.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.score.fields'`.

- [ ] **Step 3: Implement `ledgerline/score/fields.py`**

```python
"""Typed field comparators. Value in [-3, +1]; see spec §5."""

from __future__ import annotations

import math
from typing import Any

from rapidfuzz.distance import Levenshtein

from ..schemas import FieldSpec
from .normalize import canon_id, canon_text


def cer(gt: str, pred: str) -> float:
    if not gt:
        return 0.0 if not pred else 1.0
    return Levenshtein.distance(gt, pred) / len(gt)


def _is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _equal(f: FieldSpec, gt: Any, pred: Any) -> bool:
    if f.type == "amount":
        return type(pred) is int and pred == gt
    if f.type == "quantity":
        return _is_num(pred) and round(pred * 1000) == round(gt * 1000)
    if f.type == "id":
        return isinstance(pred, str) and canon_id(pred) == canon_id(gt)
    if f.type in ("date", "enum"):
        return isinstance(pred, str) and pred.strip() == gt
    if f.type == "bool":
        return isinstance(pred, bool) and pred is gt
    raise ValueError(f"no exact comparator for type {f.type!r}")


def field_value(f: FieldSpec, gt: Any, pred: Any) -> float:
    if isinstance(pred, str) and not pred.strip():
        pred = None
    if gt is None:
        return 1.0 if pred is None else -1.0
    if pred is None:
        return 0.0
    if f.type == "text":
        if not isinstance(pred, str):
            return -1.0
        s = max(0.0, 1.0 - 2.0 * cer(canon_text(gt, f.casefold), canon_text(pred, f.casefold)))
        return 2.0 * s - 1.0
    if _equal(f, gt, pred):
        return 1.0
    return -3.0 if f.critical else -1.0
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/score/test_fields.py -v`
Expected: 21 passed.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/score/fields.py tests/score/test_fields.py
git commit -m "feat(score): typed field comparators with exact amounts" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: Line-item matching

**Files:**
- Create: `ledgerline/score/lineitems.py`
- Test: `tests/score/test_lineitems.py`

**Interfaces:**
- Consumes: `field_value`, `FieldSpec`, `get_schema`.
- Produces:
  - `MIN_SIM = 0.5`;
  - `row_sim(fields, gt_row: dict, pred_row: dict) -> float`: the mean over row fields of `max(0, v_f)`;
  - `RowsResult(f1, precision, recall, matched)`, frozen, where `matched` is a tuple of `(gt_idx, pred_idx, sim)`;
  - `score_rows(fields, gt_rows, pred_rows) -> RowsResult`. `None` counts as an empty list.
- **Similarities below `MIN_SIM` are zeroed before the assignment** (not dropped after it). That makes the matched total, and so F1 = 2·T/(n_pred + n_gt), the maximum of a function that never decreases in any pair's similarity.

- [ ] **Step 1: Write the failing tests**

`tests/score/test_lineitems.py`:

```python
import pytest

from ledgerline.schemas import get_schema
from ledgerline.score.lineitems import MIN_SIM, row_sim, score_rows

FIELDS = get_schema("commercial_invoice.v1").line
ROWS = [
    {"description": "Cotton T-shirts, knitted", "hs_code": "6109.10", "quantity": 1200,
     "unit_price": 350, "amount": 420000},
    {"description": "Men's denim trousers", "hs_code": "6203.42", "quantity": 300,
     "unit_price": 1250, "amount": 375000},
    {"description": "LED panel lights 40W", "hs_code": "9405.11", "quantity": 2.5,
     "unit_price": 900, "amount": 2250},
]
SPAM = {"description": "zzz"}


def test_perfect():
    r = score_rows(FIELDS, ROWS, ROWS)
    assert (r.f1, r.precision, r.recall) == (1.0, 1.0, 1.0)
    assert [(i, j) for i, j, _ in r.matched] == [(0, 0), (1, 1), (2, 2)]


def test_order_invariant():
    assert score_rows(FIELDS, ROWS, list(reversed(ROWS))).f1 == 1.0


def test_both_empty_is_perfect():
    assert score_rows(FIELDS, [], None).f1 == 1.0


def test_one_side_empty_is_zero():
    assert score_rows(FIELDS, ROWS, []).f1 == 0.0
    assert score_rows(FIELDS, [], ROWS).f1 == 0.0


def test_spam_rows_lower_precision():
    r = score_rows(FIELDS, ROWS, ROWS + [SPAM] * 10)
    assert r.recall == 1.0
    assert r.precision == pytest.approx(3 / 13)
    assert r.f1 == pytest.approx(6 / 16)


def test_missing_row_lowers_recall():
    r = score_rows(FIELDS, ROWS, ROWS[:2])
    assert r.precision == 1.0 and r.recall == pytest.approx(2 / 3)


def test_one_wrong_field_is_partial_credit():
    pred = [dict(ROWS[0], amount=1), ROWS[1], ROWS[2]]
    assert row_sim(FIELDS, ROWS[0], pred[0]) == pytest.approx(0.8)
    assert score_rows(FIELDS, ROWS, pred).f1 == pytest.approx(2 * 2.8 / 6)


def test_below_min_sim_is_unmatched():
    pred = [{"description": ROWS[0]["description"]}]
    assert row_sim(FIELDS, ROWS[0], pred[0]) < MIN_SIM
    r = score_rows(FIELDS, ROWS[:1], pred)
    assert r.f1 == 0.0 and r.matched == ()


def test_merged_rows_get_at_most_one_match():
    merged = {"description": ROWS[0]["description"] + " " + ROWS[1]["description"],
              "hs_code": "6109.10", "quantity": 1500, "unit_price": None, "amount": 795000}
    assert score_rows(FIELDS, ROWS[:2], [merged]).recall <= 0.5
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/score/test_lineitems.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.score.lineitems'`.

- [ ] **Step 3: Implement `ledgerline/score/lineitems.py`**

```python
"""Order-invariant line-item scoring: Hungarian assignment on row similarity."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np
from scipy.optimize import linear_sum_assignment

from ..schemas import FieldSpec
from .fields import field_value

MIN_SIM = 0.5


@dataclass(frozen=True)
class RowsResult:
    f1: float
    precision: float
    recall: float
    matched: tuple[tuple[int, int, float], ...]


def row_sim(fields: Sequence[FieldSpec], gt_row: dict[str, Any], pred_row: dict[str, Any]) -> float:
    vals = [max(0.0, field_value(f, gt_row.get(f.path), pred_row.get(f.path))) for f in fields]
    return sum(vals) / len(vals)


def score_rows(fields: Sequence[FieldSpec], gt_rows, pred_rows) -> RowsResult:
    gt_rows, pred_rows = list(gt_rows or []), list(pred_rows or [])
    if not gt_rows and not pred_rows:
        return RowsResult(1.0, 1.0, 1.0, ())
    if not gt_rows or not pred_rows:
        return RowsResult(0.0, 0.0, 0.0, ())
    sim = np.array([[row_sim(fields, g, p) for p in pred_rows] for g in gt_rows], dtype=np.float64)
    gated = np.where(sim >= MIN_SIM, sim, 0.0)
    rows, cols = linear_sum_assignment(gated, maximize=True)
    matched = tuple((int(i), int(j), float(gated[i, j]))
                    for i, j in zip(rows, cols) if gated[i, j] > 0.0)
    total = sum(m[2] for m in matched)
    precision, recall = total / len(pred_rows), total / len(gt_rows)
    f1 = 2.0 * total / (len(pred_rows) + len(gt_rows))
    return RowsResult(f1, precision, recall, matched)
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/score/test_lineitems.py -v`
Expected: 9 passed.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/score/lineitems.py tests/score/test_lineitems.py
git commit -m "feat(score): Hungarian line-item matching with soft F1" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14: Document score

**Files:**
- Create: `ledgerline/score/document.py`
- Test: `tests/score/test_document.py`

**Interfaces:**
- Consumes: `validate`, `get_schema`, `get_path`, `field_value`, `score_rows`.
- Produces:
  - `W_HEADER = 0.65`, `W_ROWS = 0.35`;
  - `DocScore(valid: bool, reason: str, doc_acc: float, header: float, f1_rows: float, field_values: dict[str, float])`, frozen;
  - `score_document(schema_id: str, truth: dict, pred: Any) -> DocScore`.
- `pred` is the miner's `result` object. Signature and cap checks happen before this (Plan 2 and Task 15). **Any validation error gives `valid=False` and `doc_acc=0.0`.**

- [ ] **Step 1: Write the failing tests**

`tests/score/test_document.py`:

```python
import copy

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ledgerline.gen.doc import DocPlan
from ledgerline.gen.families import BUILDERS
from ledgerline.schemas import SCHEMA_IDS, get_path, get_schema
from ledgerline.score.document import score_document

SEED = bytes(range(32))


def truth_for(fam, seed=SEED, idx=0):
    return BUILDERS[fam](DocPlan(seed, idx, fam, "clean", 0, False)).truth


def set_path(obj, path, value):
    *parents, leaf = path.split(".")
    for p in parents:
        obj = obj[p]
    obj[leaf] = value


def corrupt(f, v):
    """A wrong, schema-valid value for field f whose ground truth is v."""
    if v is None:
        return {"amount": 1, "quantity": 1, "date": "2000-01-01", "id": "X", "text": "zzzz",
                "bool": True, "enum": f.enum[0] if f.enum else None}[f.type]
    if f.type in ("amount", "quantity"):
        return v + 1
    if f.type == "date":
        return "2000-01-01" if v != "2000-01-01" else "2000-01-02"
    if f.type == "id":
        return v + "9"
    if f.type == "text":
        return "zz" + v[::-1]
    if f.type == "bool":
        return not v
    return next(e for e in f.enum if e != v)


@pytest.mark.parametrize("fam", SCHEMA_IDS)
def test_perfect_prediction_scores_one(fam):
    t = truth_for(fam)
    s = score_document(fam, t, copy.deepcopy(t))
    assert s.valid and s.doc_acc == 1.0 and s.header == 1.0 and s.f1_rows == 1.0


def test_string_amount_invalidates_document():
    t = truth_for("vn_einvoice.v1")
    pred = copy.deepcopy(t)
    pred["total"] = "1.250.000"
    s = score_document("vn_einvoice.v1", t, pred)
    assert not s.valid and s.doc_acc == 0.0 and s.reason


def test_float_amount_invalidates_document():
    t = truth_for("commercial_invoice.v1")
    pred = copy.deepcopy(t)
    pred["line_items"][0]["amount"] = float(pred["line_items"][0]["amount"])
    assert score_document("commercial_invoice.v1", t, pred).doc_acc == 0.0


@pytest.mark.parametrize("pred", [None, [1, 2], "total: 5", 42])
def test_non_object_prediction_is_invalid(pred):
    t = truth_for("receipt.v1")
    assert not score_document("receipt.v1", t, pred).valid


def test_unknown_key_is_invalid():
    t = truth_for("receipt.v1")
    assert not score_document("receipt.v1", t, {**t, "notes": "hi"}).valid


def test_critical_field_weighs_more():
    t = truth_for("commercial_invoice.v1")
    wrong_total = copy.deepcopy(t)
    wrong_total["total"] += 1
    wrong_sub = copy.deepcopy(t)
    wrong_sub["subtotal"] += 1
    fam = "commercial_invoice.v1"
    assert score_document(fam, t, wrong_total).doc_acc < score_document(fam, t, wrong_sub).doc_acc


def test_empty_prediction_is_valid_but_low():
    t = truth_for("commercial_invoice.v1")
    s = score_document("commercial_invoice.v1", t, {})
    assert s.valid and 0.0 <= s.doc_acc < 0.65 and s.f1_rows == 0.0


@given(seed=st.binary(min_size=32, max_size=32), fam=st.sampled_from(SCHEMA_IDS), data=st.data())
def test_fixing_a_header_field_never_lowers_score(seed, fam, data):
    t = truth_for(fam, seed)
    header = get_schema(fam).header
    picks = data.draw(st.lists(st.integers(0, len(header) - 1), min_size=1, max_size=6, unique=True))
    pred = copy.deepcopy(t)
    for i in picks:
        set_path(pred, header[i].path, corrupt(header[i], get_path(t, header[i].path)))
    before = score_document(fam, t, pred)
    assert before.valid
    for i in picks:
        set_path(pred, header[i].path, get_path(t, header[i].path))
        after = score_document(fam, t, pred)
        assert after.doc_acc >= before.doc_acc
        before = after
    assert before.doc_acc == 1.0


def test_fixing_a_line_field_raises_score():
    t = truth_for("commercial_invoice.v1")
    pred = copy.deepcopy(t)
    pred["line_items"][0]["amount"] += 1
    pred["line_items"][0]["hs_code"] += "9"
    worse = score_document("commercial_invoice.v1", t, pred).doc_acc
    pred["line_items"][0]["amount"] -= 1
    assert score_document("commercial_invoice.v1", t, pred).doc_acc > worse
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/score/test_document.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.score.document'`.

- [ ] **Step 3: Implement `ledgerline/score/document.py`**

```python
"""doc_acc = 0.65 * header + 0.35 * F1_rows (spec §5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..schemas import get_path, get_schema, validate
from .fields import field_value
from .lineitems import score_rows

W_HEADER = 0.65
W_ROWS = 0.35


@dataclass(frozen=True)
class DocScore:
    valid: bool
    reason: str
    doc_acc: float
    header: float
    f1_rows: float
    field_values: dict[str, float] = field(default_factory=dict)


def score_document(schema_id: str, truth: dict[str, Any], pred: Any) -> DocScore:
    errors = validate(schema_id, pred)
    if errors:
        return DocScore(False, "schema: " + errors[0][:200], 0.0, 0.0, 0.0)
    spec = get_schema(schema_id)
    values: dict[str, float] = {}
    num = den = 0.0
    for f in spec.header:
        v = field_value(f, get_path(truth, f.path), get_path(pred, f.path))
        w = 2.0 if f.critical else 1.0
        values[f.path] = v
        num += w * v
        den += w
    header = max(0.0, num / den)
    rows = score_rows(spec.line, truth.get("line_items"), pred.get("line_items"))
    return DocScore(True, "", W_HEADER * header + W_ROWS * rows.f1, header, rows.f1, values)
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/score/test_document.py -v`
Expected: 14 passed.

If `test_perfect_prediction_scores_one` gives 0.9999999999999999, check that `W_HEADER * 1.0 + W_ROWS * 1.0 == 1.0` in Python (it does: 0.65 + 0.35 == 1.0). Do not round scores.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/score/document.py tests/score/test_document.py
git commit -m "feat(score): document score with schema gate and critical weights" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15: Response caps (pre-parse hardening)

**Files:**
- Create: `ledgerline/protocol/__init__.py` (empty), `ledgerline/protocol/caps.py`
- Test: `tests/protocol/test_caps.py`

**Interfaces:**
- Consumes: `MAX_ROWS`, `MAX_STR` from `ledgerline.schemas.registry`.
- Produces:
  - `MAX_BODY = 262_144` and `MAX_DEPTH = 8`;
  - `max_rows(n_gt: int) -> int` = `min(200, 2*n_gt + 10)`;
  - `CapResult(ok: bool, reason: str, obj: Any = None)`, frozen;
  - `check_response(body: bytes, n_gt_rows: int) -> CapResult`. `body` is the raw HTTP body of the envelope `{"request_id", "schema_id", "result", "confidence"}`.
- Order of checks:
  1. size;
  2. a byte-level bracket-depth scan, so deep nesting is rejected before `json.loads` runs;
  3. UTF-8 decoding;
  4. `json.loads`, rejecting non-finite numbers and over-long integers;
  5. an iterative walk checking string and key length;
  6. the row cap on `result.line_items`.

  **No exception escapes.**

- [ ] **Step 1: Write the failing tests**

`tests/protocol/test_caps.py`:

```python
import json
import time

import pytest

from ledgerline.protocol.caps import MAX_BODY, check_response, max_rows


def env(result, **extra):
    return json.dumps({"request_id": "ab" * 16, "schema_id": "receipt.v1", "result": result,
                       **extra}).encode()


def test_ok():
    r = check_response(env({"total": 5, "line_items": [{"amount": 5}]}), 1)
    assert r.ok and r.obj["result"]["total"] == 5


def test_max_rows():
    assert max_rows(0) == 10 and max_rows(5) == 20 and max_rows(150) == 200


def test_body_too_large():
    r = check_response(b" " * (MAX_BODY + 1), 1)
    assert not r.ok and r.reason == "body_too_large"


@pytest.mark.parametrize("body", [b"[" * 100_000, b'{"a":' * 50_000, b"[" * 9 + b"]" * 9])
def test_too_deep(body):
    r = check_response(body, 1)
    assert not r.ok and r.reason == "too_deep"


def test_brackets_inside_strings_do_not_count():
    assert check_response(env({"seller": {"name": "[[[[[[[[[[[[[[[[{{{{{{{{"}}), 1).ok


@pytest.mark.parametrize("token", [b"NaN", b"Infinity", b"-Infinity", b"1e999"])
def test_non_finite_rejected(token):
    r = check_response(b'{"result": {"total": ' + token + b"}}", 1)
    assert not r.ok and r.reason.startswith("bad_json")


def test_huge_integer_rejected():
    r = check_response(b'{"result": {"total": ' + b"9" * 5000 + b"}}", 1)
    assert not r.ok and r.reason.startswith("bad_json")


def test_invalid_utf8_rejected():
    assert check_response(b'{"result": "\xff\xfe"}', 1).reason == "bad_utf8"


def test_not_an_object():
    assert check_response(b"[1, 2, 3]", 1).reason == "not_object"


def test_long_string_and_long_key():
    assert check_response(env({"seller": {"name": "x" * 1025}}), 1).reason == "string_too_long"
    assert check_response(env({"k" * 1025: 1}), 1).reason == "string_too_long"


def test_too_many_rows():
    rows = [{"amount": 1}] * 21
    assert check_response(env({"line_items": rows}), 5).reason == "too_many_rows"
    assert check_response(env({"line_items": rows[:20]}), 5).ok


def test_worst_case_is_fast():
    body = b'{"a":"' + b"[" * (MAX_BODY - 16) + b'"}'
    t0 = time.perf_counter()
    check_response(body, 1)
    assert time.perf_counter() - t0 < 1.0
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/protocol/test_caps.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.protocol'`.

- [ ] **Step 3: Implement `ledgerline/protocol/caps.py`**

```python
"""Hard resource caps on a miner response, applied before anything else touches it."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any

from ..schemas.registry import MAX_ROWS, MAX_STR

MAX_BODY = 262_144
MAX_DEPTH = 8
_TOKENS = re.compile(rb'"(?:[^"\\]|\\.)*"|[\[\]{}]')


@dataclass(frozen=True)
class CapResult:
    ok: bool
    reason: str
    obj: Any = None


def max_rows(n_gt: int) -> int:
    return min(MAX_ROWS, 2 * n_gt + 10)


def _too_deep(body: bytes) -> bool:
    depth = 0
    for m in _TOKENS.finditer(body):
        tok = m.group()
        if tok in (b"[", b"{"):
            depth += 1
            if depth > MAX_DEPTH:
                return True
        elif tok in (b"]", b"}"):
            depth -= 1
    return False


def _no_constants(name: str) -> Any:
    raise ValueError(f"non-finite number {name}")


def _finite_float(s: str) -> float:
    v = float(s)
    if not math.isfinite(v):
        raise ValueError("non-finite number")
    return v


def _long_string(obj: Any) -> bool:
    stack = [obj]
    while stack:
        node = stack.pop()
        if isinstance(node, str):
            if len(node) > MAX_STR:
                return True
        elif isinstance(node, dict):
            for k, v in node.items():
                if len(k) > MAX_STR:
                    return True
                stack.append(v)
        elif isinstance(node, list):
            stack.extend(node)
    return False


def check_response(body: bytes, n_gt_rows: int) -> CapResult:
    if not isinstance(body, (bytes, bytearray)):
        return CapResult(False, "not_bytes")
    if len(body) > MAX_BODY:
        return CapResult(False, "body_too_large")
    if _too_deep(body):
        return CapResult(False, "too_deep")
    try:
        text = bytes(body).decode("utf-8")
    except UnicodeDecodeError:
        return CapResult(False, "bad_utf8")
    try:
        obj = json.loads(text, parse_constant=_no_constants, parse_float=_finite_float)
    except (ValueError, RecursionError) as e:
        return CapResult(False, f"bad_json: {str(e)[:120]}")
    if not isinstance(obj, dict):
        return CapResult(False, "not_object")
    if _long_string(obj):
        return CapResult(False, "string_too_long")
    result = obj.get("result")
    rows = result.get("line_items") if isinstance(result, dict) else None
    if isinstance(rows, list) and len(rows) > max_rows(n_gt_rows):
        return CapResult(False, "too_many_rows")
    return CapResult(True, "", obj)
```

The string regex `"(?:[^"\\]|\\.)*"` skips string contents, so brackets inside strings never count. An unterminated string matches nothing, and `json.loads` rejects it afterwards. The huge-integer case is caught because Python 3.12 limits int conversion to 4300 digits and raises `ValueError`.

`ledgerline/protocol/__init__.py`: an empty file.

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/protocol/test_caps.py -v`
Expected: 17 passed.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/protocol tests/protocol/test_caps.py
git commit -m "feat(protocol): pre-parse response caps (size, depth, NaN, strings, rows)" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16: Aggregation (EMA, baseline-relative skill, latency)

**Files:**
- Create: `ledgerline/score/aggregate.py`
- Test: `tests/score/test_aggregate.py`

**Interfaces:**
- Consumes: `canonical_json`, `sha256_hex`.
- Produces:
  - constants `ALPHA_MIN = 0.1`, `SKILL_FLOOR = 0.02`, `LAT_WINDOW = 20`, `LAT_FREE_S = 8.0`, `LAT_MAX_S = 20.0`, `LAT_MIN_MULT = 0.95`;
  - `FORMULAS = {"v1-syn": {"syn": 1.0}, "v2-syn-photo": {"syn": 0.7, "photo": 0.3}}`;
  - `Track(n: dict[str,int], ema: dict[str,float], latencies: list[list[float]])` with `observe(stratum, mean_score)`;
  - `ScoreState(formula="v1-syn", miners: dict[str, Track], baseline: Track)`;
  - `update_round(state, miner_scores: dict[hk, dict[stratum, list[float]]], miner_latency: dict[hk, list[float]], baseline_scores: dict[stratum, list[float]]) -> ScoreState`. It mutates the state and returns it;
  - `stratum_skill(a, ref) -> float`;
  - `latency_multiplier(track) -> float`;
  - `skill(state, hk) -> float` and `skills(state) -> dict[str, float]`;
  - `forget(state, hk)`;
  - `to_dict(state) -> dict`, `from_dict(d) -> ScoreState`, `state_hash(state) -> str`.
- The caller (the Plan 2 validator) passes a score of **0.0 for every document a miner failed to answer**. Hotkeys absent from `miner_scores` were not queried and stay untouched.

- [ ] **Step 1: Write the failing tests**

`tests/score/test_aggregate.py`:

```python
import pytest

from ledgerline.score.aggregate import (ScoreState, forget, from_dict, latency_multiplier, skill,
                                        skills, state_hash, to_dict, update_round)


def run(state, rounds, *, photo=None, lat=1.0, base=0.5):
    """rounds: list of miner 'a' syn scores, one per round."""
    for x in rounds:
        ms = {"a": {"syn": [x]}}
        bs = {"syn": [base]}
        if photo is not None:
            ms["a"]["photo"] = [photo]
            bs["photo"] = [base]
        update_round(state, ms, {"a": [lat]}, bs)
    return state


def test_first_round_sets_ema_exactly():
    s = run(ScoreState(), [0.8])
    assert s.miners["a"].ema["syn"] == 0.8 and s.miners["a"].n["syn"] == 1


def test_warmup_is_running_mean():
    s = run(ScoreState(), [1.0, 0.0, 1.0, 0.0])
    assert s.miners["a"].ema["syn"] == pytest.approx(0.5)


def test_alpha_floor_after_ten_rounds():
    s = run(ScoreState(), [0.0] * 10 + [1.0])
    assert s.miners["a"].ema["syn"] == pytest.approx(0.1)


def test_skill_is_baseline_relative():
    assert skill(run(ScoreState(), [0.8], base=0.6), "a") == pytest.approx(0.5)


def test_skill_floor():
    assert skill(run(ScoreState(), [0.505], base=0.5), "a") == 0.0
    assert skill(run(ScoreState(), [0.52], base=0.5), "a") == pytest.approx(0.04)


def test_below_baseline_is_zero():
    assert skill(run(ScoreState(), [0.3], base=0.5), "a") == 0.0


def test_perfect_baseline_gives_zero_not_crash():
    assert skill(run(ScoreState(), [1.0], base=1.0), "a") == 0.0


def test_v2_formula_needs_photo():
    s = run(ScoreState(formula="v2-syn-photo"), [0.9])
    assert skill(s, "a") == 0.0
    s = run(ScoreState(formula="v2-syn-photo"), [0.9], photo=0.7)
    assert skill(s, "a") == pytest.approx(0.8**0.7 * 0.4**0.3)


def test_v1_ignores_photo():
    s = run(ScoreState(), [0.9], photo=0.0)
    assert skill(s, "a") == pytest.approx(0.8)


@pytest.mark.parametrize("lat,mult", [(3, 1.0), (8, 1.0), (14, 0.975), (20, 0.95), (45, 0.95)])
def test_latency_multiplier(lat, mult):
    s = run(ScoreState(), [0.9], lat=lat)
    assert latency_multiplier(s.miners["a"]) == pytest.approx(mult)


def test_latency_window_keeps_last_20_rounds():
    s = run(ScoreState(), [0.9] * 5, lat=60.0)
    s = run(s, [0.9] * 20, lat=1.0)
    assert len(s.miners["a"].latencies) == 20
    assert latency_multiplier(s.miners["a"]) == 1.0


def test_unqueried_hotkey_untouched_and_unknown_is_zero():
    s = run(ScoreState(), [0.9])
    update_round(s, {}, {}, {"syn": [0.5]})
    assert s.miners["a"].n["syn"] == 1
    assert skill(s, "nobody") == 0.0


def test_forget():
    s = run(ScoreState(), [0.9])
    forget(s, "a")
    assert skills(s) == {}


def test_round_trip_and_hash():
    s = run(ScoreState(), [0.9, 0.7])
    d = to_dict(s)
    assert to_dict(from_dict(d)) == d and state_hash(from_dict(d)) == state_hash(s)
    h = state_hash(s)
    run(s, [0.1])
    assert state_hash(s) != h
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/score/test_aggregate.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.score.aggregate'`.

- [ ] **Step 3: Implement `ledgerline/score/aggregate.py`**

```python
"""Per-hotkey, per-stratum EMA; baseline-relative skill; latency multiplier (spec §6.1-6.4)."""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from typing import Any

from ..canon import canonical_json, sha256_hex

ALPHA_MIN = 0.1
SKILL_FLOOR = 0.02
LAT_WINDOW = 20
LAT_FREE_S = 8.0
LAT_MAX_S = 20.0
LAT_MIN_MULT = 0.95
FORMULAS: dict[str, dict[str, float]] = {
    "v1-syn": {"syn": 1.0},
    "v2-syn-photo": {"syn": 0.7, "photo": 0.3},
}


def _mean(xs: list[float]) -> float:
    return math.fsum(xs) / len(xs)


@dataclass
class Track:
    n: dict[str, int] = field(default_factory=dict)
    ema: dict[str, float] = field(default_factory=dict)
    latencies: list[list[float]] = field(default_factory=list)

    def observe(self, stratum: str, mean_score: float) -> None:
        n = self.n.get(stratum, 0) + 1
        alpha = max(ALPHA_MIN, 1.0 / n)
        self.ema[stratum] = (1.0 - alpha) * self.ema.get(stratum, 0.0) + alpha * mean_score
        self.n[stratum] = n


@dataclass
class ScoreState:
    formula: str = "v1-syn"
    miners: dict[str, Track] = field(default_factory=dict)
    baseline: Track = field(default_factory=Track)


def update_round(state: ScoreState, miner_scores: dict[str, dict[str, list[float]]],
                 miner_latency: dict[str, list[float]],
                 baseline_scores: dict[str, list[float]]) -> ScoreState:
    for stratum in sorted(baseline_scores):
        if baseline_scores[stratum]:
            state.baseline.observe(stratum, _mean(baseline_scores[stratum]))
    for hk in sorted(miner_scores):
        track = state.miners.setdefault(hk, Track())
        for stratum in sorted(miner_scores[hk]):
            if miner_scores[hk][stratum]:
                track.observe(stratum, _mean(miner_scores[hk][stratum]))
        if miner_latency.get(hk):
            track.latencies.append([float(x) for x in miner_latency[hk]])
            del track.latencies[:-LAT_WINDOW]
    return state


def stratum_skill(a: float, ref: float) -> float:
    if ref >= 1.0:
        return 0.0
    s = max(0.0, (a - ref) / (1.0 - ref))
    return 0.0 if s <= SKILL_FLOOR else s


def latency_multiplier(track: Track) -> float:
    flat = [x for rnd in track.latencies for x in rnd]
    if not flat:
        return 1.0
    med = statistics.median(flat)
    if med <= LAT_FREE_S:
        return 1.0
    if med >= LAT_MAX_S:
        return LAT_MIN_MULT
    return 1.0 - (1.0 - LAT_MIN_MULT) * (med - LAT_FREE_S) / (LAT_MAX_S - LAT_FREE_S)


def skill(state: ScoreState, hk: str) -> float:
    track = state.miners.get(hk)
    if track is None:
        return 0.0
    out = 1.0
    for stratum, w in FORMULAS[state.formula].items():
        if stratum not in track.ema or stratum not in state.baseline.ema:
            return 0.0
        s = stratum_skill(track.ema[stratum], state.baseline.ema[stratum])
        if s == 0.0:
            return 0.0
        out *= s**w
    return out * latency_multiplier(track)


def skills(state: ScoreState) -> dict[str, float]:
    return {hk: skill(state, hk) for hk in sorted(state.miners)}


def forget(state: ScoreState, hk: str) -> None:
    state.miners.pop(hk, None)


def _track_dict(t: Track) -> dict[str, Any]:
    return {"n": dict(t.n), "ema": dict(t.ema), "latencies": [list(r) for r in t.latencies]}


def _track_from(d: dict[str, Any]) -> Track:
    return Track(n=dict(d["n"]), ema=dict(d["ema"]), latencies=[list(r) for r in d["latencies"]])


def to_dict(state: ScoreState) -> dict[str, Any]:
    return {"formula": state.formula, "baseline": _track_dict(state.baseline),
            "miners": {hk: _track_dict(t) for hk, t in sorted(state.miners.items())}}


def from_dict(d: dict[str, Any]) -> ScoreState:
    return ScoreState(formula=d["formula"], baseline=_track_from(d["baseline"]),
                      miners={hk: _track_from(t) for hk, t in d["miners"].items()})


def state_hash(state: ScoreState) -> str:
    return sha256_hex(canonical_json(to_dict(state)))
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/score/test_aggregate.py -v`
Expected: 18 passed.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/score/aggregate.py tests/score/test_aggregate.py
git commit -m "feat(score): EMA warm-up, baseline-relative skill and latency multiplier" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 17: Weights and u16 quantization mirror

**Files:**
- Create: `ledgerline/score/weights.py`
- Test: `tests/score/test_weights.py`

**Interfaces:**
- Produces:
  - `pool_weights(skills: dict[str, float], clusters: list[set[str]] | None = None, power: int = 3) -> dict[str, float]`:
    - a cluster's skill is the max over its members;
    - its weight is ∝ skill^power;
    - members split it equally;
    - a hotkey in no cluster is a singleton;
    - weights sum to 1, or are all 0 when every skill is 0.
  - `U16_MAX = 65535`.
  - `quantize_u16(uids: list[int], weights: list[float]) -> tuple[list[int], list[int]]`, mirroring bittensor 11.3.8 `intents/weights.py::normalize`:
    - raises `ValueError` on negative or non-finite weights;
    - all-zero input gives `([], [])`;
    - otherwise each weight becomes `round((w / max_w) * 65535)` with Python `round`;
    - zero entries are dropped and the input order is kept.
- The 40% winner pool and the clustering rule are Plan 3. Plan 2 adds a test comparing `quantize_u16` with the installed SDK function.

- [ ] **Step 1: Write the failing tests**

`tests/score/test_weights.py`:

```python
import math

import pytest

from ledgerline.score.weights import U16_MAX, pool_weights, quantize_u16


def test_cubic_proportionality():
    w = pool_weights({"a": 1.0, "b": 0.5})
    assert w["a"] / w["b"] == pytest.approx(8.0)
    assert math.fsum(w.values()) == pytest.approx(1.0)


def test_zero_skill_gets_zero():
    w = pool_weights({"a": 0.6, "b": 0.0})
    assert w == {"a": 1.0, "b": 0.0}


def test_all_zero():
    assert pool_weights({"a": 0.0, "b": 0.0}) == {"a": 0.0, "b": 0.0}
    assert pool_weights({}) == {}


def test_cluster_uses_max_and_splits_equally():
    w = pool_weights({"a": 0.9, "b": 0.3, "c": 0.9}, clusters=[{"a", "b"}])
    assert w["a"] == pytest.approx(0.25) and w["b"] == pytest.approx(0.25)
    assert w["c"] == pytest.approx(0.5)


def test_sybil_copies_gain_nothing():
    solo = pool_weights({"x": 0.8, "h": 0.8})["x"]
    split = pool_weights({"x1": 0.8, "x2": 0.8, "x3": 0.8, "h": 0.8}, clusters=[{"x1", "x2", "x3"}])
    assert split["x1"] + split["x2"] + split["x3"] == pytest.approx(solo)


def test_quantize_max_is_u16_max_and_order_kept():
    uids, q = quantize_u16([5, 2, 9], [0.2, 0.5, 0.3])
    assert uids == [5, 2, 9]
    assert q == [round(0.2 / 0.5 * U16_MAX), U16_MAX, round(0.3 / 0.5 * U16_MAX)]


def test_quantize_drops_zeros():
    assert quantize_u16([1, 2, 3], [1.0, 0.0, 1e-6]) == ([1], [U16_MAX])


def test_quantize_all_zero():
    assert quantize_u16([1, 2], [0.0, 0.0]) == ([], [])
    assert quantize_u16([], []) == ([], [])


@pytest.mark.parametrize("bad", [-0.1, float("nan"), float("inf")])
def test_quantize_rejects_bad_weights(bad):
    with pytest.raises(ValueError):
        quantize_u16([1, 2], [0.5, bad])


def test_quantize_length_mismatch():
    with pytest.raises(ValueError):
        quantize_u16([1, 2], [1.0])
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/score/test_weights.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.score.weights'`.

- [ ] **Step 3: Implement `ledgerline/score/weights.py`**

```python
"""Skill -> weights (skill^3 pool) and the SDK's u16 quantization, mirrored exactly."""

from __future__ import annotations

import math

U16_MAX = 65535


def pool_weights(skills: dict[str, float], clusters: list[set[str]] | None = None,
                 power: int = 3) -> dict[str, float]:
    groups: list[list[str]] = []
    seen: set[str] = set()
    for c in clusters or []:
        members = sorted(hk for hk in c if hk in skills and hk not in seen)
        if members:
            groups.append(members)
            seen.update(members)
    groups += [[hk] for hk in sorted(skills) if hk not in seen]

    raw = [max(skills[hk] for hk in g) ** power for g in groups]
    total = math.fsum(raw)
    out = {hk: 0.0 for hk in skills}
    if total <= 0.0:
        return out
    for g, r in zip(groups, raw):
        for hk in g:
            out[hk] = r / total / len(g)
    return out


def quantize_u16(uids: list[int], weights: list[float]) -> tuple[list[int], list[int]]:
    if len(uids) != len(weights):
        raise ValueError("uids and weights differ in length")
    for w in weights:
        if not math.isfinite(w) or w < 0:
            raise ValueError(f"invalid weight {w!r}")
    top = max(weights, default=0.0)
    if top <= 0.0:
        return [], []
    out_uids, out_w = [], []
    for uid, w in zip(uids, weights):
        q = round((w / top) * U16_MAX)
        if q > 0:
            out_uids.append(uid)
            out_w.append(q)
    return out_uids, out_w
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/score/test_weights.py -v`
Expected: 12 passed.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/score/weights.py tests/score/test_weights.py
git commit -m "feat(score): skill-cubed pool weights and SDK u16 quantization mirror" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 18: End-to-end check, demo script, README

**Files:**
- Create: `tests/test_end_to_end.py`, `scripts/demo_round.py`
- Modify: `README.md` (core-library section), `.gitignore` (add `out/`)

**Interfaces:**
- Consumes everything above. Produces nothing new: this task proves the pieces compose.

- [ ] **Step 1: Write the end-to-end test**

`tests/test_end_to_end.py`:

```python
"""Generator -> caps -> scorer -> aggregation -> weights, with four scripted miners."""

import copy

from ledgerline.canon import canonical_json
from ledgerline.gen.round import build_truth, plan_round
from ledgerline.protocol.caps import check_response
from ledgerline.score.aggregate import ScoreState, skills, update_round
from ledgerline.score.document import score_document
from ledgerline.score.weights import U16_MAX, pool_weights, quantize_u16


def envelope(schema_id, result):
    return canonical_json({"request_id": "0" * 32, "schema_id": schema_id, "result": result,
                           "confidence": {}})


def perfect(t):
    return copy.deepcopy(t)


def sloppy(t):  # right layout, one critical amount off by one minor unit
    p = copy.deepcopy(t)
    p["total"] += 1
    return p


def lazy(t):  # what a template-free baseline gets: currency and total only
    return {"currency": t["currency"], "total": t["total"]}


def stringy(t):  # amounts as strings: must be invalid
    p = copy.deepcopy(t)
    p["total"] = str(p["total"])
    return p


MINERS = {"perfect": perfect, "sloppy": sloppy, "lazy": lazy, "stringy": stringy}


def run_round(seed):
    scores = {hk: {"syn": []} for hk in MINERS}
    base = {"syn": []}
    for plan in plan_round(seed):
        truth = build_truth(plan).truth
        n_rows = len(truth["line_items"])
        for hk, miner in MINERS.items():
            cap = check_response(envelope(plan.schema_id, miner(truth)), n_rows)
            s = score_document(plan.schema_id, truth, cap.obj["result"]).doc_acc if cap.ok else 0.0
            scores[hk]["syn"].append(s)
        base["syn"].append(score_document(plan.schema_id, truth, lazy(truth)).doc_acc)
    return scores, base


def test_perfect_miner_scores_one_through_the_wire():
    for i in range(5):
        for plan in plan_round(bytes([i]) * 32):
            truth = build_truth(plan).truth
            cap = check_response(envelope(plan.schema_id, truth), len(truth["line_items"]))
            assert cap.ok, cap.reason
            assert score_document(plan.schema_id, truth, cap.obj["result"]).doc_acc == 1.0


def test_weight_ordering_over_rounds():
    state = ScoreState()
    for i in range(12):
        scores, base = run_round(bytes([i]) * 32)
        update_round(state, scores, {hk: [1.0] * 8 for hk in MINERS}, base)
    sk = skills(state)
    assert sk["perfect"] > sk["sloppy"] > 0.0
    assert sk["lazy"] == 0.0 and sk["stringy"] == 0.0

    w = pool_weights(sk)
    uid = {"perfect": 1, "sloppy": 2, "lazy": 3, "stringy": 4}
    hks = sorted(w)
    uids, q = quantize_u16([uid[h] for h in hks], [w[h] for h in hks])
    got = dict(zip(uids, q))
    assert got[1] == U16_MAX and 0 < got[2] < U16_MAX
    assert 3 not in got and 4 not in got
```

- [ ] **Step 2: Run it**

Run: `uv run pytest tests/test_end_to_end.py -v`
Expected: 2 passed. No new implementation is needed. If it fails, the bug is in an earlier task; fix it there with a regression test in that task's test file.

- [ ] **Step 3: Write `scripts/demo_round.py`**

```python
"""Render one round into ./out so a human can look at it.

usage: uv run python scripts/demo_round.py [--seed HEX64] [--k 8] [--out out]
"""

import argparse
import json
import pathlib
import sys

from ledgerline.gen.render import Renderer, font_pack_hash
from ledgerline.gen.round import render_round
from ledgerline.score.document import score_document


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", default="00" * 32)
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    seed = bytes.fromhex(a.seed)
    if len(seed) != 32:
        print("seed must be 64 hex characters", file=sys.stderr)
        return 2
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with Renderer() as r:
        docs = render_round(seed, r, a.k)
    print(f"font pack {font_pack_hash()[:16]}")
    for d in docs:
        ext = "png" if d.mime == "image/png" else "jpg"
        stem = f"{d.plan.doc_idx:02d}_{d.plan.schema_id.split('.')[0]}_{d.plan.tier}_v{d.plan.variant}"
        (out / f"{stem}.{ext}").write_bytes(d.image)
        (out / f"{stem}.json").write_text(
            json.dumps(d.truth, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self_score = score_document(d.plan.schema_id, d.truth, d.truth).doc_acc
        print(f"{stem:42s} defective={d.plan.defective!s:5s} "
              f"rows={len(d.truth['line_items']):2d} bytes={len(d.image):7d} self={self_score:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

Append `out/` to `.gitignore`.

- [ ] **Step 4: Run the demo and look at the images**

Run: `uv run python scripts/demo_round.py`
Expected: 8 lines, each `self=1.000`, and 16 files in `out/`.

Open every image and check:
- Vietnamese diacritics render (no tofu boxes);
- every amount and line is legible on `clean`;
- receipts are narrow and thermal-looking;
- `scan` is rotated and noisy, and `camera` is warped, with shading and the background visible.

If anything is unreadable on `clean`, fix the template or CSS before continuing.

- [ ] **Step 5: Add the core-library section to `README.md`**

Append:

````markdown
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
- `ledgerline.score`: typed field comparators (amounts exact, in minor units), Hungarian line-item F1, `doc_acc = 0.65·H + 0.35·F1_rows`, EMA with warm-up, baseline-relative skill, skill³ pool and the SDK's u16 quantization.
- `ledgerline.protocol.caps`: response size/depth/NaN/string/row caps applied before parsing.
````

- [ ] **Step 6: Run the full suite and the linter**

Run: `uv run pytest`
Expected: 192 passed.

Run: `uv run ruff check .`
Expected: `All checks passed!` Fix any finding in the file it names.

- [ ] **Step 7: Commit and push the branch**

```bash
git add tests/test_end_to_end.py scripts/demo_round.py README.md .gitignore
git commit -m "test: end-to-end generator-to-weights check, demo script and README" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push -u origin feat/core-library
```

Expected: the GitHub Actions run on `feat/core-library` passes on ubuntu. That includes `test_golden_truth_unchanged`, which proves the Windows-generated golden hashes match Linux.

---

## Deferred to later plans (not gaps)

| Spec item | Plan |
|---|---|
| Response signature (`X-Ledgerline-Sig`), pydantic request/response models, CPU-time budget, redirect / private-address refusal, per-miner concurrency (§3) | 2 |
| Hash chain + drand seed, commitments, round logs, `set_weights`, miners, VPS deployment (§4, §7, §9, §12) | 2 |
| Test that `quantize_u16` equals the installed SDK's `normalize` (needs `bittensor`) | 2 |
| Clusters (hard links + LLR), 40% winner pool with paired hysteresis, recompute CLI (§6.5–6.6, §7) | 3 |
| Photo anchors and `anchors.py`; `v2-syn-photo` formula activation (§8) | 3 |
| ANLS\* / field-F1 reporting, gateway, leaderboard (§5.7, §10) | 3 |
| `vn_einvoice` XML twin (Circular 91 tag set, V3), zh-pinyin trade names, hidden templates, honeypots, confidence/Brier (V1 items) | 3 or later |
