# Ledgerline Plan 2: Network to Checkpoint #2 (protocol, miners, validator, testnet) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Put the Plan 1 core library on the network. By Checkpoint #2 (2026-12-22 22:59 UTC+7) a live testnet subnet should run:
- one validator, scoring 2 honest miners and the adversarial miners every round;
- drand-seeded rounds, committed on chain;
- weights set through commit-reveal;
- signed round logs and a leaderboard v0, both published with a delay.

**Architecture:**
- **Miners** are FastAPI apps.
  - `POST /extract` verifies the validator's `btauth/1` headers fail-closed, runs a pluggable backend, and signs its response body (`X-Ledgerline-Sig`).
  - Backends: `vlm`, `baseline`, and the adversarial `random`, `prior`, `copy`, `perturb` and `oversize`.
- **The validator** is one synchronous loop. Each round is keyed by a drand round:
  1. derive the seed from the hash chain and the drand pulse;
  2. render 8 documents;
  3. query every serving miner over HTTP with httpx (signed, capped, concurrent);
  4. run the in-process baseline;
  5. judge and score;
  6. update the EMA state;
  7. commit hashes on chain;
  8. set weights once per tempo;
  9. write a canonical round log;
  10. publish old logs and the leaderboard after 2 tempos.
- **Chain access** goes only through the `Chain` protocol (`validator/chain.py`), which has a real `BittensorChain` and an in-memory `FakeChain`. Everything above it is tested on any OS.

**Tech Stack:**
- Plan 1 stack: Python 3.12, uv, pytest + hypothesis, numpy/scipy, Playwright.
- New: pydantic 2, FastAPI + uvicorn, httpx, bittensor 11.3.8 (extra `chain`, Linux/macOS only), RapidOCR 3 + onnxruntime (extra `ocr`), pytest-timeout, supervisor (VPS venv only).

**Spec:** `docs/superpowers/specs/2026-12-09-ledgerline-design.md`. Read §2, §3, §4, §6, §7, §9, §12 and §13 before starting.

**Verified references, read before the tasks that cite them:**
- `research/SDK_11_3_8_API.md`: bittensor 11.3.8 API, source-cited.
- `research/TESTNET_PROBE.md`: live testnet values (drand pulse shape, commitment encoding, hyperparameter keys, costs).
- `research/RAPIDOCR_SPIKE.md`: RapidOCR 3 API and quality on our documents.

