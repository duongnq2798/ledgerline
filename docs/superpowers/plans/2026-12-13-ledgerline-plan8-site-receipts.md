# Ledgerline Plan 8: site receipts upgrade, Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the public site show the product, the proof and the mechanism working in a judge's first three minutes. The home page gets a real invoice "receipt" hero, the leaderboard is grouped by cluster with shares and roles, and `/verify` runs a one-line command.

**Architecture:** There are three Python pieces:
- a `ledgerline verify` subcommand that downloads the published window and calls the existing `cmd_recompute`;
- `weights_round` in the VPS `leaderboard.json`;
- a script that regenerates one round's documents from its logged seed and writes static JSON and an image into `site/`.

On top of these, the Next.js site gets an extended brand system: a section head, a status chip, one-line provenance, a framed command block and a one-row header. The home, leaderboard and verify pages are rebuilt on it. New pure TypeScript functions do the cluster grouping, shares and parsing.

**Tech Stack:** Python 3.12 (httpx, argparse, Pillow, Playwright Chromium via the existing generator), pytest, ruff. Next.js 16 App Router, React 19, CSS modules, vitest. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-13-ledgerline-site-receipts-design.md` (approved 2026-12-13). The parent site spec is `docs/superpowers/specs/2026-12-11-ledgerline-site-design.md`. The critique findings F1-F28 are in `.impeccable/critique/2026-12-12T16-46-50Z__site-app-page-tsx.md`.

## Plan-time decisions
- **Spec correction (specimen image).** Generated documents pass through `augment()`, and their bytes depend on the Chromium build, which is why recompute skips `images`. The specimen therefore claims "regenerated from round N's logged seed with the round's generator". It says "byte-identical to the image the miners received" only when the regenerated `image_sha256` equals the logged one. The script records which case holds (`image_matches_log`). `truth_sha256` must always match, or the script fails.
- **Spec correction (field display).** The receipt shows the raw values the miner returned and the raw truth values, not the scorer's canonical forms (`ledgerline/score/fingerprint.canonical_value` casefolds and strips, which reads worse to a person). The ✓/✗ and the scores come from the logged `field_values`, so nothing is re-scored on the site.
- **Stamp links.** Every `<Stamp>` that speaks about a round other than the page it is on gets `href`. The stamp on `/rounds/[i]` stays unlinked, because it is already on that round's page.
- **Roles mapping.** Roles come from a committed `site/content/roles.json` (hotkey → role). The specimen script builds it from a published log's miner axon ports, mapped through the program table in `deploy/supervisord.conf.template`:
  - 8091 `honest VLM`;
  - 8092 `honest VLM-b`;
  - 8093 `floor: baseline`;
  - 8094 `floor: random`;
  - 8095 `floor: prior`;
  - 8096 `floor: oversize`;
  - 8097 and 8098 `exact copy`;
  - 8099 `perturbed copy`;
  - 8102 `noisy copy`.

  The site never guesses a role.
- **`weights_round` is computed by the leaderboard writer by scanning back through published logs.** No round-log field changes, so recompute and state hashes are untouched.
- **The verify transcript is captured by the controller, not an implementer.** The capture runs on the VPS from a temporary `git archive` of the branch, with the existing venv, `--chain`, in a fresh directory under `/root/ledgerline/home/`. The controller commits it as `site/content/verify-transcript.txt` before Task 8 is dispatched. Implementers never ssh.
- **Rounds for the share story:** 132 (before the link) and 135 (after), the first two weight-set rounds around the round-133 link. The specimen round is 135, so the receipt shows the round where `noisy` is already in `vlm`'s cluster.

## Global Constraints
- Python 3.12, `PYTHONUTF8=1 uv run --offline pytest -p no:cacheprovider` and `uv run --offline ruff check .` stay green. CI runs both.
- Site: `cd site && npm ci` (once), `npm test`, `npm run typecheck`, `npm run build`, `npm run contrast` and `node scripts/js-budget.mjs <page> 90` for index, leaderboard and verify all pass. Node ≥ 24.
- No change to scoring, rounds, round logs, recompute behaviour, the gateway, or the formulas. Every published round must recompute exactly as before.
- No new runtime or npm dependencies. No analytics or third-party scripts.
- Every number on screen comes from a published log, the live VPS files, committed JSON produced by a script from published logs, or a fact-checked repo document (`README.md`, `docs/pitch.md`, `docs/evidence/**`). Items not built are labelled "(planned)".
- Brand:
  - Tokens and the three faces are unchanged (`site/app/globals.css`).
  - Instrument Serif is used in its regular weight, never italic.
  - The stamp is only used for real verdicts, and is always a link to its round.
  - Inter is for body text. Key figures are serif or mono.
- Accessibility:
  - AA contrast.
  - Verdicts carry words or glyphs, never colour alone.
  - Visible focus.
  - `prefers-reduced-motion` shows final states at once.
  - Copy buttons keep their `aria-label`.
- Copy:
  - plain, specific English;
  - no em-dash runs;
  - no marketing words ("revolutionary", "AI-powered", "seamless");
  - text measure `max-width: 68ch` in content columns.
- Security: never print or commit secrets, env files, mnemonics or API keys; never open `ops/`; no ssh; no chain transactions; never call `/v1/extract`.
- Commits: stage files by name. Messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Branch `feat/site-receipts`; do not push.

## Review Focus
- **The verify download set and sha checks.** A judge on a slow or flaky network, or with a tampered mirror, must get a clear error and exit 2, never a silent MATCH on partial data. Tests: sha mismatch, missing file (404), and an index with no `sha256` for a round (warn and continue). Owned by Task 1.
- **Leaderboard grouping when the data shifts.** Possible inputs: rows with `weight_u16` null; all weights null; a cluster whose members have different `winner_pool` flags; singletons with `cluster` null. Shares must still sum to 100% over the weighted rows, and no row may disappear. Tests in Task 4.
- **Committed JSON going stale or malformed.** A missing or bad `specimen.json`, `share-story.json` or `roles.json` must fail the build or the test, never render an empty receipt. Tests in Task 4 (parse) and Task 6 (build-time import).
- **Mobile at 375 px.** The hero CTA must be in the first viewport, the header must stay on one row, and the specimen table must not overflow the page. Checked in Task 5 (header) and Task 6 (hero) with the screenshot step.
- **VPS down or stale while committed data renders.** The home page must still show the specimen and the share story, labelled with their rounds, while the live parts show their existing down or stale states. Covered by existing `VpsDown` paths; a Task 6 test renders the page data builders with a failed fetch.

---

### Task 1: `ledgerline verify` subcommand

**Files:**
- Create: `ledgerline/verify.py`
- Modify: `ledgerline/cli.py` (add the `verify` parser next to `recompute`, around line 726, plus `cmd_verify`)
- Test: `tests/test_cli_verify.py`

**Interfaces:**
- Consumes:
  - `ledgerline.selfcheck.needed(i: int, rounds: Sequence[int]) -> list[int]`;
  - `ledgerline.validator.logs.log_name(i: int) -> str`;
  - `ledgerline.cli.cmd_recompute(args: argparse.Namespace) -> int` (uses `public`, `round`, `chain`, `what_if`, `skip_signatures`, `network`, `netuid`).
- Produces:
  - `ledgerline.verify.DEFAULT_PUBLIC_URL = "https://ledgerline-subnet.vercel.app/data"`;
  - `fetch_window(public_url: str, dest: Path, round_: int | None, *, client: httpx.Client | None = None) -> int` (returns the round to verify);
  - `class FetchError(Exception)`;
  - CLI `ledgerline verify [--round N] [--public-url URL] [--chain] [--network NET] [--netuid ID] [--skip-signatures] [--keep DIR]`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_cli_verify.py
import gzip
import hashlib
import json
from pathlib import Path

import httpx
import pytest

from ledgerline import verify as v


def _tree(rounds, bad=None, missing=None, nosha=None):
    """In-memory published tree: {path: bytes}. Round bodies are tiny gz JSON blobs."""
    files, index = {}, {}
    for r in rounds:
        body = gzip.compress(json.dumps({"round": r}).encode(), mtime=0)
        name = f"rounds/round-{r:06d}.json.gz"
        if r != missing:
            files[name] = b"tampered" if r == bad else body
        entry = {"end_block": 1000 + r}
        if r != nosha:
            entry["sha256"] = hashlib.sha256(body).hexdigest()
        index[str(r)] = entry
    files["rounds/index.json"] = json.dumps(index).encode()
    return files


def _client(files):
    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path.split("/data/", 1)[-1]
        return httpx.Response(200, content=files[path]) if path in files else httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(handler))


URL = "https://example.test/data"


def test_downloads_the_window_and_returns_newest(tmp_path):
    files = _tree(range(1, 61))
    i = v.fetch_window(URL, tmp_path, None, client=_client(files))
    assert i == 60
    got = sorted(p.name for p in (tmp_path / "rounds").glob("round-*.json.gz"))
    assert got == [f"round-{r:06d}.json.gz" for r in range(11, 61)]  # (60-50, 60]
    assert (tmp_path / "rounds" / "index.json").exists()


def test_window_includes_next_round_when_published(tmp_path):
    files = _tree(range(1, 61))
    v.fetch_window(URL, tmp_path, 55, client=_client(files))
    names = {p.name for p in (tmp_path / "rounds").glob("round-*.json.gz")}
    assert "round-000056.json.gz" in names and "round-000006.json.gz" in names
    assert "round-000005.json.gz" not in names


def test_sha_mismatch_raises(tmp_path):
    with pytest.raises(v.FetchError, match="sha256"):
        v.fetch_window(URL, tmp_path, 60, client=_client(_tree(range(1, 61), bad=59)))


def test_missing_file_raises(tmp_path):
    with pytest.raises(v.FetchError, match="404"):
        v.fetch_window(URL, tmp_path, 60, client=_client(_tree(range(1, 61), missing=58)))


def test_round_not_published_raises(tmp_path):
    with pytest.raises(v.FetchError, match="not published"):
        v.fetch_window(URL, tmp_path, 99, client=_client(_tree(range(1, 61))))


def test_index_without_sha_warns_and_continues(tmp_path, capsys):
    v.fetch_window(URL, tmp_path, 60, client=_client(_tree(range(1, 61), nosha=57)))
    assert "no sha256 for round 57" in capsys.readouterr().err


def test_refuses_plain_http_except_localhost():
    with pytest.raises(v.FetchError, match="https"):
        v.check_url("http://example.com/data")
    v.check_url("http://127.0.0.1:8100")
    v.check_url("http://localhost:8100")
    v.check_url("https://ledgerline-subnet.vercel.app/data")


def test_cmd_verify_calls_recompute_with_downloaded_dir(tmp_path, monkeypatch):
    from ledgerline import cli

    files = _tree(range(1, 61))
    monkeypatch.setattr(v, "_default_client", lambda: _client(files))
    seen = {}

    def fake_recompute(args):
        seen.update(vars(args))
        seen["listed"] = sorted(p.name for p in (Path(args.public) / "rounds").glob("*.gz"))
        return 0

    monkeypatch.setattr(cli, "cmd_recompute", fake_recompute)
    keep = tmp_path / "keep"
    code = cli.main(["verify", "--round", "60", "--public-url", URL, "--keep", str(keep),
                     "--skip-signatures"])
    assert code == 0
    assert seen["round"] == 60 and seen["public"] == str(keep) and seen["skip_signatures"] is True
    assert seen["chain"] is False and seen["what_if"] is None
    assert len(seen["listed"]) == 50 and keep.exists()


def test_cmd_verify_temp_dir_is_removed(tmp_path, monkeypatch):
    from ledgerline import cli

    files = _tree(range(1, 61))
    monkeypatch.setattr(v, "_default_client", lambda: _client(files))
    dirs = []
    monkeypatch.setattr(cli, "cmd_recompute", lambda a: dirs.append(Path(a.public)) or 0)
    assert cli.main(["verify", "--public-url", URL, "--skip-signatures"]) == 0
    assert dirs and not dirs[0].exists()


def test_cmd_verify_falls_back_to_skip_signatures_without_bittensor(monkeypatch, capsys):
    from ledgerline import cli

    files = _tree(range(1, 61))
    monkeypatch.setattr(v, "_default_client", lambda: _client(files))
    monkeypatch.setattr(v, "signatures_available", lambda: False)
    seen = {}
    monkeypatch.setattr(cli, "cmd_recompute", lambda a: seen.update(vars(a)) or 0)
    assert cli.main(["verify", "--public-url", URL]) == 0
    assert seen["skip_signatures"] is True
    assert "signatures taken from the log" in capsys.readouterr().out


def test_cmd_verify_fetch_error_exits_2(monkeypatch, capsys):
    from ledgerline import cli

    monkeypatch.setattr(v, "_default_client", lambda: _client(_tree(range(1, 61), bad=60)))
    assert cli.main(["verify", "--public-url", URL, "--skip-signatures"]) == 2
    assert "sha256" in capsys.readouterr().err
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `PYTHONUTF8=1 uv run --offline pytest -p no:cacheprovider tests/test_cli_verify.py -q`
Expected: FAIL (`ModuleNotFoundError: ledgerline.verify`).

- [ ] **Step 3: Implement `ledgerline/verify.py`**

```python
"""`ledgerline verify`: download a published round's window from the public site and recompute
it with the same code as `ledgerline recompute` (spec Plan 8 §5). Nothing is written outside
the temporary (or --keep) directory."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .selfcheck import needed
from .validator.logs import log_name

DEFAULT_PUBLIC_URL = "https://ledgerline-subnet.vercel.app/data"
TIMEOUT_S = 30.0
RETRIES = 3


class FetchError(Exception):
    pass


def check_url(url: str) -> None:
    u = urlsplit(url)
    if u.scheme == "https" or (u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1")):
        return
    raise FetchError(f"refusing {url}: use https (http only for localhost)")


def signatures_available() -> bool:
    return sys.platform != "win32" and importlib.util.find_spec("bittensor") is not None


def _default_client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT_S, follow_redirects=True)


def _get(client: httpx.Client, url: str) -> bytes:
    last = ""
    for attempt in range(RETRIES):
        try:
            r = client.get(url)
        except httpx.TransportError as e:
            last = f"{type(e).__name__}"
        else:
            if r.status_code == 200:
                return r.content
            if r.status_code < 500:
                raise FetchError(f"{url}: HTTP {r.status_code}")
            last = f"HTTP {r.status_code}"
        time.sleep(0.5 * 2**attempt)
    raise FetchError(f"{url}: {last} after {RETRIES} attempts")


def fetch_window(public_url: str, dest: Path, round_: int | None, *,
                 client: httpx.Client | None = None) -> int:
    """Download rounds/index.json and the logs a recompute of `round_` reads into `dest`;
    return the round. Raises FetchError on any HTTP error or sha256 mismatch."""
    check_url(public_url)
    base = public_url.rstrip("/")
    c = client or _default_client()
    rounds_dir = Path(dest) / "rounds"
    rounds_dir.mkdir(parents=True, exist_ok=True)
    raw = _get(c, f"{base}/rounds/index.json")
    try:
        index = json.loads(raw)
        rounds = sorted(int(k) for k in index)
    except (ValueError, TypeError) as e:
        raise FetchError(f"rounds/index.json is not a round index: {type(e).__name__}") from e
    if not rounds:
        raise FetchError("no published round yet")
    i = rounds[-1] if round_ is None else round_
    if i not in rounds:
        raise FetchError(f"round {i} is not published (newest is {rounds[-1]})")
    (rounds_dir / "index.json").write_bytes(raw)
    for j in needed(i, rounds):
        body = _get(c, f"{base}/rounds/{log_name(j)}")
        want = (index.get(str(j)) or {}).get("sha256")
        if want is None:
            print(f"warning: no sha256 for round {j} in index.json; not checked", file=sys.stderr)
        elif hashlib.sha256(body).hexdigest() != want:
            raise FetchError(f"round {j}: sha256 does not match rounds/index.json")
        (rounds_dir / log_name(j)).write_bytes(body)
    return i


def describe(i: int, rounds: Sequence[int]) -> str:
    js = needed(i, rounds)
    return f"rounds {js[0]}..{js[-1]} ({len(js)} files)" if js else "no files"
```

- [ ] **Step 4: Add the CLI parser and `cmd_verify` in `ledgerline/cli.py`**

Add next to the `recompute` parser:

```python
    vf = sub.add_parser("verify", help="download a published round from the public site and "
                                       "recompute it (one command, no checkout needed)")
    vf.add_argument("--round", type=int, help="round index (default: newest published)")
    vf.add_argument("--public-url", default=None,
                    help="where the published rounds are (default "
                         "https://ledgerline-subnet.vercel.app/data)")
    vf.add_argument("--chain", action="store_true", help="also check against the chain "
                                                         "(read-only, no wallet)")
    vf.add_argument("--network", help="--chain: network (default test)")
    vf.add_argument("--netuid", type=_netuid_arg, help="--chain: subnet (default 697)")
    vf.add_argument("--skip-signatures", action="store_true",
                    help="take signature outcomes from the log (automatic on Windows)")
    vf.add_argument("--keep", help="download into this directory and keep it")
    vf.set_defaults(fn=cmd_verify)
```

And the handler near `cmd_recompute`:

```python
def cmd_verify(args: argparse.Namespace) -> int:
    """Download the window for one published round and run `cmd_recompute` on it."""
    import shutil
    import tempfile

    from . import verify as v

    url = args.public_url or v.DEFAULT_PUBLIC_URL
    skip = args.skip_signatures
    if not skip and not v.signatures_available():
        skip = True
        print("note: sr25519 verification needs bittensor on Linux/macOS; signatures taken "
              "from the log (--skip-signatures)")
    tmp = None
    dest = Path(args.keep) if args.keep else Path(tmp := tempfile.mkdtemp(prefix="ledgerline-"))
    try:
        try:
            i = v.fetch_window(url, dest, args.round, client=v._default_client())
        except v.FetchError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        print(f"downloaded round {i} and its window from {url}")
        ns = argparse.Namespace(public=str(dest), round=i, chain=args.chain, what_if=None,
                                skip_signatures=skip, network=args.network, netuid=args.netuid)
        return cmd_recompute(ns)
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
```

Read the `recompute` parser before writing the Namespace: give it every attribute `cmd_recompute` and `_read_chain` read (at least `public`, `round`, `chain`, `what_if`, `skip_signatures`, `network`, `netuid`), with the parser's defaults for any others.

Note: the tests monkeypatch `cli.cmd_recompute`. Call it through the module global as written; do not bind it at import time.

- [ ] **Step 5: Run the tests, then ruff**

Run: `PYTHONUTF8=1 uv run --offline pytest -p no:cacheprovider tests/test_cli_verify.py -q`, then `uv run --offline ruff check .`
Expected: all pass; ruff clean.

- [ ] **Step 6: Live smoke run (read-only, Windows-safe)**

Run: `PYTHONUTF8=1 uv run --offline ledgerline verify --skip-signatures`
Expected: "downloaded round N …", recompute check lines, and a final `MATCH`. Paste the last 5 lines into the report. If the network is unreachable, say so and skip this step.

- [ ] **Step 7: Commit**

```bash
git add ledgerline/verify.py ledgerline/cli.py tests/test_cli_verify.py
git commit -m "feat: ledgerline verify, one command to download and recompute a published round"
```

---

### Task 2: `weights_round` in `leaderboard.json`

**Files:**
- Modify: `ledgerline/validator/logs.py` (`write_leaderboard`, ~line 230; add `weights_round`)
- Test: `tests/validator/test_logs.py` (append)

**Interfaces:**
- Consumes: `chain_weights(log) -> tuple[dict[str,int] | None, str]`, `ON_CHAIN`, `load_index`, `read_log`, `log_name` (all in `ledgerline/validator/logs.py`).
- Produces:
  - `weights_round(public_dir: Path, log: dict, vector: dict[str,int] | None, *, max_back: int = 64) -> int | None`;
  - the `leaderboard.json` key `"weights_round"` (int or null), which the site reads in Task 4.

- [ ] **Step 1: Write the failing tests**

Read the existing helpers in `tests/validator/test_logs.py` that write a published tree (search for `write_leaderboard` or `latest_published` tests) and reuse them. Write tests that build published logs whose `weights` blocks are:

1. Round 10 `{"status": "set", "receipt": {...}, "u16": {"1": 65535}}`, round 11 `{"status": "not_due", "last_set_u16": {"1": 65535}}` → `weights_round == 10` for the leaderboard at round 11.
2. The newest log itself is `set` with a receipt → `weights_round` equals the newest round.
3. `not_due` with `last_set_unconfirmed: true` → the vector is None → `weights_round is None`.
4. No set round within `max_back` logs → `None`.
5. A set round whose `u16` differs from the shown vector (an older set) is skipped; the newest matching one is returned.
6. `write_leaderboard` output JSON contains `"weights_round"`. Existing keys (`round`, `weights_status`, `rows`) are unchanged.

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONUTF8=1 uv run --offline pytest -p no:cacheprovider tests/validator/test_logs.py -q -k weights_round`
Expected: FAIL (`weights_round` not defined).

- [ ] **Step 3: Implement**

```python
def weights_round(public_dir: Path, log: dict[str, Any], vector: dict[str, int] | None, *,
                  max_back: int = 64) -> int | None:
    """The newest published round, at or before `log`'s round, whose set_weights call reached
    the chain with a receipt and whose u16 vector equals `vector` (the one the leaderboard
    shows). None when `vector` is None or no such round is within `max_back` published logs.
    Reads published logs only; no round-log field is added."""
    if vector is None:
        return None
    rounds_dir = Path(public_dir) / "rounds"
    index = load_index(rounds_dir)
    upto = int(log["round"])
    candidates = sorted((int(k) for k in index if int(k) <= upto), reverse=True)[:max_back]
    for r in candidates:
        lg = log if r == upto else read_log(rounds_dir / log_name(r))
        w = lg.get("weights") or {}
        if (str(w.get("status")) in ON_CHAIN and w.get("receipt")
                and dict(w.get("u16") or {}) == vector):
            return r
    return None
```

In `write_leaderboard`, after `vector, weights_status = chain_weights(log)`:

```python
    wr = weights_round(public_dir, log, vector)
```

Then add `"weights_round": wr` to the `canonical_json({...})` dict. In the HTML page's weights sentence, append `f" Weights set at round {wr}."` when `wr` is not None and differs from `log["round"]`.

Check `load_index`'s real signature: it takes the rounds directory or the public directory. Pass what it expects. Check that the `u16` keys in `chain_weights` and in logs are strings, and compare like with like.

- [ ] **Step 4: Run the tests and the leaderboard/loop suites**

Run: `PYTHONUTF8=1 uv run --offline pytest -p no:cacheprovider tests/validator/test_logs.py tests/validator/test_loop.py -q`, then `uv run --offline ruff check .`
Expected: PASS; ruff clean.

- [ ] **Step 5: Commit**

```bash
git add ledgerline/validator/logs.py tests/validator/test_logs.py
git commit -m "feat: leaderboard.json weights_round (the round whose vector the weights column shows)"
```

---

### Task 3: specimen, share-story and roles generator

**Files:**
- Create: `scripts/site_specimen.py`
- Create (generated, committed): `site/content/specimen.json`, `site/content/share-story.json`, `site/content/roles.json`, `site/public/specimen/round-000135-doc-K.webp`
- Test: `tests/test_site_specimen.py`

**Interfaces:**
- Consumes:
  - `ledgerline.gen.round.render_round(seed: bytes, renderer, k=8) -> list[RenderedDoc]`, where `RenderedDoc` has `doc_id`, `plan`, `truth`, `image`, `mime`, `image_sha256`, `truth_sha256`;
  - `ledgerline.gen.render.Renderer`, a context-managed Chromium renderer (read its `__init__`, `__enter__`/`close` usage in `ledgerline/gen/render.py` and follow how `ledgerline/validator` or `anchors` use it);
  - `ledgerline.verify.fetch_window` (Task 1) for downloads.
- Produces (pure, tested):
  - `choose_doc(results: list[dict]) -> int` (index into the round's docs);
  - `field_rows(result: dict, truth: dict, answer: dict) -> list[dict]`;
  - `share_story(before: dict, after: dict, roles: dict[str, str]) -> dict`;
  - `roles_from_log(log: dict, port_roles: dict[int, str]) -> dict[str, str]`.
- Produces (files, consumed by Task 4): JSON shapes exactly as below.

`site/content/specimen.json`:
```json
{
  "round": 135, "doc_index": 3, "doc_count": 8, "doc_id": "…", "schema_id": "commercial_invoice.v1",
  "truth_sha256": "…", "image": "/specimen/round-000135-doc-3.webp", "image_width": 1200,
  "image_height": 1553, "image_matches_log": false,
  "miner": {"uid": 11, "hotkey": "5…", "role": "honest VLM"},
  "doc_score": 0.9583,
  "fields": [{"name": "invoice_number", "miner": "INV/26/58478", "truth": "INV/26/58478", "score": 1.0}],
  "flow": {"seed_prefix": "061a1fa3", "drand_round": 34759908, "miners": 10, "log_sha256_prefix": "2e2e9f12"},
  "generated_at": "2026-12-13T00:00:00Z",
  "command": "uv run --offline python scripts/site_specimen.py --round 135"
}
```

`site/content/share-story.json`:
```json
{
  "before": {"round": 132, "operator_share": 0.807, "vlm_b_share": 0.194, "noisy_linked": false,
             "rows": [{"hotkey": "5…", "role": "noisy copy", "share": 0.199, "cluster": 3}]},
  "after":  {"round": 135, "operator_share": 0.710, "vlm_b_share": 0.291, "noisy_linked": true,
             "rows": [...]},
  "command": "uv run --offline python scripts/site_specimen.py --round 135 --before 132 --after 135"
}
```

`site/content/roles.json`: `{"5…hotkey": "honest VLM", …}`, one entry per demo-fleet hotkey present in the specimen round's log.

Definitions:
- `share` is the miner's weight in `payout.weights` divided by the sum over the round.
- `operator_share` is the summed share of every hotkey whose role is `honest VLM`, `exact copy`, `perturbed copy` or `noisy copy`. They are one operator by construction: they all relay or copy `vlm`.
- `vlm_b_share` is the share of the `honest VLM-b` hotkey.
- `noisy_linked` is true when the noisy hotkey shares a cluster with the honest VLM in that round's `clusters.clusters`.

- [ ] **Step 1: Write the failing tests for the pure functions**

```python
# tests/test_site_specimen.py
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "site_specimen", Path(__file__).resolve().parents[1] / "scripts" / "site_specimen.py")
sp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sp)

PORTS = {8091: "honest VLM", 8092: "honest VLM-b", 8097: "exact copy", 8102: "noisy copy"}


def _log(weights, clusters, axons):
    return {"payout": {"weights": weights}, "clusters": {"clusters": clusters},
            "miners": [{"hotkey": h, "axon": f"1.2.3.4:{p}"} for h, p in axons.items()]}


def test_roles_from_log_maps_ports_and_skips_unknown():
    log = _log({}, [], {"A": 8091, "B": 8092, "C": 8097, "Z": 9999})
    assert sp.roles_from_log(log, PORTS) == {"A": "honest VLM", "B": "honest VLM-b",
                                             "C": "exact copy"}


def test_choose_doc_prefers_mixed_right_and_wrong():
    results = [
        {"field_values": {f"f{i}": 1.0 for i in range(9)}},                    # all right
        {"field_values": {**{f"f{i}": 1.0 for i in range(6)}, "x": 0.0}},     # mixed
        {"field_values": {"a": 0.0, "b": 0.0}},
    ]
    assert sp.choose_doc(results) == 1


def test_choose_doc_falls_back_to_most_fields():
    results = [{"field_values": {"a": 1.0}}, {"field_values": {"a": 1.0, "b": 1.0, "c": 1.0}}]
    assert sp.choose_doc(results) == 1


def test_field_rows_use_logged_scores_and_display_values():
    result = {"field_values": {"invoice_number": 1.0, "seller.name": 0.0}}
    truth = {"invoice_number": "INV-1", "seller": {"name": "Harbor Ltd."}}
    answer = {"invoice_number": "INV-1", "seller": {"name": None}}
    rows = sp.field_rows(result, truth, answer)
    assert rows == [
        {"name": "invoice_number", "miner": "INV-1", "truth": "INV-1", "score": 1.0},
        {"name": "seller.name", "miner": None, "truth": "Harbor Ltd.", "score": 0.0},
    ]


def test_share_story_totals():
    roles = {"V": "honest VLM", "C": "exact copy", "N": "noisy copy", "B": "honest VLM-b"}
    before = _log({"V": 30, "C": 30, "N": 20, "B": 20}, [["V", "C"], ["N"], ["B"]],
                  {"V": 8091, "C": 8097, "N": 8102, "B": 8092})
    before["round"] = 132
    after = _log({"V": 25, "C": 25, "N": 20, "B": 30}, [["V", "C", "N"], ["B"]],
                 {"V": 8091, "C": 8097, "N": 8102, "B": 8092})
    after["round"] = 135
    s = sp.share_story(before, after, roles)
    assert s["before"]["round"] == 132 and s["before"]["operator_share"] == 0.8
    assert s["before"]["vlm_b_share"] == 0.2 and s["before"]["noisy_linked"] is False
    assert s["after"]["operator_share"] == 0.7 and s["after"]["noisy_linked"] is True
    assert abs(sum(r["share"] for r in s["after"]["rows"]) - 1.0) < 1e-9
```

- [ ] **Step 2: Run them to verify they fail**

Run: `PYTHONUTF8=1 uv run --offline pytest -p no:cacheprovider tests/test_site_specimen.py -q`
Expected: FAIL (the script does not exist).

- [ ] **Step 3: Implement `scripts/site_specimen.py`**

The script has three parts.

**Pure functions** (as tested):
- `roles_from_log`: reads the port from `axon.rsplit(":", 1)[1]`.
- `choose_doc`: the first result with at least one field below 1.0 and at least five at 1.0. Otherwise the one with the most fields.
- `field_rows`: iterates `result["field_values"]` in key order. It resolves dotted names against nested dicts for both truth and answer (`a.b` reads `d["a"]["b"]`; a missing key gives None). Display values are the raw values (see Plan-time decisions): `str(v)` for non-None scalars, `None` for missing, and `json.dumps` for lists/dicts. Values are never truncated in the JSON.
- `share_story`: rounds shares to 3 decimals in `operator_share` and `vlm_b_share`. Row shares are kept at full precision in `rows`.

**`PORT_ROLES` constant:** the eleven-port mapping from Plan-time decisions. Add a comment pointing at `deploy/supervisord.conf.template`.

**`main()` with argparse:** `--round` (default 135), `--before` (132), `--after` (135), `--public-url` (default `ledgerline.verify.DEFAULT_PUBLIC_URL`), `--doc` (optional override), `--out-site` (default `site`). It:
1. Calls `fetch_window` into a temp dir for `--round`. Fetches `--before` and `--after` logs too (reuse `fetch_window`, or download with the same client and sha check).
2. Reads round logs with `ledgerline.validator.logs.read_log`.
3. Finds the honest VLM miner through `roles_from_log` (role `honest VLM`) and its `results`. Picks the doc with `choose_doc` unless `--doc` is given.
4. Regenerates the round with `render_round(bytes.fromhex(log["seed"]), renderer)`. Asserts every `truth_sha256` equals `log["docs"][k]["truth_sha256"]` (exit 1 with a clear message otherwise). Sets `image_matches_log = (rd.image_sha256 == log["docs"][k]["image_sha256"])`.
5. Decodes the miner's answer: `json.loads(base64.b64decode(result["body_b64"]))["result"]`.
6. Converts the image to WebP with Pillow: width ≤ 1200, quality stepping 80 → 50 until ≤ 180 KB. Writes to `site/public/specimen/round-{round:06d}-doc-{k}.webp`. Removes any older `round-*-doc-*.webp` in that folder.
7. Writes the three JSON files with `json.dumps(..., indent=2, ensure_ascii=False) + "\n"`:
   - `doc_score` is the result's `score` rounded to 4 decimals;
   - `flow` takes `seed[:8]`, `drand_round`, `len(log["miners"])` and the round's sha256 prefix from `index.json`;
   - `generated_at` is UTC now (ISO, seconds);
   - `command` is the exact argv used.

- [ ] **Step 4: Run the unit tests**

Run: `PYTHONUTF8=1 uv run --offline pytest -p no:cacheprovider tests/test_site_specimen.py -q`, then `uv run --offline ruff check .`
Expected: PASS; ruff clean.

- [ ] **Step 5: Generate the committed content**

Run: `PYTHONUTF8=1 uv run --offline python scripts/site_specimen.py --round 135 --before 132 --after 135`

Expected:
- The three JSON files and one `.webp` (≤ 180 KB) are written.
- `share-story.json` has before operator ≈ 0.807, vlm-b ≈ 0.194; after operator ≈ 0.710, vlm-b ≈ 0.291. These are the values read from the published logs on 2026-12-12; if yours differ, report the difference, do not edit.
- Open the image (Read tool) and check it is a legible invoice.

Paste the JSON headline values and `image_matches_log` into the report.

- [ ] **Step 6: Commit**

```bash
git add scripts/site_specimen.py tests/test_site_specimen.py site/content/specimen.json site/content/share-story.json site/content/roles.json site/public/specimen/
git commit -m "feat: site specimen, share-story and roles generated from published round logs"
```

---

### Task 4: site data layer (parse, grouping, shares, roles)

**Files:**
- Create: `site/lib/board.ts` (grouping and shares), `site/lib/content.ts` (typed imports and parsers for the committed JSON)
- Modify: `site/lib/parse.ts` (`Leaderboard.weightsRound`, optional)
- Test: `site/test/board.test.ts`, `site/test/content.test.ts`, `site/test/parse.test.ts` (append)

**Interfaces:**
- Consumes: `LeaderboardRow`, `Leaderboard`, `Parsed<T>` from `site/lib/parse.ts`; the JSON files from Task 3.
- Produces:
  - `parse.ts`: `Leaderboard` gains `weightsRound: number | null`. It is parsed from `weights_round` (int in 0..1e9, or null). An absent key gives null; any other value fails the parse with reason `"leaderboard.json weights_round is not a round"`.
  - `board.ts`:
    ```ts
    export interface ClusterGroup { key: string; cluster: number | null; rows: LeaderboardRow[]; share: number | null; winnerPool: boolean; }
    export function shares(rows: readonly LeaderboardRow[]): Map<number, number | null>; // uid -> share in [0,1], null when weightU16 is null; weighted rows sum to 1 (empty map values null when no weights)
    export function groupByCluster(rows: readonly LeaderboardRow[]): ClusterGroup[]; // order: groups by descending share (null last), ties by best member skill; members by skill desc then uid; singletons (cluster null) get key `uid-${uid}`
    export function pct(x: number | null): string; // "49.9%" (one decimal), "—" for null
    export type SortKey = "share" | "skill" | "uid";
    export function sortRows(rows: readonly LeaderboardRow[], key: SortKey, sh: Map<number, number | null>): LeaderboardRow[];
    ```
  - `content.ts`:
    ```ts
    export interface SpecimenField { name: string; miner: string | null; truth: string | null; score: number; }
    export interface Specimen { round: number; docIndex: number; docCount: number; docId: string; schemaId: string; truthSha256: string; image: string; imageWidth: number; imageHeight: number; imageMatchesLog: boolean; miner: { uid: number; hotkey: string; role: string }; docScore: number; fields: SpecimenField[]; flow: { seedPrefix: string; drandRound: number; miners: number; logSha256Prefix: string }; generatedAt: string; command: string; }
    export interface ShareSide { round: number; operatorShare: number; vlmBShare: number; noisyLinked: boolean; rows: { hotkey: string; role: string; share: number; cluster: number | null }[]; }
    export interface ShareStory { before: ShareSide; after: ShareSide; command: string; }
    export function parseSpecimen(x: unknown): Parsed<Specimen>;
    export function parseShareStory(x: unknown): Parsed<ShareStory>;
    export function parseRoles(x: unknown): Parsed<Record<string, string>>;
    export const specimen: Specimen;      // parsed at module load from site/content/specimen.json; throws on bad data (build fails)
    export const shareStory: ShareStory;  // same
    export const roles: Record<string, string>; // same
    ```

- [ ] **Step 1: Write the failing vitest tests**

```ts
// site/test/board.test.ts
import { describe, expect, it } from "vitest";
import { groupByCluster, pct, shares, sortRows } from "@/lib/board";
import type { LeaderboardRow } from "@/lib/parse";

const row = (uid: number, o: Partial<LeaderboardRow> = {}): LeaderboardRow => ({
  uid, hotkey: `5${"A".repeat(46)}${uid}`.slice(0, 48), coldkey: "", cluster: null, clusterSize: null,
  winnerPool: false, skill: 0, emaSyn: 0, rounds: 1, medianLatencyS: null, weightU16: null,
  docs: 8, validDocs: 8, reasons: [], ...o,
});

describe("shares", () => {
  it("normalises weighted rows to 1 and leaves null weights null", () => {
    const s = shares([row(1, { weightU16: 30000 }), row(2, { weightU16: 10000 }), row(3)]);
    expect(s.get(1)).toBeCloseTo(0.75);
    expect(s.get(2)).toBeCloseTo(0.25);
    expect(s.get(3)).toBeNull();
  });
  it("all-null weights give all null", () => {
    expect([...shares([row(1), row(2)]).values()]).toEqual([null, null]);
  });
});

describe("groupByCluster", () => {
  it("groups members, sums shares, orders by share, keeps singletons", () => {
    const rows = [
      row(11, { cluster: 1, clusterSize: 2, winnerPool: true, skill: 0.99, weightU16: 20000 }),
      row(15, { cluster: 1, clusterSize: 2, winnerPool: true, skill: 0.99, weightU16: 20000 }),
      row(12, { skill: 0.98, weightU16: 30000 }),
      row(4, { cluster: 2, clusterSize: 1, skill: 0, weightU16: 0 }),
    ];
    const g = groupByCluster(rows);
    expect(g.map((x) => x.key)).toEqual(["c1", "uid-12", "c2"]);
    expect(g[0].share).toBeCloseTo(40000 / 70000);
    expect(g[0].rows.map((r) => r.uid)).toEqual([11, 15]);
    expect(g.flatMap((x) => x.rows)).toHaveLength(4);
  });
});

describe("pct and sortRows", () => {
  it("formats", () => {
    expect(pct(0.4994)).toBe("49.9%");
    expect(pct(null)).toBe("—");
  });
  it("sorts by share then uid", () => {
    const rows = [row(1, { weightU16: 1 }), row(2, { weightU16: 3 }), row(3)];
    const s = shares(rows);
    expect(sortRows(rows, "share", s).map((r) => r.uid)).toEqual([2, 1, 3]);
    expect(sortRows(rows, "uid", s).map((r) => r.uid)).toEqual([1, 2, 3]);
  });
});
```

`site/test/content.test.ts` must cover these cases:
1. `parseSpecimen` accepts the committed `site/content/specimen.json` and rejects: a missing `fields`, a field score outside 0..1, a non-`/specimen/` image path, and a negative round.
2. `parseShareStory` accepts the committed file and rejects shares outside 0..1.
3. `parseRoles` rejects non-string values and keys that are not ss58-shaped. Reuse the `SS58` regex from `parse.ts`; export it if it is not exported.
4. The module-level `specimen`, `shareStory` and `roles` load without throwing.

Append to `site/test/parse.test.ts`: `weights_round` absent → null; 132 → 132; "x" → parse fails with the reason above.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd site && npx vitest run test/board.test.ts test/content.test.ts test/parse.test.ts`
Expected: FAIL (modules missing).

- [ ] **Step 3: Implement `board.ts`, `content.ts` and the `parse.ts` change**

Follow the hand-written parser style in `parse.ts` (no zod). In `content.ts`, import the JSON with `import raw from "@/content/specimen.json"` (check `tsconfig.json` for `resolveJsonModule` and the `@/` alias; the existing `recorded-call.json` import in `/try` shows the pattern). Parse it at module load. If the parse fails, `throw new Error("site/content/specimen.json: " + reason)`.

- [ ] **Step 4: Run all site tests and typecheck**

Run: `cd site && npm test && npm run typecheck`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add site/lib/board.ts site/lib/content.ts site/lib/parse.ts site/test/board.test.ts site/test/content.test.ts site/test/parse.test.ts
git commit -m "feat(site): cluster grouping, shares, committed-content parsers, weights_round"
```

---

### Task 5: brand system and shared shell

**Files:**
- Create: `site/components/SectionHead.tsx` + `.module.css`, `site/components/StatusChip.tsx` + `.module.css`, `site/components/Provenance.tsx` + `.module.css`
- Modify: `site/components/PageHead.tsx` + css, `CommandBlock.tsx` + `CommandBlock.module.css`, `AsOf.tsx` + css, `SiteHeader.tsx` + css, `SiteFooter.tsx` + css, `Stamp.tsx` (link wrapper), `site/app/globals.css` (measure, eyebrow, rule utilities)
- Test: `site/test/shell.test.ts`

**Interfaces:**
- Consumes: `RoundStamp` (`lib/vps.ts`), `Stamp` word types (`lib/verdict.ts`).
- Produces:
  ```tsx
  <SectionHead index="01" label="RECEIPT" title="Every score has a receipt." id="receipt" />  // eyebrow "01 / RECEIPT", serif h2 (h1 when as="h1"), ruled hairline
  <PageHead index="02" label="LEADERBOARD" title="…" status={<StatusChip … />}>lead</PageHead>  // existing callers keep working: index/label/status optional
  <StatusChip round={135} word="MATCH" href="/rounds/135" fetchedAt="…" />  // "Live on testnet · netuid 697 · round 135 · MATCH"; word null -> "not checked"
  <Provenance fetchedAt="…" sources={[{ label: "Latest round", url: "…", fetchedAt: "…" }]} />  // one line + <details> list; stale source age shown inline
  <Stamp … href="/rounds/135" />  // when href is given the stamp is wrapped in a link with a focus ring
  ```
  `CommandBlock` keeps its props. Only its look changes: a full 1 px hairline frame with a mono label tab, and no coloured left border.

- [ ] **Step 1: Write the failing tests**

`site/test/shell.test.ts` must test the pure helpers you extract:
- `statusText(round: number, word: string | null): string` returns `"Live on testnet · netuid 697 · round 135 · MATCH"`, and `"… round 135 · not checked"` for null.
- `provenanceLine(fetchedAt: string, n: number, now: Date): string` returns `"Live · fetched 16:39 UTC · 4 sources"`.
- `isStale(fetchedAt: string, now: Date, maxMs: number): boolean`.
- The `AsOf` wrapped-text helper produces no leading space (F19). Read `AsOf.tsx` first, find where the leading space or sizer comes from, and test the function that builds the text.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd site && npx vitest run test/shell.test.ts`
Expected: FAIL.

- [ ] **Step 3: Implement**

- **`globals.css`:**
  - `.measure { max-width: 68ch }`, applied to content `p`, `li` and `dd` via the page modules (do not cap tables or code);
  - an `.eyebrow` mono uppercase style (letter-spacing 0.08em, 12-13px, muted);
  - a `.rule` hairline.

  Reuse the existing tokens only; add no new colours.
- **`SectionHead`:** the serif title in regular weight. The `id` is used for in-page anchors.
- **`PageHead`:** existing pages pass `title` and children and must render the same. The new optional props add the eyebrow and status.
- **`SiteHeader`:**
  - stays on one row at 375 px: the brand mark plus 4 links, with GitHub as an icon-only link (an inline SVG mark with `aria-label="GitHub repository"`);
  - shorter gaps; the links may scroll horizontally inside the nav (`overflow-x: auto`, `scrollbar-width: none`) rather than wrap;
  - the current page keeps `aria-current`;
  - verify at 375 and 320 px in step 4.
- **`SiteFooter`:** two compact rows: links (GitHub, README, Verify, Rounds) and the hackathon credit plus the licence line. No closing CTA here; the home page owns it (Task 6).
- **`Stamp`:** the optional `href` wraps it in `next/link` with a visible focus outline. `/rounds/[i]` keeps its stamp unlinked (it is that round's page); the home hero passes `href` (Task 6).
- **`AsOf`:** remove the leading-space and indent artefact (F19). Keep the 30 s client refresh behaviour if it exists, and make sure no `aria-live` is on the age text.
- **`CommandBlock.module.css`:** replace `border-left: 3px solid var(--verified)` (line 20) with a full hairline frame, plus a mono label tab on the top edge.

- [ ] **Step 4: Verify visually and run the checks**

Run: `cd site && npm test && npm run typecheck && npm run build && npm run contrast`.

Then start `npm run start`, or the dev server with mock data (`node scripts/mock-vps.mjs` exists; read `site/README.md` for the local-data setup). Take screenshots of `/` at 1440×900 and 375×812, and of the header at 320 px. Use a Playwright one-off script run with `uv run --offline python`; Playwright is already a Python dependency. Save the screenshots to the scratchpad, not the repo. Check:
- the header is on one row;
- the stamp link shows a focus ring when tabbed;
- the command block has its frame.

Note the screenshot paths in the report.

- [ ] **Step 5: Commit**

```bash
git add site/components/SectionHead.tsx site/components/SectionHead.module.css site/components/StatusChip.tsx site/components/StatusChip.module.css site/components/Provenance.tsx site/components/Provenance.module.css site/components/PageHead.tsx site/components/PageHead.module.css site/components/CommandBlock.tsx site/components/CommandBlock.module.css site/components/AsOf.tsx site/components/AsOf.module.css site/components/SiteHeader.tsx site/components/SiteHeader.module.css site/components/SiteFooter.tsx site/components/SiteFooter.module.css site/components/Stamp.tsx site/app/globals.css site/test/shell.test.ts
git commit -m "feat(site): ledger section heads, status chip, one-line provenance, framed commands, one-row header"
```

---

### Task 6: home page, "every score has a receipt"

**Files:**
- Modify (rebuild): `site/app/page.tsx`, `site/app/home.module.css`
- Create: `site/components/Receipt.tsx` + css, `site/components/MatchStrip.tsx` + css, `site/components/RoundFlow.tsx` + css, `site/components/ShareBar.tsx` + css
- Test: `site/test/home.test.ts`

**Interfaces:**
- Consumes:
  - `specimen`, `shareStory`, `roles` (`lib/content.ts`, Task 4);
  - `SectionHead`, `StatusChip`, `Provenance`, `Stamp` with `href`, and `CommandBlock` (Task 5);
  - `getRoundIndex`, `getRecentStamps`, `getLeaderboard`, `getGateway` (`lib/vps.ts`);
  - `pct` (`lib/board.ts`);
  - the verify command string from Task 8's helper. Until Task 8 lands, define `verifyCommand(i: number | null): string` in `site/lib/judge.ts` here; Task 8 reuses it.
- Produces:
  - `verifyCommand(i)` returns `uvx --from git+https://github.com/duongnq2798/ledgerline ledgerline verify --round ${i}`, or with no `--round` when `i` is null;
  - `matchCells(stamps: RoundStamp[]): { round: number; word: string; href: string }[]`, newest last, in `site/lib/words.ts`.

The section order and content are fixed by spec §4.1 (read it now). Requirements per section:

1. **Hero.**
   - `SectionHead as="h1" index="01" label="RECEIPT" title="Every score has a receipt."`.
   - The lede, exactly: "Invoice and receipt extraction, scored against known answers that anyone can recompute."
   - A `StatusChip` from the newest stamp with a verdict.
   - CTAs: "Recompute a round" → `/verify` (primary), and "GitHub" → `REPO_URL`.
   - `Receipt`:
     - the image via `next/image` with explicit width and height from the JSON, `priority`, and alt text "Commercial invoice, document {k+1} of 8 in round {round}";
     - the field table with columns Field, Miner answer, Truth, ✓/✗ (with a visually hidden "correct"/"wrong");
     - the footer "Document score {docScore} · round {round}, document {k+1} of {docCount} · miner uid {uid} ({role})", plus "regenerated from the round's logged seed" or "byte-identical to the image the miners received" depending on `imageMatchesLog`;
     - the round's `Stamp` with `href={/rounds/${round}}`.
   - Desktop layout: copy on the left, the receipt on the right, overlapping the ledger rule like a pinned sheet.
   - At ≤ 640 px: title, lede, CTAs, chip, then the receipt with the first 6 fields and the rest in `<details>` "All {n} fields". The CTA must sit above the 812 px fold at 375 px.
   - Signature motion: check lines tick in (4 short mono lines from the specimen's real flow values), then the stamp presses. CSS only, about 1.2 s total. With `prefers-reduced-motion: reduce` it shows the final state.
2. **MATCH strip.**
   - `SectionHead index="02" label="SELF-CHECK"` with the title "48 rounds, recomputed by the validator itself" (use the real count).
   - `MatchStrip` cells: a word or glyph (✓ MATCH, ✗ MISMATCH, · NOT CHECKED, ? NOT CONFIRMED), each with `aria-label` "Round N: WORD", linking to `/rounds/N`.
   - The four live figures stay as small serif numbers.
   - `Provenance` replaces the source wall.
3. **How a round works.**
   - `SectionHead index="03" label="ROUND"`.
   - `RoundFlow` is an inline SVG or CSS grid of 8 steps with arrows: hash chain + drand → seed `{seedPrefix}…` → 8 documents → `{miners}` miners → scoring → commit-reveal → published log `{logSha256Prefix}…` → recompute → stamp.
   - Each step has a one-line plain-English caption. It wraps to a vertical list on mobile.
4. **What stops gaming.**
   - `SectionHead index="04" label="MECHANISM"`.
   - A table with columns Attack, Defence and Live evidence, with 4 rows:
     - exact copy → identity rule (≥90% identical on ≥20 shared docs) → "vlm and 3 copies form one cluster";
     - noisy copy → LLR link (τ = ln 1000) → "noisy linked from round 133";
     - shared coldkey → hard link;
     - floor or spam answers → skill 0.
   - Then `ShareBar` from `shareStory`: two stacked horizontal bars, before (round 132) and after (round 135). Segments are operator and vlm-b, labelled with `pct()`, plus one sentence built from the JSON values.
   - One limit line linking to `docs/sim/results.md` on GitHub.
5. **Why it matters.**
   - `SectionHead index="05" label="MARKET"`.
   - Three short blocks taken from `docs/pitch.md`: who re-keys documents today, the beachhead (accounting-service firms and tax agents in Vietnam; forwarders), and why auditable accuracy matters to a buyer.
   - A path line "gateway (live) → API keys (live, by hand) → self-serve keys and mainnet (planned)".
   - Read `docs/pitch.md` and copy facts only; no new numbers.
6. **Verify.**
   - `SectionHead index="06" label="VERIFY"`.
   - A `CommandBlock` with `verifyCommand(newest round)`.
   - Below it, the excerpt (first 3 lines … last 3 lines) of `site/content/verify-transcript.txt`, if present. Task 8 adds it; until then show nothing.
7. **Closing band.**
   - "Recompute round {N} yourself →" (`/verify`), plus GitHub and README buttons.
   - The video button is rendered only when `site/lib/config.ts` has a non-empty `VIDEO_URL` (add it, default empty).

- [ ] **Step 1: Write the failing tests**

`site/test/home.test.ts` covers:
- `matchCells` maps stamps to words and hrefs, newest last;
- `verifyCommand(135)` and `verifyCommand(null)` give exact strings;
- the `ShareBar` sentence helper `shareSentence(story)` returns exactly "When noisy was linked, the operator's total share fell from 80.7% to 71.0%, and vlm-b's rose from 19.4% to 29.1%." when given the committed JSON (compute the expected string from the JSON in the test, do not hard-code it);
- `receiptRows(specimen, max)` returns the first `max` fields and the remainder count.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd site && npx vitest run test/home.test.ts`
Expected: FAIL.

- [ ] **Step 3: Implement the page and components**

Read `/impeccable` craft guidance before writing UI: `C:/Users/eric/.claude/skills/impeccable/reference/craft-floor.md`. Keep the page a server component. Add client JS only if a section genuinely needs it; none of these should.

- [ ] **Step 4: Verify**

Run: `cd site && npm test && npm run typecheck && npm run build && npm run contrast && node scripts/js-budget.mjs index 90`.

Take screenshots of `/` at 1440×900 (top and full page) and 375×812 (top and full page) with mock data. Check:
- the CTA is visible in the first mobile viewport;
- the receipt is legible;
- no horizontal page overflow at 375;
- the motion ends on the stamp;
- with reduced motion emulated, it shows the final state.

Also run the detector: `C:/Users/eric/.claude/skills/impeccable/scripts/impeccable.cmd detect --json site/app site/components`. Fix new findings, or list them with the reason they stay.

- [ ] **Step 5: Commit**

```bash
git add site/app/page.tsx site/app/home.module.css site/components/Receipt.tsx site/components/Receipt.module.css site/components/MatchStrip.tsx site/components/MatchStrip.module.css site/components/RoundFlow.tsx site/components/RoundFlow.module.css site/components/ShareBar.tsx site/components/ShareBar.module.css site/lib/judge.ts site/lib/words.ts site/lib/config.ts site/test/home.test.ts
git commit -m "feat(site): home page rebuilt around a real receipt, MATCH strip, round flow, share story, market"
```

---

### Task 7: leaderboard grouped by cluster

**Files:**
- Modify: `site/app/leaderboard/page.tsx`, `site/components/LedgerTable.tsx` + css (if needed), `site/components/Hotkey.tsx` + css
- Create: `site/components/SortableBoard.tsx` (client island, `"use client"`), `site/components/Glossary.tsx`
- Test: `site/test/leaderboard.test.ts`

**Interfaces:**
- Consumes:
  - `groupByCluster`, `shares`, `pct`, `sortRows`, `SortKey` (Task 4);
  - `roles`, `shareStory` (Task 4);
  - `ShareBar` and `shareSentence` (Task 6);
  - `PageHead` with index, label and status (Task 5);
  - `Leaderboard.weightsRound` (Task 4).
- Produces: `weightsCaption(board: Leaderboard): string` in `site/lib/words.ts`:
  - `"Weights set at round R; clusters from round N."`;
  - plus `" Clusters may have changed since the vector was set."` when R ≠ N;
  - when `weightsRound` is null, it falls back to the current wording derived from `weightsStatus` (move the existing sentence logic here).

Requirements (spec §4.2):
- **Server render.** The table is grouped by cluster. Each group has a subtotal row: "Cluster #k · n members · {pct(share)} of emission", plus "winner pool" when set. Member rows follow.
- **Columns:** UID, Role (chip from `roles`, empty when unknown), Hotkey (short, with an icon copy button), Share (`pct`, with raw u16 in `title`), Skill (4 decimals, mono), Valid docs (`validDocs/docs`), Median latency.
- **Muting.** Zero-skill, zero-weight rows get a muted style, kept in place.
- **Caption:** "Demo fleet run by the Ledgerline team; roles from the deploy record (deploy/supervisord.conf.template)." plus `weightsCaption`.
- **`SortableBoard` client island.** Sort buttons in the headers (Share, Skill, UID) with `aria-sort`. Pressing one switches from the grouped view to a flat sorted view, with a "Group by cluster" button to go back. Initial HTML is the grouped server render, so it works without JS. It must stay within the 90 KB page budget: no libraries.
- **Story box** at the top: `ShareBar` with `shareSentence`, and a link to `docs/evidence/plan7/replay.md` on GitHub.
- **`Glossary`:** `<dfn>` and `<abbr title>` for u16 ("weights are sent as 16-bit integers; shown here as a share of emission"), tempo, EMA, winner pool and drand. They are used inline in the lead and caption.
- **Mobile.** At 375 px the visible columns are UID, Role, Share and Skill. The others are reachable by the table's own horizontal scroll container. The page itself must not scroll horizontally.

- [ ] **Step 1: Write the failing tests**

`site/test/leaderboard.test.ts` covers:
- `weightsCaption` for R = N, R ≠ N and null;
- for the fixture `site/test/fixtures/leaderboard.json`, the grouped render data puts the cluster with the highest share first, and its subtotal equals the sum of its members' shares;
- every row appears exactly once.

Export a pure `boardView(board, roles)` from the page module or `lib/board.ts`, and test that.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd site && npx vitest run test/leaderboard.test.ts`
Expected: FAIL.

- [ ] **Step 3: Implement**

- [ ] **Step 4: Verify**

Run: `cd site && npm test && npm run typecheck && npm run build && npm run contrast && node scripts/js-budget.mjs leaderboard 90`.

Take screenshots of `/leaderboard` at 1440 and 375 with mock data. Then check by keyboard: sort, regroup, and the focus ring on the copy button.

- [ ] **Step 5: Commit**

```bash
git add site/app/leaderboard/page.tsx site/components/SortableBoard.tsx site/components/Glossary.tsx site/components/Hotkey.tsx site/components/Hotkey.module.css site/components/LedgerTable.tsx site/components/LedgerTable.module.css site/lib/words.ts site/lib/board.ts site/test/leaderboard.test.ts
git commit -m "feat(site): leaderboard grouped by cluster with shares, roles, sorting and the noisy story"
```

---

### Task 8: verify page, one line first

**Prerequisite (controller, before dispatch).** `site/content/verify-transcript.txt` exists. The controller captures it on the VPS with `ledgerline verify --round N --chain`, from a `git archive` of this branch, in a fresh directory, and commits it. The first three lines record the command, the UTC time and the round.

**Files:**
- Modify: `site/app/verify/page.tsx`, `site/app/verify/verify.module.css`, `site/lib/judge.ts` (reuse `verifyCommand` from Task 6)
- Create: `site/components/CommandTabs.tsx` (no JS: two `<details>`, or CSS-only radio tabs that work without JS)
- Test: `site/test/verify-page.test.ts` (extend)

**Interfaces:**
- Consumes:
  - `verifyCommand` (Task 6);
  - `CommandBlock`, `SectionHead`, `PageHead` (Task 5);
  - the existing `downloadRecipe` and `commandFor` (`lib/judge.ts`; keep them byte-identical to `test/fixtures/judge-golden.json`);
  - `site/content/verify-transcript.txt`.
- Produces: `transcriptExcerpt(text: string, head = 3, tail = 4): { meta: string[]; lines: string[]; elided: number }` in `site/lib/judge.ts`. Task 6's home section switches to it.

Requirements (spec §4.4), in order:
1. **Requirements.** Python 3.12 and uv, with one-line install hints that link to uv's docs. Signature checks need Linux or macOS. On Windows the command uses `--skip-signatures` and says so.
2. **Command.** `CommandTabs`:
   - "Without chain": `verifyCommand(N)`;
   - "With chain (Linux/macOS)": `verifyCommand(N) + " --chain"`.

   N is the newest published round with a verdict, as today.
3. **Expected output.** A `CommandBlock` labelled "Output, round {round}, {time} UTC", showing `transcriptExcerpt`, with "…{elided} more check lines…".
4. **What it does.** 4 steps: download, check sha256 against `index.json`, recompute, compare.
5. **What each stamp means.** Keep the current content.
6. **Why logs are late.** Keep it.
7. **"Download the files yourself".** A `<details>` containing the existing `downloadRecipe` block, unchanged.

Content columns use `.measure`. Rewrite the em-dash runs (11 today) with commas, colons or full stops.

- [ ] **Step 1: Write the failing tests**

Extend `site/test/verify-page.test.ts` with:
- `transcriptExcerpt` on a sample text: meta lines are parsed, the head and tail are kept, the elided count is correct, and the final line ends in MATCH;
- the page data builder puts "Requirements" before "Command";
- `downloadRecipe` output is unchanged (the golden test still passes).

- [ ] **Step 2: Run them to verify they fail**

Run: `cd site && npx vitest run test/verify-page.test.ts`
Expected: FAIL.

- [ ] **Step 3: Implement**

Then update the home page's verify section to use `transcriptExcerpt`.

- [ ] **Step 4: Verify**

Run: `cd site && npm test && npm run typecheck && npm run build && npm run contrast && node scripts/js-budget.mjs verify 90`.

Take screenshots of `/verify` at 1440 and 375. Re-run the detector on `site/app site/components`. The `side-tab` finding and the `/verify` line-length findings must be gone.

- [ ] **Step 5: Commit**

```bash
git add site/app/verify/page.tsx site/app/verify/verify.module.css site/components/CommandTabs.tsx site/lib/judge.ts site/app/page.tsx site/test/verify-page.test.ts
git commit -m "feat(site): verify page leads with the one-line command, requirements first, real output"
```

---

## After all tasks (controller)
1. Run the final whole-branch review, then the fix wave and the scoped re-review.
2. Run the full checks: `PYTHONUTF8=1 uv run --offline pytest -p no:cacheprovider`, `uv run --offline ruff check .`, and `cd site && npm test && npm run typecheck && npm run build && npm run contrast`.
3. Take screenshots of `/`, `/leaderboard` and `/verify` at 1440 and 375 (Claude in Chrome on a Vercel preview, or a local build).
4. Re-run `/impeccable critique` on `site/app/page.tsx`. The target is at least 32/40 with no P0. Ledger the score.
5. User gates: push and PR; Vercel deploy on merge (pre-approved); `deploy_push.sh` plus a validator restart for `weights_round` (between rounds), each asked separately.