**Series:** Plan 2 of 3.
- **Plan 1** (merged or in PR #1): core library.
- **Plan 3** (Dec 23–Jan 2): clusters + 40% winner pool, `ledgerline recompute`, photo anchors (`v2-syn-photo`), simulator, gateway.

## Global Constraints

- **Branch:** work on `feat/network`.
  - Cut it from `main` if PR #1 is merged.
  - Otherwise cut it from `feat/core-library` and rebase onto `main` after the merge.
  - Every commit message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Python** `>=3.12,<3.13`. Use `uv` for everything local.
- **Lazy heavy imports.** `bittensor`, `rapidocr`, `onnxruntime` and `playwright` are imported **only inside functions or methods**, never at module top level. `tests/test_boundaries.py` enforces this.
  - Reason: `bittensor-core` ships no Windows wheel, so the dev box (Windows) runs every test except those marked `chain`, and ubuntu CI runs them all.
- **bittensor** is pinned to `==11.3.8`, in extra `chain` with marker `sys_platform != 'win32'`.
  - Chain access lives only in `ledgerline/validator/chain.py`.
  - btauth helpers live in `ledgerline/protocol/auth.py`.
  - Response-signature verification lives in `ledgerline/protocol/signing.py`.
  - Wallet loading lives in `ledgerline/cli.py`.
- **Protocol (spec §3), exact values:**
  - Route `POST /extract`; request `{"request_id", "schema_id", "image": {"mime", "b64"}, "deadline_ms"}`.
  - `request_id` is 32 lowercase hex characters. `deadline_ms` defaults to 20000.
  - Response `{"request_id", "schema_id", "result", "confidence"}`.
  - Response header `X-Ledgerline-Sig: 0x<128 hex>`, an sr25519 signature by the miner hotkey over `sha256(b"ledgerline-resp/1" + request_id.encode("ascii") + sha256(body).digest())`.
  - Requests carry `btauth/1` headers from `bt.http_auth.sign(..., receiver_ss58=<miner hotkey>)`.
- **Validator caps (spec §3.4):**
  - Body ≤ `ledgerline.protocol.caps.MAX_BODY` (256 KiB). The validator **stops reading** past it.
  - 20 s per document, measured end to end.
  - No redirects. ≤ 2 requests in flight per miner.
  - Private, loopback, link-local, multicast, reserved and unspecified axon addresses are refused unless `LEDGERLINE_ALLOW_LOCAL=1`.
  - A violation scores that document 0 and the round continues.
- **Rounds (spec §4):**
  - K = 8 documents, all stratum `syn`. Formula `v1-syn` (photo anchors are Plan 3).
  - Hash chain N = 10,000, H = SHA-256. Drand spacing Δ = 200 quicknet rounds (3 s each, so about 50 blocks of 12 s).
  - `seed_i = SHAKE256(b"ledgerline-seed/1" ‖ s_i ‖ drand_randomness(r_start + i·Δ))`, 32 bytes.
  - Round index i ≥ 1 is `floor((LastStoredRound − r_start) / Δ)`. A missed index is recorded, never replayed.
- **Commitments (spec §4.3), every round, through `set_commitment` + `submit_call(signer="hotkey")`.** Three fields:
  1. `{"Sha256": s_0}`.
  2. `{"Raw24": b"ll1;" ‖ r_start u64 BE ‖ Δ u32 BE ‖ N u32 BE ‖ i u32 BE}`. This is a superset of the spec's field 2: it adds i so each commitment is self-describing.
  3. `{"Sha256": sha256(H(round_log_{i−1}) ‖ H(state_i))}`. H is the 32-byte digest; for i = 1 the previous hash is 32 zero bytes.
  - `MaxFields` = 3 [TESTNET_PROBE §3].
- **Weights:**
  - `pool_weights(skills)` (skill³; no clusters until Plan 3).
  - `set_weights` runs when `block − last_weights_block ≥ tempo` (or on the first eligible round).
  - Never weight UID 0 or the validator's own hotkey.
  - When no skill is positive, or the vector is below `min_allowed_weights`, skip and log the reason. Never pad.
  - A `ValueError` or `TypeError` from aggregate/weights falls back to re-submitting the previous u16 vector.
  - Pass `version_key` = the subnet's `weights_version`.
- **Logs (spec §7):**
  - Canonical JSON (`ledgerline.canon.canonical_json`), gzip with `mtime=0`. H(log) is the sha256 of the canonical bytes, before gzip.
  - Published (copied to the public dir) once `current_block ≥ end_block + 2·tempo`.
  - **The leaderboard is built only from the latest published log**, never from live state, so it cannot undo commit-reveal.
- **Determinism for recompute:** a scoring outcome must never depend on wall-clock CPU speed.
  - The 2 s scoring budget (§3.4) is met by the caps' bounded input. A worst-case test pins it (< 2 s).
  - At runtime, `cpu_s` is measured and logged. Exceeding 2 s is flagged as `cpu_budget` in the log but does **not** zero the score, because that would be unreproducible.
- **Secrets and the shared VPS** (`ops/VPS.md`, `memory: vps-shared-no-delete`):
  - Touch only `~/ledgerline`. Install nothing system-wide.
  - Pick ports only after `ss -tlnp`, outside 11000–22999.
  - Every process runs with `HOME=/root/ledgerline/home` so bittensor's `~/.bittensor` caches stay inside our dir [TESTNET_PROBE §0].
  - The hash-chain secret `x` is stored `chmod 600` and never logged. Never print or commit mnemonics, API keys or `.env` files.
- **User gates (stop and ask; never assume):**
  - D1: create the testnet subnet (locks 1 tTAO).
  - D2: VLM provider + API key.
  - D4: public URL/port exposure.
  - Creating extra coldkeys or wallets.
  - Any tTAO transfer, stake or registration (state the amounts).
  - Any `apt`/system install (Playwright libraries).
  - Opening a firewall port.

## Review Focus

The five failure modes the spec implies that are most likely to bite a person running this network. Each is pinned by a test in the task named.

1. **The validator was down for an hour, or restarts mid-run.** Expected: the skipped round indices are recorded as missed, no seed or drand round is reused, and it resumes from the saved state. Task 16: `test_missed_rounds_are_recorded_not_replayed`, `test_restart_resumes_from_state`.
2. **A miner streams 50 MB, or drips bytes slowly.** Expected: reading stops at 256 KiB, and the 20 s limit covers the whole exchange, not each chunk. Task 9: `test_oversize_stream_is_cut`, `test_slow_drip_times_out`.
3. **A captured validator request is replayed, sent to a different miner, or sent too late.** Expected: 401, with the backend never invoked. Task 5: `test_replay_wrong_receiver_stale_rejected`; Task 12: `test_unauthenticated_request_never_reaches_backend`.
4. **The RPC node drops during `commit` or `set_weights`.** Expected: the round still completes and logs the error; weights are retried next round; state stays consistent. Task 16: `test_chain_errors_do_not_abort_round`.
5. **A weight vector the chain would reject** (all zero, below `min_allowed_weights`, or only UID 0 scores). Expected: skip with a logged reason, never crash and never pad. Task 16: `test_skip_below_min_allowed_weights`, `test_uid0_and_self_never_weighted`.

---

## File Structure

```
pyproject.toml                         + pydantic/fastapi/uvicorn/httpx; extras ocr, chain; script `ledgerline`
.gitattributes                         binary-safe fonts + golden files
.github/workflows/ci.yml               --all-extras, ruff, pytest (chain tests run here)
ledgerline/protocol/models.py          ExtractRequest/ExtractResponse (pydantic), request/response bodies, envelope check
ledgerline/protocol/signing.py         response_message, sign_response, verify_response (sr25519 via bt.sp_core)
ledgerline/protocol/auth.py            RequestSigner/RequestVerifier protocols + btauth/1 implementations, AuthFailed
ledgerline/score/weights.py            + clip_to_max_weight, chain_u16 (SDK conform mirror)
ledgerline/validator/__init__.py
ledgerline/validator/randomness.py     Anchor, hash chain, drand schedule, seed, request ids, commitment fields
ledgerline/validator/chain.py          Neuron/Snapshot/Receipt, Chain protocol, BittensorChain, parse helpers
ledgerline/validator/fakechain.py      FakeChain (tests, local demo)
ledgerline/validator/query.py          Target/Reply, axon address policy, signed capped concurrent queries
ledgerline/validator/judge.py          Judgement, judge(): gate (error/sig/caps/envelope) + score
ledgerline/validator/state.py          ValidatorState, atomic file writes, anchor/secret storage
ledgerline/validator/logs.py           round log hash/write, delayed publication, leaderboard v0
ledgerline/validator/loop.py           ValidatorConfig, Validator.run_round / run_forever
ledgerline/miner/__init__.py
ledgerline/miner/auth.py               Authorizer (allowlist or permit+stake)
ledgerline/miner/server.py             create_app(): POST /extract, GET /health
ledgerline/miner/backends/__init__.py  Job, Backend protocol, make_backend()
ledgerline/miner/backends/adversarial.py  random, prior, oversize, proxy (copy/perturb)
ledgerline/miner/backends/vlm.py       OpenAI-compatible VLM backend
ledgerline/miner/backends/baseline.py  rules over OCR lines (pure) + RapidOCR engine (lazy)
ledgerline/config.py                   MinerSettings / ValidatorSettings from environment
ledgerline/cli.py                      `ledgerline` CLI: miner, validator init/run, serve-public, chain-info
deploy/README.md                       VPS + testnet runbook with user gates
deploy/supervisord.conf.template       user-level supervisor (venv), all processes
deploy/env/*.env.example               per-process env templates (no secrets)
deploy/requirements.lock.txt           `uv export` of the lock (hashes) for the VPS venv
scripts/deploy_push.sh                 git archive → VPS ~/ledgerline/app (no GitHub creds on VPS)
scripts/check_ordering.py              asserts the expected weight ordering from a published log
docs/checkpoint2.md                    evidence: netuid, extrinsic ids, published rounds
tests/...                              one test module per new module, plus tests/test_network_e2e.py
```

---

### Task 1: Dependencies, extras, CI and the lazy-import boundary

**Files:**
- Modify: `pyproject.toml`
- Modify: `uv.lock` (regenerated)
- Modify: `.github/workflows/ci.yml`
- Modify: `tests/conftest.py`
- Create: `tests/test_boundaries.py`

**Interfaces:**
- Produces:
  - pytest markers `chain` (needs bittensor; Linux/macOS) and `ocr` (needs the RapidOCR extra and models);
  - a default 300 s test timeout;
  - the rule, enforced by test, that importing any `ledgerline.*` module never imports `bittensor`, `rapidocr`, `onnxruntime` or `playwright`.

- [ ] **Step 1: Write the failing boundary test**

```python
# tests/test_boundaries.py
"""Heavy/optional dependencies must be imported lazily (inside functions)."""

import subprocess
import sys
import textwrap

SCRIPT = textwrap.dedent("""
    import importlib, pkgutil, sys
    import ledgerline
    for m in pkgutil.walk_packages(ledgerline.__path__, "ledgerline."):
        importlib.import_module(m.name)
    heavy = [n for n in ("bittensor", "rapidocr", "onnxruntime", "playwright") if n in sys.modules]
    print(",".join(heavy))
""")


def test_heavy_deps_are_imported_lazily():
    out = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True,
                         check=True)
    assert out.stdout.strip() == ""


def test_network_deps_installed():
    import fastapi  # noqa: F401
    import httpx  # noqa: F401
    import pydantic  # noqa: F401
    import uvicorn  # noqa: F401
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `uv run pytest tests/test_boundaries.py -v`
Expected: `test_network_deps_installed` FAILS with `ModuleNotFoundError: No module named 'fastapi'`. The boundary test passes already, since Plan 1 is lazy.

- [ ] **Step 3: Edit `pyproject.toml`**

Replace the `dependencies` list and add the extras, the dev dependency and the pytest settings:

```toml
dependencies = [
  "numpy>=2.0",
  "scipy>=1.13",
  "jsonschema>=4.23",
  "jinja2>=3.1",
  "rapidfuzz>=3.9",
  "pillow>=10.4",
  "playwright>=1.45",
  "pydantic>=2.9",
  "fastapi>=0.115",
  "uvicorn>=0.30",
  "httpx>=0.27",
]

[project.optional-dependencies]
ocr = ["rapidocr==3.10.1", "onnxruntime==1.32.0"]
# bittensor-core ships wheels for manylinux/macOS only (research/SDK_11_3_8_API.md §10).
chain = ["bittensor==11.3.8; sys_platform != 'win32'"]
```

Add `"pytest-timeout>=2.3"` to `[dependency-groups] dev`. Replace `[tool.pytest.ini_options]` with:

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "--import-mode=importlib -q"
timeout = 300
markers = [
  "render: needs Playwright Chromium (uv run playwright install chromium)",
  "chain: needs bittensor 11.3.8 (extra 'chain'; Linux/macOS only)",
  "ocr: needs the 'ocr' extra (RapidOCR + onnxruntime) and its models",
]
```

- [ ] **Step 4: Lock and sync**

Run: `uv lock`. Then run `uv sync --extra ocr`, which is everything that installs on Windows.
Expected: the lock resolves for all platforms (it contains `bittensor==11.3.8` with its marker), and the sync succeeds on Windows without building `bittensor-core`.
If `uv lock` tries to build `bittensor-core` from sdist, stop and report: the marker should prevent that.

- [ ] **Step 5: CI installs everything and lints**

Replace the job steps in `.github/workflows/ci.yml`:

```yaml
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - run: uv python install 3.12
      - run: uv sync --locked --all-extras
      - run: uv run playwright install --with-deps chromium
      - run: uv run ruff check .
      - run: uv run pytest
```

- [ ] **Step 6: Run the tests and make sure they pass**

Run: `uv run pytest tests/test_boundaries.py -v`, then `uv run pytest -q`.
Expected: both pass. The full suite stays green.

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml uv.lock .github/workflows/ci.yml tests/test_boundaries.py
git commit -m "build: network deps, ocr/chain extras, pytest-timeout, lazy-import boundary test

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Plan 1 carry-forward hardening

The follow-ups in `docs/superpowers/plans/2026-12-09-plan1-followups.md` that the network code depends on:
- a long-running renderer that cannot fetch the internet and cannot leak a driver;
- pinned fonts;
- schema text that tells miners how to encode values;
- line-ending-safe golden files.

**Files:**
- Modify: `ledgerline/gen/render.py` (`Renderer.__enter__`, new `_block`)
- Modify: `scripts/fetch_fonts.py`
- Modify: `scripts/make_golden.py:27`
- Modify: `ledgerline/schemas/registry.py` (`_prop`, new `_TYPE_DESCRIPTIONS`)
- Modify: `ledgerline/score/aggregate.py` (delete the inert `# noqa: TRY004 - strict ValueError contract` comments only)
- Create: `.gitattributes`
- Test: `tests/gen/test_render.py` (append), `tests/test_fetch_fonts.py`, `tests/schemas/test_registry.py` (append)

**Interfaces:**
- Produces:
  - `Renderer.blocked: list[str]`, the URLs aborted because they were not on `https://ledgerline.invalid`;
  - a `Renderer.__enter__` that stops the Playwright driver if browser start fails;
  - `json_schema(schema_id)` property nodes now carry a `description` for every `amount`, `quantity`, `date` and `id` field.

- [ ] **Step 1: Write the failing tests**

Append to `tests/gen/test_render.py`:

```python
import pytest

from ledgerline.gen.render import Renderer, render_html
from ledgerline.gen.round import build_truth, plan_round


@pytest.mark.render
def test_external_requests_are_blocked(renderer):
    html = render_html(build_truth(plan_round(bytes(32))[0]))
    html = html.replace("</body>", '<img src="https://example.com/x.png"></body>')
    png = renderer.render(html, 800)
    assert png.startswith(b"\x89PNG")
    assert "https://example.com/x.png" in renderer.blocked


def test_enter_failure_stops_driver(monkeypatch):
    import playwright.sync_api as api

    stopped = []

    class FakePW:
        class chromium:  # noqa: N801 - mimics the Playwright attribute
            @staticmethod
            def launch():
                raise RuntimeError("no browser")

        def stop(self):
            stopped.append(True)

    class Starter:
        def start(self):
            return FakePW()

    monkeypatch.setattr(api, "sync_playwright", lambda: Starter())
    with pytest.raises(RuntimeError, match="no browser"):
        Renderer().__enter__()
    assert stopped == [True]
```

Create `tests/test_fetch_fonts.py`:

```python
import hashlib
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location("fetch_fonts", ROOT / "scripts" / "fetch_fonts.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_committed_fonts_match_pins():
    mod = load()
    assert set(mod.SHA256) == set(mod.FILES)
    for name, digest in mod.SHA256.items():
        assert hashlib.sha256((mod.DEST / name).read_bytes()).hexdigest() == digest, name


def test_main_is_offline_when_fonts_present(monkeypatch):
    mod = load()

    def boom(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(mod.urllib.request, "urlopen", boom)
    assert mod.main() == 0
```

Append to `tests/schemas/test_registry.py`:

```python
def test_schema_documents_encodings():
    from ledgerline.schemas import json_schema

    s = json_schema("commercial_invoice.v1")["properties"]
    assert "minor units" in s["total"]["description"]
    assert "YYYY-MM-DD" in s["issue_date"]["description"]
    assert "ISO 3166-1 alpha-2" in s["country_of_origin"]["description"]
    assert '"#"' in s["invoice_number"]["description"]
    row = s["line_items"]["items"]["properties"]
    assert "minor units" in row["unit_price"]["description"]
    assert "3 decimals" in row["quantity"]["description"]
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/gen/test_render.py tests/test_fetch_fonts.py tests/schemas/test_registry.py -v`
Expected:
- `test_external_requests_are_blocked` fails with `AttributeError: 'Renderer' object has no attribute 'blocked'`.
- `test_enter_failure_stops_driver` fails (`stopped == []`).
- The fetch_fonts tests fail (`AttributeError: SHA256`).
- `test_schema_documents_encodings` fails with `KeyError: 'description'`.

- [ ] **Step 3: Harden the renderer**

Replace `Renderer.__enter__` and add `_block`:

```python
    def __enter__(self) -> Self:
        from playwright.sync_api import sync_playwright

        self._fonts = _font_bytes()
        self._html = ""
        self.blocked: list[str] = []
        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.chromium.launch()
            self._page = self._browser.new_page(device_scale_factor=1)
            # Playwright consults routes in reverse registration order: the catch-all
            # registered first only sees requests the origin route below does not take.
            self._page.route("**/*", self._block)
            self._page.route(f"{ORIGIN}/**", self._serve)
        except BaseException:
            self._pw.stop()
            raise
        return self

    def _block(self, route) -> None:
        self.blocked.append(route.request.url)
        route.abort()
```

- [ ] **Step 4: Pin fonts and write them atomically**

In `scripts/fetch_fonts.py`, add `import hashlib` and `import os` to the imports, keep `BASE`, `FILES` and `DEST`, then add `SHA256` and replace `main`:

```python
SHA256 = {
    "BeVietnamPro-Regular.ttf": "cd1ef6e9d7db28ad5cdb88a65ccbe693870e60d340b791f349d248342b4fe4c3",
    "BeVietnamPro-Bold.ttf": "7f738fe5c43c8872807b20e2d30d42163618de8a4daf7f48a939adac32c16847",
    "RobotoMono-wght.ttf": "66a80e79d17e4c7cabd162e2916578a4cc08fd19eef6e2a643305eae9c567b2b",
    "NotoSerif-wdth-wght.ttf": "4d8e6761424656867019081a1a01336f3cb086982682698714054fc33f782713",
    "OFL-BeVietnamPro.txt": "6b7f8f73609a25ea78c891e34cf37b06f8a676b7ea986e941e43b009110f2a85",
    "OFL-RobotoMono.txt": "50ab8dd54680d3473f649c9db86fece88434d097c7834475c1c72d2f8c429215",
    "OFL-NotoSerif.txt": "cee9892f9f0cc8fe882c9e9537ee6a89621d86ee7ceaf70b02e2b2b1c25c061a",
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)
    for name, rel in FILES.items():
        target = DEST / name
        if target.exists():
            if _sha(target.read_bytes()) != SHA256[name]:
                print(f"MISMATCH {name}: delete it to re-fetch", file=sys.stderr)
                return 1
            print(f"ok {name}")
            continue
        with urllib.request.urlopen(BASE + rel, timeout=60) as r:
            data = r.read()
        if _sha(data) != SHA256[name]:
            print(f"upstream changed {name}: got {_sha(data)}", file=sys.stderr)
            return 1
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, target)
        print(f"wrote {name} ({len(data)} bytes)")
    return 0
```

- [ ] **Step 5: Describe encodings in the exported schema**

In `ledgerline/schemas/registry.py`, add this next to `_DESCRIPTIONS` and replace `_prop`:

```python
_TYPE_DESCRIPTIONS: dict[str, str] = {
    "amount": ("JSON integer in the currency's minor units (VND: dong, exponent 0; "
               "USD/EUR/SGD: cents, exponent 2). A float or a string invalidates the document."),
    "quantity": "JSON number with at most 3 decimals.",
    "date": "ISO date YYYY-MM-DD.",
    "id": "Copy as printed; scoring trims, uppercases and maps confusables (O/0, I/1).",
}


def _prop(f: FieldSpec) -> dict[str, Any]:
    if f.type == "enum":
        return {"enum": [*f.enum, None]}
    node = dict(_TYPE_SCHEMA[f.type])
    desc = _DESCRIPTIONS.get(f.path) or _TYPE_DESCRIPTIONS.get(f.type)
    if desc:
        node["description"] = desc
    return node
```

- [ ] **Step 6: Make line endings safe across OSes**

Create `.gitattributes`:

```
ledgerline/gen/assets/fonts/* -text
tests/golden/* -text
```

In `scripts/make_golden.py`, change line 27 to:
`OUT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")`.
Delete every `  # noqa: TRY004 - strict ValueError contract` suffix in `ledgerline/score/aggregate.py`; change nothing else on those lines.

- [ ] **Step 7: Run the tests and make sure they pass**

Run: `uv run pytest -q` and `uv run ruff check .`
Expected: all green, including `test_golden_truth_unchanged`. Truth does not depend on descriptions.

- [ ] **Step 8: Commit**

```bash
git add .gitattributes ledgerline/gen/render.py scripts/fetch_fonts.py scripts/make_golden.py \
  ledgerline/schemas/registry.py ledgerline/score/aggregate.py tests/gen/test_render.py \
  tests/test_fetch_fonts.py tests/schemas/test_registry.py
git commit -m "fix: renderer blocks external requests and cannot leak a driver; pinned fonts; schema encodings documented

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Weight conformance mirror, cross-checked against the SDK

`bt.SetWeights` does more than normalize:
1. It clips to `max_weights_limit` when that is below 65535.
2. Then it max-upscales to u16 and drops zeros.

This is `research/SDK_11_3_8_API.md` §6, `intents/weights.py::_conform` L316-338. Our log must record exactly what the chain receives.

**Files:**
- Modify: `ledgerline/score/weights.py`
- Modify: `README.md` (the "not verified against the SDK until Plan 2" clause)
- Test: `tests/score/test_weights.py` (append), `tests/score/test_weights_sdk.py` (new, `chain`)

**Interfaces:**
- Consumes: `quantize_u16(uids, weights) -> (list[int], list[int])` and `U16_MAX` (Plan 1).
- Produces:
  - `clip_to_max_weight(weights: list[float], limit: float) -> list[float]`;
  - `chain_u16(uids: list[int], weights: list[float], max_weights_limit: int = U16_MAX, self_uid: int | None = None) -> tuple[list[int], list[int]]`;
  - `quantize_u16` now also raises `ValueError` for a uid outside 0..65535.

- [ ] **Step 1: Write the failing tests**

Append to `tests/score/test_weights.py`:

```python
from ledgerline.score.weights import chain_u16, clip_to_max_weight


def test_clip_noop_when_under_limit():
    assert clip_to_max_weight([1.0, 1.0], 0.6) == [0.5, 0.5]


def test_clip_caps_the_top_weight():
    out = clip_to_max_weight([8.0, 1.0, 1.0], 0.5)
    assert max(out) / sum(out) <= 0.5 + 1e-6
    assert out[1] == out[2]


def test_clip_all_zero_raises():
    with pytest.raises(ValueError):
        clip_to_max_weight([0.0, 0.0], 0.5)


def test_chain_u16_without_limit_equals_quantize():
    assert chain_u16([1, 2, 3], [0.5, 0.25, 0.0]) == quantize_u16([1, 2, 3], [0.5, 0.25, 0.0])


def test_chain_u16_with_limit_flattens_top():
    uids, vals = chain_u16([1, 2, 3], [8.0, 1.0, 1.0], max_weights_limit=U16_MAX // 2)
    assert uids == [1, 2, 3] and vals[0] == U16_MAX and vals[1] == vals[2] and vals[1] > U16_MAX // 4


def test_chain_u16_self_weight_exempt_from_clip():
    assert chain_u16([7], [1.0], max_weights_limit=100, self_uid=7) == ([7], [U16_MAX])


def test_uid_range_checked():
    with pytest.raises(ValueError):
        quantize_u16([70000], [1.0])
```

Create `tests/score/test_weights_sdk.py`:

```python
"""Our mirror must equal what bittensor 11.3.8 submits (normalize after clip)."""

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

pytestmark = pytest.mark.chain
sdk = pytest.importorskip("bittensor.intents.weights")

from ledgerline.score.weights import U16_MAX, chain_u16  # noqa: E402


@given(st.lists(st.floats(0.0, 1e6, allow_nan=False, allow_infinity=False), min_size=1,
                max_size=40),
       st.integers(1, U16_MAX))
def test_matches_sdk(ws, limit):
    assume(sum(ws) > 0)
    uids = list(range(1, len(ws) + 1))
    floats = list(ws)
    try:
        if limit < U16_MAX:
            floats = sdk.clip_to_max_weight(floats, limit / U16_MAX)
        expected = sdk.normalize(uids, floats)
    except Exception:
        with pytest.raises(Exception):  # noqa: B017 - SDK and mirror must both refuse
            chain_u16(uids, ws, limit)
        return
    assert chain_u16(uids, ws, limit) == expected
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/score/test_weights.py -v`
Expected: FAIL with `ImportError: cannot import name 'chain_u16'`. The SDK test is skipped on Windows and fails the same way on CI.

- [ ] **Step 3: Implement**

In `ledgerline/score/weights.py`, add `from itertools import accumulate` to the imports, add the uid check to `quantize_u16`, and append the two functions:

```python
def quantize_u16(uids: list[int], weights: list[float]) -> tuple[list[int], list[int]]:
    if len(uids) != len(weights):
        raise ValueError("uids and weights differ in length")
    for u in uids:
        if not 0 <= u <= U16_MAX:
            raise ValueError(f"uid {u!r} outside 0..65535")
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


def clip_to_max_weight(weights: list[float], limit: float) -> list[float]:
    """Verbatim port of bittensor 11.3.8 intents/weights.py::clip_to_max_weight.

    Normalizes to sum 1 with no element above `limit`. Float `sum` (not fsum) on purpose:
    the mirror must round exactly like the SDK. Raises ValueError where the SDK raises
    BittensorError.
    """
    n = len(weights)
    total = float(sum(weights))
    if n == 0 or total <= 0:
        raise ValueError("All weights are zero; nothing to set.")
    if n * limit <= 1:
        return [1.0 / n] * n
    estimation = sorted(w / total for w in weights)
    if estimation[-1] <= limit:
        return [w / total for w in weights]
    epsilon = 1e-7
    cumsum = list(accumulate(estimation))
    n_values = sum(
        1 for i, e in enumerate(estimation) if e / ((n - i - 1) * e + cumsum[i] + epsilon) < limit
    )
    cutoff_scale = (limit * cumsum[n_values - 1] - epsilon) / (1 - limit * (n - n_values))
    cutoff = cutoff_scale * total
    clipped = [min(float(w), cutoff) for w in weights]
    clipped_total = sum(clipped)
    return [w / clipped_total for w in clipped]


def chain_u16(uids: list[int], weights: list[float], max_weights_limit: int = U16_MAX,
              self_uid: int | None = None) -> tuple[list[int], list[int]]:
    """The (uids, u16) pair bt.SetWeights submits for these float weights (SDK `_conform`)."""
    floats = list(weights)
    is_self_weight = self_uid is not None and list(uids) == [self_uid]
    if not is_self_weight and max_weights_limit < U16_MAX:
        floats = clip_to_max_weight(floats, max_weights_limit / U16_MAX)
    return quantize_u16(list(uids), floats)
```

In `README.md`, replace `(not verified against the SDK until Plan 2)` with `(cross-checked against bittensor 11.3.8 in CI: tests/score/test_weights_sdk.py)`.

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest tests/score -v`
Expected: PASS. `test_weights_sdk.py` shows SKIPPED on Windows and runs on CI.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/score/weights.py README.md tests/score/test_weights.py tests/score/test_weights_sdk.py
git commit -m "feat: mirror the SDK weight conform step (clip + u16) and cross-check it in CI

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Protocol models and response signatures

**Files:**
- Create: `ledgerline/protocol/models.py`
- Create: `ledgerline/protocol/signing.py`
- Test: `tests/protocol/test_models.py`, `tests/protocol/test_signing.py`

**Interfaces:**
- Consumes:
  - `ledgerline.schemas.SCHEMA_IDS`;
  - `ledgerline.canon.canonical_json`.
- Produces, in `models.py`:
  - constants `REQUEST_ID_RE: re.Pattern`, `DEADLINE_MS = 20_000`, `MIMES = ("image/png", "image/jpeg")`, `MAX_IMAGE_B64 = 12_000_000`, `ENVELOPE_KEYS = frozenset({"request_id", "schema_id", "result", "confidence"})`;
  - `class ImagePayload(BaseModel)` with `mime`, `b64` and `.decode() -> bytes`;
  - `class ExtractRequest(BaseModel)` with `request_id`, `schema_id`, `image` and `deadline_ms`;
  - `class ExtractResponse(BaseModel)` with `request_id`, `schema_id`, `result: dict` and `confidence: dict[str, float]`;
  - `new_request_id() -> str`;
  - `build_request(schema_id: str, image: bytes, mime: str, request_id: str, deadline_ms: int = DEADLINE_MS) -> ExtractRequest`;
  - `to_body(model: BaseModel) -> bytes`, the canonical JSON of `model_dump()`;
  - `envelope_problem(obj: dict, request_id: str, schema_id: str) -> str`, which returns `""` when OK.
- Produces, in `signing.py`:
  - `SIG_HEADER = "X-Ledgerline-Sig"`, `RESP_DOMAIN = b"ledgerline-resp/1"`;
  - `class Signer(Protocol): def sign(self, message: bytes) -> bytes`;
  - `response_message(request_id: str, body: bytes) -> bytes` (32 bytes);
  - `sign_response(signer: Signer, request_id: str, body: bytes) -> str` (`"0x"` + 128 hex);
  - `verify_response(hotkey_ss58: str, request_id: str, body: bytes, sig: str | None) -> bool` (lazy `bittensor`, `bt.sp_core.verify_strict`).

- [ ] **Step 1: Write the failing tests**

```python
# tests/protocol/test_models.py
import base64

import pytest
from pydantic import ValidationError

from ledgerline.protocol.models import (
    DEADLINE_MS,
    ExtractRequest,
    ExtractResponse,
    build_request,
    envelope_problem,
    new_request_id,
    to_body,
)

RID = "ab" * 16


def test_new_request_id_shape():
    rid = new_request_id()
    assert len(rid) == 32 and int(rid, 16) >= 0 and rid == rid.lower()


def test_build_and_roundtrip():
    req = build_request("receipt.v1", b"\x89PNG..", "image/png", RID)
    assert req.deadline_ms == DEADLINE_MS
    again = ExtractRequest.model_validate_json(to_body(req))
    assert again == req and again.image.decode() == b"\x89PNG.."


@pytest.mark.parametrize("field,value", [
    ("request_id", "AB" * 16), ("request_id", "ab" * 15), ("schema_id", "nope.v1"),
    ("deadline_ms", 10), ("extra", 1),
])
def test_request_rejects(field, value):
    d = build_request("receipt.v1", b"x", "image/png", RID).model_dump()
    d[field] = value
    with pytest.raises(ValidationError):
        ExtractRequest.model_validate(d)


def test_bad_mime_and_base64():
    d = build_request("receipt.v1", b"x", "image/png", RID).model_dump()
    d["image"]["mime"] = "image/gif"
    with pytest.raises(ValidationError):
        ExtractRequest.model_validate(d)
    d["image"] = {"mime": "image/png", "b64": "***"}
    with pytest.raises(ValidationError):
        ExtractRequest.model_validate(d)


def test_response_body_is_canonical():
    r = ExtractResponse(request_id=RID, schema_id="receipt.v1", result={"total": 5, "b": None})
    assert to_body(r) == (b'{"confidence":{},"request_id":"' + RID.encode()
                          + b'","result":{"b":null,"total":5},"schema_id":"receipt.v1"}')


def test_envelope_problem():
    ok = {"request_id": RID, "schema_id": "receipt.v1", "result": {}, "confidence": {}}
    assert envelope_problem(ok, RID, "receipt.v1") == ""
    assert envelope_problem({**ok, "request_id": "cd" * 16}, RID, "receipt.v1") == "wrong_request_id"
    assert envelope_problem({**ok, "schema_id": "vn_einvoice.v1"}, RID, "receipt.v1") == "wrong_schema_id"
    assert envelope_problem({**ok, "result": []}, RID, "receipt.v1") == "no_result"
    assert envelope_problem({**ok, "x": 1}, RID, "receipt.v1") == "unknown_key"
    no_conf = {k: v for k, v in ok.items() if k != "confidence"}
    assert envelope_problem(no_conf, RID, "receipt.v1") == ""


def test_image_b64_roundtrip_large():
    img = bytes(range(256)) * 1000
    req = build_request("receipt.v1", img, "image/jpeg", RID)
    assert base64.b64decode(req.image.b64) == img
```

```python
# tests/protocol/test_signing.py
import hashlib

import pytest

from ledgerline.protocol.signing import response_message, sign_response, verify_response

RID = "ab" * 16


def test_message_vector():
    # sha256(b"ledgerline-resp/1" + b"abab..ab" + sha256(b"{}")) computed independently.
    assert response_message(RID, b"{}").hex() == (
        "a0ad309a8c1820cb1a693be4fae1894d2e7e3318f9419781fe4cecf94490a6ce")


def test_message_binds_request_and_body():
    assert response_message(RID, b"{}") != response_message("cd" * 16, b"{}")
    assert response_message(RID, b"{}") != response_message(RID, b"{ }")


def test_message_rejects_bad_request_id():
    with pytest.raises(ValueError):
        response_message("XYZ", b"{}")


class EchoSigner:
    def sign(self, message: bytes) -> bytes:
        return hashlib.sha512(message).digest()


def test_sign_format():
    sig = sign_response(EchoSigner(), RID, b"{}")
    assert sig.startswith("0x") and len(sig) == 130


@pytest.mark.parametrize("sig", [None, "", "0xzz", "0x" + "00" * 10, 5])
def test_verify_rejects_malformed_without_bittensor(sig):
    assert verify_response("5Grw", RID, b"{}", sig) is False


@pytest.mark.chain
def test_sr25519_roundtrip():
    bt = pytest.importorskip("bittensor")
    alice = bt.sp_core.Keypair.create_from_uri("//Alice")
    bob = bt.sp_core.Keypair.create_from_uri("//Bob")
    sig = sign_response(alice, RID, b'{"x":1}')
    assert verify_response(alice.ss58_address, RID, b'{"x":1}', sig)
    assert not verify_response(bob.ss58_address, RID, b'{"x":1}', sig)
    assert not verify_response(alice.ss58_address, RID, b'{"x":2}', sig)
    assert not verify_response("not-an-address", RID, b'{"x":1}', sig)
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/protocol -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.protocol.models'`.

- [ ] **Step 3: Implement `models.py`**

```python
# ledgerline/protocol/models.py
"""Wire models for POST /extract (spec §3.1–3.2)."""

from __future__ import annotations

import base64
import binascii
import re
import secrets
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..canon import canonical_json
from ..schemas import SCHEMA_IDS

REQUEST_ID_RE = re.compile(r"[0-9a-f]{32}")
DEADLINE_MS = 20_000
MIMES = ("image/png", "image/jpeg")
MAX_IMAGE_B64 = 12_000_000
ENVELOPE_KEYS = frozenset({"request_id", "schema_id", "result", "confidence"})


def _check_rid(v: str) -> str:
    if not isinstance(v, str) or not REQUEST_ID_RE.fullmatch(v):
        raise ValueError("request_id must be 32 lowercase hex characters")
    return v


def _check_schema(v: str) -> str:
    if v not in SCHEMA_IDS:
        raise ValueError(f"unknown schema_id {v!r}")
    return v


class ImagePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    mime: Literal["image/png", "image/jpeg"]
    b64: str = Field(max_length=MAX_IMAGE_B64)

    @field_validator("b64")
    @classmethod
    def _b64(cls, v: str) -> str:
        try:
            base64.b64decode(v, validate=True)
        except (binascii.Error, ValueError) as e:
            raise ValueError("image.b64 is not valid base64") from e
        return v

    def decode(self) -> bytes:
        return base64.b64decode(self.b64, validate=True)


class ExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    request_id: str
    schema_id: str
    image: ImagePayload
    deadline_ms: int = Field(default=DEADLINE_MS, ge=1_000, le=60_000)

    @field_validator("request_id")
    @classmethod
    def _rid(cls, v: str) -> str:
        return _check_rid(v)

    @field_validator("schema_id")
    @classmethod
    def _sid(cls, v: str) -> str:
        return _check_schema(v)


class ExtractResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str
    schema_id: str
    result: dict[str, Any]
    confidence: dict[str, float] = Field(default_factory=dict)

    @field_validator("request_id")
    @classmethod
    def _rid(cls, v: str) -> str:
        return _check_rid(v)

    @field_validator("schema_id")
    @classmethod
    def _sid(cls, v: str) -> str:
        return _check_schema(v)


def new_request_id() -> str:
    return secrets.token_hex(16)


def build_request(schema_id: str, image: bytes, mime: str, request_id: str,
                  deadline_ms: int = DEADLINE_MS) -> ExtractRequest:
    return ExtractRequest(request_id=request_id, schema_id=schema_id,
                          image=ImagePayload(mime=mime, b64=base64.b64encode(image).decode()),
                          deadline_ms=deadline_ms)


def to_body(model: BaseModel) -> bytes:
    return canonical_json(model.model_dump())


def envelope_problem(obj: dict[str, Any], request_id: str, schema_id: str) -> str:
    """Envelope checks after caps (obj is a parsed dict). "" means OK."""
    if set(obj) - ENVELOPE_KEYS:
        return "unknown_key"
    if obj.get("request_id") != request_id:
        return "wrong_request_id"
    if obj.get("schema_id") != schema_id:
        return "wrong_schema_id"
    if not isinstance(obj.get("result"), dict):
        return "no_result"
    return ""
```

- [ ] **Step 4: Implement `signing.py`**

```python
# ledgerline/protocol/signing.py
"""Miner response signatures (spec §3.2). bittensor is imported lazily (verify only)."""

from __future__ import annotations

import hashlib
from typing import Protocol

from .models import REQUEST_ID_RE

SIG_HEADER = "X-Ledgerline-Sig"
RESP_DOMAIN = b"ledgerline-resp/1"


class Signer(Protocol):
    def sign(self, message: bytes) -> bytes: ...


def response_message(request_id: str, body: bytes) -> bytes:
    if not isinstance(request_id, str) or not REQUEST_ID_RE.fullmatch(request_id):
        raise ValueError("request_id must be 32 lowercase hex characters")
    return hashlib.sha256(
        RESP_DOMAIN + request_id.encode("ascii") + hashlib.sha256(body).digest()).digest()


def sign_response(signer: Signer, request_id: str, body: bytes) -> str:
    return "0x" + bytes(signer.sign(response_message(request_id, body))).hex()


def verify_response(hotkey_ss58: str, request_id: str, body: bytes, sig: str | None) -> bool:
    """True only for a valid sr25519 signature by `hotkey_ss58`. Never raises."""
    if not isinstance(sig, str) or not sig:
        return False
    try:
        raw = bytes.fromhex(sig.removeprefix("0x"))
        msg = response_message(request_id, body)
    except ValueError:
        return False
    if len(raw) != 64:
        return False
    import bittensor as bt

    try:
        return bool(bt.sp_core.verify_strict(msg, raw, hotkey_ss58, bt.CRYPTO_SR25519))
    except (ValueError, TypeError):
        return False
```

- [ ] **Step 5: Run the tests and make sure they pass**

Run: `uv run pytest tests/protocol -v && uv run pytest tests/test_boundaries.py`
Expected: PASS. `test_sr25519_roundtrip` is SKIPPED on Windows.

- [ ] **Step 6: Commit**

```bash
git add ledgerline/protocol/models.py ledgerline/protocol/signing.py tests/protocol/test_models.py tests/protocol/test_signing.py
git commit -m "feat: /extract wire models and sr25519 response signatures

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: btauth/1 request signing and verification

**Files:**
- Create: `ledgerline/protocol/auth.py`
- Test: `tests/protocol/test_auth.py`

**Interfaces:**
- Produces:
  - `class AuthFailed(Exception)`;
  - `class RequestSigner(Protocol)` with attribute `hotkey: str` and `headers(self, *, path: str, body: bytes, receiver: str) -> dict[str, str]`;
  - `class BtRequestSigner(RequestSigner)`, built from `BtRequestSigner(wallet_or_keypair)`; it accepts a `bt.Wallet` (uses `.hotkey`) or an `sp_core.Keypair`;
  - `class RequestVerifier(Protocol)` with `verify(self, headers: Mapping[str, str], body: bytes, *, path: str) -> str`, which returns the sender ss58 or raises `AuthFailed`;
  - `class BtRequestVerifier(RequestVerifier)`, built from `BtRequestVerifier(self_hotkey: str, trusted: Iterable[str])`, with `.set_trusted(trusted)` and a read-only `.trusted: frozenset[str]`.
- Facts used ([C] `research/SDK_11_3_8_API.md` §1):
  - `bt.http_auth.sign(wallet, *, method, path, body, receiver_ss58)` returns headers.
  - `configure_verifier(self_hotkey, trusted_sender_schemes={ss58: bt.CRYPTO_SR25519})`.
  - `verify(headers, body, *, method, path, self_hotkey_ss58)` returns `Caller(hotkey_ss58, ...)` and raises subclasses of `bt.http_auth.AuthError`.
  - Freshness is 10 s; the nonce store is in memory.
  - Before writing the `except`, check the exception's import path with `python -c "import bittensor as bt; print(bt.http_auth.AuthError.__mro__)"` (CI or VPS).

- [ ] **Step 1: Write the failing tests**

```python
# tests/protocol/test_auth.py
import time

import pytest

from ledgerline.protocol.auth import AuthFailed, BtRequestSigner, BtRequestVerifier

pytestmark = pytest.mark.chain
bt = pytest.importorskip("bittensor")


@pytest.fixture(scope="module")
def keys():
    k = bt.sp_core.Keypair.create_from_uri
    return {n: k(f"//{n}") for n in ("Alice", "Bob", "Charlie", "Dave")}


def test_roundtrip(keys):
    vali, miner = keys["Alice"], keys["Bob"]
    signer = BtRequestSigner(vali)
    assert signer.hotkey == vali.ss58_address
    v = BtRequestVerifier(miner.ss58_address, [vali.ss58_address])
    h = signer.headers(path="/extract", body=b'{"a":1}', receiver=miner.ss58_address)
    assert v.verify(h, b'{"a":1}', path="/extract") == vali.ss58_address


def test_replay_wrong_receiver_stale_rejected(keys):
    vali, miner, other = keys["Alice"], keys["Bob"], keys["Charlie"]
    v = BtRequestVerifier(miner.ss58_address, [vali.ss58_address])
    signer = BtRequestSigner(vali)
    h = signer.headers(path="/extract", body=b"{}", receiver=miner.ss58_address)
    v.verify(h, b"{}", path="/extract")
    with pytest.raises(AuthFailed):  # replay
        v.verify(h, b"{}", path="/extract")
    h2 = signer.headers(path="/extract", body=b"{}", receiver=other.ss58_address)
    with pytest.raises(AuthFailed):  # meant for another miner
        v.verify(h2, b"{}", path="/extract")
    old = bt.http_auth.sign(vali, method="POST", path="/extract", body=b"{}",
                            receiver_ss58=miner.ss58_address, nonce_ns=time.time_ns() - 30 * 10**9)
    with pytest.raises(AuthFailed):  # stale
        v.verify(old, b"{}", path="/extract")


def test_untrusted_tampered_and_wrong_path(keys):
    vali, miner, stranger = keys["Alice"], keys["Bob"], keys["Dave"]
    v = BtRequestVerifier(miner.ss58_address, [vali.ss58_address])
    h = BtRequestSigner(stranger).headers(path="/extract", body=b"{}", receiver=miner.ss58_address)
    with pytest.raises(AuthFailed):
        v.verify(h, b"{}", path="/extract")
    h = BtRequestSigner(vali).headers(path="/extract", body=b"{}", receiver=miner.ss58_address)
    with pytest.raises(AuthFailed):
        v.verify(h, b"{ }", path="/extract")
    h = BtRequestSigner(vali).headers(path="/extract", body=b"{}", receiver=miner.ss58_address)
    with pytest.raises(AuthFailed):
        v.verify(h, b"{}", path="/other")


def test_empty_trust_is_fail_closed(keys):
    v = BtRequestVerifier(keys["Bob"].ss58_address, [])
    h = BtRequestSigner(keys["Alice"]).headers(path="/extract", body=b"{}",
                                               receiver=keys["Bob"].ss58_address)
    with pytest.raises(AuthFailed):
        v.verify(h, b"{}", path="/extract")


def test_set_trusted_updates(keys):
    v = BtRequestVerifier(keys["Bob"].ss58_address, [])
    v.set_trusted([keys["Alice"].ss58_address])
    assert v.trusted == frozenset({keys["Alice"].ss58_address})
    h = BtRequestSigner(keys["Alice"]).headers(path="/extract", body=b"{}",
                                               receiver=keys["Bob"].ss58_address)
    assert v.verify(h, b"{}", path="/extract") == keys["Alice"].ss58_address
```

- [ ] **Step 2: Run them to make sure they fail**

Run, on CI or with bittensor installed: `uv run pytest tests/protocol/test_auth.py -v`
Expected: FAIL with `ModuleNotFoundError: ledgerline.protocol.auth`. On Windows the module is SKIPPED, so also run `uv run python -c "import ledgerline.protocol.auth"`, which must fail before Step 3 and succeed after.

- [ ] **Step 3: Implement**

```python
# ledgerline/protocol/auth.py
"""btauth/1 request headers (validator, proxy miners) and fail-closed verification (miners)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Protocol


class AuthFailed(Exception):
    """The request is not authentic (401). The message is the SDK error class name."""


class RequestSigner(Protocol):
    hotkey: str

    def headers(self, *, path: str, body: bytes, receiver: str) -> dict[str, str]: ...


class RequestVerifier(Protocol):
    def verify(self, headers: Mapping[str, str], body: bytes, *, path: str) -> str: ...


class BtRequestSigner:
    def __init__(self, wallet_or_keypair: Any) -> None:
        self._signer = wallet_or_keypair
        self.hotkey: str = getattr(wallet_or_keypair, "hotkey", wallet_or_keypair).ss58_address

    def headers(self, *, path: str, body: bytes, receiver: str) -> dict[str, str]:
        import bittensor as bt

        return dict(bt.http_auth.sign(self._signer, method="POST", path=path, body=body,
                                      receiver_ss58=receiver))


class BtRequestVerifier:
    def __init__(self, self_hotkey: str, trusted: Iterable[str]) -> None:
        self.self_hotkey = self_hotkey
        self._trusted: frozenset[str] = frozenset()
        self._configure(frozenset(trusted))

    @property
    def trusted(self) -> frozenset[str]:
        return self._trusted

    def set_trusted(self, trusted: Iterable[str]) -> None:
        new = frozenset(trusted)
        if new != self._trusted:
            self._configure(new)

    def _configure(self, trusted: frozenset[str]) -> None:
        import bittensor as bt

        bt.http_auth.configure_verifier(
            self.self_hotkey,
            trusted_sender_schemes={hk: bt.CRYPTO_SR25519 for hk in sorted(trusted)})
        self._trusted = trusted

    def verify(self, headers: Mapping[str, str], body: bytes, *, path: str) -> str:
        import bittensor as bt

        try:
            caller = bt.http_auth.verify(headers, body, method="POST", path=path,
                                         self_hotkey_ss58=self.self_hotkey)
        except bt.http_auth.AuthError as e:
            raise AuthFailed(type(e).__name__) from e
        return caller.hotkey_ss58
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run on CI: push the branch and check the `chain` tests in the Actions log. Locally run `uv run pytest tests/protocol tests/test_boundaries.py -v`.
Expected: local PASS, with `test_auth.py` SKIPPED. CI PASS with `test_auth.py` run.
If CI shows `configure_verifier` rejecting an empty mapping, change `_configure` to skip the SDK call when `trusted` is empty. `verify` then raises `BadSignature` for every sender, which is still fail-closed, and the test pins it.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/protocol/auth.py tests/protocol/test_auth.py
git commit -m "feat: btauth/1 request signer and fail-closed verifier wrappers

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Hash chain, drand schedule, seeds and commitment fields

Pure functions for spec §4.1 and §4.3. No chain access.

**Files:**
- Create: `ledgerline/validator/__init__.py` (empty)
- Create: `ledgerline/validator/randomness.py`
- Test: `tests/validator/test_randomness.py`

**Interfaces:**
- Produces:
  - constants `SEED_DOMAIN = b"ledgerline-seed/1"`, `SCHEDULE_TAG = b"ll1;"`, `CHAIN_N = 10_000`, `DELTA = 200`, `ZERO32 = bytes(32)`;
  - `class ChainExhausted(Exception)`;
  - `@dataclass(frozen=True) class Anchor(s0: bytes, r_start: int, delta: int = DELTA, n: int = CHAIN_N, version: int = 1)`, with methods `.to_dict()`, `Anchor.from_dict(d)`, `.drand_round(i) -> int` and `.round_at(drand_round) -> int`;
  - `new_secret() -> bytes`;
  - `chain_value(x: bytes, j: int, n: int = CHAIN_N) -> bytes`;
  - `make_anchor(x: bytes, r_start: int, delta: int = DELTA, n: int = CHAIN_N) -> Anchor`;
  - `verify_chain_value(s_i: bytes, i: int, s0: bytes) -> bool`;
  - `derive_seed(s_i: bytes, randomness: bytes) -> bytes` (32 bytes);
  - `schedule_bytes(anchor: Anchor, i: int) -> bytes` (24 bytes). `i = 0` is allowed: it is the anchor commitment `validator init` publishes before round 1's drand pulse exists;
  - `commitment_fields(anchor: Anchor, i: int, prev_log_hash: bytes, state_hash: bytes) -> list[tuple[str, bytes]]`;
  - `derive_request_id(seed: bytes, doc_id: str, hotkey: str) -> str` (32 hex characters).

- [ ] **Step 1: Write the failing tests**

```python
# tests/validator/test_randomness.py
import hashlib

import pytest

from ledgerline.validator.randomness import (
    CHAIN_N,
    ZERO32,
    Anchor,
    ChainExhausted,
    chain_value,
    commitment_fields,
    derive_request_id,
    derive_seed,
    make_anchor,
    schedule_bytes,
    verify_chain_value,
)

X = bytes(range(32))


def test_golden_vectors():
    # Computed independently with hashlib (sha256 applied 10000 / 9999 times to bytes(range(32))).
    assert chain_value(X, 0).hex() == (
        "0941efbe0559aba276cb23d0064518639a79d628d953948c4e29668dca3a475c")
    s1 = chain_value(X, 1)
    assert s1.hex() == "ce3856354dfb5cdfba4299f6ad467abc1fb935b8ee3fdfde2f9b41ee48db4095"
    assert derive_seed(s1, bytes([7]) * 32).hex() == (
        "ee69b7e7861e124ed6dd0b62d35693ac755ee4686a36241c77c96da3a339b4b0")


def test_chain_links_backwards():
    for i in (1, 2, 500, CHAIN_N):
        assert hashlib.sha256(chain_value(X, i)).digest() == chain_value(X, i - 1)
    assert chain_value(X, CHAIN_N) == X


def test_verify_chain_value():
    a = make_anchor(X, r_start=1000)
    assert verify_chain_value(chain_value(X, 7), 7, a.s0)
    assert not verify_chain_value(chain_value(X, 8), 7, a.s0)
    assert verify_chain_value(a.s0, 0, a.s0)


def test_exhausted_and_bad_inputs():
    with pytest.raises(ChainExhausted):
        chain_value(X, CHAIN_N + 1)
    with pytest.raises(ValueError):
        chain_value(X, -1)
    with pytest.raises(ValueError):
        chain_value(b"short", 1)


def test_schedule():
    a = Anchor(s0=ZERO32, r_start=1000, delta=200)
    assert a.drand_round(1) == 1200 and a.drand_round(3) == 1600
    assert [a.round_at(r) for r in (999, 1199, 1200, 1399, 1400, 1601)] == [0, 0, 1, 1, 2, 3]
    with pytest.raises(ValueError):
        a.drand_round(0)


def test_anchor_dict_roundtrip_and_validation():
    a = make_anchor(X, r_start=34_670_960)
    assert Anchor.from_dict(a.to_dict()) == a
    with pytest.raises(ValueError):
        Anchor.from_dict({**a.to_dict(), "s0": "00"})
    with pytest.raises(ValueError):
        Anchor.from_dict({**a.to_dict(), "delta": 0})
    with pytest.raises(ValueError):
        Anchor.from_dict({**a.to_dict(), "r_start": "1"})


def test_seed_depends_on_both_inputs():
    s = chain_value(X, 3)
    assert len(derive_seed(s, b"r1")) == 32
    assert derive_seed(s, b"r1") != derive_seed(s, b"r2")
    assert derive_seed(s, b"r1") != derive_seed(chain_value(X, 4), b"r1")
    with pytest.raises(ValueError):
        derive_seed(s, b"")


def test_schedule_bytes_layout():
    a = Anchor(s0=ZERO32, r_start=0x0102030405060708, delta=200, n=10_000)
    b = schedule_bytes(a, 5)
    assert len(b) == 24 and b[:4] == b"ll1;"
    assert int.from_bytes(b[4:12], "big") == 0x0102030405060708
    assert int.from_bytes(b[12:16], "big") == 200
    assert int.from_bytes(b[16:20], "big") == 10_000
    assert int.from_bytes(b[20:24], "big") == 5
    assert schedule_bytes(a, 0)[20:24] == bytes(4)  # i = 0: the anchor commitment from `validator init`
    with pytest.raises(ValueError):
        schedule_bytes(a, -1)


def test_commitment_fields():
    a = make_anchor(X, r_start=1000)
    prev, st = bytes([1]) * 32, bytes([2]) * 32
    f = commitment_fields(a, 4, prev, st)
    assert f == [("Sha256", a.s0), ("Raw", schedule_bytes(a, 4)),
                 ("Sha256", hashlib.sha256(prev + st).digest())]
    with pytest.raises(ValueError):
        commitment_fields(a, 4, b"\x01", st)


def test_request_ids_are_distinct_and_stable():
    seed = bytes(32)
    r1 = derive_request_id(seed, "doc1", "hkA")
    assert r1 == derive_request_id(seed, "doc1", "hkA") and len(r1) == 32
    assert r1 != derive_request_id(seed, "doc1", "hkB") != derive_request_id(seed, "doc2", "hkA")
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/validator/test_randomness.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.validator'`.

- [ ] **Step 3: Implement**

```python
# ledgerline/validator/randomness.py
"""Hash chain + drand round seeds (spec §4.1) and on-chain commitment fields (spec §4.3)."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from typing import Any

SEED_DOMAIN = b"ledgerline-seed/1"
REQ_DOMAIN = b"ledgerline-req/1"
SCHEDULE_TAG = b"ll1;"
CHAIN_N = 10_000
DELTA = 200
ZERO32 = bytes(32)


class ChainExhausted(Exception):
    """Round index beyond the hash chain: re-anchor (logged, visible on chain)."""


def _h(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def _uint(name: str, v: Any, lo: int, hi: int) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        raise ValueError(f"{name} must be an int in [{lo}, {hi}], got {v!r}")
    return v


@dataclass(frozen=True)
class Anchor:
    s0: bytes
    r_start: int
    delta: int = DELTA
    n: int = CHAIN_N
    version: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.s0, bytes) or len(self.s0) != 32:
            raise ValueError("s0 must be 32 bytes")
        _uint("r_start", self.r_start, 0, 2**64 - 1)
        _uint("delta", self.delta, 1, 2**32 - 1)
        _uint("n", self.n, 1, 2**32 - 1)
        _uint("version", self.version, 1, 1)

    def to_dict(self) -> dict[str, Any]:
        return {"s0": self.s0.hex(), "r_start": self.r_start, "delta": self.delta, "n": self.n,
                "version": self.version}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Anchor:
        try:
            s0 = bytes.fromhex(d["s0"])
            return cls(s0=s0, r_start=d["r_start"], delta=d["delta"], n=d["n"],
                       version=d["version"])
        except (KeyError, TypeError) as e:
            raise ValueError(f"bad anchor: {e}") from e

    def drand_round(self, i: int) -> int:
        _uint("round index", i, 1, 2**32 - 1)
        return self.r_start + i * self.delta

    def round_at(self, drand_round: int) -> int:
        """Largest i >= 1 whose drand round is <= drand_round; 0 before round 1."""
        if drand_round < self.r_start + self.delta:
            return 0
        return (drand_round - self.r_start) // self.delta


def new_secret() -> bytes:
    return secrets.token_bytes(32)


def chain_value(x: bytes, j: int, n: int = CHAIN_N) -> bytes:
    """s_j = H^(n-j)(x)."""
    if not isinstance(x, bytes) or len(x) != 32:
        raise ValueError("secret must be 32 bytes")
    if isinstance(j, bool) or not isinstance(j, int) or j < 0:
        raise ValueError(f"bad chain index {j!r}")
    if j > n:
        raise ChainExhausted(f"round {j} > chain length {n}")
    v = x
    for _ in range(n - j):
        v = _h(v)
    return v


def make_anchor(x: bytes, r_start: int, delta: int = DELTA, n: int = CHAIN_N) -> Anchor:
    return Anchor(s0=chain_value(x, 0, n), r_start=r_start, delta=delta, n=n)


def verify_chain_value(s_i: bytes, i: int, s0: bytes) -> bool:
    v = s_i
    for _ in range(i):
        v = _h(v)
    return v == s0


def derive_seed(s_i: bytes, randomness: bytes) -> bytes:
    if len(s_i) != 32 or not randomness:
        raise ValueError("need a 32-byte chain value and non-empty drand randomness")
    return hashlib.shake_256(SEED_DOMAIN + s_i + randomness).digest(32)


def schedule_bytes(anchor: Anchor, i: int) -> bytes:
    _uint("round index", i, 0, 2**32 - 1)
    return (SCHEDULE_TAG + anchor.r_start.to_bytes(8, "big") + anchor.delta.to_bytes(4, "big")
            + anchor.n.to_bytes(4, "big") + i.to_bytes(4, "big"))


def commitment_fields(anchor: Anchor, i: int, prev_log_hash: bytes,
                      state_hash: bytes) -> list[tuple[str, bytes]]:
    if len(prev_log_hash) != 32 or len(state_hash) != 32:
        raise ValueError("log and state hashes must be 32-byte digests")
    return [("Sha256", anchor.s0), ("Raw", schedule_bytes(anchor, i)),
            ("Sha256", _h(prev_log_hash + state_hash))]


def derive_request_id(seed: bytes, doc_id: str, hotkey: str) -> str:
    """Per (round, document, miner) id. Recomputable from the log, unique per miner."""
    return hashlib.sha256(REQ_DOMAIN + seed + doc_id.encode() + b"/" + hotkey.encode()
                          ).hexdigest()[:32]
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest tests/validator/test_randomness.py -v`
Expected: PASS. If a golden vector differs, the implementation is wrong; do not edit the vector.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/validator/__init__.py ledgerline/validator/randomness.py tests/validator/test_randomness.py
git commit -m "feat: hash-chain + drand round seeds and commitment fields

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Chain boundary: `Chain` protocol, `BittensorChain`, `FakeChain`

**Files:**
- Create: `ledgerline/validator/chain.py`
- Create: `ledgerline/validator/fakechain.py`
- Test: `tests/validator/test_chain.py`

**Interfaces:**
- Produces, in `chain.py`:
  - `@dataclass(frozen=True) class Neuron(uid: int, hotkey: str, coldkey: str, axon: str | None, validator_permit: bool, stake: float)`. `stake` is in alpha units, `rao / 1e9`, because `.tao` raises on subnet stake [TESTNET_PROBE §5].
  - `@dataclass(frozen=True) class Snapshot(block: int, tempo: int, neurons: tuple[Neuron, ...])`, with `.by_hotkey() -> dict[str, Neuron]`.
  - `@dataclass(frozen=True) class Hyper(tempo: int, max_weights_limit: int, min_allowed_weights: int, weights_version: int, commit_reveal_period: int, commit_reveal_enabled: bool)`.
  - `@dataclass(frozen=True) class Receipt(block_hash: str | None, extrinsic_id: str | None)`, with `.to_dict()`.
  - `class Chain(Protocol)` with: `block() -> int`, `snapshot() -> Snapshot`, `hyperparameters() -> Hyper`, `drand_last_round() -> int`, `drand_randomness(round_: int) -> bytes | None`, `commit(fields: list[tuple[str, bytes]]) -> Receipt`, and `set_weights(uids: list[int], weights: list[float], version_key: int) -> Receipt`.
  - Pure helpers: `neuron_from(n) -> Neuron`, `parse_pulse(v) -> bytes | None`, `commitment_info(fields) -> dict`, `hyper_from(d: dict) -> Hyper`, `receipt_from(res) -> Receipt`.
  - `class BittensorChain(Chain)`, built from `BittensorChain(network: str, netuid: int, wallet)`, with `.close()`.
- Produces, in `fakechain.py`: `class FakeChain(Chain)`.
  - `FakeChain(neurons, *, block=1_000, tempo=360, drand_round=1_000_000, min_allowed_weights=1, max_weights_limit=65535, weights_version=0)`.
  - Mutable attributes: `.neurons`, `.commits`, `.weights`, `.fail_commit: int`, `.fail_weights: int`.
  - Method `.advance(drand_rounds: int)`, which moves `drand_last_round` forward and the block by `drand_rounds // 4`, since 4 drand rounds of 3 s equal one 12 s block.
  - Randomness is `sha256(b"fake-drand/" + round u64 BE)`; rounds above the last stored round return `None`.
- Facts used ([C] `research/TESTNET_PROBE.md`):
  - A pulse is `{"round": int, "randomness": "0x" + 64 hex, "signature": "0x…"}`; rounds outside the stored range return `None`.
  - Commitment encodings `{"Sha256": bytes32}` and `{"Raw24": bytes}` compose.
  - The hyperparameter dict keys `tempo`, `max_weights_limit`, `min_allowed_weights`, `weights_version`, `commit_reveal_period` and `commit_reveal_weights_enabled` exist.
  - Metagraph `axon` is `"ip:port"` or `None`, and `total_stake` is a Balance with `.rao`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/validator/test_chain.py
from types import SimpleNamespace as NS

import pytest

from ledgerline.validator.chain import (
    Neuron,
    Receipt,
    commitment_info,
    hyper_from,
    neuron_from,
    parse_pulse,
    receipt_from,
)
from ledgerline.validator.fakechain import FakeChain

HP = {"tempo": 360, "max_weights_limit": 65535, "min_allowed_weights": 1, "weights_version": 0,
      "commit_reveal_period": 2, "commit_reveal_weights_enabled": True, "kappa": 32767}


def test_neuron_from_metagraph_object():
    n = neuron_from(NS(uid=3, hotkey="hk", coldkey="ck", axon="1.2.3.4:8091",
                       validator_permit=False, total_stake=NS(rao=2_500_000_000)))
    assert n == Neuron(3, "hk", "ck", "1.2.3.4:8091", False, 2.5)


def test_parse_pulse():
    r = "0x" + "ab" * 32
    assert parse_pulse({"round": 5, "randomness": r, "signature": "0x" + "00" * 48}) == bytes.fromhex("ab" * 32)
    assert parse_pulse({"round": 5, "randomness": bytes(32)}) == bytes(32)
    assert parse_pulse(None) is None
    with pytest.raises(ValueError):
        parse_pulse({"round": 5, "randomness": "0x1234"})
    with pytest.raises(ValueError):
        parse_pulse({"round": 5})


def test_commitment_info():
    info = commitment_info([("Sha256", bytes(32)), ("Raw", b"ll1;" + bytes(20)), ("Sha256", b"\x01" * 32)])
    assert info == {"fields": [{"Sha256": bytes(32)}, {"Raw24": b"ll1;" + bytes(20)},
                               {"Sha256": b"\x01" * 32}]}
    with pytest.raises(ValueError):
        commitment_info([("Sha256", b"\x00")])
    with pytest.raises(ValueError):
        commitment_info([("Raw", bytes(129))])
    with pytest.raises(ValueError):
        commitment_info([("Sha256", bytes(32))] * 4)
    with pytest.raises(ValueError):
        commitment_info([("Blake", bytes(32))])


def test_hyper_from_and_receipt():
    h = hyper_from(HP)
    assert (h.tempo, h.min_allowed_weights, h.commit_reveal_period, h.commit_reveal_enabled) == (360, 1, 2, True)
    with pytest.raises(ValueError):
        hyper_from({"tempo": 360})
    assert receipt_from(NS(block_hash="0xab", extrinsic_id="10-0002")) == Receipt("0xab", "10-0002")
    assert Receipt("0xab", "10-0002").to_dict() == {"block_hash": "0xab", "extrinsic_id": "10-0002"}


def test_fake_chain_behaviour():
    c = FakeChain([Neuron(1, "m1", "c1", "1.2.3.4:1", False, 0.0)], drand_round=100, block=50)
    assert c.drand_randomness(100) is not None and c.drand_randomness(101) is None
    c.advance(400)
    assert c.drand_last_round() == 500 and c.block() == 150
    assert c.snapshot().by_hotkey()["m1"].uid == 1
    r = c.commit([("Sha256", bytes(32))])
    assert c.commits[-1][1] == [("Sha256", bytes(32))] and r.extrinsic_id
    c.fail_weights = 1
    with pytest.raises(ConnectionError):
        c.set_weights([1], [1.0], 0)
    c.set_weights([1], [1.0], 0)
    assert c.weights[-1][1:] == ([1], [1.0], 0)
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/validator/test_chain.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.validator.chain'`.

- [ ] **Step 3: Implement `chain.py`**

```python
# ledgerline/validator/chain.py
"""The only module that talks to the chain. bittensor is imported lazily (see Global Constraints)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

MAX_FIELDS = 3
RAW_MAX = 128


@dataclass(frozen=True)
class Neuron:
    uid: int
    hotkey: str
    coldkey: str
    axon: str | None
    validator_permit: bool
    stake: float


@dataclass(frozen=True)
class Snapshot:
    block: int
    tempo: int
    neurons: tuple[Neuron, ...]

    def by_hotkey(self) -> dict[str, Neuron]:
        return {n.hotkey: n for n in self.neurons}


@dataclass(frozen=True)
class Hyper:
    tempo: int
    max_weights_limit: int
    min_allowed_weights: int
    weights_version: int
    commit_reveal_period: int
    commit_reveal_enabled: bool


@dataclass(frozen=True)
class Receipt:
    block_hash: str | None
    extrinsic_id: str | None

    def to_dict(self) -> dict[str, str | None]:
        return {"block_hash": self.block_hash, "extrinsic_id": self.extrinsic_id}


class Chain(Protocol):
    def block(self) -> int: ...
    def snapshot(self) -> Snapshot: ...
    def hyperparameters(self) -> Hyper: ...
    def drand_last_round(self) -> int: ...
    def drand_randomness(self, round_: int) -> bytes | None: ...
    def commit(self, fields: list[tuple[str, bytes]]) -> Receipt: ...
    def set_weights(self, uids: list[int], weights: list[float], version_key: int) -> Receipt: ...


def neuron_from(n: Any) -> Neuron:
    stake = getattr(getattr(n, "total_stake", None), "rao", 0) or 0
    return Neuron(uid=int(n.uid), hotkey=str(n.hotkey), coldkey=str(n.coldkey),
                  axon=n.axon if isinstance(n.axon, str) and n.axon else None,
                  validator_permit=bool(n.validator_permit), stake=int(stake) / 1e9)


def parse_pulse(v: Any) -> bytes | None:
    if v is None:
        return None
    if not isinstance(v, dict) or "randomness" not in v:
        raise ValueError(f"unexpected pulse shape: {type(v).__name__}")
    r = v["randomness"]
    raw = bytes.fromhex(r.removeprefix("0x")) if isinstance(r, str) else bytes(r)
    if len(raw) != 32:
        raise ValueError(f"drand randomness must be 32 bytes, got {len(raw)}")
    return raw


def commitment_info(fields: list[tuple[str, bytes]]) -> dict[str, Any]:
    if not 1 <= len(fields) <= MAX_FIELDS:
        raise ValueError(f"1..{MAX_FIELDS} commitment fields, got {len(fields)}")
    out = []
    for kind, data in fields:
        if kind == "Sha256":
            if len(data) != 32:
                raise ValueError("Sha256 field needs 32 bytes")
            out.append({"Sha256": bytes(data)})
        elif kind == "Raw":
            if not 0 < len(data) <= RAW_MAX:
                raise ValueError(f"Raw field needs 1..{RAW_MAX} bytes")
            out.append({f"Raw{len(data)}": bytes(data)})
        else:
            raise ValueError(f"unsupported commitment field kind {kind!r}")
    return {"fields": out}


def hyper_from(d: dict[str, Any]) -> Hyper:
    try:
        return Hyper(tempo=int(d["tempo"]), max_weights_limit=int(d["max_weights_limit"]),
                     min_allowed_weights=int(d["min_allowed_weights"]),
                     weights_version=int(d["weights_version"]),
                     commit_reveal_period=int(d["commit_reveal_period"]),
                     commit_reveal_enabled=bool(d["commit_reveal_weights_enabled"]))
    except (KeyError, TypeError) as e:
        raise ValueError(f"hyperparameters missing {e}") from e


def receipt_from(res: Any) -> Receipt:
    return Receipt(block_hash=getattr(res, "block_hash", None),
                   extrinsic_id=getattr(res, "extrinsic_id", None))


class BittensorChain:
    """bittensor 11.3.8 SyncClient adapter. All writes are signed by the wallet's hotkey;
    fees are charged to its coldkey (research/SDK_11_3_8_API.md §5–7)."""

    def __init__(self, network: str, netuid: int, wallet: Any) -> None:
        import bittensor as bt

        self._bt = bt
        self.netuid = netuid
        self._wallet = wallet
        self._cm = bt.SyncClient(network)
        self._client = self._cm.__enter__()

    def close(self) -> None:
        self._cm.__exit__(None, None, None)

    def block(self) -> int:
        return int(self._client.block)

    def snapshot(self) -> Snapshot:
        mg = self._client.subnets.metagraph(self.netuid)
        if mg is None:
            raise LookupError(f"subnet {self.netuid} does not exist")
        return Snapshot(block=int(mg.block), tempo=int(mg.tempo),
                        neurons=tuple(neuron_from(n) for n in mg.neurons))

    def hyperparameters(self) -> Hyper:
        d = self._client.read("subnet_hyperparameters", netuid=self.netuid)
        if d is None:
            raise LookupError(f"subnet {self.netuid} does not exist")
        return hyper_from(d)

    def drand_last_round(self) -> int:
        return int(self._client.query(self._bt.storage.Drand.LastStoredRound))

    def drand_randomness(self, round_: int) -> bytes | None:
        return parse_pulse(self._client.query(self._bt.storage.Drand.Pulses, [round_]))

    def commit(self, fields: list[tuple[str, bytes]]) -> Receipt:
        call = self._bt.calls.Commitments.set_commitment(netuid=self.netuid,
                                                         info=commitment_info(fields))
        res = self._client.submit_call(call, self._wallet, signer="hotkey")
        res.raise_for_failure()
        return receipt_from(res)

    def set_weights(self, uids: list[int], weights: list[float], version_key: int) -> Receipt:
        intent = self._bt.SetWeights(netuid=self.netuid, uids=list(uids), weights=list(weights),
                                     version_key=version_key)
        res = self._client.execute(intent, self._wallet)
        res.raise_for_failure()
        return receipt_from(res)
```

- [ ] **Step 4: Implement `fakechain.py`**

```python
# ledgerline/validator/fakechain.py
"""In-memory Chain for tests and offline demos. Mirrors BittensorChain's contract."""

from __future__ import annotations

import hashlib

from .chain import Hyper, Neuron, Receipt, Snapshot, commitment_info


class FakeChain:
    def __init__(self, neurons: list[Neuron], *, block: int = 1_000, tempo: int = 360,
                 drand_round: int = 1_000_000, min_allowed_weights: int = 1,
                 max_weights_limit: int = 65535, weights_version: int = 0) -> None:
        self.neurons = list(neurons)
        self._block = block
        self._last = drand_round
        self.hyper = Hyper(tempo=tempo, max_weights_limit=max_weights_limit,
                           min_allowed_weights=min_allowed_weights,
                           weights_version=weights_version, commit_reveal_period=2,
                           commit_reveal_enabled=True)
        self.commits: list[tuple[int, list[tuple[str, bytes]]]] = []
        self.weights: list[tuple[int, list[int], list[float], int]] = []
        self.fail_commit = 0
        self.fail_weights = 0
        self._n = 0

    def advance(self, drand_rounds: int) -> None:
        self._last += drand_rounds
        self._block += drand_rounds // 4

    def block(self) -> int:
        return self._block

    def snapshot(self) -> Snapshot:
        return Snapshot(block=self._block, tempo=self.hyper.tempo, neurons=tuple(self.neurons))

    def hyperparameters(self) -> Hyper:
        return self.hyper

    def drand_last_round(self) -> int:
        return self._last

    def drand_randomness(self, round_: int) -> bytes | None:
        if round_ > self._last:
            return None
        return hashlib.sha256(b"fake-drand/" + round_.to_bytes(8, "big")).digest()

    def _receipt(self) -> Receipt:
        self._n += 1
        return Receipt(block_hash="0x" + hashlib.sha256(str(self._n).encode()).hexdigest(),
                       extrinsic_id=f"{self._block}-{self._n:04d}")

    def commit(self, fields: list[tuple[str, bytes]]) -> Receipt:
        commitment_info(fields)  # same validation as the real chain adapter
        if self.fail_commit:
            self.fail_commit -= 1
            raise ConnectionError("fake rpc dropped (commit)")
        self.commits.append((self._block, list(fields)))
        return self._receipt()

    def set_weights(self, uids: list[int], weights: list[float], version_key: int) -> Receipt:
        if self.fail_weights:
            self.fail_weights -= 1
            raise ConnectionError("fake rpc dropped (set_weights)")
        self.weights.append((self._block, list(uids), list(weights), version_key))
        return self._receipt()
```

- [ ] **Step 5: Run the tests and make sure they pass**

Run: `uv run pytest tests/validator/test_chain.py tests/test_boundaries.py -v`
Expected: PASS. `BittensorChain` is exercised for real only in Task 20 (testnet); its pure helpers are covered here.

- [ ] **Step 6: Commit**

```bash
git add ledgerline/validator/chain.py ledgerline/validator/fakechain.py tests/validator/test_chain.py
git commit -m "feat: Chain boundary (bittensor adapter, pure parsers) and FakeChain

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Validator state and atomic persistence

**Files:**
- Create: `ledgerline/validator/state.py`
- Test: `tests/validator/test_state.py`

**Interfaces:**
- Consumes:
  - `ScoreState`, `to_dict` and `from_dict` from `ledgerline.score.aggregate`;
  - `Anchor` from Task 6.
- Produces:
  - `@dataclass class ValidatorState` with fields `score: ScoreState`, `last_round: int = 0`, `last_weights_block: int = -1`, `last_weights: dict[int, int]` (uid → u16), `last_log_hash: str = "00"*32` and `missed: list[int]`;
  - `state_to_dict(vs) -> dict`;
  - `state_from_dict(d) -> ValidatorState`, which raises `ValueError` on anything malformed;
  - `atomic_write(path: Path, data: bytes, mode: int = 0o644) -> None`;
  - `save_state(path, vs)`;
  - `load_state(path) -> ValidatorState`: fresh if the file is missing, `ValueError` if corrupt. It never silently resets EMAs.
  - `save_secret(path, x)` (0o600; `FileExistsError` if present) and `load_secret(path) -> bytes`;
  - `save_anchor(path, anchor)` (`FileExistsError` if present) and `load_anchor(path) -> Anchor`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/validator/test_state.py
import os
import sys

import pytest

from ledgerline.score.aggregate import ScoreState, update_round
from ledgerline.validator.randomness import make_anchor
from ledgerline.validator.state import (
    ValidatorState,
    atomic_write,
    load_anchor,
    load_secret,
    load_state,
    save_anchor,
    save_secret,
    save_state,
    state_from_dict,
    state_to_dict,
)


def sample() -> ValidatorState:
    s = update_round(ScoreState(), {"hkA": {"syn": [0.9, 0.8]}}, {"hkA": [1.0, 2.0]},
                     {"syn": [0.3, 0.4]})
    return ValidatorState(score=s, last_round=7, last_weights_block=1234,
                          last_weights={3: 65535, 4: 100}, last_log_hash="ab" * 32, missed=[5])


def test_roundtrip(tmp_path):
    p = tmp_path / "state.json"
    save_state(p, sample())
    got = load_state(p)
    assert state_to_dict(got) == state_to_dict(sample())
    assert got.last_weights == {3: 65535, 4: 100}


def test_missing_file_is_fresh(tmp_path):
    vs = load_state(tmp_path / "nope.json")
    assert vs.last_round == 0 and vs.last_weights_block == -1 and vs.score.miners == {}


def test_corrupt_state_refuses(tmp_path):
    p = tmp_path / "state.json"
    p.write_text("{not json")
    with pytest.raises(ValueError):
        load_state(p)
    d = state_to_dict(sample())
    for bad in ({**d, "last_round": -1}, {**d, "last_log_hash": "zz"},
                {**d, "last_weights": {"3": 70000}}, {**d, "version": 99}):
        with pytest.raises(ValueError):
            state_from_dict(bad)


def test_atomic_write_keeps_old_file_on_failure(tmp_path, monkeypatch):
    p = tmp_path / "f.bin"
    atomic_write(p, b"old")

    def boom(*a):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        atomic_write(p, b"new")
    assert p.read_bytes() == b"old"


def test_secret_and_anchor(tmp_path):
    x = bytes(range(32))
    save_secret(tmp_path / "secret.json", x)
    assert load_secret(tmp_path / "secret.json") == x
    with pytest.raises(FileExistsError):
        save_secret(tmp_path / "secret.json", x)
    a = make_anchor(x, r_start=1000)
    save_anchor(tmp_path / "anchor.json", a)
    assert load_anchor(tmp_path / "anchor.json") == a
    with pytest.raises(FileExistsError):
        save_anchor(tmp_path / "anchor.json", a)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_secret_is_owner_only(tmp_path):
    save_secret(tmp_path / "secret.json", bytes(32))
    assert (os.stat(tmp_path / "secret.json").st_mode & 0o777) == 0o600
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/validator/test_state.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

```python
# ledgerline/validator/state.py
"""Validator state on disk. Writes are atomic; corrupt state stops the validator (no silent reset)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..canon import canonical_json
from ..score.aggregate import ScoreState, from_dict, to_dict
from .randomness import Anchor

STATE_VERSION = 1


@dataclass
class ValidatorState:
    score: ScoreState = field(default_factory=ScoreState)
    last_round: int = 0
    last_weights_block: int = -1
    last_weights: dict[int, int] = field(default_factory=dict)
    last_log_hash: str = "00" * 32
    missed: list[int] = field(default_factory=list)


def _int(name: str, v: Any, lo: int) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or v < lo:
        raise ValueError(f"state.{name} must be an int >= {lo}, got {v!r}")
    return v


def state_to_dict(vs: ValidatorState) -> dict[str, Any]:
    return {"version": STATE_VERSION, "score": to_dict(vs.score), "last_round": vs.last_round,
            "last_weights_block": vs.last_weights_block,
            "last_weights": {str(u): w for u, w in sorted(vs.last_weights.items())},
            "last_log_hash": vs.last_log_hash, "missed": list(vs.missed)}


def state_from_dict(d: Any) -> ValidatorState:
    if not isinstance(d, dict) or d.get("version") != STATE_VERSION:
        raise ValueError("state: unsupported or missing version")
    try:
        lw = d["last_weights"]
        h = d["last_log_hash"]
        missed = d["missed"]
        if not isinstance(lw, dict) or not isinstance(missed, list) or not isinstance(h, str):
            raise ValueError("state: wrong container types")
        if len(h) != 64 or any(c not in "0123456789abcdef" for c in h):
            raise ValueError("state.last_log_hash must be 64 lowercase hex chars")
        weights = {}
        for k, v in lw.items():
            uid = int(k)
            _int("last_weights value", v, 1)
            if not 0 <= uid <= 65535 or v > 65535:
                raise ValueError(f"state.last_weights[{k}] out of range")
            weights[uid] = v
        return ValidatorState(score=from_dict(d["score"]),
                              last_round=_int("last_round", d["last_round"], 0),
                              last_weights_block=_int("last_weights_block",
                                                      d["last_weights_block"], -1),
                              last_weights=weights, last_log_hash=h,
                              missed=[_int("missed[]", m, 1) for m in missed])
    except KeyError as e:
        raise ValueError(f"state: missing key {e}") from e


def atomic_write(path: Path, data: bytes, mode: int = 0o644) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def save_state(path: Path, vs: ValidatorState) -> None:
    atomic_write(path, canonical_json(state_to_dict(vs)))


def load_state(path: Path) -> ValidatorState:
    path = Path(path)
    if not path.exists():
        return ValidatorState()
    try:
        d = json.loads(path.read_bytes())
    except (ValueError, UnicodeDecodeError) as e:
        raise ValueError(f"state file {path} is corrupt: {e}") from e
    return state_from_dict(d)


def _create_only(path: Path, data: bytes, mode: int) -> None:
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"{path} exists; refusing to overwrite")
    atomic_write(path, data, mode)


def save_secret(path: Path, x: bytes) -> None:
    if len(x) != 32:
        raise ValueError("secret must be 32 bytes")
    _create_only(path, canonical_json({"x": x.hex()}), 0o600)


def load_secret(path: Path) -> bytes:
    x = bytes.fromhex(json.loads(Path(path).read_bytes())["x"])
    if len(x) != 32:
        raise ValueError("secret must be 32 bytes")
    return x


def save_anchor(path: Path, anchor: Anchor) -> None:
    _create_only(path, canonical_json(anchor.to_dict()), 0o644)


def load_anchor(path: Path) -> Anchor:
    return Anchor.from_dict(json.loads(Path(path).read_bytes()))
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest tests/validator/test_state.py -v`
Expected: PASS. The POSIX permission test is SKIPPED on Windows and runs on CI.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/validator/state.py tests/validator/test_state.py
git commit -m "feat: validator state with atomic writes, create-only secret and anchor

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Signed, capped, concurrent miner queries

**Files:**
- Create: `ledgerline/validator/query.py`
- Test: `tests/validator/test_query.py`

**Interfaces:**
- Consumes:
  - `RequestSigner` (Task 5);
  - `SIG_HEADER` (Task 4);
  - `MAX_BODY` (`ledgerline.protocol.caps`).
- Produces:
  - `PATH = "/extract"`;
  - `@dataclass(frozen=True) class Target(uid: int, hotkey: str, coldkey: str, url: str)`;
  - `@dataclass(frozen=True) class Reply(body: bytes | None, sig: str | None, status: int | None, latency_s: float, error: str = "")`. `error` is one of `""`, `"timeout"`, `"connect"`, `"http_error"`, `"redirect"`, `"http_<code>"`, `"body_too_large"` or `"encoding"`.
  - `axon_url(axon: str | None, allow_local: bool) -> tuple[str | None, str]`, returning `(url, "")` or `(None, reason)` with reason `no_axon`, `bad_axon` or `address_refused`;
  - `async query_all(plan: dict[str, tuple[Target, list[tuple[str, bytes]]]], signer: RequestSigner, *, per_miner: int = 2, timeout: float = 20.0, transport: httpx.AsyncBaseTransport | None = None) -> dict[str, dict[str, Reply]]`. `plan` maps hotkey → (target, [(key, body)]), and the result maps hotkey → key → Reply.
  - `run_queries(...)`, the same as `query_all` wrapped in `asyncio.run`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/validator/test_query.py
import asyncio

import httpx
import pytest

from ledgerline.protocol.caps import MAX_BODY
from ledgerline.validator.query import Target, axon_url, run_queries


class FakeSigner:
    hotkey = "vali"

    def __init__(self):
        self.calls = []

    def headers(self, *, path, body, receiver):
        self.calls.append((path, receiver))
        return {"x-test-receiver": receiver}


T = Target(uid=1, hotkey="m1", coldkey="c1", url="http://m1.test:9000")


def plan(n=1, target=T):
    return {target.hotkey: (target, [(f"d{i}", b'{"q":%d}' % i) for i in range(n)])}


@pytest.mark.parametrize("axon,allow,expected", [
    ("77.216.230.5:8091", False, ("http://77.216.230.5:8091", "")),
    ("127.0.0.1:8091", False, (None, "address_refused")),
    ("127.0.0.1:8091", True, ("http://127.0.0.1:8091", "")),
    ("10.1.2.3:80", False, (None, "address_refused")),
    ("169.254.0.9:80", False, (None, "address_refused")),
    ("0.0.0.0:80", False, (None, "address_refused")),
    ("[::1]:80", False, (None, "address_refused")),
    ("[2001:4860::1]:80", False, ("http://[2001:4860::1]:80", "")),
    (None, False, (None, "no_axon")),
    ("garbage", False, (None, "bad_axon")),
    ("1.2.3.4:0", False, (None, "bad_axon")),
    ("example.com:80", False, (None, "bad_axon")),
])
def test_axon_url(axon, allow, expected):
    assert axon_url(axon, allow) == expected


def test_ok_reply_has_body_sig_latency():
    async def handler(req):
        assert req.headers["x-test-receiver"] == "m1"
        assert req.url.path == "/extract"
        return httpx.Response(200, content=b'{"ok":1}', headers={"X-Ledgerline-Sig": "0xab"})

    s = FakeSigner()
    out = run_queries(plan(), s, transport=httpx.MockTransport(handler))
    r = out["m1"]["d0"]
    assert (r.body, r.sig, r.status, r.error) == (b'{"ok":1}', "0xab", 200, "")
    assert r.latency_s >= 0 and s.calls == [("/extract", "m1")]


def test_redirect_is_not_followed():
    calls = []

    async def handler(req):
        calls.append(req.url)
        return httpx.Response(302, headers={"location": "http://169.254.169.254/"})

    r = run_queries(plan(), FakeSigner(), transport=httpx.MockTransport(handler))["m1"]["d0"]
    assert r.error == "redirect" and len(calls) == 1


def test_http_error_status():
    async def handler(req):
        return httpx.Response(503)

    assert run_queries(plan(), FakeSigner(), transport=httpx.MockTransport(handler))["m1"]["d0"].error == "http_503"


def test_oversize_stream_is_cut():
    produced = []

    async def big():
        for _ in range(10_000):  # 640 MB if fully read
            produced.append(1)
            yield b"x" * 65536

    async def handler(req):
        return httpx.Response(200, content=big())

    r = run_queries(plan(), FakeSigner(), transport=httpx.MockTransport(handler))["m1"]["d0"]
    assert r.error == "body_too_large" and r.body is None
    assert len(produced) <= MAX_BODY // 65536 + 3


def test_slow_drip_times_out():
    async def drip():
        for _ in range(100):
            await asyncio.sleep(0.05)
            yield b" "

    async def handler(req):
        return httpx.Response(200, content=drip())

    r = run_queries(plan(), FakeSigner(), timeout=0.5,
                    transport=httpx.MockTransport(handler))["m1"]["d0"]
    assert r.error == "timeout" and r.latency_s == pytest.approx(0.5)


def test_compressed_body_refused():
    async def handler(req):
        return httpx.Response(200, content=b"\x1f\x8b...", headers={"content-encoding": "gzip"})

    assert run_queries(plan(), FakeSigner(), transport=httpx.MockTransport(handler))["m1"]["d0"].error == "encoding"


def test_connect_error():
    async def handler(req):
        raise httpx.ConnectError("refused", request=req)

    assert run_queries(plan(), FakeSigner(), transport=httpx.MockTransport(handler))["m1"]["d0"].error == "connect"


def test_at_most_two_in_flight_per_miner_and_one_signature_per_request():
    inflight, peak = {"m1": 0, "m2": 0}, {"m1": 0, "m2": 0}

    async def handler(req):
        hk = req.headers["x-test-receiver"]
        inflight[hk] += 1
        peak[hk] = max(peak[hk], inflight[hk])
        await asyncio.sleep(0.02)
        inflight[hk] -= 1
        return httpx.Response(200, content=b"{}")

    t2 = Target(uid=2, hotkey="m2", coldkey="c2", url="http://m2.test:9000")
    s = FakeSigner()
    out = run_queries({**plan(8), **plan(8, t2)}, s, transport=httpx.MockTransport(handler))
    assert peak == {"m1": 2, "m2": 2}
    assert len(out["m1"]) == len(out["m2"]) == 8 and len(s.calls) == 16
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/validator/test_query.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

```python
# ledgerline/validator/query.py
"""Signed, capped, concurrent POST /extract to miners (spec §3.4)."""

from __future__ import annotations

import asyncio
import ipaddress
import time
from dataclasses import dataclass

import httpx

from ..protocol.auth import RequestSigner
from ..protocol.caps import MAX_BODY
from ..protocol.signing import SIG_HEADER

PATH = "/extract"


@dataclass(frozen=True)
class Target:
    uid: int
    hotkey: str
    coldkey: str
    url: str


@dataclass(frozen=True)
class Reply:
    body: bytes | None
    sig: str | None
    status: int | None
    latency_s: float
    error: str = ""


def axon_url(axon: str | None, allow_local: bool) -> tuple[str | None, str]:
    if not axon:
        return None, "no_axon"
    host, sep, port = axon.rpartition(":")
    if not sep:
        return None, "bad_axon"
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
        p = int(port)
    except ValueError:
        return None, "bad_axon"
    if not 1 <= p <= 65535:
        return None, "bad_axon"
    special = (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
               or ip.is_reserved or ip.is_unspecified)
    if special and not allow_local:
        return None, "address_refused"
    return (f"http://[{ip}]:{p}" if ip.version == 6 else f"http://{ip}:{p}"), ""


async def _fetch(client: httpx.AsyncClient, target: Target, body: bytes, signer: RequestSigner,
                 timeout: float) -> Reply:
    t0 = time.perf_counter()

    def elapsed() -> float:
        return time.perf_counter() - t0

    try:
        async with asyncio.timeout(timeout):
            # Sign as late as possible: btauth freshness is 10 s.
            headers = signer.headers(path=PATH, body=body, receiver=target.hotkey)
            headers["content-type"] = "application/json"
            async with client.stream("POST", target.url + PATH, content=body,
                                     headers=headers) as r:
                if 300 <= r.status_code < 400:
                    return Reply(None, None, r.status_code, elapsed(), "redirect")
                if r.status_code != 200:
                    return Reply(None, None, r.status_code, elapsed(), f"http_{r.status_code}")
                if r.headers.get("content-encoding", "identity") != "identity":
                    return Reply(None, None, 200, elapsed(), "encoding")
                chunks, size = [], 0
                async for chunk in r.aiter_raw():
                    size += len(chunk)
                    if size > MAX_BODY:
                        return Reply(None, None, 200, elapsed(), "body_too_large")
                    chunks.append(chunk)
                return Reply(b"".join(chunks), r.headers.get(SIG_HEADER), 200, elapsed())
    except TimeoutError:
        return Reply(None, None, None, timeout, "timeout")
    except httpx.ConnectError:
        return Reply(None, None, None, elapsed(), "connect")
    except httpx.HTTPError:
        return Reply(None, None, None, elapsed(), "http_error")


async def _query_miner(client: httpx.AsyncClient, target: Target, jobs: list[tuple[str, bytes]],
                       signer: RequestSigner, per_miner: int, timeout: float) -> dict[str, Reply]:
    sem = asyncio.Semaphore(per_miner)

    async def one(key: str, body: bytes) -> tuple[str, Reply]:
        async with sem:
            return key, await _fetch(client, target, body, signer, timeout)

    return dict(await asyncio.gather(*(one(k, b) for k, b in jobs)))


async def query_all(plan: dict[str, tuple[Target, list[tuple[str, bytes]]]],
                    signer: RequestSigner, *, per_miner: int = 2, timeout: float = 20.0,
                    transport: httpx.AsyncBaseTransport | None = None
                    ) -> dict[str, dict[str, Reply]]:
    async with httpx.AsyncClient(follow_redirects=False, trust_env=False, transport=transport,
                                 timeout=httpx.Timeout(timeout),
                                 headers={"accept-encoding": "identity"},
                                 limits=httpx.Limits(max_connections=None,
                                                     max_keepalive_connections=64)) as client:
        hks = list(plan)
        results = await asyncio.gather(*(_query_miner(client, plan[hk][0], plan[hk][1], signer,
                                                      per_miner, timeout) for hk in hks))
    return dict(zip(hks, results))


def run_queries(plan: dict[str, tuple[Target, list[tuple[str, bytes]]]], signer: RequestSigner,
                *, per_miner: int = 2, timeout: float = 20.0,
                transport: httpx.AsyncBaseTransport | None = None) -> dict[str, dict[str, Reply]]:
    return asyncio.run(query_all(plan, signer, per_miner=per_miner, timeout=timeout,
                                 transport=transport))
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest tests/validator/test_query.py -v`
Expected: PASS, in under 10 s total.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/validator/query.py tests/validator/test_query.py
git commit -m "feat: signed capped concurrent miner queries (no redirects, 256 KiB cut, 20 s end-to-end)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Judging a reply: gate, then score

**Files:**
- Create: `ledgerline/validator/judge.py`
- Test: `tests/validator/test_judge.py`

**Interfaces:**
- Consumes:
  - `Reply` (Task 9) and `verify_response` (Task 4);
  - `check_response`, `max_rows` and `MAX_BODY` (caps);
  - `envelope_problem` (Task 4);
  - `score_document -> DocScore(valid, reason, doc_acc, header, f1_rows, field_values)`;
  - `RenderedDoc` (`ledgerline.gen.round`).
- Produces:
  - `CPU_BUDGET_S = 2.0`;
  - `Verify = Callable[[str, str, bytes, str | None], bool]`;
  - `@dataclass(frozen=True) class Judgement(doc_id, hotkey, request_id, score: float, valid: bool, reason: str, latency_s: float, cpu_s: float = 0.0, header: float = 0.0, f1_rows: float = 0.0, field_values: dict[str, float] = {}, flags: tuple[str, ...] = ())`, with `.to_dict()`;
  - `judge(doc, hotkey, request_id, reply, *, verify: Verify = verify_response, timeout_s: float = 20.0) -> Judgement`;
  - `judge_result(doc, hotkey, request_id, result: Any, latency_s: float = 0.0) -> Judgement`, which scores a parsed `result` with no signature (the validator's own baseline);
  - the gate order: transport error → signature → caps → envelope → `score_document`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/validator/test_judge.py
import copy
import json
import time

import pytest

from ledgerline.gen.round import RenderedDoc, build_truth, doc_id, plan_round
from ledgerline.protocol.caps import MAX_BODY, max_rows
from ledgerline.validator.judge import judge, judge_result
from ledgerline.validator.query import Reply

RID = "ab" * 16


def doc(i=0, seed=bytes(32)) -> RenderedDoc:
    p = plan_round(seed)[i]
    t = build_truth(p).truth
    return RenderedDoc(doc_id(seed, i), p, t, b"img", "image/png", "x", "y")


def body(d, result, rid=RID):
    return json.dumps({"request_id": rid, "schema_id": d.plan.schema_id, "result": result,
                       "confidence": {}}).encode()


def ok_verify(hk, rid, b, sig):
    return sig == "good"


def reply(b, sig="good", latency=1.5, error=""):
    return Reply(b, sig, 200 if not error else None, latency, error)


def test_perfect_answer_scores_one():
    d = doc()
    j = judge(d, "m1", RID, reply(body(d, copy.deepcopy(d.truth))), verify=ok_verify)
    assert j.valid and j.score == pytest.approx(1.0) and j.reason == "" and j.latency_s == 1.5
    assert j.field_values and j.flags == ()


def test_timeout_records_full_latency():
    j = judge(doc(), "m1", RID, Reply(None, None, None, 20.0, "timeout"), verify=ok_verify)
    assert (j.score, j.valid, j.reason, j.latency_s) == (0.0, False, "timeout", 20.0)


def test_bad_signature_scores_zero_before_parsing():
    d = doc()
    j = judge(d, "m1", RID, reply(b"not json at all", sig="bad"), verify=ok_verify)
    assert j.reason == "bad_signature" and j.score == 0.0


def test_cap_violation():
    d = doc()
    deep = b'{"result":' + b"[" * 50 + b"]" * 50 + b"}"
    assert judge(d, "m1", RID, reply(deep), verify=ok_verify).reason == "cap:too_deep"


def test_wrong_request_id():
    d = doc()
    j = judge(d, "m1", RID, reply(body(d, d.truth, rid="cd" * 16)), verify=ok_verify)
    assert j.reason == "wrong_request_id" and j.score == 0.0


def test_schema_invalid_is_zero():
    d = doc()
    bad = copy.deepcopy(d.truth)
    bad["total"] = str(bad["total"])
    j = judge(d, "m1", RID, reply(body(d, bad)), verify=ok_verify)
    assert not j.valid and j.score == 0.0 and j.reason.startswith("schema")


def test_judge_result_for_baseline():
    d = doc()
    assert judge_result(d, "baseline", RID, copy.deepcopy(d.truth)).score == pytest.approx(1.0)
    j = judge_result(d, "baseline", RID, None)
    assert j.score == 0.0 and j.reason == "no_result"


def test_worst_case_within_caps_scores_under_two_seconds():
    """Spec §3.4 budget: the caps bound the work. Max rows of 1000-char strings."""
    d = doc()
    n_gt = len(d.truth.get("line_items") or [])
    row = {"description": "đ" * 1000, "quantity": 1, "unit_price": 1, "amount": 1}
    result = copy.deepcopy(d.truth)
    for k, v in list(result.items()):
        if isinstance(v, str):
            result[k] = "Ð" * 1000
    rows = []
    for _ in range(max_rows(n_gt)):
        r = dict(row)
        for f in (d.truth.get("line_items") or [{}])[0]:
            r.setdefault(f, None)
        rows.append(r)
    result["line_items"] = rows
    b = body(d, result)
    assert len(b) <= MAX_BODY
    t0 = time.perf_counter()
    j = judge(d, "m1", RID, reply(b), verify=ok_verify)
    assert time.perf_counter() - t0 < 2.0 and j.cpu_s < 2.0
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/validator/test_judge.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

```python
# ledgerline/validator/judge.py
"""Per-document gate + score (spec §5.1): error -> signature -> caps -> envelope -> score."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from ..gen.round import RenderedDoc
from ..protocol.caps import check_response
from ..protocol.models import envelope_problem
from ..protocol.signing import verify_response
from ..score.document import score_document
from .query import Reply

CPU_BUDGET_S = 2.0
Verify = Callable[[str, str, bytes, str | None], bool]


@dataclass(frozen=True)
class Judgement:
    doc_id: str
    hotkey: str
    request_id: str
    score: float
    valid: bool
    reason: str
    latency_s: float
    cpu_s: float = 0.0
    header: float = 0.0
    f1_rows: float = 0.0
    field_values: dict[str, float] = field(default_factory=dict)
    flags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["flags"] = list(self.flags)
        return d


def _zero(doc: RenderedDoc, hk: str, rid: str, reason: str, latency: float) -> Judgement:
    return Judgement(doc.doc_id, hk, rid, 0.0, False, reason, latency)


def judge_result(doc: RenderedDoc, hotkey: str, request_id: str, result: Any,
                 latency_s: float = 0.0) -> Judgement:
    if not isinstance(result, dict):
        return _zero(doc, hotkey, request_id, "no_result", latency_s)
    t0 = time.process_time()
    ds = score_document(doc.plan.schema_id, doc.truth, result)
    cpu = time.process_time() - t0
    # Logged, never zeroed: the score must be reproducible on any machine (Global Constraints).
    flags = ("cpu_budget",) if cpu > CPU_BUDGET_S else ()
    return Judgement(doc.doc_id, hotkey, request_id, ds.doc_acc, ds.valid,
                     "" if ds.valid else ds.reason, latency_s, cpu, ds.header, ds.f1_rows,
                     dict(ds.field_values), flags)


def judge(doc: RenderedDoc, hotkey: str, request_id: str, reply: Reply, *,
          verify: Verify = verify_response, timeout_s: float = 20.0) -> Judgement:
    latency = timeout_s if reply.error == "timeout" else min(reply.latency_s, timeout_s)
    if reply.error:
        return _zero(doc, hotkey, request_id, reply.error, latency)
    body = reply.body or b""
    if not verify(hotkey, request_id, body, reply.sig):
        return _zero(doc, hotkey, request_id, "bad_signature", latency)
    cap = check_response(body, len(doc.truth.get("line_items") or []))
    if not cap.ok:
        return _zero(doc, hotkey, request_id, "cap:" + cap.reason, latency)
    problem = envelope_problem(cap.obj, request_id, doc.plan.schema_id)
    if problem:
        return _zero(doc, hotkey, request_id, problem, latency)
    return judge_result(doc, hotkey, request_id, cap.obj["result"], latency)
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest tests/validator/test_judge.py -v`
Expected: PASS.
If the worst-case test exceeds 2 s, do NOT raise the limit. Report it: the caps would then not bound scoring, and the spec's budget is violated.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/validator/judge.py tests/validator/test_judge.py
git commit -m "feat: judge replies (signature, caps, envelope gates) with a pinned CPU bound

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Round logs, delayed publication, leaderboard v0

**Files:**
- Create: `ledgerline/validator/logs.py`
- Test: `tests/validator/test_logs.py`

**Interfaces:**
- Consumes: `atomic_write` (Task 8) and `canonical_json` / `sha256_hex`.
- Produces:
  - constants `LOG_VERSION = "ll-round/1"`, `PUBLISH_TEMPOS = 2`;
  - `log_bytes(log: dict) -> bytes` (canonical), `log_hash(log) -> str` (sha256 hex of `log_bytes`) and `log_name(i) -> str` (`"round-000042.json.gz"`);
  - `write_log(rounds_dir: Path, log: dict) -> str`. It requires keys `round` and `end_block`, writes gzip with `mtime=0`, updates `rounds_dir/index.json` (`{"<i>": {"end_block": b, "sha256": h}}`) and returns the hash.
  - `read_log(path: Path) -> dict`;
  - `publish_due(rounds_dir: Path, public_dir: Path, current_block: int, tempo: int) -> list[int]`, which copies to `public_dir/rounds/` every round with `end_block + 2·tempo ≤ current_block` that is not yet published, and updates `public_dir/rounds/index.json`;
  - `latest_published(public_dir) -> dict | None`;
  - `leaderboard_rows(log: dict) -> list[dict]` and `write_leaderboard(public_dir: Path) -> None` (`leaderboard.json` + `index.html`, every miner-derived string HTML-escaped, built only from `latest_published`).
- The round log dict shape is produced by Task 16. Keys used here: `round`, `end_block`, `miners[] = {uid, hotkey, coldkey, results[] = {score, reason, latency_s}}`, `skills = {hotkey: float}`, `weights = {"u16": {"<uid>": int}, "status": str}` and `post_state = to_dict(ScoreState)`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/validator/test_logs.py
import gzip
import hashlib
import json

from ledgerline.canon import canonical_json
from ledgerline.validator.logs import (
    latest_published,
    leaderboard_rows,
    log_hash,
    log_name,
    publish_due,
    read_log,
    write_leaderboard,
    write_log,
)


def mk(i, end_block, hk="5Abc", reason=""):
    return {
        "version": "ll-round/1", "round": i, "end_block": end_block,
        "miners": [{"uid": 3, "hotkey": hk, "coldkey": "5Col", "results": [
            {"score": 0.9, "reason": reason, "latency_s": 2.0},
            {"score": 0.0, "reason": "timeout", "latency_s": 20.0}]}],
        "skills": {hk: 0.42},
        "weights": {"u16": {"3": 65535}, "status": "set"},
        "post_state": {"formula": "v1-syn", "baseline": {"n": {"syn": 1}, "ema": {"syn": 0.3},
                                                         "latencies": []},
                       "miners": {hk: {"n": {"syn": 2}, "ema": {"syn": 0.8},
                                       "latencies": [[2.0, 20.0]]}}},
    }


def test_write_read_hash_and_determinism(tmp_path):
    log = mk(4, 100)
    h = write_log(tmp_path, log)
    assert h == log_hash(log) == hashlib.sha256(canonical_json(log)).hexdigest()
    p = tmp_path / log_name(4)
    first = p.read_bytes()
    assert read_log(p) == log
    write_log(tmp_path, log)
    assert p.read_bytes() == first  # gzip mtime=0: byte-identical rewrite
    assert gzip.decompress(first) == canonical_json(log)
    idx = json.loads((tmp_path / "index.json").read_text())
    assert idx == {"4": {"end_block": 100, "sha256": h}}


def test_publish_respects_two_tempos(tmp_path):
    priv, pub = tmp_path / "rounds", tmp_path / "public"
    write_log(priv, mk(1, 100))
    write_log(priv, mk(2, 150))
    assert publish_due(priv, pub, current_block=819, tempo=360) == []
    assert publish_due(priv, pub, current_block=820, tempo=360) == [1]
    assert publish_due(priv, pub, current_block=820, tempo=360) == []  # idempotent
    assert publish_due(priv, pub, current_block=10_000, tempo=360) == [2]
    assert (pub / "rounds" / log_name(2)).read_bytes() == (priv / log_name(2)).read_bytes()
    assert latest_published(pub)["round"] == 2


def test_leaderboard_from_published_only_and_escaped(tmp_path):
    priv, pub = tmp_path / "rounds", tmp_path / "public"
    write_leaderboard(pub)  # nothing published yet: a placeholder page, no crash
    assert "No published rounds yet" in (pub / "index.html").read_text(encoding="utf-8")
    write_log(priv, mk(1, 100, hk="<script>alert(1)</script>", reason="schema: '<b>x</b>'"))
    publish_due(priv, pub, current_block=10_000, tempo=360)
    write_leaderboard(pub)
    html = (pub / "index.html").read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    assert "<b>x</b>" not in html
    rows = json.loads((pub / "leaderboard.json").read_text(encoding="utf-8"))
    assert rows["round"] == 1 and rows["rows"][0]["weight_u16"] == 65535


def test_leaderboard_rows():
    rows = leaderboard_rows(mk(9, 1))
    r = rows[0]
    assert (r["uid"], r["skill"], r["ema_syn"], r["rounds"]) == (3, 0.42, 0.8, 2)
    assert r["median_latency_s"] == 11.0 and r["valid_docs"] == 1 and r["docs"] == 2
    assert r["reasons"] == {"timeout": 1}
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/validator/test_logs.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

```python
# ledgerline/validator/logs.py
"""Round logs (spec §7): canonical, hashed, gzip(mtime=0); published >= 2 tempos later."""

from __future__ import annotations

import gzip
import html
import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

from ..canon import canonical_json, sha256_hex
from .state import atomic_write

LOG_VERSION = "ll-round/1"
PUBLISH_TEMPOS = 2


def log_bytes(log: dict[str, Any]) -> bytes:
    return canonical_json(log)


def log_hash(log: dict[str, Any]) -> str:
    return sha256_hex(log_bytes(log))


def log_name(i: int) -> str:
    return f"round-{i:06d}.json.gz"


def _load_index(d: Path) -> dict[str, dict[str, Any]]:
    p = Path(d) / "index.json"
    return json.loads(p.read_bytes()) if p.exists() else {}


def write_log(rounds_dir: Path, log: dict[str, Any]) -> str:
    rounds_dir = Path(rounds_dir)
    i, end_block = int(log["round"]), int(log["end_block"])
    data = log_bytes(log)
    h = sha256_hex(data)
    atomic_write(rounds_dir / log_name(i), gzip.compress(data, mtime=0))
    index = _load_index(rounds_dir)
    index[str(i)] = {"end_block": end_block, "sha256": h}
    atomic_write(rounds_dir / "index.json", canonical_json(index))
    return h


def read_log(path: Path) -> dict[str, Any]:
    return json.loads(gzip.decompress(Path(path).read_bytes()))


def publish_due(rounds_dir: Path, public_dir: Path, current_block: int, tempo: int) -> list[int]:
    rounds_dir, out = Path(rounds_dir), Path(public_dir) / "rounds"
    index, published = _load_index(rounds_dir), _load_index(out)
    due = sorted(int(i) for i, m in index.items()
                 if i not in published and m["end_block"] + PUBLISH_TEMPOS * tempo <= current_block)
    for i in due:
        atomic_write(out / log_name(i), (rounds_dir / log_name(i)).read_bytes())
        published[str(i)] = index[str(i)]
    if due:
        atomic_write(out / "index.json", canonical_json(published))
    return due


def latest_published(public_dir: Path) -> dict[str, Any] | None:
    out = Path(public_dir) / "rounds"
    published = _load_index(out)
    if not published:
        return None
    return read_log(out / log_name(max(int(i) for i in published)))


def leaderboard_rows(log: dict[str, Any]) -> list[dict[str, Any]]:
    state = log.get("post_state", {}).get("miners", {})
    u16 = (log.get("weights") or {}).get("u16") or {}
    rows = []
    for m in log.get("miners", []):
        hk = m["hotkey"]
        track = state.get(hk, {})
        lats = [x for rnd in track.get("latencies", []) for x in rnd]
        results = m.get("results", [])
        rows.append({
            "uid": m["uid"], "hotkey": hk, "coldkey": m.get("coldkey", ""),
            "skill": float(log.get("skills", {}).get(hk, 0.0)),
            "ema_syn": float(track.get("ema", {}).get("syn", 0.0)),
            "rounds": int(track.get("n", {}).get("syn", 0)),
            "median_latency_s": statistics.median(lats) if lats else None,
            "weight_u16": int(u16.get(str(m["uid"]), 0)),
            "docs": len(results),
            "valid_docs": sum(1 for r in results if not r.get("reason")),
            "reasons": dict(Counter(r["reason"].split(":")[0] for r in results if r.get("reason"))),
        })
    rows.sort(key=lambda r: (-r["skill"], r["uid"]))
    return rows


def write_leaderboard(public_dir: Path) -> None:
    public_dir = Path(public_dir)
    log = latest_published(public_dir)
    e = html.escape
    if log is None:
        page = ("<!doctype html><meta charset=utf-8><title>Ledgerline leaderboard</title>"
                "<h1>Ledgerline</h1><p>No published rounds yet. Logs are published "
                f"{PUBLISH_TEMPOS} tempos after each round.</p>")
        atomic_write(public_dir / "index.html", page.encode())
        return
    rows = leaderboard_rows(log)
    atomic_write(public_dir / "leaderboard.json",
                 canonical_json({"round": log["round"], "rows": rows}))
    trs = "".join(
        f"<tr><td>{r['uid']}</td><td><code>{e(r['hotkey'])}</code></td>"
        f"<td>{r['skill']:.4f}</td><td>{r['ema_syn']:.4f}</td><td>{r['rounds']}</td>"
        f"<td>{'' if r['median_latency_s'] is None else format(r['median_latency_s'], '.1f')}</td>"
        f"<td>{r['weight_u16']}</td><td>{r['valid_docs']}/{r['docs']}</td>"
        f"<td>{e(', '.join(f'{k}×{v}' for k, v in sorted(r['reasons'].items())))}</td></tr>"
        for r in rows)
    published = sorted(int(i) for i in _load_index(public_dir / "rounds"))
    links = " ".join(f'<a href="rounds/{log_name(i)}">{i}</a>' for i in published[-50:])
    page = (
        "<!doctype html><meta charset=utf-8><title>Ledgerline leaderboard</title>"
        "<style>body{font:14px system-ui;margin:2rem}td,th{padding:.3rem .6rem;"
        "border-bottom:1px solid #ddd;text-align:left}code{font-size:12px}</style>"
        f"<h1>Ledgerline: leaderboard v0</h1><p>As of published round {log['round']} "
        f"(published {PUBLISH_TEMPOS} tempos after it ran, so scores cannot undo "
        "commit-reveal). Skill is relative to the validator's OCR baseline.</p>"
        "<table><tr><th>UID</th><th>Hotkey</th><th>Skill</th><th>EMA syn</th><th>Rounds</th>"
        "<th>Median latency (s)</th><th>Weight (u16)</th><th>Valid docs</th><th>Reasons</th>"
        f"</tr>{trs}</table><h2>Round logs</h2><p>{links}</p>")
    atomic_write(public_dir / "index.html", page.encode())
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest tests/validator/test_logs.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/validator/logs.py tests/validator/test_logs.py
git commit -m "feat: canonical round logs, delayed publication and leaderboard v0

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: Miner server, auth policy and the backend contract

**Files:**
- Create: `ledgerline/miner/__init__.py` (empty)
- Create: `ledgerline/miner/backends/__init__.py`
- Create: `ledgerline/miner/auth.py`
- Create: `ledgerline/miner/server.py`
- Test: `tests/miner/test_server.py`, `tests/miner/test_auth_policy.py`

**Interfaces:**
- Consumes:
  - `RequestVerifier`, `AuthFailed`, `BtRequestVerifier`, `BtRequestSigner` (Task 5);
  - `Signer`, `sign_response`, `SIG_HEADER` (Task 4);
  - `ExtractRequest`, `ExtractResponse`, `to_body` (Task 4);
  - `Neuron` (Task 7).
- Produces, in `backends/__init__.py`:
  - `@dataclass(frozen=True) class Job(request_id: str, schema_id: str, image: bytes, mime: str, deadline_s: float)`;
  - `MinerOutput = dict[str, Any] | bytes`, either a `result` dict that the server wraps in the envelope, or raw body bytes passed through (adversarial);
  - `class Backend(Protocol)` with `name: str` and `async def extract(self, job: Job) -> MinerOutput`.
- Produces, in `auth.py`: `class Authorizer(allowlist: Iterable[str], min_stake: float | None = None)` with `.update(neurons: Iterable[Neuron])`, `.trusted() -> frozenset[str]` and `.allowed(hotkey) -> bool`.
  - Fail-closed policy, spec §3.3. The sender must be on the allowlist, **or** (when `min_stake` is set) hold `validator_permit` with `stake ≥ min_stake`.
  - `trusted()` is the set handed to the btauth verifier: the allowlist, plus every registered hotkey when `min_stake` is set. An unknown signer gets 401, and a known but unpermitted one gets 403.
- Produces, in `server.py`:
  - `MAX_REQUEST_BYTES = 16_000_000`;
  - `create_app(*, backend: Backend, verifier: RequestVerifier, authorizer: Authorizer, signer: Signer, max_concurrency: int = 4) -> FastAPI`.
- Status codes:
  - 401 when the signature is invalid, stale, replayed or for another receiver;
  - 403 when the sender is not permitted;
  - 413 when the request is too large;
  - 422 for a bad request;
  - 504 when the backend misses its deadline;
  - 500 on a backend error;
  - 200 with `X-Ledgerline-Sig` on success.
- `GET /health` returns `{"ok": true}` and nothing else (no backend name).

- [ ] **Step 1: Write the failing tests**

```python
# tests/miner/test_auth_policy.py
from ledgerline.miner.auth import Authorizer
from ledgerline.validator.chain import Neuron


def n(hk, permit, stake):
    return Neuron(1, hk, "ck", None, permit, stake)


def test_allowlist_only():
    a = Authorizer(["vali"])
    a.update([n("other", True, 1e9)])
    assert a.allowed("vali") and not a.allowed("other")
    assert a.trusted() == frozenset({"vali"})


def test_permit_and_stake_mode():
    a = Authorizer(["owner"], min_stake=100.0)
    a.update([n("big", True, 500.0), n("small", True, 5.0), n("noperm", False, 9e9)])
    assert a.allowed("owner") and a.allowed("big")
    assert not a.allowed("small") and not a.allowed("noperm")
    assert a.trusted() == frozenset({"owner", "big", "small", "noperm"})
    a.update([n("small", True, 5.0)])  # deregistered "big" loses access
    assert not a.allowed("big")
```

```python
# tests/miner/test_server.py
import asyncio
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from ledgerline.miner.auth import Authorizer
from ledgerline.miner.server import MAX_REQUEST_BYTES, create_app
from ledgerline.protocol.auth import AuthFailed
from ledgerline.protocol.models import build_request, to_body
from ledgerline.protocol.signing import SIG_HEADER, response_message

RID = "ab" * 16


class FakeVerifier:
    def verify(self, headers, body, *, path):
        hk = headers.get("x-test-sender")
        if not hk or path != "/extract":
            raise AuthFailed("BadSignature")
        return hk


class FakeSigner:
    def sign(self, message: bytes) -> bytes:
        return hashlib.sha512(message).digest()


class Stub:
    name = "stub"

    def __init__(self, out=None, sleep=0.0, boom=False):
        self.calls, self.out, self.sleep, self.boom = [], out, sleep, boom

    async def extract(self, job):
        self.calls.append(job)
        if self.sleep:
            await asyncio.sleep(self.sleep)
        if self.boom:
            raise RuntimeError("secret internal detail")
        return self.out if self.out is not None else {"total": 5}


def client(backend, allow=("vali",)):
    app = create_app(backend=backend, verifier=FakeVerifier(), authorizer=Authorizer(allow),
                     signer=FakeSigner())
    return TestClient(app)


def req_body(deadline_ms=20_000):
    return to_body(build_request("receipt.v1", b"\x89PNG", "image/png", RID, deadline_ms))


def test_unauthenticated_request_never_reaches_backend():
    b = Stub()
    r = client(b).post("/extract", content=req_body())
    assert r.status_code == 401 and b.calls == []


def test_unpermitted_sender_is_403():
    b = Stub()
    r = client(b).post("/extract", content=req_body(), headers={"x-test-sender": "stranger"})
    assert r.status_code == 403 and b.calls == []


def test_bad_request_is_422():
    r = client(Stub()).post("/extract", content=b'{"nope":1}', headers={"x-test-sender": "vali"})
    assert r.status_code == 422


def test_too_large_is_413():
    r = client(Stub()).post("/extract", content=b"x" * (MAX_REQUEST_BYTES + 1),
                            headers={"x-test-sender": "vali"})
    assert r.status_code == 413


def test_ok_envelope_and_signature():
    b = Stub(out={"total": 5, "currency": "VND"})
    r = client(b).post("/extract", content=req_body(), headers={"x-test-sender": "vali"})
    assert r.status_code == 200
    assert json.loads(r.content) == {"request_id": RID, "schema_id": "receipt.v1",
                                     "result": {"total": 5, "currency": "VND"}, "confidence": {}}
    expected = "0x" + hashlib.sha512(response_message(RID, r.content)).hexdigest()
    assert r.headers[SIG_HEADER] == expected
    job = b.calls[0]
    assert (job.request_id, job.schema_id, job.image, job.mime) == (RID, "receipt.v1", b"\x89PNG", "image/png")


def test_raw_bytes_pass_through_signed():
    r = client(Stub(out=b"[[[[")).post("/extract", content=req_body(), headers={"x-test-sender": "vali"})
    assert r.status_code == 200 and r.content == b"[[[[" and r.headers[SIG_HEADER].startswith("0x")


def test_deadline_is_504():
    r = client(Stub(sleep=3.0)).post("/extract", content=req_body(deadline_ms=1_000),
                                     headers={"x-test-sender": "vali"})
    assert r.status_code == 504


def test_backend_error_is_500_without_detail():
    r = client(Stub(boom=True)).post("/extract", content=req_body(), headers={"x-test-sender": "vali"})
    assert r.status_code == 500 and b"secret internal detail" not in r.content


def test_health_reveals_nothing():
    r = client(Stub()).get("/health")
    assert r.status_code == 200 and r.json() == {"ok": True}


@pytest.mark.chain
def test_real_btauth_end_to_end():
    bt = pytest.importorskip("bittensor")
    from ledgerline.protocol.auth import BtRequestSigner, BtRequestVerifier

    vali = bt.sp_core.Keypair.create_from_uri("//Alice")
    miner = bt.sp_core.Keypair.create_from_uri("//Bob")
    app = create_app(backend=Stub(), verifier=BtRequestVerifier(miner.ss58_address, [vali.ss58_address]),
                     authorizer=Authorizer([vali.ss58_address]), signer=miner)
    body = req_body()
    h = BtRequestSigner(vali).headers(path="/extract", body=body, receiver=miner.ss58_address)
    c = TestClient(app)
    assert c.post("/extract", content=body, headers=h).status_code == 200
    assert c.post("/extract", content=body, headers=h).status_code == 401  # replay
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/miner -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.miner'`.

- [ ] **Step 3: Implement the backend contract and the authorizer**

```python
# ledgerline/miner/backends/__init__.py
"""Miner backend contract. A backend returns a `result` dict, or raw body bytes (adversarial)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

MinerOutput = dict[str, Any] | bytes


@dataclass(frozen=True)
class Job:
    request_id: str
    schema_id: str
    image: bytes
    mime: str
    deadline_s: float


class Backend(Protocol):
    name: str

    async def extract(self, job: Job) -> MinerOutput: ...
```

```python
# ledgerline/miner/auth.py
"""Who may query this miner (spec §3.3, fail-closed)."""

from __future__ import annotations

from collections.abc import Iterable

from ..validator.chain import Neuron


class Authorizer:
    def __init__(self, allowlist: Iterable[str], min_stake: float | None = None) -> None:
        self.allowlist = frozenset(allowlist)
        self.min_stake = min_stake
        self._registered: frozenset[str] = frozenset()
        self._permitted: frozenset[str] = frozenset()

    def update(self, neurons: Iterable[Neuron]) -> None:
        ns = list(neurons)
        self._registered = frozenset(n.hotkey for n in ns)
        if self.min_stake is not None:
            self._permitted = frozenset(n.hotkey for n in ns
                                        if n.validator_permit and n.stake >= self.min_stake)

    def trusted(self) -> frozenset[str]:
        extra = self._registered if self.min_stake is not None else frozenset()
        return self.allowlist | extra

    def allowed(self, hotkey: str) -> bool:
        return hotkey in self.allowlist or hotkey in self._permitted
```

- [ ] **Step 4: Implement the server**

```python
# ledgerline/miner/server.py
"""Miner HTTP app: POST /extract (btauth/1 verified, fail-closed), GET /health."""

from __future__ import annotations

import asyncio
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError

from ..protocol.auth import AuthFailed, RequestVerifier
from ..protocol.models import ExtractRequest, ExtractResponse, to_body
from ..protocol.signing import SIG_HEADER, Signer, sign_response
from .auth import Authorizer
from .backends import Backend, Job

MAX_REQUEST_BYTES = 16_000_000
PATH = "/extract"
log = logging.getLogger("ledgerline.miner")


def _err(status: int, code: str) -> JSONResponse:
    return JSONResponse({"error": code}, status_code=status)


def create_app(*, backend: Backend, verifier: RequestVerifier, authorizer: Authorizer,
               signer: Signer, max_concurrency: int = 4) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    gate = asyncio.Semaphore(max_concurrency)

    @app.get("/health")
    async def health() -> dict[str, bool]:
        return {"ok": True}

    @app.post(PATH)
    async def extract(request: Request) -> Response:
        declared = request.headers.get("content-length", "0")
        if not declared.isdigit() or int(declared) > MAX_REQUEST_BYTES:
            return _err(413, "too_large")
        raw = bytearray()
        async for chunk in request.stream():
            raw += chunk
            if len(raw) > MAX_REQUEST_BYTES:
                return _err(413, "too_large")
        body = bytes(raw)
        try:
            sender = verifier.verify(request.headers, body, path=PATH)
        except AuthFailed as e:
            log.info("401 %s", e)
            return _err(401, "unauthorized")
        if not authorizer.allowed(sender):
            log.info("403 %s", sender)
            return _err(403, "forbidden")
        try:
            req = ExtractRequest.model_validate_json(body)
        except ValidationError:
            return _err(422, "bad_request")
        job = Job(req.request_id, req.schema_id, req.image.decode(), req.image.mime,
                  req.deadline_ms / 1000)
        try:
            async with gate:
                out = await asyncio.wait_for(backend.extract(job),
                                             timeout=max(0.5, job.deadline_s - 0.5))
            if isinstance(out, (bytes, bytearray)):
                resp = bytes(out)
            else:
                resp = to_body(ExtractResponse(request_id=req.request_id,
                                               schema_id=req.schema_id, result=out))
        except TimeoutError:
            return _err(504, "deadline")
        except Exception:
            log.exception("backend %s failed", getattr(backend, "name", "?"))
            return _err(500, "backend_error")
        return Response(resp, media_type="application/json",
                        headers={SIG_HEADER: sign_response(signer, req.request_id, resp)})

    return app
```

- [ ] **Step 5: Run the tests and make sure they pass**

Run: `uv run pytest tests/miner -v && uv run pytest tests/test_boundaries.py`
Expected: PASS. `test_real_btauth_end_to_end` is SKIPPED on Windows and passes on CI.

- [ ] **Step 6: Commit**

```bash
git add ledgerline/miner tests/miner
git commit -m "feat: miner server with fail-closed btauth policy and signed responses

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: Adversarial backends: random, prior, oversize, copy and perturb

Spec §9. These miners exist to show the mechanism working: the floor pays ~0, and caps protect the round. Copies are proxies of an honest miner. Clustering them is Plan 3; Plan 2 shows they get the same score as the original.

**Files:**
- Create: `ledgerline/miner/backends/adversarial.py`
- Test: `tests/miner/test_adversarial.py`

**Interfaces:**
- Consumes:
  - `Job`, `MinerOutput` (Task 12);
  - `Stream` (`ledgerline.gen.prng`);
  - `get_schema`, `validate`, `SCHEMA_IDS`;
  - `build_request`, `to_body` (Task 4);
  - `RequestSigner` (Task 5).
- Produces:
  - `set_path(obj: dict, path: str, value) -> None`;
  - `random_result(schema_id: str, request_id: str) -> dict` (schema-valid, deterministic per request);
  - `PRIOR: dict[str, dict]`;
  - `perturb_result(schema_id: str, result: Any) -> Any`. It is schema-aware and keeps the scorer's meaning while changing the bytes:
    - `id` fields are lower-cased (`canon_id` upper-cases);
    - casefold `text` fields (party names) become upper-case NFD;
    - other `text` fields become NFD with doubled spaces (`canon_text` applies NFC and collapses whitespace);
    - numbers, dates, enums and bools are untouched. Enums are compared case-sensitively and validated against a closed set.
  - `class RandomBackend`, `class PriorBackend` and `class OversizeBackend(big_bytes: int = 50 * 1024 * 1024)`;
  - `class ProxyBackend(name: str, upstream_url: str, upstream_hotkey: str, signer: RequestSigner, *, perturb: bool = False, transport=None)`.
  - `OversizeBackend` cycles by `int(request_id[:2], 16) % 3`: 0 sends a 50 MB body, 1 sends 100k-deep nesting, 2 sends 10k rows.

- [ ] **Step 1: Write the failing tests**

```python
# tests/miner/test_adversarial.py
import asyncio
import copy
import json

import httpx

from ledgerline.gen.round import build_truth, plan_round
from ledgerline.miner.backends import Job
from ledgerline.miner.backends.adversarial import (
    PRIOR,
    OversizeBackend,
    PriorBackend,
    ProxyBackend,
    RandomBackend,
    perturb_result,
    random_result,
    set_path,
)
from ledgerline.protocol.caps import MAX_BODY, check_response
from ledgerline.schemas import SCHEMA_IDS, validate
from ledgerline.score.document import score_document


def job(rid="ab" * 16, schema="receipt.v1"):
    return Job(rid, schema, b"img", "image/png", 20.0)


def test_set_path():
    d = {}
    set_path(d, "seller.name", "X")
    set_path(d, "total", 1)
    assert d == {"seller": {"name": "X"}, "total": 1}


def test_random_is_schema_valid_and_deterministic():
    for sid in SCHEMA_IDS:
        r = random_result(sid, "ab" * 16)
        assert validate(sid, r) == []
        assert r == random_result(sid, "ab" * 16) != random_result(sid, "cd" * 16)


def test_prior_is_schema_valid_constant():
    for sid in SCHEMA_IDS:
        assert validate(sid, PRIOR[sid]) == []
    out = asyncio.run(PriorBackend().extract(job()))
    assert out == PRIOR["receipt.v1"] and out is not PRIOR["receipt.v1"]


def test_random_backend_returns_dict():
    assert isinstance(asyncio.run(RandomBackend().extract(job())), dict)


def test_oversize_modes_are_all_rejected_by_caps():
    reasons = set()
    for rid in ("00" * 16, "01" * 16, "02" * 16):
        body = asyncio.run(OversizeBackend(big_bytes=MAX_BODY * 2).extract(job(rid)))
        assert isinstance(body, bytes)
        r = check_response(body, 5)
        assert not r.ok
        reasons.add(r.reason)
    assert reasons == {"body_too_large", "too_deep", "too_many_rows"}


def test_perturb_changes_bytes_not_score():
    for i, sid_doc in enumerate(plan_round(bytes(32))[:6]):
        truth = build_truth(sid_doc).truth
        p = perturb_result(sid_doc.schema_id, copy.deepcopy(truth))
        assert validate(sid_doc.schema_id, p) == []
        assert json.dumps(p, sort_keys=True) != json.dumps(truth, sort_keys=True)
        assert score_document(sid_doc.schema_id, truth, p).doc_acc == \
            score_document(sid_doc.schema_id, truth, truth).doc_acc


def test_proxy_forwards_signed_and_returns_upstream_result():
    seen = {}

    async def upstream(req):
        seen["receiver"] = req.headers["x-test-receiver"]
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"request_id": "ab" * 16, "schema_id": "receipt.v1",
                                         "result": {"total": 7, "seller": {"name": "Hòa"}},
                                         "confidence": {}})

    class S:
        hotkey = "copy1"

        def headers(self, *, path, body, receiver):
            return {"x-test-receiver": receiver}

    copy_b = ProxyBackend("copy", "http://up.test:1", "vlm-hk", S(),
                          transport=httpx.MockTransport(upstream))
    out = asyncio.run(copy_b.extract(job()))
    assert out == {"total": 7, "seller": {"name": "Hòa"}}
    assert seen["receiver"] == "vlm-hk" and seen["body"]["request_id"] == "ab" * 16
    pert = ProxyBackend("perturb", "http://up.test:1", "vlm-hk", S(), perturb=True,
                        transport=httpx.MockTransport(upstream))
    p = asyncio.run(pert.extract(job()))
    assert p["total"] == 7 and p["seller"]["name"] != "Hòa"
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/miner/test_adversarial.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

```python
# ledgerline/miner/backends/adversarial.py
"""Demo adversaries (spec §9): random, prior, oversize, copy and perturb proxies."""

from __future__ import annotations

import copy
import hashlib
import unicodedata
from typing import Any

import httpx

from ...gen.prng import Stream
from ...protocol.auth import RequestSigner
from ...protocol.models import build_request, to_body
from ...schemas import get_schema
from . import Job, MinerOutput

ALNUM = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789"
WORDS = ("alpha", "beta", "trading", "co", "ltd", "street", "office", "goods", "service",
         "hàng", "công", "ty")


def set_path(obj: dict[str, Any], path: str, value: Any) -> None:
    *parents, leaf = path.split(".")
    node = obj
    for p in parents:
        node = node.setdefault(p, {})
    node[leaf] = value


def _rand_value(f: Any, s: Stream) -> Any:
    if f.type == "amount":
        return s.uint(10_000_000)
    if f.type == "quantity":
        return 1 + s.uint(100)
    if f.type == "date":
        return f"{2025 + s.uint(2)}-{1 + s.uint(12):02d}-{1 + s.uint(28):02d}"
    if f.type == "id":
        return "".join(s.choice(ALNUM) for _ in range(8))
    if f.type == "enum":
        return s.choice(f.enum)
    if f.type == "text":
        return " ".join(s.choice(WORDS) for _ in range(3))
    if f.type == "bool":
        return s.chance(0.5)
    raise ValueError(f"unknown field type {f.type!r}")


def random_result(schema_id: str, request_id: str) -> dict[str, Any]:
    s = Stream(hashlib.sha256(request_id.encode()).digest(), 0, "miner/random")
    spec = get_schema(schema_id)
    out: dict[str, Any] = {}
    for f in spec.header:
        set_path(out, f.path, _rand_value(f, s))
    out["line_items"] = [{f.path: _rand_value(f, s) for f in spec.line}
                         for _ in range(1 + s.uint(5))]
    return out


PRIOR: dict[str, dict[str, Any]] = {
    "commercial_invoice.v1": {"currency": "USD", "incoterms": "FOB",
                              "arithmetic_consistent": True, "line_items": []},
    "receipt.v1": {"currency": "VND", "payment_method": "cash", "arithmetic_consistent": True,
                   "line_items": []},
    "vn_einvoice.v1": {"currency": "VND", "arithmetic_consistent": True, "line_items": []},
}


class RandomBackend:
    name = "random"

    async def extract(self, job: Job) -> MinerOutput:
        return random_result(job.schema_id, job.request_id)


class PriorBackend:
    name = "prior"

    async def extract(self, job: Job) -> MinerOutput:
        return copy.deepcopy(PRIOR[job.schema_id])


class OversizeBackend:
    name = "oversize"

    def __init__(self, big_bytes: int = 50 * 1024 * 1024) -> None:
        self.big_bytes = big_bytes

    async def extract(self, job: Job) -> MinerOutput:
        mode = int(job.request_id[:2], 16) % 3
        if mode == 0:
            return b'{"pad":"' + b"a" * self.big_bytes + b'"}'
        if mode == 1:
            return b'{"result":' + b"[" * 100_000 + b"]" * 100_000 + b"}"
        rows = b",".join([b"{}"] * 10_000)
        return (b'{"request_id":"' + job.request_id.encode() + b'","schema_id":"'
                + job.schema_id.encode() + b'","result":{"line_items":[' + rows
                + b']},"confidence":{}}')


def _perturb_value(f: Any, v: Any) -> Any:
    if not isinstance(v, str):
        return v
    if f.type == "id":
        return v.lower()
    if f.type == "text" and f.casefold:
        return unicodedata.normalize("NFD", v.upper())
    if f.type == "text":
        return unicodedata.normalize("NFD", v).replace(" ", "  ")
    return v  # date / enum: compared exactly, leave alone


def perturb_result(schema_id: str, result: Any) -> Any:
    """Same score after the scorer's normalization (canon_id, canon_text), different bytes."""
    if not isinstance(result, dict):
        return result
    spec = get_schema(schema_id)
    out = copy.deepcopy(result)
    for f in spec.header:
        *parents, leaf = f.path.split(".")
        node = out
        for p in parents:
            node = node.get(p) if isinstance(node, dict) else None
        if isinstance(node, dict) and leaf in node:
            node[leaf] = _perturb_value(f, node[leaf])
    rows = out.get("line_items")
    if isinstance(rows, list):
        line = {f.path: f for f in spec.line}
        for row in rows:
            if isinstance(row, dict):
                for k in list(row):
                    if k in line:
                        row[k] = _perturb_value(line[k], row[k])
    return out


class ProxyBackend:
    def __init__(self, name: str, upstream_url: str, upstream_hotkey: str,
                 signer: RequestSigner, *, perturb: bool = False,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.name = name
        self.url = upstream_url.rstrip("/") + "/extract"
        self.upstream_hotkey = upstream_hotkey
        self.signer = signer
        self.perturb = perturb
        self._transport = transport

    async def extract(self, job: Job) -> MinerOutput:
        body = to_body(build_request(job.schema_id, job.image, job.mime, job.request_id,
                                     int(job.deadline_s * 1000)))
        headers = self.signer.headers(path="/extract", body=body, receiver=self.upstream_hotkey)
        headers["content-type"] = "application/json"
        async with httpx.AsyncClient(transport=self._transport, follow_redirects=False,
                                     trust_env=False, timeout=max(1.0, job.deadline_s - 1.0)) as c:
            r = await c.post(self.url, content=body, headers=headers)
        r.raise_for_status()
        result = r.json()["result"]
        return perturb_result(job.schema_id, result) if self.perturb else result
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest tests/miner/test_adversarial.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/miner/backends/adversarial.py tests/miner/test_adversarial.py
git commit -m "feat: adversarial demo backends (random, prior, oversize, copy/perturb proxies)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14: VLM backend (OpenAI-compatible)

Spec §9 `vlm` and `vlm-b`. The provider is decision D2 (the user's), so this backend is generic: any OpenAI-compatible `/chat/completions` that accepts image data URLs. `vlm-b` differs from `vlm` by `prompt_variant="b"` and/or a different model.

**Files:**
- Create: `ledgerline/miner/backends/vlm.py`
- Test: `tests/miner/test_vlm.py`

**Interfaces:**
- Consumes:
  - `Job` (Task 12);
  - `json_schema`, `validate`, `get_schema` (`ledgerline.schemas`).
- Produces:
  - `@dataclass(frozen=True) class VlmConfig(base_url: str, model: str, api_key: str, prompt_variant: str = "a", json_mode: bool = True, timeout_s: float = 18.0, max_tokens: int = 4096, max_attempts: int = 2)`;
  - `build_messages(schema_id: str, image: bytes, mime: str, variant: str) -> list[dict]`;
  - `parse_json_object(text: str) -> dict | None`;
  - `repair(schema_id: str, obj: dict) -> dict`, which drops unknown keys, turns integral floats and digit strings in amount fields into ints, and coerces non-list `line_items` to `None`;
  - `class VlmBackend(cfg: VlmConfig, transport: httpx.AsyncBaseTransport | None = None)`, with `name = "vlm"`.
- The API key is never logged or included in exceptions.

- [ ] **Step 1: Write the failing tests**

```python
# tests/miner/test_vlm.py
import asyncio
import json

import httpx
import pytest

from ledgerline.miner.backends import Job
from ledgerline.miner.backends.vlm import (
    VlmBackend,
    VlmConfig,
    build_messages,
    parse_json_object,
    repair,
)

CFG = VlmConfig(base_url="https://llm.test/v1", model="m", api_key="sk-secret")
JOB = Job("ab" * 16, "receipt.v1", b"\x89PNG", "image/png", 20.0)


def reply(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_messages_contain_schema_rules_and_image():
    m = build_messages("receipt.v1", b"\x89PNG", "image/png", "a")
    sys_txt = m[0]["content"]
    assert "minor units" in sys_txt and '"line_items"' in sys_txt and "YYYY-MM-DD" in sys_txt
    img = m[1]["content"][1]["image_url"]["url"]
    assert img.startswith("data:image/png;base64,")
    assert build_messages("receipt.v1", b"x", "image/png", "b")[0]["content"] != sys_txt


@pytest.mark.parametrize("text,expected", [
    ('{"a":1}', {"a": 1}),
    ('```json\n{"a":1}\n```', {"a": 1}),
    ('Sure! {"a": {"b": 2}} hope this helps', {"a": {"b": 2}}),
    ("no json here", None),
    ("[1,2]", None),
])
def test_parse_json_object(text, expected):
    assert parse_json_object(text) == expected


def test_repair():
    r = repair("receipt.v1", {"total": 1250000.0, "tax_total": "125000", "bogus": 1,
                              "seller": {"name": "A", "zip": "x"},
                              "line_items": [{"amount": 5.0, "foo": 1}, "junk"]})
    assert r == {"total": 1250000, "tax_total": 125000, "seller": {"name": "A"},
                 "line_items": [{"amount": 5}]}
    assert repair("receipt.v1", {"line_items": "none"})["line_items"] is None
    assert repair("receipt.v1", {"total": 12.5})["total"] == 12.5  # not integral: left for the validator


def test_success_first_try_and_request_shape():
    seen = []

    async def handler(req):
        seen.append(req)
        return reply('{"total": 5, "currency": "VND"}')

    out = asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(JOB))
    assert out == {"total": 5, "currency": "VND"}
    body = json.loads(seen[0].content)
    assert seen[0].url == "https://llm.test/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer sk-secret"
    assert body["model"] == "m" and body["temperature"] == 0
    assert body["response_format"] == {"type": "json_object"}


def test_retry_with_validation_feedback():
    calls = []

    async def handler(req):
        calls.append(json.loads(req.content))
        if len(calls) == 1:
            return reply('{"total": 12.5}')
        return reply('{"total": 1250}')

    out = asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(JOB))
    assert out == {"total": 1250} and len(calls) == 2
    assert "failed validation" in calls[1]["messages"][-1]["content"]


def test_api_error_does_not_leak_key():
    async def handler(req):
        return httpx.Response(401, json={"error": "bad key"})

    with pytest.raises(Exception) as ei:
        asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(JOB))
    assert "sk-secret" not in str(ei.value) and "sk-secret" not in repr(ei.value)
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/miner/test_vlm.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

```python
# ledgerline/miner/backends/vlm.py
"""Honest miner: an OpenAI-compatible vision-language model with validation + one repair turn."""

from __future__ import annotations

import base64
import json
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from ...schemas import get_schema, json_schema, validate
from . import Job, MinerOutput

RULES = """Rules:
- Use null for anything not printed on the document. Never guess or invent values.
- Amounts are JSON integers in the currency's minor units: VND has no decimals
  (1.250.000 -> 1250000); USD/EUR/SGD are cents ($1,234.50 -> 123450).
- Dates are YYYY-MM-DD. Slash dates on Vietnamese documents are day/month/year.
- country_of_origin is the ISO 3166-1 alpha-2 code (Vietnam -> "VN").
- Copy ids (invoice numbers, tax ids, HS codes, ky_hieu, ma_cqt) exactly as printed.
- One line_items row per printed line number; keep wrapped descriptions in their row.
- arithmetic_consistent is true only if line amounts sum to the subtotal and
  subtotal + tax_total = total.
Reply with the JSON object only."""

PROMPTS = {
    "a": "You extract structured data from one document image. Return ONLY one JSON object "
         "valid against this JSON Schema (draft 2020-12).\n{rules}\nJSON Schema:\n{schema}",
    "b": "You are a meticulous accounts-payable clerk transcribing an invoice or receipt into "
         "a fixed JSON format. Output a single JSON object that validates against the schema "
         "below.\n{rules}\nSchema:\n{schema}",
}


@dataclass(frozen=True)
class VlmConfig:
    base_url: str
    model: str
    api_key: str
    prompt_variant: str = "a"
    json_mode: bool = True
    timeout_s: float = 18.0
    max_tokens: int = 4096
    max_attempts: int = 2

    def __repr__(self) -> str:  # never print the key
        return f"VlmConfig(base_url={self.base_url!r}, model={self.model!r}, api_key=***)"


class VlmError(Exception):
    pass


def build_messages(schema_id: str, image: bytes, mime: str, variant: str) -> list[dict[str, Any]]:
    schema = json.dumps(json_schema(schema_id), ensure_ascii=False)
    system = PROMPTS[variant].format(rules=RULES, schema=schema)
    url = f"data:{mime};base64,{base64.b64encode(image).decode()}"
    return [{"role": "system", "content": system},
            {"role": "user", "content": [
                {"type": "text", "text": f"Extract this document as {schema_id}."},
                {"type": "image_url", "image_url": {"url": url}}]}]


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def parse_json_object(text: str) -> dict[str, Any] | None:
    t = _FENCE.sub("", text.strip())
    start, end = t.find("{"), t.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        obj = json.loads(t[start:end + 1])
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def _to_int(v: Any) -> Any:
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, str) and re.fullmatch(r"-?\d{1,18}", v.strip()):
        return int(v.strip())
    return v


def repair(schema_id: str, obj: dict[str, Any]) -> dict[str, Any]:
    spec = get_schema(schema_id)
    allowed = json_schema(schema_id)["properties"]
    out: dict[str, Any] = {}
    for k, v in obj.items():
        if k not in allowed:
            continue
        sub = allowed[k].get("properties")
        if sub is not None and isinstance(v, dict):
            v = {kk: vv for kk, vv in v.items() if kk in sub}
        out[k] = v
    amount_paths = [f.path for f in spec.header if f.type == "amount"]
    for p in amount_paths:
        if p in out:
            out[p] = _to_int(out[p])
    if "line_items" in out:
        rows = out["line_items"]
        if not isinstance(rows, list):
            out["line_items"] = None
        else:
            line_keys = {f.path: f.type for f in spec.line}
            out["line_items"] = [
                {k: (_to_int(v) if line_keys[k] == "amount" else v)
                 for k, v in row.items() if k in line_keys}
                for row in rows if isinstance(row, dict)]
    return out


class VlmBackend:
    name = "vlm"

    def __init__(self, cfg: VlmConfig, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.cfg = cfg
        self._transport = transport

    async def _complete(self, messages: list[dict[str, Any]], timeout: float) -> str:
        payload: dict[str, Any] = {"model": self.cfg.model, "messages": messages,
                                   "temperature": 0, "max_tokens": self.cfg.max_tokens}
        if self.cfg.json_mode:
            payload["response_format"] = {"type": "json_object"}
        async with httpx.AsyncClient(transport=self._transport, timeout=timeout,
                                     trust_env=False) as c:
            r = await c.post(self.cfg.base_url.rstrip("/") + "/chat/completions", json=payload,
                             headers={"authorization": f"Bearer {self.cfg.api_key}"})
        if r.status_code != 200:
            raise VlmError(f"VLM API returned HTTP {r.status_code}")
        try:
            return r.json()["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise VlmError("VLM API returned an unexpected body") from e

    async def extract(self, job: Job) -> MinerOutput:
        deadline = time.monotonic() + job.deadline_s - 1.0
        messages = build_messages(job.schema_id, job.image, job.mime, self.cfg.prompt_variant)
        best: dict[str, Any] | None = None
        for _ in range(self.cfg.max_attempts):
            remaining = deadline - time.monotonic()
            if remaining < 1.0:
                break
            text = await self._complete(messages, min(self.cfg.timeout_s, remaining))
            obj = parse_json_object(text)
            if obj is None:
                errors = ["the reply was not a JSON object"]
            else:
                best = repair(job.schema_id, obj)
                errors = validate(job.schema_id, best)
                if not errors:
                    return best
            messages = messages + [
                {"role": "assistant", "content": text[:4000]},
                {"role": "user", "content": "Your JSON failed validation: "
                 + "; ".join(errors[:5]) + ". Reply with the corrected JSON object only."}]
        return best if best is not None else {}
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest tests/miner/test_vlm.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/miner/backends/vlm.py tests/miner/test_vlm.py
git commit -m "feat: OpenAI-compatible VLM backend with schema validation and one repair turn

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15: Baseline backend (RapidOCR + rules), also the validator's reference

Spec §4.2 step 3 and §9 `baseline`. Facts from `research/RAPIDOCR_SPIKE.md`:
- `rapidocr==3.10.1`. The default PP-OCRv6 small models are bundled, so nothing is downloaded.
- `eng(bytes)` returns `.boxes (N,4,2)`, `.txts` and `.scores`. All three are `None` on an empty page.
- Lines are not in reading order: group rows by y-center with a tolerance of 0.6 × box height.
- Speed is about 3 s per document warm. The first call takes 10–20 s, so build the engine once.
- Vietnamese tone marks are lossy: ế ộ ạ ụ ợ … can never be output. Digits, ids, dates and amounts read reliably (16/16 on the spike).

The baseline therefore fills only `invoice_number`, `issue_date`, `currency`, `seller.tax_id`, `subtotal`, `tax_total`, `total` and `arithmetic_consistent`. Every other field is left null, which scores 0, not −1. Label patterns run on *folded* text (NFD, marks stripped, đ→d, lower case) and tolerate one dropped vowel (`t\w?ng`).

**Files:**
- Create: `ledgerline/miner/backends/baseline.py`
- Test: `tests/miner/test_baseline_rules.py`, `tests/miner/test_baseline_ocr.py` (`ocr` + `render`)

**Interfaces:**
- Consumes: `CURRENCY_EXP`, `validate`, `Job`.
- Produces:
  - `fold(s: str) -> str`;
  - `group_rows(boxes, txts, tol: float = 0.6) -> list[str]`;
  - `parse_amount(token: str, exp: int) -> int | None`;
  - `extract_from_rows(rows: list[str], schema_id: str) -> dict` (always schema-valid);
  - `class OcrEngine`, lazy `RapidOCR`, thread-safe, with `__call__(image: bytes) -> list[str]` (rows);
  - `class BaselineBackend(engine: Callable[[bytes], list[str]] | None = None)`, with `name = "baseline"`, `extract_sync(image: bytes, schema_id: str) -> dict` and `async extract(job)`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/miner/test_baseline_rules.py
import numpy as np
import pytest

from ledgerline.miner.backends.baseline import (
    extract_from_rows,
    fold,
    group_rows,
    parse_amount,
)
from ledgerline.schemas import validate


def test_fold():
    assert fold("Tổng cộng ĐƠN") == "tong cong don"


@pytest.mark.parametrize("tok,exp,expected", [
    ("1.250.000", 0, 1250000), ("1,250,000", 0, 1250000), ("480,722.47", 2, 48072247),
    ("480.722,47", 2, 48072247), ("1234.50", 2, 123450), ("1,234", 2, 123400),
    ("-12.00", 2, -1200), ("abc", 0, None),
])
def test_parse_amount(tok, exp, expected):
    assert parse_amount(tok, exp) == expected


def test_group_rows_orders_by_y_then_x():
    boxes = np.array([
        [[300, 10], [400, 10], [400, 30], [300, 30]],   # same row, right
        [[10, 12], [100, 12], [100, 32], [10, 32]],     # same row, left
        [[10, 60], [100, 60], [100, 80], [10, 80]],     # next row
    ], dtype=np.float32)
    assert group_rows(boxes, ("Total", "Invoice No.", "VND")) == ["Invoice No. Total", "VND"]
    assert group_rows(None, None) == []


VN_EINVOICE = [
    "ông ty TNH Xut nhp khu Thu Tin",
    "Mã s thu: 0871359745 HÓA ĐON GIÁ TR! GIA TĂNG",
    "Đa chi: S 446 Trn Hưng Đo Ngày 06 tháng 08 năm 2026",
    "Ký hiu: 1C26TAB S: 7609161",
    "Đơn v tin t: VND",
    "1 Bàn phím 2 450.000 900.000",
    "Cng tin hàng 900.000",
    "Tin thu GTGT 90.000",
    "Tng tin thanh toán 990.000",
]

CI = [
    "Alpha Trading Co. Ltd",
    "USCC: 91350200MA2Y8XKX3T COMMERCIAL INVOICE",
    "Invoice No. CI-2025-00012 Date October 1, 2025",
    "Currency USD Incoterms FOB",
    "1 Steel bolts 7318.15 1,000 pcs 1.25 1,250.00",
    "Subtotal 1,250.00",
    "VAT (10%) 125.00",
    "TOTAL (USD) 1,375.00",
]

RC_EN = ["CORNER MART", "EIN: 12-3456789", "RECEIPT", "Receipt No.: #48213",
         "Date: 03/04/2026", "Subtotal 10.00", "Sales tax (8%) 0.80", "TOTAL (USD) 10.80"]


def test_vn_einvoice_rules():
    r = extract_from_rows(VN_EINVOICE, "vn_einvoice.v1")
    assert r["invoice_number"] == "7609161" and r["issue_date"] == "2026-08-06"
    assert r["currency"] == "VND" and r["seller"] == {"tax_id": "0871359745"}
    assert (r["subtotal"], r["tax_total"], r["total"]) == (900000, 90000, 990000)
    assert r["arithmetic_consistent"] is True and validate("vn_einvoice.v1", r) == []


def test_commercial_invoice_rules():
    r = extract_from_rows(CI, "commercial_invoice.v1")
    assert r["invoice_number"] == "CI-2025-00012" and r["issue_date"] == "2025-10-01"
    assert r["currency"] == "USD" and r["seller"]["tax_id"] == "91350200MA2Y8XKX3T"
    assert (r["subtotal"], r["tax_total"], r["total"]) == (125000, 12500, 137500)
    assert validate("commercial_invoice.v1", r) == []


def test_receipt_us_dates_are_month_first():
    r = extract_from_rows(RC_EN, "receipt.v1")
    assert r["issue_date"] == "2026-03-04" and r["invoice_number"] == "#48213"
    assert r["total"] == 1080 and r["tax_total"] == 80


def test_nothing_found_is_valid_and_mostly_null():
    r = extract_from_rows(["blurry", "nothing"], "receipt.v1")
    assert validate("receipt.v1", r) == [] and r.get("total") is None
```

```python
# tests/miner/test_baseline_ocr.py
"""Real OCR on rendered documents: the baseline must be a working, positive floor."""

import statistics

import pytest

from ledgerline.gen.round import render_round
from ledgerline.miner.backends.baseline import BaselineBackend
from ledgerline.schemas import validate
from ledgerline.score.document import score_document

pytestmark = [pytest.mark.ocr, pytest.mark.render, pytest.mark.timeout(600)]
pytest.importorskip("rapidocr")


def test_baseline_floor_on_a_round(renderer):
    docs = render_round(bytes([1]) * 32, renderer)
    b = BaselineBackend()
    scores = []
    for d in docs:
        r = b.extract_sync(d.image, d.plan.schema_id)
        assert validate(d.plan.schema_id, r) == []
        scores.append(score_document(d.plan.schema_id, d.truth, r).doc_acc)
    mean = statistics.fmean(scores)
    print("baseline doc_acc per doc:", [round(s, 3) for s in scores], "mean", round(mean, 3))
    assert 0.15 <= mean <= 0.8  # a floor: clearly positive, clearly beatable
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/miner/test_baseline_rules.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

```python
# ledgerline/miner/backends/baseline.py
"""Reference baseline (spec §4.2/§9): RapidOCR rows + label rules for digit-heavy fields only."""

from __future__ import annotations

import asyncio
import re
import threading
import unicodedata
from collections import Counter
from collections.abc import Callable
from datetime import date
from typing import Any

from ...schemas import CURRENCY_EXP, validate
from . import Job, MinerOutput

MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december")
NUM = re.compile(r"-?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|-?\d+(?:[.,]\d{1,2})?")
TOTAL = re.compile(r"\btotal\b|amount due|t\w?ng c\w?ng|t\w?ng ti\w?n thanh")
SUBTOTAL = re.compile(r"subtotal|sub-total|t\w?m t\w?nh|c\w?ng ti\w?n h")
TAX = re.compile(r"(?:\bvat|\btax|gtgt)\s*\(\s*\d+\s*%|ti\w?n thu\w? gtgt")
TAX_ID = re.compile(r"\b(?:tax code|tax id|vat id|uscc|uen|brn|registration no\.?|ein|mst|"
                    r"ma s\w? thu\w?|thu\w?)\s*:\s*([a-z0-9][a-z0-9\-]{5,24})")
INV = (re.compile(r"invoice no\.?\s*:?\s*(#?[a-z0-9][a-z0-9/\-]*)"),
       re.compile(r"receipt no\.?\s*:?\s*(#?[a-z0-9][a-z0-9/\-]*)"),
       re.compile(r"\bs\w? h\w?\s*:\s*(#?[a-z0-9][a-z0-9/\-]*)"),
       re.compile(r"(?:^|\s)s\w?\s*:\s*(\d{1,8})\b"))


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def group_rows(boxes: Any, txts: Any, tol: float = 0.6) -> list[str]:
    if boxes is None or not txts:
        return []
    items = sorted((float(b[:, 1].mean()), float(b[:, 0].min()),
                    float(b[:, 1].max() - b[:, 1].min()), t) for b, t in zip(boxes, txts))
    rows, cur = [], []
    for it in items:
        if cur and abs(it[0] - sum(c[0] for c in cur) / len(cur)) > tol * max(it[2], 1.0):
            rows.append(cur)
            cur = []
        cur.append(it)
    rows.append(cur)
    return [" ".join(c[3] for c in sorted(r, key=lambda c: c[1])) for r in rows]


def parse_amount(token: str, exp: int) -> int | None:
    t = token.replace(" ", "")
    if not re.fullmatch(r"-?[\d.,]*\d", t):
        return None
    neg, t = t.startswith("-"), t.lstrip("-")
    if exp == 0:
        v = int(re.sub(r"\D", "", t))
    else:
        m = re.search(r"[.,](\d{2})$", t)
        whole, frac = (t[:m.start()], m.group(1)) if m else (t, "0")
        v = int(re.sub(r"\D", "", whole) or "0") * 10**exp + int(frac.ljust(exp, "0")[:exp])
    return -v if neg else v


def _amount(row: str, exp: int) -> int | None:
    toks = [t for t in NUM.findall(row) if not row[row.find(t) + len(t):].startswith("%")]
    return parse_amount(toks[-1], exp) if toks else None


def _currency(rows: list[str], schema_id: str) -> str | None:
    seen = Counter(c for r in rows for c in re.findall(r"\b(VND|USD|EUR|SGD)\b", r.upper()))
    if seen:
        return seen.most_common(1)[0][0]
    return "VND" if schema_id == "vn_einvoice.v1" else None


def _date(frows: list[str], month_first: bool) -> str | None:
    for r in frows:
        cands = []
        for m in re.finditer(r"\b(\d{4})-(\d{2})-(\d{2})\b", r):
            cands.append((int(m[1]), int(m[2]), int(m[3])))
        for m in re.finditer(r"ng\w?y\s*(\d{1,2})\D{1,10}(\d{1,2})\D{1,10}(\d{4})", r):
            cands.append((int(m[3]), int(m[2]), int(m[1])))
        for m in re.finditer(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", r):
            a, b, y = int(m[1]), int(m[2]), int(m[3])
            cands.append((y, a, b) if month_first else (y, b, a))
        for m in re.finditer(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2}),\s*(\d{4})", r):
            cands.append((int(m[3]), MONTHS.index(m[1]) + 1, int(m[2])))
        for m in re.finditer(r"\b(\d{1,2})-(" + "|".join(x[:3] for x in MONTHS) + r")-(\d{4})", r):
            cands.append((int(m[3]), [x[:3] for x in MONTHS].index(m[2]) + 1, int(m[1])))
        for y, mo, d in cands:
            try:
                return date(y, mo, d).isoformat()
            except ValueError:
                continue
    return None


def _first(frows: list[str], pats: tuple[re.Pattern[str], ...]) -> str | None:
    for pat in pats:
        for r in frows:
            m = pat.search(r)
            if m:
                return m.group(1).upper()
    return None


def extract_from_rows(rows: list[str], schema_id: str) -> dict[str, Any]:
    frows = [fold(r) for r in rows]
    currency = _currency(rows, schema_id)
    exp = CURRENCY_EXP.get(currency or "", 0)
    month_first = schema_id == "receipt.v1" and currency == "USD"
    sub = next((_amount(r, exp) for r in frows if SUBTOTAL.search(r) and _amount(r, exp) is not None), None)
    tax = next((_amount(r, exp) for r in frows if TAX.search(r) and _amount(r, exp) is not None), None)
    tot = next((_amount(r, exp) for r in reversed(frows)
                if TOTAL.search(r) and _amount(r, exp) is not None), None)
    tax_id = _first(frows, (TAX_ID,))
    out: dict[str, Any] = {
        "invoice_number": _first(frows, INV),
        "issue_date": _date(frows, month_first),
        "currency": currency,
        "seller": {"tax_id": tax_id} if tax_id else None,
        "subtotal": sub, "tax_total": tax, "total": tot,
        "arithmetic_consistent": (True if None not in (sub, tax, tot) and sub + tax == tot
                                  else None),
        "line_items": None,
    }
    out = {k: v for k, v in out.items() if v is not None}
    return out if not validate(schema_id, out) else {}


class OcrEngine:
    """Lazy, thread-safe RapidOCR (default bundled PP-OCRv6 small models)."""

    def __init__(self) -> None:
        self._eng = None
        self._lock = threading.Lock()

    def __call__(self, image: bytes) -> list[str]:
        with self._lock:
            if self._eng is None:
                from rapidocr import RapidOCR

                self._eng = RapidOCR(params={"Global.log_level": "warning"})
            out = self._eng(image)
        return group_rows(out.boxes, out.txts)


class BaselineBackend:
    name = "baseline"

    def __init__(self, engine: Callable[[bytes], list[str]] | None = None) -> None:
        self._engine = engine or OcrEngine()

    def extract_sync(self, image: bytes, schema_id: str) -> dict[str, Any]:
        return extract_from_rows(self._engine(image), schema_id)

    async def extract(self, job: Job) -> MinerOutput:
        return await asyncio.to_thread(self.extract_sync, job.image, job.schema_id)
```

`invoice_number` is upper-cased because `canon_id` upper-cases anyway; `"#48213"` keeps its `#`, which scoring ignores.
The receipt test expects `"#48213"`. `_first` runs `.upper()`, and `"#48213".upper()` is `"#48213"`.

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest tests/miner/test_baseline_rules.py -v`
Expected: PASS.

Then run `uv sync --extra ocr && uv run pytest tests/miner/test_baseline_ocr.py -v -s`.
Expected: PASS. Write the printed mean `doc_acc` into the task report.
- If the mean is below 0.15, inspect the folded rows of the failing documents (print them) and fix the patterns. Don't lower the bound.
- If a rule fixture in the rules test turns out wrong against real OCR output, add the real row as a new fixture rather than editing the old one.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/miner/backends/baseline.py tests/miner/test_baseline_rules.py tests/miner/test_baseline_ocr.py
git commit -m "feat: RapidOCR baseline backend (digit fields only), the validator's reference floor

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16: The validator round and run loop

Spec §4.2, the steps in order. One function owns the round: `Validator.run_round`. Everything it touches came from Tasks 6–11, and the chain is the `Chain` protocol, so every test here runs on Windows against `FakeChain`.

**Files:**
- Create: `ledgerline/validator/loop.py`
- Test: `tests/validator/test_loop.py`

**Interfaces:**
- Consumes:
  - Task 6: `Anchor`, `ChainExhausted`, `ZERO32`, `chain_value`, `commitment_fields`, `derive_request_id`, `derive_seed`, `make_anchor`, `new_secret`;
  - Task 7: `Chain`, `Snapshot`, `Hyper`, `Neuron`, `FakeChain`;
  - Task 8: `ValidatorState`, `atomic_write`, `load_state`, `save_state`, `save_secret`, `load_secret`, `save_anchor`, `load_anchor`;
  - Task 9: `Target`, `Reply`, `axon_url`, `run_queries`;
  - Task 10: `judge`, `judge_result`, `Judgement`, `Verify`;
  - Task 11: `LOG_VERSION`, `write_log`, `publish_due`, `write_leaderboard`;
  - Task 4: `build_request`, `to_body`, `verify_response`;
  - Task 3: `chain_u16`; Plan 1: `pool_weights`, `U16_MAX`, `update_round`, `skills`, `forget`, `state_hash`, `to_dict`, `RenderedDoc`, `canonical_json`.
- Produces:
  - `STRATUM = "syn"`, `ANCHOR_COMMIT = "anchor_commit.json"`;
  - `@dataclass(frozen=True) class ValidatorConfig(data_dir: Path, public_dir: Path, timeout_s: float = 20.0, per_miner: int = 2, allow_local: bool = False, exclude_hotkeys: frozenset[str] = frozenset(), poll_s: float = 12.0)`, with properties `state_path`, `secret_path`, `anchor_path`, `rounds_dir`;
  - `init_validator(cfg: ValidatorConfig, chain: Chain) -> dict`. It creates the secret and the anchor (`r_start` = the current last stored drand round, so round 1's pulse is still in the future), commits the anchor with round index 0, and records the receipt in `data_dir/anchor_commit.json`. It is idempotent: rerunning after a failed commit retries only the commit. It refuses (`ValueError`) once round 1's pulse is public, because the anchor would no longer be a pre-commitment.
  - `class Validator(cfg, chain, signer: RequestSigner, make_docs: Callable[[bytes], list[RenderedDoc]], baseline: Callable[[bytes, str], dict], *, verify: Verify = verify_response, transport: httpx.AsyncBaseTransport | None = None, doc_meta: dict | None = None)`:
    - `doc_meta` is logged as `generator` (production: `{"font_pack": font_pack_hash(), "ledgerline": __version__}`);
    - `.state: ValidatorState`, `.anchor: Anchor`;
    - `.due() -> int`, the round index to run now, or 0;
    - `.run_round() -> dict | None`, the round log it wrote, or `None` when nothing is due;
    - `.run_forever(stop: Callable[[], bool] = lambda: False, sleep: Callable[[float], None] = time.sleep) -> None`.
- `make_docs` is `lambda seed: render_round(seed, renderer)` in production (Task 18) and a fake in tests. `baseline` is `BaselineBackend().extract_sync` in production.
- Round log keys (Task 11 reads `round`, `end_block`, `miners`, `skills`, `weights`, `post_state`):
  - `version`, `formula`, `round`, `end_block`, `drand_round`, `drand_randomness`, `chain_value`, `seed`, `anchor`, `prev_log_hash`, `missed`;
  - `generator` (font pack hash, package version), `docs[] = {doc_id, stratum, schema_id, tier, variant, defective, image_sha256, truth_sha256}`;
  - `baseline[]` (Judgement dicts);
  - `miners[] = {uid, hotkey, coldkey, results[]}`, where each result is a Judgement dict plus the spec §7 evidence `sig`, `status` and `body_b64` (the exact signed bytes; `None` when nothing was read, e.g. a cut oversize body);
  - `aggregate_error`, `skills`, `pre_state_hash`, `post_state`, `state_hash`;
  - `commit = {ok, block_hash, extrinsic_id} | {ok: false, error}`;
  - `weights = {status, u16: {"<uid>": int}, float?: {"<uid>": float}, receipt?, error?}`. `status` is one of `set`, `fallback`, `not_due`, `error`, `skip:no_positive_skill`, `skip:below_min_allowed_weights` or `skip:error`.
- `chain_value` (`s_i`) is safe to publish: the log is public only after 2 tempos, and `s_i` reveals only `s_j` for `j < i`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/validator/test_loop.py
import base64
import dataclasses
import hashlib
import json

import httpx
import pytest

from ledgerline.canon import canonical_json
from ledgerline.gen.round import RenderedDoc, build_truth, doc_id, plan_round, truth_sha256
from ledgerline.protocol.signing import SIG_HEADER
from ledgerline.validator import loop as loop_mod
from ledgerline.validator.chain import Neuron
from ledgerline.validator.fakechain import FakeChain
from ledgerline.validator.logs import log_hash
from ledgerline.validator.loop import Validator, ValidatorConfig, init_validator
from ledgerline.validator.randomness import DELTA, verify_chain_value


def fake_docs(seed):
    out = []
    for p in plan_round(seed, 3):
        truth = build_truth(p).truth
        did = doc_id(seed, p.doc_idx)
        img = b"img/" + did.encode()
        out.append(RenderedDoc(did, p, truth, img, "image/png",
                               hashlib.sha256(img).hexdigest(), truth_sha256(truth)))
    return out


class Net:
    """Miners behind a MockTransport, by port: 'oracle' answers the truth, 'empty' answers {}."""

    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.truth = {}
        self.hits = []

    def make_docs(self, seed):
        docs = fake_docs(seed)
        self.truth.update({d.image: d.truth for d in docs})
        return docs

    def handler(self, request):
        self.hits.append(request.url.port)
        req = json.loads(request.content)
        img = base64.b64decode(req["image"]["b64"])
        kind = self.behaviour[request.url.port]
        result = self.truth[img] if kind == "oracle" else {}
        body = canonical_json({"request_id": req["request_id"], "schema_id": req["schema_id"],
                               "result": result, "confidence": {}})
        return httpx.Response(200, content=body, headers={SIG_HEADER: "0xok"})


class Signer:
    hotkey = "vali"

    def headers(self, *, path, body, receiver):
        return {}


NEURONS = [
    Neuron(0, "owner", "ck0", "127.0.0.1:9000", True, 1000.0),
    Neuron(1, "vali", "ck1", None, True, 1000.0),
    Neuron(2, "good", "ck2", "127.0.0.1:9002", False, 0.0),
    Neuron(3, "bad", "ck3", "127.0.0.1:9003", False, 0.0),
]


@pytest.fixture
def world(tmp_path):
    def build(**chain_kw):
        net = Net({9000: "oracle", 9002: "oracle", 9003: "empty"})
        chain = FakeChain(list(NEURONS), **chain_kw)
        cfg = ValidatorConfig(data_dir=tmp_path / "data", public_dir=tmp_path / "public",
                              allow_local=True, timeout_s=5.0)
        init_validator(cfg, chain)
        chain.advance(DELTA)

        def make():
            return Validator(cfg, chain, Signer(), net.make_docs, lambda img, sid: {},
                             verify=lambda hk, rid, body, sig: sig == "0xok",
                             transport=httpx.MockTransport(net.handler))

        return net, chain, cfg, make

    return build


def test_init_commits_anchor_once_and_refuses_late(tmp_path):
    chain = FakeChain(list(NEURONS))
    cfg = ValidatorConfig(data_dir=tmp_path / "d", public_dir=tmp_path / "p")
    first = init_validator(cfg, chain)
    assert len(chain.commits) == 1 and chain.commits[0][1][1][1][20:24] == bytes(4)  # i = 0
    assert init_validator(cfg, chain) == first and len(chain.commits) == 1  # idempotent
    (cfg.data_dir / "anchor_commit.json").unlink()
    chain.advance(DELTA)
    with pytest.raises(ValueError, match="too late"):
        init_validator(cfg, chain)


def test_validator_requires_init(tmp_path):
    cfg = ValidatorConfig(data_dir=tmp_path / "d", public_dir=tmp_path / "p")
    with pytest.raises(ValueError, match="validator init"):
        Validator(cfg, FakeChain(list(NEURONS)), Signer(), fake_docs, lambda i, s: {})


def test_round_happy_path(world):
    net, chain, cfg, make = world()
    v = make()
    rec = v.run_round()
    assert rec["round"] == 1 and rec["missed"] == []
    assert verify_chain_value(bytes.fromhex(rec["chain_value"]), 1, v.anchor.s0)
    assert [m["hotkey"] for m in rec["miners"]] == ["good", "bad"]
    good = rec["miners"][0]["results"]
    assert all(r["score"] == 1.0 and r["reason"] == "" for r in good)
    body = base64.b64decode(good[0]["body_b64"])  # the exact signed bytes, for recompute
    assert good[0]["sig"] == "0xok" and json.loads(body)["request_id"] == good[0]["request_id"]
    assert rec["pre_state_hash"] != rec["state_hash"]
    assert rec["commit"]["ok"] is True and len(chain.commits) == 2  # anchor + round 1
    assert rec["weights"]["status"] == "set"
    _, uids, weights, version = chain.weights[-1]
    assert uids == [2] and weights == [1.0] and version == 0
    assert (cfg.rounds_dir / "round-000001.json.gz").exists()
    assert v.state.last_round == 1 and v.state.last_log_hash == log_hash(rec)
    assert v.run_round() is None  # nothing new is due


def test_request_ids_are_per_miner_and_per_round(world):
    net, chain, cfg, make = world()
    rec = make().run_round()
    rids = [r["request_id"] for m in rec["miners"] for r in m["results"]]
    assert len(set(rids)) == len(rids)


def test_uid0_and_self_never_weighted(world):
    net, chain, cfg, make = world()
    v = make()
    for _ in range(3):
        v.run_round()
        chain.advance(DELTA)
    assert 9000 not in net.hits
    for _, uids, _, _ in chain.weights:
        assert 0 not in uids and 1 not in uids


def test_missed_rounds_are_recorded_not_replayed(world):
    net, chain, cfg, make = world()
    v = make()
    first = v.run_round()
    chain.advance(3 * DELTA)
    rec = v.run_round()
    assert rec["round"] == 4 and rec["missed"] == [2, 3]
    assert rec["drand_round"] == v.anchor.drand_round(4) != first["drand_round"]
    assert v.state.missed == [2, 3] and v.state.last_round == 4


def test_restart_resumes_from_state(world):
    net, chain, cfg, make = world()
    v1 = make()
    rec1 = v1.run_round()
    v2 = make()
    assert v2.state.last_round == 1
    assert loop_mod.state_hash(v2.state.score) == rec1["state_hash"]
    assert v2.run_round() is None
    chain.advance(DELTA)
    rec2 = v2.run_round()
    assert rec2["round"] == 2 and rec2["prev_log_hash"] == log_hash(rec1)


def test_chain_errors_do_not_abort_round(world):
    net, chain, cfg, make = world()
    chain.fail_commit, chain.fail_weights = 1, 1
    v = make()
    rec = v.run_round()
    assert rec["commit"]["ok"] is False and "rpc dropped" in rec["commit"]["error"]
    assert rec["weights"]["status"] == "error"
    assert v.state.last_round == 1 and v.state.last_weights_block == -1
    chain.advance(DELTA)
    rec2 = v.run_round()
    assert rec2["commit"]["ok"] is True and rec2["weights"]["status"] == "set"


def test_skip_below_min_allowed_weights(world):
    net, chain, cfg, make = world(min_allowed_weights=3)
    rec = make().run_round()
    assert rec["weights"]["status"] == "skip:below_min_allowed_weights"
    assert chain.weights == []


def test_no_positive_skill_is_skipped(world):
    net, chain, cfg, make = world()
    net.behaviour[9002] = "empty"
    rec = make().run_round()
    assert rec["weights"]["status"] == "skip:no_positive_skill" and chain.weights == []


def test_weights_cadence_is_one_tempo(world):
    net, chain, cfg, make = world()
    v = make()
    assert v.run_round()["weights"]["status"] == "set"
    chain.advance(DELTA)  # 50 blocks < tempo 360
    assert v.run_round()["weights"]["status"] == "not_due"
    assert len(chain.weights) == 1


def test_fallback_resubmits_previous_vector(world, monkeypatch):
    net, chain, cfg, make = world(tempo=10)
    v = make()
    v.run_round()
    prev = dict(v.state.last_weights)

    def boom(*a, **k):
        raise ValueError("bad skill")

    monkeypatch.setattr(loop_mod, "pool_weights", boom)
    chain.advance(DELTA)
    rec = v.run_round()
    assert rec["weights"]["status"] == "fallback"
    assert chain.weights[-1][1] == sorted(prev)


def test_deregistered_miner_is_forgotten(world):
    net, chain, cfg, make = world()
    v = make()
    v.run_round()
    assert "bad" in v.state.score.miners
    chain.neurons = [n for n in chain.neurons if n.hotkey != "bad"]
    chain.advance(DELTA)
    v.run_round()
    assert "bad" not in v.state.score.miners


def test_unreachable_miner_scores_zero(world):
    net, chain, cfg, make = world()
    chain.neurons.append(Neuron(4, "ghost", "ck4", None, False, 0.0))
    chain.neurons.append(Neuron(5, "lan", "ck5", "10.0.0.5:8091", False, 0.0))
    v = make()
    v.cfg = dataclasses.replace(v.cfg, allow_local=False)
    rec = v.run_round()
    reasons = {m["hotkey"]: {r["reason"] for r in m["results"]} for m in rec["miners"]}
    assert reasons["ghost"] == {"no_axon"}
    assert reasons["lan"] == {"address_refused"}


def test_publishes_after_two_tempos(world):
    net, chain, cfg, make = world(tempo=10)
    v = make()
    v.run_round()
    assert not (cfg.public_dir / "leaderboard.json").exists()
    chain.advance(DELTA)  # +50 blocks >= 2 * tempo
    v.run_round()
    board = json.loads((cfg.public_dir / "leaderboard.json").read_text())
    assert board["round"] == 1


def test_run_forever_survives_errors(world):
    net, chain, cfg, make = world()
    v = make()
    calls = {"n": 0}
    real = v.run_round

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("rpc")
        return real()

    v.run_round = flaky
    v.run_forever(stop=lambda: calls["n"] >= 2, sleep=lambda s: None)
    assert calls["n"] == 2 and v.state.last_round == 1
```

`test_unreachable_miner_scores_zero` turns `allow_local` off so the LAN address is refused. The `127.0.0.1` miners are then refused as well, which this test does not care about. `leaderboard.json` is Task 11's `{"round": i, "rows": [...]}`.

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/validator/test_loop.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'ledgerline.validator.loop'`.

- [ ] **Step 3: Implement**

```python
# ledgerline/validator/loop.py
"""One validator round (spec §4.2) and the run loop. Chain access only via `Chain`."""

from __future__ import annotations

import base64
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from ..canon import canonical_json
from ..gen.round import RenderedDoc
from ..protocol.auth import RequestSigner
from ..protocol.models import build_request, to_body
from ..protocol.signing import verify_response
from ..score.aggregate import forget, skills, state_hash, to_dict, update_round
from ..score.weights import U16_MAX, chain_u16, pool_weights
from .chain import Chain, Hyper, Snapshot
from .judge import Judgement, Verify, judge, judge_result
from .logs import LOG_VERSION, publish_due, write_leaderboard, write_log
from .query import Reply, Target, axon_url, run_queries
from .randomness import (
    ZERO32,
    Anchor,
    ChainExhausted,
    chain_value,
    commitment_fields,
    derive_request_id,
    derive_seed,
    make_anchor,
    new_secret,
)
from .state import (
    ValidatorState,
    atomic_write,
    load_anchor,
    load_secret,
    load_state,
    save_anchor,
    save_secret,
    save_state,
)

log = logging.getLogger("ledgerline.validator")
STRATUM = "syn"
ANCHOR_COMMIT = "anchor_commit.json"


@dataclass(frozen=True)
class ValidatorConfig:
    data_dir: Path
    public_dir: Path
    timeout_s: float = 20.0
    per_miner: int = 2
    allow_local: bool = False
    exclude_hotkeys: frozenset[str] = frozenset()
    poll_s: float = 12.0

    @property
    def state_path(self) -> Path:
        return self.data_dir / "state.json"

    @property
    def secret_path(self) -> Path:
        return self.data_dir / "secret.bin"

    @property
    def anchor_path(self) -> Path:
        return self.data_dir / "anchor.json"

    @property
    def rounds_dir(self) -> Path:
        return self.data_dir / "rounds"


def _err(e: BaseException) -> str:
    return f"{type(e).__name__}: {str(e)[:200]}"


def init_validator(cfg: ValidatorConfig, chain: Chain) -> dict[str, Any]:
    receipt_path = cfg.data_dir / ANCHOR_COMMIT
    if receipt_path.exists():
        return json.loads(receipt_path.read_text())
    if cfg.secret_path.exists() != cfg.anchor_path.exists():
        raise ValueError("half-initialised data dir: secret.bin and anchor.json must both exist "
                         "or both be absent")
    if not cfg.secret_path.exists():
        cfg.data_dir.mkdir(parents=True, exist_ok=True)
        x = new_secret()
        save_secret(cfg.secret_path, x)
        save_anchor(cfg.anchor_path, make_anchor(x, r_start=chain.drand_last_round()))
    anchor = load_anchor(cfg.anchor_path)
    if anchor.round_at(chain.drand_last_round()) > 0:
        raise ValueError("too late: round 1's drand pulse is already public, so this anchor is no "
                         "longer a pre-commitment. Move secret.bin and anchor.json aside, then "
                         "run `ledgerline validator init` again.")
    receipt = chain.commit(commitment_fields(anchor, 0, ZERO32, ZERO32))
    out = {"anchor": anchor.to_dict(), "receipt": receipt.to_dict()}
    atomic_write(receipt_path, canonical_json(out))
    return out


class Validator:
    def __init__(self, cfg: ValidatorConfig, chain: Chain, signer: RequestSigner,
                 make_docs: Callable[[bytes], list[RenderedDoc]],
                 baseline: Callable[[bytes, str], dict[str, Any]], *,
                 verify: Verify = verify_response,
                 transport: httpx.AsyncBaseTransport | None = None,
                 doc_meta: dict[str, Any] | None = None) -> None:
        if not (cfg.data_dir / ANCHOR_COMMIT).exists():
            raise ValueError("no committed anchor: run `ledgerline validator init` first")
        self.cfg, self.chain, self.signer = cfg, chain, signer
        self.make_docs, self.baseline, self.verify = make_docs, baseline, verify
        self.transport = transport
        self.doc_meta = dict(doc_meta or {})
        self.anchor: Anchor = load_anchor(cfg.anchor_path)
        self._x = load_secret(cfg.secret_path)
        self.state: ValidatorState = load_state(cfg.state_path)

    # -- round ------------------------------------------------------------------------------

    def due(self) -> int:
        i = self.anchor.round_at(self.chain.drand_last_round())
        return i if i > self.state.last_round else 0

    def run_round(self) -> dict[str, Any] | None:
        i = self.due()
        if not i:
            return None
        if i > self.anchor.n:
            raise ChainExhausted(f"round {i} is past the hash chain (n={self.anchor.n})")
        randomness = self.chain.drand_randomness(self.anchor.drand_round(i))
        if randomness is None:  # RPC glitch: the pulse is <= LastStoredRound, retry next poll
            log.warning("drand round %d not readable yet", self.anchor.drand_round(i))
            return None
        missed = list(range(self.state.last_round + 1, i))
        s_i = chain_value(self._x, i, self.anchor.n)
        seed = derive_seed(s_i, randomness)
        docs = self.make_docs(seed)
        snap = self.chain.snapshot()
        hyper = self.chain.hyperparameters()

        judgements, evidence = self._query_and_judge(seed, docs, snap)
        base = [self._baseline(d) for d in docs]
        pre_hash = state_hash(self.state.score)

        agg_error = ""
        try:
            update_round(self.state.score,
                         {hk: {STRATUM: [j.score for j in js]} for hk, js in judgements.items()},
                         {hk: [j.latency_s for j in js] for hk, js in judgements.items()},
                         {STRATUM: [b.score for b in base]})
        except (ValueError, TypeError) as e:
            agg_error = _err(e)
            log.error("aggregate failed: %s", agg_error)
        registered = snap.by_hotkey()
        for hk in list(self.state.score.miners):
            if hk not in registered:
                forget(self.state.score, hk)

        sh = state_hash(self.state.score)
        commit = self._commit(i, sh)
        block = self.chain.block()
        weights = self._weights(snap, hyper, block, agg_error)
        try:
            sk = skills(self.state.score)
        except (ValueError, TypeError) as e:
            sk = {}
            agg_error = agg_error or _err(e)

        record = {
            "version": LOG_VERSION, "formula": self.state.score.formula, "round": i,
            "end_block": block, "drand_round": self.anchor.drand_round(i),
            "drand_randomness": randomness.hex(), "chain_value": s_i.hex(), "seed": seed.hex(),
            "anchor": self.anchor.to_dict(), "prev_log_hash": self.state.last_log_hash,
            "missed": missed, "generator": self.doc_meta,
            "docs": [{"doc_id": d.doc_id, "stratum": d.stratum, "schema_id": d.plan.schema_id,
                      "tier": d.plan.tier, "variant": d.plan.variant,
                      "defective": d.plan.defective, "image_sha256": d.image_sha256,
                      "truth_sha256": d.truth_sha256} for d in docs],
            "baseline": [b.to_dict() for b in base],
            "miners": [{"uid": registered[hk].uid, "hotkey": hk, "coldkey": registered[hk].coldkey,
                        "results": [{**j.to_dict(), **e} for j, e in zip(js, evidence[hk])]}
                       for hk, js in judgements.items()],
            "aggregate_error": agg_error, "skills": sk, "pre_state_hash": pre_hash,
            "post_state": to_dict(self.state.score), "state_hash": sh,
            "commit": commit, "weights": weights,
        }
        h = write_log(self.cfg.rounds_dir, record)
        self.state.last_log_hash = h
        self.state.last_round = i
        self.state.missed.extend(missed)
        save_state(self.cfg.state_path, self.state)
        if publish_due(self.cfg.rounds_dir, self.cfg.public_dir, block, hyper.tempo):
            write_leaderboard(self.cfg.public_dir)
        log.info("round %d done: %d miners, commit=%s, weights=%s", i, len(judgements),
                 commit.get("ok"), weights["status"])
        return record

    def _miners(self, snap: Snapshot) -> list:
        me = self.signer.hotkey
        return [n for n in snap.neurons
                if n.uid != 0 and n.hotkey != me and n.hotkey not in self.cfg.exclude_hotkeys]

    def _query_and_judge(self, seed: bytes, docs: list[RenderedDoc], snap: Snapshot
                         ) -> tuple[dict[str, list[Judgement]], dict[str, list[dict[str, Any]]]]:
        """Judgements per miner, plus the evidence recompute needs: the signed body and sig."""
        miners = self._miners(snap)
        deadline_ms = int(self.cfg.timeout_s * 1000)
        plan: dict[str, tuple[Target, list[tuple[str, bytes]]]] = {}
        unreachable: dict[str, str] = {}
        for n in miners:
            url, why = axon_url(n.axon, self.cfg.allow_local)
            if url is None:
                unreachable[n.hotkey] = why
                continue
            reqs = [(d.doc_id, to_body(build_request(
                d.plan.schema_id, d.image, d.mime,
                derive_request_id(seed, d.doc_id, n.hotkey), deadline_ms))) for d in docs]
            plan[n.hotkey] = (Target(n.uid, n.hotkey, n.coldkey, url), reqs)
        replies = run_queries(plan, self.signer, per_miner=self.cfg.per_miner,
                              timeout=self.cfg.timeout_s, transport=self.transport) if plan else {}
        out: dict[str, list[Judgement]] = {}
        evidence: dict[str, list[dict[str, Any]]] = {}
        for n in miners:
            js, ev = [], []
            for d in docs:
                rid = derive_request_id(seed, d.doc_id, n.hotkey)
                if n.hotkey in unreachable:
                    reply = Reply(None, None, None, self.cfg.timeout_s, unreachable[n.hotkey])
                else:
                    reply = replies[n.hotkey][d.doc_id]
                js.append(judge(d, n.hotkey, rid, reply, verify=self.verify,
                                timeout_s=self.cfg.timeout_s))
                ev.append({"sig": reply.sig, "status": reply.status,
                           "body_b64": base64.b64encode(reply.body).decode()
                           if reply.body is not None else None})
            out[n.hotkey] = js
            evidence[n.hotkey] = ev
        return out, evidence

    def _baseline(self, d: RenderedDoc) -> Judgement:
        try:
            result = self.baseline(d.image, d.plan.schema_id)
        except Exception:
            log.exception("baseline failed on %s", d.doc_id)
            result = {}
        return judge_result(d, "baseline", "", result)

    def _commit(self, i: int, sh: str) -> dict[str, Any]:
        try:
            r = self.chain.commit(commitment_fields(
                self.anchor, i, bytes.fromhex(self.state.last_log_hash), bytes.fromhex(sh)))
        except Exception as e:  # RPC drop etc.: the round still completes (Review Focus 4)
            log.error("commit failed: %s", _err(e))
            return {"ok": False, "error": _err(e)}
        return {"ok": True, **r.to_dict()}

    def _weights(self, snap: Snapshot, hyper: Hyper, block: int, agg_error: str) -> dict[str, Any]:
        st = self.state
        if st.last_weights_block >= 0 and block - st.last_weights_block < hyper.tempo:
            return {"status": "not_due", "u16": {}}
        by_hk = snap.by_hotkey()
        me = self.signer.hotkey
        self_uid = by_hk[me].uid if me in by_hk else None
        status = "set"
        try:
            if agg_error:
                raise ValueError(agg_error)
            eligible = {hk: s for hk, s in skills(st.score).items()
                        if hk in by_hk and by_hk[hk].uid != 0 and hk != me
                        and hk not in self.cfg.exclude_hotkeys}
            pairs = sorted((by_hk[hk].uid, w) for hk, w in pool_weights(eligible).items() if w > 0)
        except (ValueError, TypeError) as e:
            if not st.last_weights:
                return {"status": "skip:error", "error": _err(e), "u16": {}}
            pairs = sorted((uid, w / U16_MAX) for uid, w in st.last_weights.items())
            status = "fallback"
        uids, ws = [u for u, _ in pairs], [w for _, w in pairs]
        q_uids, q_w = chain_u16(uids, ws, hyper.max_weights_limit, self_uid) if pairs else ([], [])
        u16 = {str(u): w for u, w in zip(q_uids, q_w)}
        floats = {str(u): w for u, w in zip(uids, ws)}
        if not q_uids:
            return {"status": "skip:no_positive_skill", "u16": {}}
        if len(q_uids) < hyper.min_allowed_weights:
            return {"status": "skip:below_min_allowed_weights", "u16": u16, "float": floats}
        try:
            receipt = self.chain.set_weights(uids, ws, hyper.weights_version)
        except Exception as e:  # retried next round: last_weights_block is not advanced
            log.error("set_weights failed: %s", _err(e))
            return {"status": "error", "error": _err(e), "u16": u16, "float": floats}
        st.last_weights_block = block
        st.last_weights = dict(zip(q_uids, q_w))
        return {"status": status, "u16": u16, "float": floats, "receipt": receipt.to_dict()}

    # -- loop -------------------------------------------------------------------------------

    def run_forever(self, stop: Callable[[], bool] = lambda: False,
                    sleep: Callable[[float], None] = time.sleep) -> None:
        while not stop():
            try:
                self.run_round()
            except ChainExhausted:
                raise
            except Exception:
                log.exception("round failed; retrying at the next poll")
            sleep(self.cfg.poll_s)
```

`test_skip_below_min_allowed_weights` expects `chain.weights == []` and only that status. The `u16` it logs is the vector that would have been sent, which helps debugging.

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest tests/validator -v && uv run pytest`
Expected: PASS; the whole suite stays green.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/validator/loop.py tests/validator/test_loop.py
git commit -m "feat: validator round loop (seed, query, judge, EMA, commit, weights, logs)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 17: In-process network end to end

The whole network in one test, with no sockets and no chain:
- the real `create_app` miners behind httpx `ASGITransport`s, routed by port;
- the real proxy backends calling their upstream through the same router;
- the real validator loop on `FakeChain`.

Only the signatures are faked (sha512 keyed by hotkey), because sr25519 needs bittensor. Task 5's and Task 12's `chain` tests cover the real ones.

**Files:**
- Test: `tests/test_network_e2e.py`

**Interfaces:**
- Consumes: `create_app`, `Authorizer` (Task 12); `ProxyBackend`, `RandomBackend`, `PriorBackend`, `OversizeBackend` (Task 13); `Validator`, `ValidatorConfig`, `init_validator` (Task 16); `FakeChain`, `Neuron` (Task 7); `response_message` (Task 4); `AuthFailed` (Task 5); `MAX_BODY`.
- Produces: nothing new. If this test exposes a contract mismatch between tasks, fix it in the module that broke the contract and name it in the task report.

- [ ] **Step 1: Write the test**

```python
# tests/test_network_e2e.py
"""Validator + real miner apps + proxies over ASGI, on FakeChain."""

import hashlib
import json

import httpx

from ledgerline.gen.round import RenderedDoc, build_truth, doc_id, plan_round, truth_sha256
from ledgerline.miner.auth import Authorizer
from ledgerline.miner.backends.adversarial import (
    OversizeBackend,
    PriorBackend,
    ProxyBackend,
    RandomBackend,
)
from ledgerline.miner.server import create_app
from ledgerline.protocol.auth import AuthFailed
from ledgerline.protocol.caps import MAX_BODY
from ledgerline.protocol.signing import response_message
from ledgerline.validator.chain import Neuron
from ledgerline.validator.fakechain import FakeChain
from ledgerline.validator.loop import Validator, ValidatorConfig, init_validator
from ledgerline.validator.randomness import DELTA

TRUTH: dict[bytes, dict] = {}


def make_docs(seed):
    out = []
    for p in plan_round(seed, 4):
        truth = build_truth(p).truth
        did = doc_id(seed, p.doc_idx)
        img = b"img/" + did.encode()
        TRUTH[img] = truth
        out.append(RenderedDoc(did, p, truth, img, "image/png",
                               hashlib.sha256(img).hexdigest(), truth_sha256(truth)))
    return out


class Oracle:
    name = "oracle"

    async def extract(self, job):
        return TRUTH[job.image]


class KeyedSigner:
    """Fake sr25519: the signature binds the hotkey and the message."""

    def __init__(self, hk):
        self.hotkey = hk

    def sign(self, message):
        return hashlib.sha512(self.hotkey.encode() + message).digest()

    def headers(self, *, path, body, receiver):
        return {"x-test-sender": self.hotkey, "x-test-receiver": receiver}


class HeaderVerifier:
    def __init__(self, me):
        self.me = me

    def verify(self, headers, body, *, path):
        if headers.get("x-test-receiver") != self.me or not headers.get("x-test-sender"):
            raise AuthFailed("WrongReceiver")
        return headers["x-test-sender"]


def verify(hk, rid, body, sig):
    return sig == "0x" + hashlib.sha512(hk.encode() + response_message(rid, body)).hexdigest()


class Router(httpx.AsyncBaseTransport):
    def __init__(self):
        self.apps = {}

    async def handle_async_request(self, request):
        return await self.apps[request.url.port].handle_async_request(request)


def test_network_round_trip(tmp_path):
    router = Router()
    up = "http://127.0.0.1:9002"
    miners = {  # uid: (hotkey, port, backend, allowlist)
        2: ("vlm", 9002, Oracle(), ["vali", "copy", "perturb"]),
        3: ("copy", 9003, ProxyBackend("copy", up, "vlm", KeyedSigner("copy"), transport=router),
            ["vali"]),
        4: ("perturb", 9004, ProxyBackend("perturb", up, "vlm", KeyedSigner("perturb"),
                                          perturb=True, transport=router), ["vali"]),
        5: ("random", 9005, RandomBackend(), ["vali"]),
        6: ("prior", 9006, PriorBackend(), ["vali"]),
        7: ("oversize", 9007, OversizeBackend(big_bytes=MAX_BODY * 2), ["vali"]),
    }
    neurons = [Neuron(0, "owner", "ck", "127.0.0.1:9000", True, 1e3),
               Neuron(1, "vali", "ck", None, True, 1e3)]
    for uid, (hk, port, backend, allow) in miners.items():
        app = create_app(backend=backend, verifier=HeaderVerifier(hk),
                         authorizer=Authorizer(allow), signer=KeyedSigner(hk))
        router.apps[port] = httpx.ASGITransport(app=app)
        neurons.append(Neuron(uid, hk, f"ck-{hk}", f"127.0.0.1:{port}", False, 0.0))

    chain = FakeChain(neurons, tempo=10)
    cfg = ValidatorConfig(data_dir=tmp_path / "data", public_dir=tmp_path / "public",
                          allow_local=True, timeout_s=10.0)
    init_validator(cfg, chain)
    chain.advance(DELTA)
    v = Validator(cfg, chain, KeyedSigner("vali"), make_docs, lambda img, sid: {},
                  verify=verify, transport=router)
    rec = v.run_round()
    chain.advance(DELTA)
    rec2 = v.run_round()

    by = {m["hotkey"]: m["results"] for m in rec["miners"]}
    assert set(by) == {"vlm", "copy", "perturb", "random", "prior", "oversize"}
    assert all(r["score"] == 1.0 for r in by["vlm"])
    assert [r["score"] for r in by["copy"]] == [r["score"] for r in by["vlm"]]
    assert [r["score"] for r in by["perturb"]] == [r["score"] for r in by["vlm"]]
    assert all(r["score"] == 0.0 and (r["reason"] == "body_too_large"
                                      or r["reason"].startswith("cap:"))
               for r in by["oversize"])

    sk = rec2["skills"]
    honest = sk["vlm"]
    assert honest > 0 and sk["copy"] == honest and sk["perturb"] == honest
    assert sk["oversize"] == 0.0
    assert max(sk["random"], sk["prior"]) < honest

    for _, uids, _, _ in chain.weights:
        assert 0 not in uids and 1 not in uids
    assert len(chain.commits) == 3  # anchor + 2 rounds
    board = json.loads((cfg.public_dir / "leaderboard.json").read_text())
    assert board["round"] == 1
```

- [ ] **Step 2: Run it**

Run: `uv run pytest tests/test_network_e2e.py -v`
Expected: PASS. It must pass with no code changes if Tasks 12–16 kept their contracts. If it fails, the failure names the contract to fix. Fix the module, not the test, unless the test contradicts a task's stated interface; in that case, record which one in the report.

- [ ] **Step 3: Commit**

```bash
git add tests/test_network_e2e.py
git commit -m "test: in-process network e2e (real miner apps, proxies, validator loop, FakeChain)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 18: Configuration, backend factory and the `ledgerline` CLI

**Files:**
- Create: `ledgerline/config.py`
- Create: `ledgerline/cli.py`
- Modify: `ledgerline/miner/backends/__init__.py` (append `BACKENDS`, `make_backend`)
- Modify: `pyproject.toml` (`[project.scripts] ledgerline = "ledgerline.cli:main"`)
- Test: `tests/test_config.py`, `tests/test_cli.py`

**Interfaces:**
- Produces, in `config.py`:
  - `class ConfigError(ValueError)`;
  - `@dataclass(frozen=True) class WalletSettings(name: str, hotkey: str, path: str)`;
  - `@dataclass(frozen=True) class MinerSettings(wallet, backend: str, host: str, port: int, allowlist: tuple[str, ...], upstream_url: str, upstream_hotkey: str)`;
  - `@dataclass(frozen=True) class ValidatorSettings(wallet, network: str, netuid: int, data_dir: Path, public_dir: Path, allow_local: bool, exclude_hotkeys: frozenset[str], poll_s: float)`;
  - `miner_settings(env: Mapping[str, str], backend: str) -> MinerSettings`, `validator_settings(env) -> ValidatorSettings` and `vlm_config(env, *, default_variant: str = "a") -> VlmConfig`.
- Environment variables (none of them is ever logged):

| Variable | Used by | Default |
|---|---|---|
| `LEDGERLINE_WALLET_NAME` | all | `ledgerline` |
| `LEDGERLINE_WALLET_HOTKEY` | all | required |
| `LEDGERLINE_WALLET_PATH` | all | `~/ledgerline/wallets` |
| `LEDGERLINE_HOST` / `LEDGERLINE_PORT` | miner | `0.0.0.0` / `8091` |
| `LEDGERLINE_ALLOWLIST` | miner | required, comma-separated ss58 |
| `LEDGERLINE_UPSTREAM_URL` / `LEDGERLINE_UPSTREAM_HOTKEY` | copy, perturb | required for those backends |
| `LEDGERLINE_VLM_BASE_URL` / `_MODEL` / `_API_KEY` | vlm, vlm-b | required for those backends |
| `LEDGERLINE_VLM_PROMPT_VARIANT` / `_JSON_MODE` | vlm, vlm-b | `a` (`b` for vlm-b) / `1` |
| `LEDGERLINE_NETWORK` / `LEDGERLINE_NETUID` | validator, chain-info | `test` / required |
| `LEDGERLINE_DATA_DIR` / `LEDGERLINE_PUBLIC_DIR` | validator | `~/ledgerline/data` / `~/ledgerline/public` |
| `LEDGERLINE_ALLOW_LOCAL` | validator | `0` |
| `LEDGERLINE_EXCLUDE_HOTKEYS` | validator | empty |
| `LEDGERLINE_POLL_S` | validator | `12` |

- Produces, in `backends/__init__.py`:
  - `BACKENDS = ("vlm", "vlm-b", "baseline", "random", "prior", "oversize", "copy", "perturb")`;
  - `make_backend(name: str, env: Mapping[str, str], signer=None) -> Backend`, with lazy imports.
- Produces, in `cli.py`:
  - `main(argv: list[str] | None = None) -> int`;
  - subcommands `miner --backend NAME`, `validator init`, `validator run [--once]`, `serve-public [--dir D] [--host H] [--port P]` and `chain-info`;
  - `make_public_server(directory: Path, host: str, port: int) -> ThreadingHTTPServer`, which serves static files only, with no directory listings.
- Axon registration uses btcli's verified `tx serve-axon` (Task 20), not new code.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_config.py
from pathlib import Path

import pytest

from ledgerline.config import ConfigError, miner_settings, validator_settings, vlm_config

BASE = {"LEDGERLINE_WALLET_HOTKEY": "m1", "LEDGERLINE_ALLOWLIST": "5Vali, 5Copy ,"}


def test_miner_settings_defaults():
    s = miner_settings(BASE, "random")
    assert (s.wallet.name, s.wallet.hotkey, s.host, s.port) == ("ledgerline", "m1", "0.0.0.0", 8091)
    assert s.allowlist == ("5Vali", "5Copy")


def test_missing_required_names_the_variable():
    with pytest.raises(ConfigError, match="LEDGERLINE_ALLOWLIST"):
        miner_settings({"LEDGERLINE_WALLET_HOTKEY": "m1"}, "random")
    with pytest.raises(ConfigError, match="LEDGERLINE_UPSTREAM_URL"):
        miner_settings(BASE, "copy")


def test_bad_port_rejected():
    with pytest.raises(ConfigError, match="LEDGERLINE_PORT"):
        miner_settings({**BASE, "LEDGERLINE_PORT": "http"}, "random")


def test_validator_settings():
    s = validator_settings({"LEDGERLINE_WALLET_HOTKEY": "v", "LEDGERLINE_NETUID": "412",
                            "LEDGERLINE_EXCLUDE_HOTKEYS": "a,b", "LEDGERLINE_ALLOW_LOCAL": "1"})
    assert s.network == "test" and s.netuid == 412 and s.allow_local is True
    assert s.exclude_hotkeys == frozenset({"a", "b"})
    assert s.data_dir == Path("~/ledgerline/data").expanduser()


def test_vlm_config_hides_key():
    env = {"LEDGERLINE_VLM_BASE_URL": "https://x/v1", "LEDGERLINE_VLM_MODEL": "m",
           "LEDGERLINE_VLM_API_KEY": "sk-secret"}
    c = vlm_config(env, default_variant="b")
    assert c.prompt_variant == "b" and c.json_mode is True
    assert "sk-secret" not in repr(c)
    with pytest.raises(ConfigError, match="LEDGERLINE_VLM_API_KEY"):
        vlm_config({k: v for k, v in env.items() if "KEY" not in k})
```

```python
# tests/test_cli.py
import threading
import urllib.error
import urllib.request

import pytest

from ledgerline.cli import main, make_public_server
from ledgerline.miner.backends import BACKENDS, make_backend


def test_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--help"])
    assert e.value.code == 0
    assert "validator" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["random", "prior", "oversize"])
def test_make_backend_adversarial(name):
    assert make_backend(name, {}).name == name


def test_make_backend_proxy_and_unknown():
    env = {"LEDGERLINE_UPSTREAM_URL": "http://1.2.3.4:8091", "LEDGERLINE_UPSTREAM_HOTKEY": "5Up"}

    class S:
        hotkey = "me"

        def headers(self, **k):
            return {}

    assert make_backend("perturb", env, S()).perturb is True
    with pytest.raises(ValueError, match="unknown backend"):
        make_backend("gpt", {})
    assert set(BACKENDS) >= {"vlm", "vlm-b", "baseline", "copy"}


def test_public_server_serves_files_only(tmp_path):
    (tmp_path / "leaderboard.json").write_text('{"round": 1}')
    (tmp_path / "rounds").mkdir()
    srv = make_public_server(tmp_path, "127.0.0.1", 0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        assert urllib.request.urlopen(base + "/leaderboard.json").read() == b'{"round": 1}'
        for path in ("/rounds/", "/../pyproject.toml"):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(base + path)
            assert e.value.code == 404
    finally:
        srv.shutdown()
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/test_config.py tests/test_cli.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the settings**

```python
# ledgerline/config.py
"""Process settings from environment variables. Values are never logged."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .miner.backends.vlm import VlmConfig


class ConfigError(ValueError):
    pass


def _req(env: Mapping[str, str], key: str) -> str:
    v = env.get(key, "").strip()
    if not v:
        raise ConfigError(f"{key} is required")
    return v


def _csv(v: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in v.split(",") if x.strip())


def _bool(v: str) -> bool:
    return v.strip().lower() in ("1", "true", "yes", "on")


def _int(env: Mapping[str, str], key: str, default: str) -> int:
    v = env.get(key, default).strip()
    if not v.isdigit():
        raise ConfigError(f"{key} must be a non-negative integer")
    return int(v)


@dataclass(frozen=True)
class WalletSettings:
    name: str
    hotkey: str
    path: str


def wallet_settings(env: Mapping[str, str]) -> WalletSettings:
    return WalletSettings(env.get("LEDGERLINE_WALLET_NAME", "ledgerline"),
                          _req(env, "LEDGERLINE_WALLET_HOTKEY"),
                          env.get("LEDGERLINE_WALLET_PATH", "~/ledgerline/wallets"))


@dataclass(frozen=True)
class MinerSettings:
    wallet: WalletSettings
    backend: str
    host: str
    port: int
    allowlist: tuple[str, ...]
    upstream_url: str
    upstream_hotkey: str


def miner_settings(env: Mapping[str, str], backend: str) -> MinerSettings:
    allow = _csv(_req(env, "LEDGERLINE_ALLOWLIST"))
    up_url = up_hk = ""
    if backend in ("copy", "perturb"):
        up_url = _req(env, "LEDGERLINE_UPSTREAM_URL")
        up_hk = _req(env, "LEDGERLINE_UPSTREAM_HOTKEY")
    port = _int(env, "LEDGERLINE_PORT", "8091")
    if not 1 <= port <= 65535:
        raise ConfigError("LEDGERLINE_PORT must be in 1..65535")
    return MinerSettings(wallet_settings(env), backend, env.get("LEDGERLINE_HOST", "0.0.0.0"),
                         port, allow, up_url, up_hk)


@dataclass(frozen=True)
class ValidatorSettings:
    wallet: WalletSettings
    network: str
    netuid: int
    data_dir: Path
    public_dir: Path
    allow_local: bool
    exclude_hotkeys: frozenset[str]
    poll_s: float


def validator_settings(env: Mapping[str, str]) -> ValidatorSettings:
    return ValidatorSettings(
        wallet=wallet_settings(env),
        network=env.get("LEDGERLINE_NETWORK", "test"),
        netuid=_int(env, "LEDGERLINE_NETUID", ""),
        data_dir=Path(env.get("LEDGERLINE_DATA_DIR", "~/ledgerline/data")).expanduser(),
        public_dir=Path(env.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")).expanduser(),
        allow_local=_bool(env.get("LEDGERLINE_ALLOW_LOCAL", "0")),
        exclude_hotkeys=frozenset(_csv(env.get("LEDGERLINE_EXCLUDE_HOTKEYS", ""))),
        poll_s=float(env.get("LEDGERLINE_POLL_S", "12")),
    )


def vlm_config(env: Mapping[str, str], *, default_variant: str = "a") -> VlmConfig:
    return VlmConfig(base_url=_req(env, "LEDGERLINE_VLM_BASE_URL"),
                     model=_req(env, "LEDGERLINE_VLM_MODEL"),
                     api_key=_req(env, "LEDGERLINE_VLM_API_KEY"),
                     prompt_variant=env.get("LEDGERLINE_VLM_PROMPT_VARIANT", default_variant),
                     json_mode=_bool(env.get("LEDGERLINE_VLM_JSON_MODE", "1")))
```

`_int(env, "LEDGERLINE_NETUID", "")` raises `ConfigError("LEDGERLINE_NETUID must be …")` when the variable is unset. That is the intended "required" behaviour.

- [ ] **Step 4: Implement the backend factory**

In `ledgerline/miner/backends/__init__.py`, add `from collections.abc import Mapping` to the imports at the top (ruff E402 rejects a mid-file import), then append:

```python
BACKENDS = ("vlm", "vlm-b", "baseline", "random", "prior", "oversize", "copy", "perturb")


def make_backend(name: str, env: Mapping[str, str], signer: Any = None) -> Backend:
    """Build a backend by name. Heavy dependencies are imported only for the one chosen."""
    if name in ("random", "prior", "oversize", "copy", "perturb"):
        from .adversarial import OversizeBackend, PriorBackend, ProxyBackend, RandomBackend

        if name == "random":
            return RandomBackend()
        if name == "prior":
            return PriorBackend()
        if name == "oversize":
            return OversizeBackend()
        from ...config import ConfigError

        url, hk = env.get("LEDGERLINE_UPSTREAM_URL", ""), env.get("LEDGERLINE_UPSTREAM_HOTKEY", "")
        if not url or not hk or signer is None:
            raise ConfigError(f"{name} needs LEDGERLINE_UPSTREAM_URL, "
                              "LEDGERLINE_UPSTREAM_HOTKEY and a signer")
        return ProxyBackend(name, url, hk, signer, perturb=(name == "perturb"))
    if name in ("vlm", "vlm-b"):
        from ...config import vlm_config
        from .vlm import VlmBackend

        b = VlmBackend(vlm_config(env, default_variant="b" if name == "vlm-b" else "a"))
        b.name = name
        return b
    if name == "baseline":
        from .baseline import BaselineBackend

        return BaselineBackend()
    raise ValueError(f"unknown backend {name!r}; choose from {', '.join(BACKENDS)}")
```

`config.py` imports `VlmConfig` from `vlm.py` at module top. That is fine: `vlm.py` imports only httpx and our schemas, and `test_boundaries.py` keeps it that way.

- [ ] **Step 5: Implement the CLI**

```python
# ledgerline/cli.py
"""`ledgerline` command line. Wallets load here (and only here); secrets are never printed."""

from __future__ import annotations

import argparse
import functools
import logging
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .config import ConfigError, miner_settings, validator_settings
from .miner.backends import BACKENDS, make_backend

log = logging.getLogger("ledgerline")


def _wallet(ws):
    import bittensor as bt

    return bt.Wallet(ws.name, ws.hotkey, path=ws.path)


def cmd_miner(args: argparse.Namespace) -> int:
    import uvicorn

    from .miner.auth import Authorizer
    from .miner.server import create_app
    from .protocol.auth import BtRequestSigner, BtRequestVerifier

    s = miner_settings(os.environ, args.backend)
    wallet = _wallet(s.wallet)
    me = wallet.hotkey.ss58_address
    authorizer = Authorizer(s.allowlist)
    backend = make_backend(args.backend, os.environ, BtRequestSigner(wallet))
    app = create_app(backend=backend, verifier=BtRequestVerifier(me, authorizer.trusted()),
                     authorizer=authorizer, signer=wallet.hotkey)
    log.info("miner %s (%s) on %s:%d", args.backend, me, s.host, s.port)
    uvicorn.run(app, host=s.host, port=s.port, log_level="info", access_log=False)
    return 0


def _validator_parts(s):
    from .validator.chain import BittensorChain
    from .validator.loop import ValidatorConfig

    wallet = _wallet(s.wallet)
    chain = BittensorChain(s.network, s.netuid, wallet)
    cfg = ValidatorConfig(data_dir=s.data_dir, public_dir=s.public_dir, allow_local=s.allow_local,
                          exclude_hotkeys=s.exclude_hotkeys, poll_s=s.poll_s)
    return wallet, chain, cfg


def cmd_validator_init(args: argparse.Namespace) -> int:
    from .validator.loop import init_validator

    _, chain, cfg = _validator_parts(validator_settings(os.environ))
    try:
        out = init_validator(cfg, chain)
    finally:
        chain.close()
    print("anchor committed:", out["receipt"])
    return 0


def cmd_validator_run(args: argparse.Namespace) -> int:
    from . import __version__
    from .gen.render import Renderer, font_pack_hash
    from .gen.round import render_round
    from .miner.backends.baseline import BaselineBackend
    from .protocol.auth import BtRequestSigner
    from .validator.loop import Validator

    wallet, chain, cfg = _validator_parts(validator_settings(os.environ))
    baseline = BaselineBackend()
    try:
        with Renderer() as renderer:
            warm = render_round(bytes(32), renderer, 1)[0]
            baseline.extract_sync(warm.image, warm.plan.schema_id)  # first OCR call takes 10-20 s
            v = Validator(cfg, chain, BtRequestSigner(wallet),
                          lambda seed: render_round(seed, renderer), baseline.extract_sync,
                          doc_meta={"font_pack": font_pack_hash(), "ledgerline": __version__})
            if args.once:
                rec = v.run_round()
                print("ran round", rec["round"] if rec else "none (nothing due)")
            else:
                v.run_forever()
    finally:
        chain.close()
    return 0


class _StaticHandler(SimpleHTTPRequestHandler):
    def list_directory(self, path):  # no directory listings
        self.send_error(404)
        return None

    def log_message(self, fmt, *args):
        log.debug("public %s", fmt % args)


def make_public_server(directory: Path, host: str, port: int) -> ThreadingHTTPServer:
    handler = functools.partial(_StaticHandler, directory=str(directory))
    return ThreadingHTTPServer((host, port), handler)


def cmd_serve_public(args: argparse.Namespace) -> int:
    d = Path(args.dir or os.environ.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")).expanduser()
    d.mkdir(parents=True, exist_ok=True)
    srv = make_public_server(d, args.host, args.port)
    log.info("serving %s on %s:%d", d, args.host, args.port)
    srv.serve_forever()
    return 0


def cmd_chain_info(args: argparse.Namespace) -> int:
    from .validator.chain import BittensorChain

    s = validator_settings(os.environ)
    chain = BittensorChain(s.network, s.netuid, None)
    try:
        h, snap = chain.hyperparameters(), chain.snapshot()
    finally:
        chain.close()
    print(f"netuid {s.netuid} block {snap.block} {h}")
    for n in snap.neurons:
        print(f"uid {n.uid:3d} {n.hotkey} axon={n.axon} permit={n.validator_permit} "
              f"stake={n.stake:.4f}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ledgerline", description="Ledgerline subnet node")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("miner", help="run a miner (POST /extract)")
    m.add_argument("--backend", required=True, choices=BACKENDS)
    m.set_defaults(fn=cmd_miner)
    v = sub.add_parser("validator", help="validator commands")
    vs = v.add_subparsers(dest="vcmd", required=True)
    vs.add_parser("init", help="create + commit the hash-chain anchor").set_defaults(
        fn=cmd_validator_init)
    r = vs.add_parser("run", help="run rounds")
    r.add_argument("--once", action="store_true")
    r.set_defaults(fn=cmd_validator_run)
    sp = sub.add_parser("serve-public", help="serve published logs + leaderboard (static)")
    sp.add_argument("--dir")
    sp.add_argument("--host", default="0.0.0.0")
    sp.add_argument("--port", type=int, default=8099)
    sp.set_defaults(fn=cmd_serve_public)
    sub.add_parser("chain-info", help="print hyperparameters and neurons").set_defaults(
        fn=cmd_chain_info)
    return p


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except ConfigError as e:
        print(f"config error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
```

`BittensorChain(network, netuid, None)` must work for read-only use. If Task 7's constructor dereferences the wallet eagerly, make it lazy: only `commit` and `set_weights` use it. Note that change in the report.

Add to `pyproject.toml`:

```toml
[project.scripts]
ledgerline = "ledgerline.cli:main"
```

- [ ] **Step 6: Run the tests and make sure they pass**

Run: `uv sync && uv run pytest tests/test_config.py tests/test_cli.py tests/test_boundaries.py -v && uv run ledgerline --help`
Expected: PASS, and the help text lists `miner`, `validator`, `serve-public` and `chain-info`.

- [ ] **Step 7: Commit**

```bash
git add ledgerline/config.py ledgerline/cli.py ledgerline/miner/backends/__init__.py pyproject.toml uv.lock tests/test_config.py tests/test_cli.py
git commit -m "feat: env settings, backend factory and the ledgerline CLI

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 19: Deploy kit for the shared VPS

Nothing here touches the VPS yet; Task 20 does that, step by step and gated. This task writes the files and checks them locally.

Rules from `memory: vps-shared-no-delete` and `ops/VPS.md`:
- Everything lives under `/root/ledgerline`. Nothing is installed system-wide.
- Supervisor runs from our venv, with its socket in our dir.
- `HOME=/root/ledgerline/home` for every process.
- Ports come from the `ss -tlnp` check, outside 11000–22999. The template uses 8091–8100; change them if `ss` shows a conflict.

**Files:**
- Create: `deploy/supervisord.conf.template`
- Create: `deploy/env/validator.env.example`, `deploy/env/miner.env.example`
- Create: `deploy/requirements.lock.txt` (generated)
- Create: `deploy/README.md`
- Create: `scripts/deploy_push.sh`
- Modify: `.gitignore` (add `deploy/env/*.env`)
- Test: `tests/test_deploy_kit.py`

**Interfaces:**
- Consumes: the `ledgerline` CLI (Task 18).
- Produces: `deploy/supervisord.conf.template` with programs `validator`, `public` (port 8100), and `miner-<name>` for each of `vlm`, `vlm-b`, `baseline`, `random`, `prior`, `oversize`, `copy-1`, `copy-2`, `perturb` (ports 8091–8099; spec §9 has two exact copies). Each program sources `/root/ledgerline/env/<program>.env` and runs the venv's `ledgerline`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_deploy_kit.py
import configparser
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MINERS = ("vlm", "vlm-b", "baseline", "random", "prior", "oversize", "copy-1", "copy-2",
          "perturb")  # spec §9: copy x2


def conf():
    c = configparser.RawConfigParser(strict=True)
    c.read(ROOT / "deploy" / "supervisord.conf.template")
    return c


def test_every_process_is_defined_and_confined():
    c = conf()
    names = {s.split(":", 1)[1] for s in c.sections() if s.startswith("program:")}
    assert names == {"validator", "public"} | {f"miner-{m}" for m in MINERS}
    ports = []
    for s in c.sections():
        if not s.startswith("program:"):
            continue
        cmd, env = c.get(s, "command"), c.get(s, "environment")
        assert "/root/ledgerline/.venv/bin/ledgerline" in cmd
        assert 'HOME="/root/ledgerline/home"' in env
        ports += [int(p) for p in re.findall(r"LEDGERLINE_PORT=(\d+)|--port (\d+)", cmd + env)
                  for p in p if p]
    assert all(not 11000 <= p <= 22999 for p in ports) and len(ports) == len(set(ports))
    assert c.get("unix_http_server", "file").startswith("/root/ledgerline/")


def test_env_examples_hold_no_secrets():
    for f in (ROOT / "deploy" / "env").glob("*.example"):
        for line in f.read_text().splitlines():
            if "KEY" in line or "MNEMONIC" in line:
                assert line.rstrip().endswith("=") or "<" in line, f"{f.name}: {line}"


def test_lockfile_has_hashes_and_pins():
    text = (ROOT / "deploy" / "requirements.lock.txt").read_text()
    assert "--hash=sha256:" in text
    assert re.search(r"^bittensor==11\.3\.8", text, re.M)
    assert re.search(r"^rapidocr==3\.10\.1", text, re.M)


def test_env_files_are_ignored():
    assert "deploy/env/*.env" in (ROOT / ".gitignore").read_text()
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `uv run pytest tests/test_deploy_kit.py -v`
Expected: FAIL, because the files are missing.

- [ ] **Step 3: Write the supervisor template**

```ini
; deploy/supervisord.conf.template  ->  copy to /root/ledgerline/supervisord.conf
; Run:  /root/ledgerline/.venv/bin/supervisord -c /root/ledgerline/supervisord.conf
; All state under /root/ledgerline. Ports 8091-8100: re-check with `ss -tlnp` first.

[unix_http_server]
file=/root/ledgerline/run/supervisor.sock
chmod=0700

[supervisord]
logfile=/root/ledgerline/logs/supervisord.log
pidfile=/root/ledgerline/run/supervisord.pid
childlogdir=/root/ledgerline/logs
nodaemon=false

[rpcinterface:supervisor]
supervisor.rpcinterface_factory = supervisor.rpcinterface:make_main_rpcinterface

[supervisorctl]
serverurl=unix:///root/ledgerline/run/supervisor.sock

[program:validator]
command=/bin/bash -c 'set -a; . /root/ledgerline/env/validator.env; exec /root/ledgerline/.venv/bin/ledgerline validator run'
environment=HOME="/root/ledgerline/home"
directory=/root/ledgerline
autorestart=true
startsecs=30
stopwaitsecs=30

[program:public]
command=/bin/bash -c 'set -a; . /root/ledgerline/env/validator.env; exec /root/ledgerline/.venv/bin/ledgerline serve-public --port 8100'
environment=HOME="/root/ledgerline/home"
directory=/root/ledgerline
autorestart=true

[program:miner-vlm]
command=/bin/bash -c 'set -a; . /root/ledgerline/env/miner-vlm.env; exec /root/ledgerline/.venv/bin/ledgerline miner --backend vlm'
environment=HOME="/root/ledgerline/home",LEDGERLINE_PORT="8091"
directory=/root/ledgerline
autorestart=true

[program:miner-vlm-b]
command=/bin/bash -c 'set -a; . /root/ledgerline/env/miner-vlm-b.env; exec /root/ledgerline/.venv/bin/ledgerline miner --backend vlm-b'
environment=HOME="/root/ledgerline/home",LEDGERLINE_PORT="8092"
directory=/root/ledgerline
autorestart=true

[program:miner-baseline]
command=/bin/bash -c 'set -a; . /root/ledgerline/env/miner-baseline.env; exec /root/ledgerline/.venv/bin/ledgerline miner --backend baseline'
environment=HOME="/root/ledgerline/home",LEDGERLINE_PORT="8093"
directory=/root/ledgerline
autorestart=true

[program:miner-random]
command=/bin/bash -c 'set -a; . /root/ledgerline/env/miner-random.env; exec /root/ledgerline/.venv/bin/ledgerline miner --backend random'
environment=HOME="/root/ledgerline/home",LEDGERLINE_PORT="8094"
directory=/root/ledgerline
autorestart=true

[program:miner-prior]
command=/bin/bash -c 'set -a; . /root/ledgerline/env/miner-prior.env; exec /root/ledgerline/.venv/bin/ledgerline miner --backend prior'
environment=HOME="/root/ledgerline/home",LEDGERLINE_PORT="8095"
directory=/root/ledgerline
autorestart=true

[program:miner-oversize]
command=/bin/bash -c 'set -a; . /root/ledgerline/env/miner-oversize.env; exec /root/ledgerline/.venv/bin/ledgerline miner --backend oversize'
environment=HOME="/root/ledgerline/home",LEDGERLINE_PORT="8096"
directory=/root/ledgerline
autorestart=true

[program:miner-copy-1]
command=/bin/bash -c 'set -a; . /root/ledgerline/env/miner-copy-1.env; exec /root/ledgerline/.venv/bin/ledgerline miner --backend copy'
environment=HOME="/root/ledgerline/home",LEDGERLINE_PORT="8097"
directory=/root/ledgerline
autorestart=true

[program:miner-copy-2]
command=/bin/bash -c 'set -a; . /root/ledgerline/env/miner-copy-2.env; exec /root/ledgerline/.venv/bin/ledgerline miner --backend copy'
environment=HOME="/root/ledgerline/home",LEDGERLINE_PORT="8098"
directory=/root/ledgerline
autorestart=true

[program:miner-perturb]
command=/bin/bash -c 'set -a; . /root/ledgerline/env/miner-perturb.env; exec /root/ledgerline/.venv/bin/ledgerline miner --backend perturb'
environment=HOME="/root/ledgerline/home",LEDGERLINE_PORT="8099"
directory=/root/ledgerline
autorestart=true
```

The `environment=` port is set before the env file is sourced, so a `LEDGERLINE_PORT` line in an env file overrides it. The examples therefore leave the port out.

- [ ] **Step 4: Write the env examples, the lock and the ignore rule**

```bash
# deploy/env/miner.env.example  ->  /root/ledgerline/env/miner-<backend>.env  (chmod 600)
LEDGERLINE_WALLET_NAME=ledgerline
LEDGERLINE_WALLET_HOTKEY=<hotkey name, e.g. m-vlm>
LEDGERLINE_WALLET_PATH=/root/ledgerline/wallets
LEDGERLINE_ALLOWLIST=<validator hotkey ss58>[,<copy-1 ss58>,<copy-2 ss58>,<perturb ss58> for miner-vlm only]
# copy / perturb only:
LEDGERLINE_UPSTREAM_URL=http://<VPS public IP>:8091
LEDGERLINE_UPSTREAM_HOTKEY=<miner-vlm hotkey ss58>
# vlm / vlm-b only (D2: provider chosen by the user; the user types the key on the VPS):
LEDGERLINE_VLM_BASE_URL=<https://.../v1>
LEDGERLINE_VLM_MODEL=<model id>
LEDGERLINE_VLM_API_KEY=
LEDGERLINE_VLM_JSON_MODE=1
```

```bash
# deploy/env/validator.env.example  ->  /root/ledgerline/env/validator.env  (chmod 600)
LEDGERLINE_WALLET_NAME=ledgerline
LEDGERLINE_WALLET_HOTKEY=<validator hotkey name>
LEDGERLINE_WALLET_PATH=/root/ledgerline/wallets
LEDGERLINE_NETWORK=test
LEDGERLINE_NETUID=<netuid from D1>
LEDGERLINE_DATA_DIR=/root/ledgerline/data
LEDGERLINE_PUBLIC_DIR=/root/ledgerline/public
LEDGERLINE_ALLOW_LOCAL=0
LEDGERLINE_EXCLUDE_HOTKEYS=
LEDGERLINE_POLL_S=12
```

Add `deploy/env/*.env` to `.gitignore`. Then generate the lock:

```bash
uv add --optional deploy supervisor   # uv records the resolved version in uv.lock
uv export --frozen --no-dev --extra chain --extra ocr --extra render --extra deploy --no-emit-project -o deploy/requirements.lock.txt
```

If the project has no `render` extra (Playwright may be a core dependency from Plan 1), drop that flag. The lock is resolved for Linux, as the `chain` marker requires. Check that the bittensor line is present.

- [ ] **Step 5: Write the push script**

```bash
#!/usr/bin/env bash
# scripts/deploy_push.sh REF  - ship a committed tree to the VPS. No GitHub credentials on the VPS.
set -euo pipefail
REF="${1:-HEAD}"
HOST="${LEDGERLINE_SSH:-ledgerline-vps}"
SHA="$(git rev-parse --verify "$REF^{commit}")"
git archive --format=tar.gz "$SHA" | ssh "$HOST" "set -euo pipefail
  cd /root/ledgerline
  rm -rf app.new && mkdir app.new && tar -xzf - -C app.new
  echo $SHA > app.new/DEPLOYED_SHA
  rm -rf app.prev && if [ -d app ]; then mv app app.prev; fi && mv app.new app
  HOME=/root/ledgerline/home .venv/bin/pip install --quiet --require-hashes -r app/deploy/requirements.lock.txt
  HOME=/root/ledgerline/home .venv/bin/pip install --quiet --no-deps ./app
  echo deployed $SHA"
```

Every `rm -rf` targets `/root/ledgerline/app.new` or `/root/ledgerline/app.prev`, both ours. Run `chmod +x scripts/deploy_push.sh` and `git update-index --chmod=+x scripts/deploy_push.sh`.

- [ ] **Step 6: Write the runbook `deploy/README.md`**

The runbook is the ordered checklist Task 20 executes. Its sections, each with the exact commands:
1. **Preflight (read-only):**
   - `ssh ledgerline-vps 'free -m; nproc; df -h /root; ss -tlnp; /root/ledgerline/.venv/bin/python -V'`.
   - Needs Python 3.12.x in the venv, ≥ 3 GB free RAM, and ports 8091–8100 free. Stop and report if any fails.
2. **Deploy:** `scripts/deploy_push.sh HEAD`.
3. **Playwright:**
   - `HOME=/root/ledgerline/home .venv/bin/playwright install chromium` (downloads into our `home/.cache`).
   - Then check the libraries: `ldd $(find /root/ledgerline/home/.cache/ms-playwright -name chrome -type f | head -1) | grep "not found"`.
   - Any missing library is a **user gate** (it needs `apt`). Stop and ask.
4. **Wallets (user gate: name every key to be created):**
   - Under the existing testnet coldkey `ledgerline`: `btcli wallet new-hotkey` for `vali`, `m-vlm`, `m-vlm-b`, `m-baseline`, `m-random`, `m-prior` and `m-oversize`.
   - Spec §9/§12: the copies and `perturb` run under **their own coldkeys**, so Plan 3 can show that clustering comes from behaviour, not shared ownership. `btcli wallet new-coldkey` + `new-hotkey` for wallets `ll-copy1`, `ll-copy2` and `ll-perturb` (hotkey `default`).
   - All under `--wallet-path /root/ledgerline/wallets`. Mnemonics go to a `chmod 600` file in `/root/ledgerline/secrets/`, never to the terminal log.
   - Funding the 3 extra coldkeys is a separate **user gate**: one small `btcli wallet transfer` each, amount = that key's registration burn + 0.05 tTAO for fees, stated before sending.
5. **Subnet (D1 user gate, 1 tTAO lock):**
   - `btcli -n test ... subnets create-cost`, then `subnets create`, then `hparams start --netuid N`.
   - Then `hparams set --name commit_reveal_period --value 2`.
   - Check with `hparams get --netuid N` that `immunity_period` is 5000 (spec §12: keep it, since 5000 > 2 × 360); report it if not.
   - Record N.
6. **Registration (user gate: 10 registrations, validator + 9 miners):**
   - The burn starts at 0.1 tTAO and grows ×1.26 per registration, decaying with a 360-block half-life (spec §12). Space the registrations out and run `subnets burn-cost N` before each one.
   - State the current burn × 10 as an upper estimate before starting, and stop if a single burn exceeds that estimate.
   - Register the validator first: `btcli -n test ... subnets register --netuid N --hotkey <name>` (with `-w ll-copy1` etc. for the separate-coldkey miners).
7. **Validator permit:** check `btcli -n test subnets metagraph N`. If `vali` has no permit, a stake is needed (**user gate**: state the amount).
8. **Env files:**
   - Copy the examples to `/root/ledgerline/env/*.env`, `chmod 600`.
   - The user types `LEDGERLINE_VLM_API_KEY` (D2).
9. **Axons:** `btcli -n test ... tx serve-axon --netuid N --ip <VPS public IP> --port <port>` for each miner, using that miner's own wallet (`-w ll-copy1 -H default` etc. for the separate-coldkey miners).
10. **Init + start:**
    - `ledgerline validator init` (with the validator env sourced).
    - Then copy the template to `/root/ledgerline/supervisord.conf`, `mkdir -p run logs`, start `supervisord -c …`, and check `supervisorctl -c … status`.
11. **Public leaderboard (D4 user gate):**
    - Port 8100 is only reachable from outside if the user opens it.
    - The validator reaches miners at the VPS's own public IP, which stays on the host, so no inbound firewall change is needed for scoring.
12. **Stop / roll back:**
    - `supervisorctl -c … stop all`.
    - Roll back by moving `app.prev` back into place; it touches nothing outside our dir.

- [ ] **Step 7: Run the tests and make sure they pass**

Run: `uv run pytest tests/test_deploy_kit.py -v && bash -n scripts/deploy_push.sh`
Expected: PASS, with no syntax errors.

- [ ] **Step 8: Commit**

```bash
git add deploy scripts/deploy_push.sh .gitignore pyproject.toml uv.lock tests/test_deploy_kit.py
git commit -m "chore: VPS deploy kit (venv supervisor, env templates, hashed lock, push script, runbook)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 20: Testnet bring-up and Checkpoint #2 evidence

This is the only task that spends tTAO or touches the VPS. Each step marked **GATE** stops for the user's explicit yes, with the amount or target named. Nothing is invented: `docs/checkpoint2.md` holds only values copied from real command output.

**Files:**
- Create: `scripts/check_ordering.py`
- Create: `docs/checkpoint2.md`
- Test: `tests/test_check_ordering.py`

**Interfaces:**
- Consumes:
  - the published log from Task 11 (`public/rounds/round-*.json.gz`, read with `read_log`, and `latest_published`);
  - a roles file `{"<hotkey ss58>": "vlm" | "vlm-b" | "baseline" | "random" | "prior" | "oversize" | "copy" | "perturb"}`.
- Produces: `check(log: dict, roles: dict[str, str]) -> list[str]`, the list of violated expectations (empty when OK). The CLI is `python scripts/check_ordering.py PUBLIC_DIR ROLES_JSON`; it prints a table and exits 1 on violations.
- Expectations (spec §9). The skills come from the log, which equals what the weights were computed from:
  - E1: `max(vlm, vlm-b) > 0`;
  - E2: every `random`, `prior`, `oversize` and `baseline` miner has skill `<` the lowest positive honest skill;
  - E3: `oversize == 0`;
  - E4: `copy` and `perturb` are each within 5% of `vlm`. Plan 2 pays copies like the original; Plan 3's clustering closes that gap. The check shows the problem honestly; it does not hide it.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_check_ordering.py
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "check_ordering", Path(__file__).resolve().parents[1] / "scripts" / "check_ordering.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

ROLES = {"a": "vlm", "b": "vlm-b", "c": "baseline", "d": "random", "e": "prior",
         "f": "oversize", "g": "copy", "h": "perturb"}


def log(**sk):
    return {"round": 7, "skills": sk}


def test_expected_ordering_passes():
    sk = dict(a=0.40, b=0.35, c=0.0, d=0.0, e=0.01, f=0.0, g=0.40, h=0.39)
    assert mod.check(log(**sk), ROLES) == []


def test_violations_are_named():
    sk = dict(a=0.40, b=0.35, c=0.0, d=0.5, e=0.0, f=0.1, g=0.20, h=0.40)
    v = mod.check(log(**sk), ROLES)
    assert any("E2" in x and "random" in x for x in v)
    assert any("E3" in x for x in v)
    assert any("E4" in x and "copy" in x for x in v)


def test_no_honest_skill_fails_e1():
    assert any("E1" in x for x in mod.check(log(a=0.0, b=0.0), {"a": "vlm", "b": "vlm-b"}))
```

- [ ] **Step 2: Run it to make sure it fails**

Run: `uv run pytest tests/test_check_ordering.py -v`
Expected: FAIL, because `scripts/check_ordering.py` does not exist.

- [ ] **Step 3: Implement**

```python
# scripts/check_ordering.py
"""Check the spec §9 ordering on the latest published round log."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HONEST = ("vlm", "vlm-b")
FLOOR = ("random", "prior", "oversize", "baseline")


def check(log: dict, roles: dict[str, str]) -> list[str]:
    sk = log.get("skills", {})
    by_role: dict[str, list[float]] = {}
    for hk, role in roles.items():
        by_role.setdefault(role, []).append(float(sk.get(hk, 0.0)))
    out = []
    honest = [s for r in HONEST for s in by_role.get(r, [])]
    if not honest or max(honest) <= 0:
        out.append("E1: no honest miner has positive skill")
        return out
    low = min(s for s in honest if s > 0)
    for role in FLOOR:
        for s in by_role.get(role, []):
            if s >= low:
                out.append(f"E2: {role} skill {s:.4f} >= lowest honest {low:.4f}")
    if any(s != 0.0 for s in by_role.get("oversize", [])):
        out.append("E3: oversize has non-zero skill")
    ref = max(by_role.get("vlm", [0.0]))
    for role in ("copy", "perturb"):
        for s in by_role.get(role, []):
            if ref > 0 and abs(s - ref) > 0.05 * ref:
                out.append(f"E4: {role} skill {s:.4f} differs from vlm {ref:.4f} by > 5%")
    return out


def main(argv: list[str]) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from ledgerline.validator.logs import latest_published

    public, roles_path = Path(argv[1]), Path(argv[2])
    log = latest_published(public)
    if log is None:
        print("no published round yet")
        return 1
    roles = json.loads(roles_path.read_text())
    print(f"round {log['round']} (end block {log['end_block']})")
    for hk, role in sorted(roles.items(), key=lambda kv: kv[1]):
        print(f"  {role:9s} {hk}  skill={log['skills'].get(hk, 0.0):.4f}")
    problems = check(log, roles)
    for p in problems:
        print("VIOLATION", p)
    print("OK" if not problems else f"{len(problems)} violation(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
```

- [ ] **Step 4: Run the tests and commit**

Run: `uv run pytest tests/test_check_ordering.py -v && uv run pytest`
Expected: PASS, full suite green.

```bash
git add scripts/check_ordering.py tests/test_check_ordering.py
git commit -m "feat: ordering check for published round logs (spec §9 expectations)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 5: Bring up the testnet, following `deploy/README.md` steps 1–12 in order**

Each **GATE** is a stop. Ask in one message: the action, the target and the amount. Then wait.
- Step 1 preflight: report the numbers. Stop if RAM is under 3 GB or any port is taken.
- Step 3 Playwright: a missing library is a **GATE** (apt).
- Step 4: **GATE**: 7 new hotkeys under the existing testnet coldkey, and 3 new coldkeys (`ll-copy1`, `ll-copy2`, `ll-perturb`). Funding them is another **GATE**, with the amounts.
- Step 5: **GATE D1**. Show `subnets create-cost` output first.
- Step 6: **GATE**. Show `burn-cost`, then the × 10 estimate; registrations are spaced out.
- Step 7: **GATE** only if a stake is needed.
- Step 8: **GATE D2**. The user types the API key on the VPS; it is never pasted into this chat.
- Step 11: **GATE D4**.

- [ ] **Step 6: Verify on chain and in the logs (read-only)**

```bash
ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/validator.env && HOME=/root/ledgerline/home .venv/bin/ledgerline chain-info'
ssh ledgerline-vps 'ls /root/ledgerline/data/rounds | tail -3; ls /root/ledgerline/public/rounds | tail -3'
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf status'
```

Expected:
- every miner has `axon=<public ip>:<port>`;
- rounds are accumulating;
- all 11 programs are `RUNNING`;
- after 2 tempos (2 × 360 blocks ≈ 2.4 h) the first logs are published.

Then, on the VPS, write `/root/ledgerline/roles.json` (hotkey ss58 → role, from `btcli wallet list`) and run:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/python app/scripts/check_ordering.py public roles.json'
```

Expected: E1–E3 OK. E4 OK as well; that copies are paid like the original is the Plan 3 problem, shown honestly. If anything else fails, debug with superpowers:systematic-debugging before going on.

- [ ] **Step 7: Write `docs/checkpoint2.md` from real outputs only**

Sections:
- **Subnet:** netuid, creation extrinsic (block hash and extrinsic id from btcli output), and hyperparameters (`chain-info` output).
- **Nodes:** uid → role → hotkey (public) → axon port.
- **Rounds:** the first round index, the latest round, any missed rounds, and the commit receipts (block hash, extrinsic id) for 3 sample rounds, copied from the logs' `commit` fields.
- **Weights:** 2 sample `weights` entries (status, u16, receipt).
- **Ordering:** the verbatim `check_ordering.py` output.
- **Published artifacts:** the leaderboard URL if D4 was approved; otherwise "local only" plus the file list.
- **Known gaps (deferred to Plan 3):** the table below.

Any value not yet observed is written as "pending (not yet observed)", never estimated.

- [ ] **Step 8: Commit the evidence**

```bash
git add docs/checkpoint2.md
git commit -m "docs: Checkpoint #2 evidence from the live testnet subnet

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Deferred to Plan 3 (and why it is safe to defer)

| Item | Spec | Why it can wait until after Checkpoint #2 |
|---|---|---|
| Copy clusters + 40% winner pool | §6.2 | Plan 2 shows the copy problem honestly (E4); clustering changes payouts, not the plumbing. |
| `ledgerline recompute` (replay a published log into the same weights) | §7 | Logs already carry the seed, the chain value, the per-document results and the post-state, which is everything recompute needs. |
| Photo anchors (`v2-syn-photo` formula) | §4.4 | `formula` is logged per round, so the switch is visible and versioned. |
| Simulator (honest/adversarial population at scale) | §10 | The e2e test (Task 17) covers correctness; the simulator is about economics. |
| Gateway (paid public API in front of miners) | §11 | Not needed for the subnet to function. |
| Miner trust by permit + stake (`Authorizer(min_stake=…)`), refreshed from the metagraph | §3.3 | Implemented and tested in Task 12, but the CLI wires allowlists only: one validator for now. |
| Re-anchoring when the hash chain runs out | §4.1 | 10,000 rounds × ~10 min ≈ 69 days, longer than the hackathon. `ChainExhausted` stops the loop loudly. |
| Supervisor start on VPS reboot | ops | Needs a crontab entry on a shared host: a user decision. |
| TLS for miner endpoints | §3 | Requests are signed and responses are signed; TLS adds confidentiality, not integrity. |
