# Ledgerline Plan 4: Public Gateway Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:**
- A public gateway (spec §10) on port 8101: an upload page and `POST /v1/extract` that take a PNG/JPEG photo or a one-page PDF, send it only to the **trusted lane** (our honest miners `ll-vlm` and `ll-vlmb`), and return the miner's JSON, its per-field confidence if it gives one, and the serving miner's **measured** accuracy from the published round logs, with the plain statement that an upload has no ground truth.
- Cost and privacy that hold on a public port: size, pixel and page caps, a per-address limit, API keys with a daily quota, a global daily call cap, uploads never written to disk or logs.
- Round pages with a recompute badge that comes only from the validator's own self-check run (`ledgerline selfcheck`), and the exact commands a judge runs to check a round.
- Live on the shared VPS through gated steps, with outside measurements in `docs/gateway.md` and a README section with the gateway threat model.

**Architecture:**
- `ledgerline/gateway/` is a new package: `inputs` (sniff, cap, normalise; PDF via pypdfium2), `accuracy` (published-log book: routing order and accuracy context), `limits` (per-IP limiter, daily usage ledger, hashed API keys), `route` (sign, send, verify, fall back), `form` (in-memory multipart), `pages` (escaped HTML), `app` (FastAPI routes and the order of checks).
- The gateway is its own supervisord program with its own env file and its own **unregistered** hotkey `gateway`; it never loads the validator's key and refuses to start on it. Miners accept it through the existing `LEDGERLINE_ALLOWLIST` (no miner code change).
- The trusted lane is configuration (`LEDGERLINE_GATEWAY_TRUSTED`, `hotkey@loopback-url`), not chain axons. Routing order is the published skill; a hotkey off the list is never contacted.
- `ledgerline/selfcheck.py` is a second new program (`selfcheck`, not internet-facing): it runs `ledgerline recompute --chain ... --round i` in a subprocess for each newly published round and writes `public/rounds/round-NNNNNN.html`, `.check.json` and `rounds/index.html`, which port 8100 already serves. The gateway's `/leaderboard` and `/rounds/...` redirect there.
- No validator, miner or `serve-public` code changes, so no validator restart.

**Tech Stack:** Python 3.12, FastAPI 0.166 / Starlette 1.10 / uvicorn 0.56 (already locked), httpx, Pillow 13, pypdfium2 4.30.0 (new optional extra `pdf`), Bittensor SDK 11.3.8 (btauth/1 request signing, sr25519 response signatures; on the VPS only), supervisord, pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-09-ledgerline-design.md` §10 (gateway), §3.1, §3.3 and §3.4 (protocol, auth, caps), §5.1 (judging gates), §7 (publication, HTML escaping), §11 (privacy lanes), §12 (deployment), §15 D4 (public URL).

**Base:** branch `feat/network` at `46bd748` (`.superpowers/sdd/plan4-writing-brief.md` is the brief). Every code block in Tasks 1–8 and every doc diff in Tasks 9–10 was applied to a scratch worktree of `46bd748`. After each task's state the full suite (`pytest -q`) and `ruff check .` passed there (Self-Review lists the counts). Exception: Task 1 Step 3 (`uv lock`) and Step 8 (`uv export` of the deploy lock) need PyPI and were not run at plan time; the one test line that reads the regenerated deploy lock is marked.

**Series:** Plan 1 core library, Plan 2 network, Plan 3 mechanism (live: `v4-syn-llr` since round 46), **Plan 4 gateway (this plan)**, Plan 5 photo anchors (written in parallel; it touches `ledgerline/cli.py`, `ledgerline/config.py`, `pyproject.toml`, `deploy/supervisord.conf.template` and `tests/test_deploy_kit.py` too, so expect textual merge conflicts there; every Plan 4 change to those files is an addition, see "Merging with Plan 5").

**Increments:**
- Tasks 1–5: the gateway library and app, all local (inputs, accuracy, limits, routing, app).
- Task 6: settings, CLI (`ledgerline gateway`, `ledgerline gateway-key`), the deploy kit.
- Task 7: end to end: real validator rounds on FakeChain, published logs, real miner apps.
- Task 8: `ledgerline selfcheck` and the round pages.
- Task 9: GATED deploy (four gates). Task 10: outside checks, `docs/gateway.md`, README.

## Plan-time decisions

The brief's G1–G10 are adopted; where this plan refines one, the reason is in the row.

| # | Decision | Why |
|---|---|---|
| D1 | **Separate program `gateway`** on port 8101 (G1), `ledgerline gateway --host 127.0.0.1 --port 8101` in the template; the live bind to `0.0.0.0` is its own GATE (Task 9 Gate 4), as D4 was for 8100. uvicorn: `limit_concurrency=256`, `timeout_keep_alive=5`, `access_log=False`, `proxy_headers=False`, `server_header=False`. At most `LEDGERLINE_GATEWAY_MAX_INFLIGHT=2` extractions at once (503 beyond); a 30 s deadline to receive an upload (408). | One process per concern, one restart scope. 8101 is free and outside 11000–22999. The template must stay loopback (`tests/test_deploy_kit.py` asserts no `0.0.0.0`). No access log: it would hold client addresses. No proxy headers: `X-Forwarded-For` must not pick the rate-limited address. 2 in flight matches spec §3.4 ("≤ 2 in flight per miner"). |
| D2 | **Trusted lane from config, not from the chain** (G2): `LEDGERLINE_GATEWAY_TRUSTED='<ss58>@http://127.0.0.1:8091,<ss58>@http://127.0.0.1:8092'`. An `http` URL must be loopback (else https); base URL only; no duplicate hotkeys. | No chain client and no RPC in the internet-facing process; no SSRF through an on-chain axon a miner controls; our miners are on the same host and the iptables chain admits loopback. A wrong URL cannot impersonate a miner: the btauth receiver binding and the response signature are checked against the listed hotkey. |
| D3 | **Routing**: the trusted hotkeys ordered by skill in the latest *published* round (desc); equal or unknown skill keeps the configured order, unknown last. On any failure (transport error, timeout, non-200 including 403, bad signature, §3.4 response caps, envelope, schema) the next one is tried. The gateway knows only the listed URLs, so an off-list miner is unreachable by construction; tests prove a better-scoring off-list miner is never called. | G2. Published logs only, so nothing newer than the 2-tempo publication delay leaks through routing. |
| D4 | **Reply gates = the validator's (spec §5.1) minus scoring**: `verify_response` with the listed hotkey, `check_response(body, MAX_ROWS)` (no ground truth, so the absolute 200-row cap), `envelope_problem`, `schemas.validate`. Confidence is passed through only as `str -> number in [0, 1]`. | The same trust bar as scoring. Our honest miners send `confidence: {}`; the page says "the miner gave no per-field confidence". |
| D5 | **Dedicated unregistered hotkey `gateway`** in the `ledgerline` wallet (G3; created at Gate 1). The gateway has its own `env/gateway.env` and never sources `validator.env`. At start it refuses (exit 2) a hotkey that is the latest published round's validator, any registered hotkey in it, or a trusted miner. | Spec §3.1 says organic gateway requests use the *same* hotkey as the validator (H6: miners cannot tell organic from scored traffic). That matters when the gateway routes to the open market (V1 canaries). In the MVP it reaches only our own miners, which gain nothing by spotting it; keeping the validator key out of an internet-facing process matters more. Recorded as a deviation for V1 to revisit. |
| D6 | **Miners accept the gateway through `LEDGERLINE_ALLOWLIST`** (`miner/auth.py` `Authorizer.allowed`: allowlisted or permitted; `cli.py` passes the allowlist as the verifier's trusted set), added to `miner-vlm` and `miner-vlm-b` only (Gate 2). `miner-vlm`'s `LEDGERLINE_MAX_CONCURRENCY` 8 → 10. | The copy and perturb hotkeys are already allowlisted on `miner-vlm` this way: an env change and a restart, no code, no registration. 8 was sized for validator 2 + copies 3 × 2; the gateway adds at most 2. |
| D7 | **Accuracy context** (G4) from the published logs only: the serving miner's leaderboard row in the latest published round (`validator.logs.leaderboard_rows`: skill, EMA, rounds scored, median latency, cluster, valid/total documents) and, over the newest 20 published rounds, per schema: documents, valid answers, mean doc_acc (failures count 0), mean line-item F1 over valid answers, and per header field the share of exact answers (v_f = +1) and the mean v_f. Every answer carries the sentence "There is no ground truth for your upload ...". | The logs already carry `field_values` per document (`Judgement.to_dict`), so per-field numbers are measured, not modelled. Spec §10 also lists ANLS* and field-F1 for `/leaderboard`; neither is computed anywhere in the code base (spec gap, see report), so the gateway shows what is measured and names it. |
| D8 | **Inputs** (G5): type by magic bytes (PNG, JPEG, PDF; HEIC/HEIF → 415 "upload a JPEG"); ≤ 10 MiB; ≤ 50 MP read from the header before decoding, Pillow's bomb error mapped to the same 413; JPEG `draft()`; EXIF orientation applied, alpha flattened on white, long side ≤ 2048, metadata dropped, re-encoded (PNG if the source is not a JPEG and it fits) to ≤ 3 MiB (`protocol.models.MAX_IMAGE_BYTES`). PDF: exactly one page, ≤ 200 in a side, rendered at ≤ 300 dpi and ≤ 2048 px under one global lock (PDFium is not thread-safe). | Every cap runs before any miner call. 2048 px keeps receipts legible (the validator's pages are ~1240 px wide). Dropping metadata removes GPS before the image leaves the host. Phones' file pickers convert HEIC to JPEG, so a raw HEIC is rare and gets a hint. |
| D9 | **PDF library: `pypdfium2==4.30.0`** in a new optional extra `pdf`, imported lazily (added to `tests/test_boundaries.py`). Licence: `(Apache-2.0 OR BSD-3-Clause) AND LicenseRef-PdfiumThirdParty` (PDFium BSD-3 plus permissive third-party notices). Wheels for manylinux x86_64 and win_amd64, so no apt. Without the extra a PDF gets a clean 415. | PyMuPDF is AGPL (rejected); pdf2image needs poppler from apt (USER GATE, shared VPS; rejected). The deploy lock gains `--extra pdf` (Task 1). |
| D10 | **Own in-memory multipart parser** (`gateway/form.py`) for the page; the API takes the raw image body with `?schema_id=` and `Authorization: Bearer <key>`. | `python-multipart` is not installed, and Starlette's parser spools file parts over 1 MiB to a temporary file on disk, which G7 forbids. A raw-body API is also the simplest `curl --data-binary`. |
| D11 | **Limits** (G6): per IP 10 extraction requests per sliding hour, page and API, in memory only (≤ 10,000 addresses, least recent forgotten); global cap `LEDGERLINE_GATEWAY_DAILY_CALLS=200` miner calls per UTC day, counted per call (a fallback is a second call, a 403 counts too) and persisted in `gateway/usage.json`; per-key quota (default 20 a day, set per key) counted once per request. Order: API key (401) → IP (429) → budget and quota (503/429) → in flight (503) → body (413/408) → form (400) → schema (422) → upload caps (413/415/422) → miners (502/504). | At the measured $0.00093 (`ll-vlm`) to $0.00104 (`ll-vlmb`, peak) per call, 200 calls cost at most ~$0.21 a day, ~$6.70 to the 2027-01-12 deadline. Cheap checks first; nothing that costs money runs before the free ones pass. Counting the 403 is conservative. |
| D12 | **API keys**: `llk_` + 32 url-safe characters (`secrets.token_urlsafe(24)`), stored only as sha256 in `gateway/keys.json` (0600) with a label, creation time and daily quota; id = first 12 hex of the sha256; `hmac.compare_digest`; re-read when the file changes. `ledgerline gateway-key new --label L [--daily N]` prints the key once on stdout (the notice on stderr), `list`, `revoke ID`. Logs carry only the key id. | G6. No restart to add or revoke a key. |
| D13 | **Privacy** (G7): no `UploadFile`, no spooling, no access log; one log line per request with route, status, code, schema, upload bytes and sha256, kind and the size sent, the miners tried with outcomes and latencies, total latency and key id. Never the bytes, the client address or the key. The page says what is kept, that the image goes to the miner's third-party vision-model API, and that the miner keeps the extracted JSON (not the image) in memory for up to 30 minutes (`CachingBackend`). | G7, stated where the user decides to upload. The cache note is true of `ll-vlm`/`ll-vlmb` (`LEDGERLINE_RESULT_CACHE='1'`). |
| D14 | **Routes**: `GET /` (upload page), `POST /extract` (page form → HTML), `POST /v1/extract` (JSON), `GET /health`, `GET /leaderboard` → 307 `${LEDGERLINE_PUBLIC_URL}/`, `GET /rounds` → `.../rounds/index.html`, `GET /rounds/{i}` → `.../rounds/round-NNNNNN.html`. No OpenAPI or docs routes. HTML responses carry `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'`, `nosniff`, `no-referrer`, `no-store`. | Spec §10's four routes. The leaderboard and the round files have one owner (port 8100); a second copy would drift. Every value on every page goes through `html.escape` (spec §7). |
| D15 | **Self-check is its own program `selfcheck`** (G8), next to the validator, sourcing `validator.env` (public dir, network, netuid, public URL), no wallet, no port. It checks the newest of the latest 48 published rounds without a current result, one at a time, with a 600 s timeout, and writes `round-NNNNNN.check.json` (`ll-selfcheck/1`: log sha256, verdict, exit code, time, duration, tool version and commit, command, ok/skip/fail counts and names, output, attempts, error) and the pages into `public/rounds/`. | Not in the internet-facing process (it reads the chain); not in the validator (no validator restart, no new failure mode there). Files next to the logs are served by 8100 and move with a re-anchor (deploy/README §10). |
| D16 | **Badge rules**: `MATCH` only for exit 0 with last line `MATCH`, `MISMATCH` only for exit 1 with last line `MISMATCH`, and only for the log's current sha256; anything else (exit 2/3, timeout, crash) is "no verdict yet", retried after 15 min up to 4 attempts; no result is "not checked yet"; `skip` lines are listed as skipped, never counted as ok. The page shows the judge's exact download loop (index plus the published rounds in `(i − 50, i]`, which recompute reads) and command. | G8: a badge only from a check that actually ran. `chain_log_hash` is always `skip` right after publication (the round is older than the latest commitment − 1), so the badge must not imply it passed. |
| D17 | **Leaderboard unchanged**: the validator's `index.html` gets no link to the round pages; the gateway page, `/rounds` and the README link `rounds/index.html`. | Changing `write_leaderboard` needs a validator restart, the riskiest step in Plans 2–3, for a link. |
| D18 | **State outside the public dir**: `LEDGERLINE_GATEWAY_DIR=/root/ledgerline/gateway` (keys and usage); config refuses a gateway dir that overlaps `LEDGERLINE_PUBLIC_DIR`. | `serve-public` serves any `.json` under `public/`: `keys.json` there would be published. |
| D19 | **Public URL**: the bare IP and port (`http://77.216.230.5:8101`), plain HTTP, like 8100 under D4. | No domain exists. HTTPS needs a domain or a tunnel (open question 1); a tunnel would also hide client addresses from the per-IP limit. The banner and README say uploads cross the network unencrypted. |

## Global Constraints

From the spec (verbatim):
- §10: "the gateway routes uploads only to the **trusted lane** (an allowlist of miner hotkeys, in the MVP our own honest miners). The open lane only ever sees generated documents and anchors."
- §10: "The upload page states: "demo, do not upload sensitive documents"."
- §10: "FastAPI service on the VPS, public, on a port chosen after `ss -tlnp` and outside 11000–22999."
- §7: "Miner strings are HTML-escaped on every page."
- §11: "**Privacy:** two lanes. The open lane is synthetic only."

From the brief (verbatim):
- "Only real, measured values in docs; anything not observed is "not recorded"."
- "Never print or commit mnemonics, API keys or env files. Secrets live in `/root/ledgerline/secrets` (chmod 600)."
- "The VPS is shared: touch only `/root/ledgerline`; no global installs; no apt (USER GATE)."
- "USER GATES: creating hotkeys or coldkeys; any tTAO transfer; `deploy_push.sh` and every supervisorctl restart; any VPS env-file change; git push and PRs."
- "Code, comments, docs and commit messages in English; plain language."
- "Python 3.12, ruff line length 100; `docs/evidence` is excluded from ruff."

Carried from Plans 1–3:
- Heavy or optional dependencies (`bittensor`, `rapidocr`, `onnxruntime`, `playwright`, `anthropic`, now `pypdfium2`) are imported inside functions (`tests/test_boundaries.py`).
- Wallets load only in `ledgerline/cli.py`; error messages name a variable, never its value.
- Every supervisord program: `autorestart=unexpected`, `exitcodes=0,2`, `startsecs=1`, `startretries=1000`, log caps 10 MB × 3, `stopasgroup`/`killasgroup` (`tests/test_deploy_kit.py`).
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

**User gates (stop and ask; never assume).** Task 9 Gates 1–4 and Task 10 Step 2 (an API key on the VPS, and the paid test extractions). In one message: the action, the exact files or programs, what changes, how to roll back; then wait for a yes. Read-only VPS commands need no gate. Never `cat` an env file.

## Review Focus

Five ways this plan could fail; each is pinned by a test in the task that owns it.
1. **An upload reaches a miner off the trusted list**, for example a copy that scores better. Pinned by `test_order_is_best_published_skill_among_the_trusted_only` (Task 2) and `test_gateway_routes_on_published_skill_within_the_trusted_lane_only` (Task 7: a better-scoring off-list miner that even allowlists the gateway is never called; a trusted miner's 403 falls back).
2. **Upload bytes or client addresses on disk or in logs.** Pinned by `test_upload_bytes_never_touch_disk_or_logs` (Task 5: a marker in the PNG, a 2 MiB page upload past Starlette's spool threshold, a scan of every file under the test dirs and the redirected temp dir and of the log text for the marker raw, hex and base64, for the key and the IP; metadata stripped before the miner).
3. **Spend not bounded**: a cap checked after a paid call, or a fallback that skips the cap. Pinned by `test_bad_uploads_never_reach_a_miner`, `test_oversize_uploads_are_refused_before_reading`, `test_per_ip_rate_limit`, `test_key_quota_and_daily_cap` (Task 5) and `test_the_cap_is_asked_before_every_fallback` (Task 4).
4. **The validator's key in the internet-facing process.** Pinned by `test_cmd_gateway_wires_settings_and_refuses_the_validator_hotkey` and `test_identity_guard_refuses_validator_registered_and_miner_hotkeys` (Task 6), and the e2e's `identity_problem("vali", ...)` on real published logs (Task 7).
5. **A public page that lies or injects**: a badge without a real run, a skip shown as a pass, a stale result after the log changed, or an unescaped miner string. Pinned by `test_only_a_real_verdict_makes_a_badge`, `test_a_real_recompute_gives_the_badge_and_a_changed_log_takes_it_away` (a real `recompute` subprocess) and `test_round_pages_escape_log_strings` (Task 8), `test_miner_strings_are_escaped_on_the_result_page` and `test_unknown_schema_is_422_and_escaped` (Task 5).

## File Structure

```
ledgerline/gateway/__init__.py    package docstring                                   (Task 1)
ledgerline/gateway/inputs.py      sniff, caps, normalise, PDF render                  (Task 1)
ledgerline/gateway/accuracy.py    Book: routing order + accuracy context from logs    (Task 2)
ledgerline/gateway/limits.py      IpLimiter, UsageLedger, KeyStore                    (Task 3)
ledgerline/gateway/route.py       extract_trusted: sign, send, verify, fall back      (Task 4)
ledgerline/gateway/form.py        in-memory multipart parser                          (Task 5)
ledgerline/gateway/pages.py       escaped HTML: upload, result, error                 (Task 5)
ledgerline/gateway/app.py         FastAPI app, order of checks, identity guard        (Task 5)
ledgerline/config.py              + gateway_settings, gateway_dir, gateway_key_daily  (Task 6)
                                  + selfcheck_settings                                (Task 8)
ledgerline/cli.py                 + gateway, gateway-key (Task 6), selfcheck (Task 8)
ledgerline/selfcheck.py           recompute runner, badge, round pages               (Task 8)
deploy/env/gateway.env.example    gateway env (new)                                   (Task 6)
deploy/env/validator.env.example  + LEDGERLINE_PUBLIC_URL                             (Task 8)
deploy/supervisord.conf.template  + [program:gateway] (Task 6), [program:selfcheck] (Task 8)
deploy/requirements.lock.txt      + pdf extra                                         (Task 1)
deploy/README.md                  sections 14 and 15                                  (Task 9)
README.md                         gateway section and threat model                    (Task 10)
docs/gateway.md                   measured evidence                                   (Task 10)
pyproject.toml, uv.lock           + extra pdf = ["pypdfium2==4.30.0"]                 (Task 1)
tests/gateway/conftest.py         fake sr25519, real miner apps over ASGI, rounds     (Task 4)
tests/gateway/test_*.py           inputs, accuracy, limits, route, form, app,
                                  config_cli, e2e, selfcheck                          (Tasks 1-8)
tests/test_boundaries.py          + pypdfium2 imported lazily                         (Task 1)
tests/test_deploy_kit.py          programs, ports, env example, lock                  (Tasks 1, 6, 8)
```

`tests/gateway/` has no `__init__.py`, like `tests/miner/`: the suite runs in importlib mode, so test helpers are shared through the `fleet` fixture in `conftest.py`, never imported by name.

---

### Task 1: Upload intake: sniff, cap, normalise, one-page PDF

**Files:**
- Create: `ledgerline/gateway/__init__.py`, `ledgerline/gateway/inputs.py`, `tests/gateway/test_inputs.py`
- Modify: `pyproject.toml`, `uv.lock`, `deploy/requirements.lock.txt`, `tests/test_boundaries.py`, `tests/test_deploy_kit.py`

**Interfaces:**
- Consumes: `ledgerline.protocol.models.MAX_IMAGE_BYTES` (3 MiB, the validator's image cap).
- Produces: `prepare_upload(data: bytes) -> Prepared` (`image`, `mime`, `kind`, `upload_bytes`, `upload_sha256`, `width`, `height`); `UploadRejected(status, code, detail)`; `sniff(data) -> str`; constants `MAX_UPLOAD_BYTES`, `MAX_PIXELS`, `MAX_SIDE`.

- [ ] **Step 1: Write the failing tests**

`tests/gateway/test_inputs.py`:

```python
import io
import os
import struct
import sys
import zlib

import pytest
from PIL import Image

from ledgerline.gateway import inputs
from ledgerline.gateway.inputs import (
    MAX_PIXELS,
    MAX_SIDE,
    MAX_UPLOAD_BYTES,
    UploadRejected,
    prepare_upload,
    sniff,
)
from ledgerline.protocol.models import MAX_IMAGE_BYTES

MARKER = b"LL-PRIVATE-MARKER-7f3a9c"


def png(w=400, h=300, mode="RGB", color="white", **save):
    buf = io.BytesIO()
    Image.new(mode, (w, h), color).save(buf, "PNG", **save)
    return buf.getvalue()


def jpeg(w=400, h=300, exif=None):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (200, 120, 40)).save(buf, "JPEG", quality=90,
                                                   **({"exif": exif} if exif else {}))
    return buf.getvalue()


def noise(w, h):
    return Image.frombytes("RGB", (w, h), os.urandom(w * h * 3))


def png_header_only(w, h):
    """A PNG whose IHDR claims w x h: what a decompression bomb looks like before decoding."""
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b""))
            + chunk(b"IEND", b""))


def rejected(data):
    with pytest.raises(UploadRejected) as e:
        prepare_upload(data)
    return e.value


def test_sniff_reads_magic_bytes_not_names():
    assert sniff(png()) == "png" and sniff(jpeg()) == "jpeg" and sniff(b"%PDF-1.7\n") == "pdf"
    assert sniff(b"\x00\x00\x00\x18ftypheic" + b"\x00" * 8) == "heif"
    assert sniff(b"GIF89a....") == "unknown"


def test_a_png_is_normalised_and_capped():
    p = prepare_upload(png(400, 300))
    assert (p.kind, p.mime, p.width, p.height) == ("png", "image/png", 400, 300)
    assert p.upload_bytes == len(png(400, 300)) and len(p.upload_sha256) == 64
    assert Image.open(io.BytesIO(p.image)).size == (400, 300)


def test_a_big_photo_is_scaled_to_max_side():
    buf = io.BytesIO()
    noise(3000, 1500).save(buf, "JPEG", quality=85)
    p = prepare_upload(buf.getvalue())
    assert p.mime == "image/jpeg" and max(p.width, p.height) == MAX_SIDE
    assert len(p.image) <= MAX_IMAGE_BYTES


def test_exif_never_reaches_the_miner_and_orientation_is_applied():
    exif = Image.Exif()
    exif[0x010E] = MARKER.decode()  # ImageDescription
    exif[0x0112] = 6  # Orientation: rotate 90 degrees clockwise to display
    data = jpeg(400, 300, exif=exif.tobytes())
    assert MARKER in data
    p = prepare_upload(data)
    assert MARKER not in p.image
    out = Image.open(io.BytesIO(p.image))
    assert out.size == (300, 400)  # upright
    assert not out.getexif()


def test_transparent_png_is_flattened_on_white():
    p = prepare_upload(png(10, 10, mode="RGBA", color=(0, 0, 0, 0)))
    assert Image.open(io.BytesIO(p.image)).getpixel((5, 5)) == (255, 255, 255)


@pytest.mark.parametrize("data,status,code", [
    (b"", 400, "empty"),
    (b"GIF89a" + b"\x00" * 64, 415, "unsupported_type"),
    (b"\x00\x00\x00\x18ftypheic" + b"\x00" * 64, 415, "heic"),
    (b"\x89PNG\r\n\x1a\n" + b"\x00" * MAX_UPLOAD_BYTES, 413, "too_large"),
])
def test_type_and_size_caps(data, status, code):
    e = rejected(data)
    assert (e.status, e.code) == (status, code)


def test_pixel_cap_is_checked_from_the_header_before_decoding():
    side = int(MAX_PIXELS ** 0.5) + 100  # just over the cap: Pillow itself would decode it
    e = rejected(png_header_only(side, side))
    assert (e.status, e.code) == (413, "too_many_pixels") and f"{side}x{side}" in e.detail


def test_a_decompression_bomb_is_refused_before_decoding():
    e = rejected(png_header_only(30_000, 30_000))  # 900 MP: Pillow's own bomb error
    assert (e.status, e.code) == (413, "too_many_pixels")


def test_a_truncated_image_is_undecodable():
    data = png(400, 300, color=(1, 2, 3))
    e = rejected(data[: len(data) // 2])
    assert (e.status, e.code) == (422, "undecodable")


def test_a_page_too_big_for_png_goes_to_jpeg(monkeypatch):
    buf = io.BytesIO()
    noise(300, 300).save(buf, "PNG")
    data = buf.getvalue()
    j = io.BytesIO()
    Image.open(io.BytesIO(data)).convert("RGB").save(j, "JPEG", quality=90)
    monkeypatch.setattr(inputs, "MAX_IMAGE_BYTES", (len(data) + j.tell()) // 2)
    assert prepare_upload(data).mime == "image/jpeg"


def test_an_image_that_never_fits_is_refused(monkeypatch):
    monkeypatch.setattr(inputs, "MAX_IMAGE_BYTES", 1000)
    buf = io.BytesIO()
    noise(300, 300).save(buf, "PNG")
    e = rejected(buf.getvalue())
    assert (e.status, e.code) == (413, "too_detailed")


def _pdf(pages):
    buf = io.BytesIO()
    ims = [Image.new("RGB", (595, 842), "white") for _ in range(pages)]
    ims[0].save(buf, "PDF", save_all=True, append_images=ims[1:], resolution=72)
    return buf.getvalue()


def test_a_one_page_pdf_is_rendered():
    pytest.importorskip("pypdfium2")
    p = prepare_upload(_pdf(1))
    assert (p.kind, p.mime) == ("pdf", "image/png")
    assert max(p.width, p.height) <= MAX_SIDE and p.height > p.width


@pytest.mark.parametrize("data,code", [(_pdf(2), "pdf_pages"),
                                       (b"%PDF-1.7\nnot a pdf at all", "pdf_unreadable")])
def test_bad_pdfs_are_refused(data, code):
    pytest.importorskip("pypdfium2")
    e = rejected(data)
    assert (e.status, e.code) == (422, code)


def test_pdf_without_the_extra_is_a_clean_415(monkeypatch):
    monkeypatch.setitem(sys.modules, "pypdfium2", None)  # import fails as if not installed
    e = rejected(_pdf(1))
    assert (e.status, e.code) == (415, "pdf_unavailable")
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/gateway/test_inputs.py -q`
Expected: collection error, `ModuleNotFoundError: No module named 'ledgerline.gateway'`.

- [ ] **Step 3: Add the `pdf` extra and lock it (needs PyPI)**

```diff
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -29,6 +29,8 @@ deploy = [
 claude = [
     "anthropic>=2.18.0",
 ]
+# Gateway PDF uploads (Plan 4): PDFium wheels, Apache-2.0 OR BSD-3-Clause; no system packages.
+pdf = ["pypdfium2==4.30.0"]
 
 [project.scripts]
 ledgerline = "ledgerline.cli:main"
```

```bash
uv lock
uv sync --all-extras
uv run python -c "import pypdfium2 as p; print(p.V_PYPDFIUM2, p.V_LIBPDFIUM)"
```

Expected: `uv.lock` gains `pypdfium2` 4.30.0 and the `pdf` extra; the last line prints `4.30.0` and a PDFium build number. CI runs `uv sync --locked --all-extras`, so the lock must be committed with this task. (Not run at plan time: no network. The plan's verification installed the cached `pypdfium2-4.30.0` win_amd64 wheel into the scratch venv.)

- [ ] **Step 4: Create the package**

`ledgerline/gateway/__init__.py`:

```python
"""Public gateway (spec §10): upload page, /v1/extract, trusted-lane routing."""
```

`ledgerline/gateway/inputs.py`:

```python
"""Gateway uploads: sniff, cap and normalise one photo or a one-page PDF (spec §10, G5, G7).

Everything here works on bytes in memory. Nothing is written to disk or to a log: the caller
logs only the size, the type and the sha256 that `Prepared` carries.

Caps, all applied before any miner call:
- the upload itself: at most MAX_UPLOAD_BYTES, and a PNG, a JPEG or a PDF by its magic bytes
  (the declared content type is ignored);
- decoded pixels: at most MAX_PIXELS, checked from the image header before anything is
  decoded, so a small file that would decode to a huge bitmap (a decompression bomb) is refused
  first; Pillow's own bomb check (2 x Image.MAX_IMAGE_PIXELS) is mapped to the same error;
- a PDF has exactly one page of at most MAX_PDF_POINTS per side, and is rendered at most
  MAX_SIDE pixels on its long side;
- what the miner gets: the long side scaled down to MAX_SIDE, EXIF (GPS, camera) dropped,
  re-encoded to at most protocol.models.MAX_IMAGE_BYTES, the validator's own image cap.
"""

from __future__ import annotations

import hashlib
import io
import threading
from dataclasses import dataclass
from typing import Any

from ..protocol.models import MAX_IMAGE_BYTES

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # a 12 MP phone JPEG is 2-6 MB
MAX_PIXELS = 50_000_000  # decoded; 12 MP phones are far below, 50 MP sensors just fit
MAX_SIDE = 2048  # long side sent to the miner; the validator's pages are ~1240 px wide
MAX_PDF_POINTS = 14_400.0  # 200 inches: PDF user units are 1/72 inch
PDF_MAX_SCALE = 300 / 72  # never render a PDF above 300 dpi
JPEG_QUALITIES = (90, 80, 70)
HEIF_BRANDS = (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1", b"avif")
# PDFium is not thread-safe: every PDF call runs under this lock, one document at a time.
_PDF_LOCK = threading.Lock()


class UploadRejected(ValueError):
    """An upload the gateway will not send to a miner. `status` is the HTTP status, `code` a
    stable machine-readable reason, `detail` one plain sentence for the person."""

    def __init__(self, status: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


@dataclass(frozen=True)
class Prepared:
    image: bytes  # what the miner gets
    mime: str  # "image/png" or "image/jpeg"
    kind: str  # the upload's type: "png", "jpeg" or "pdf"
    upload_bytes: int
    upload_sha256: str
    width: int
    height: int


def sniff(data: bytes) -> str:
    """The upload's type from its first bytes: png, jpeg, pdf, heif or unknown."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data[4:8] == b"ftyp" and data[8:12] in HEIF_BRANDS:
        return "heif"
    return "unknown"


def _too_many(w: int, h: int) -> UploadRejected:
    return UploadRejected(413, "too_many_pixels",
                          f"the image is {w}x{h} pixels; the limit is {MAX_PIXELS:,} pixels")


def _open_image(data: bytes, kind: str) -> Any:
    from PIL import Image

    try:
        im = Image.open(io.BytesIO(data), formats=["PNG" if kind == "png" else "JPEG"])
    except Image.DecompressionBombError as e:
        raise UploadRejected(413, "too_many_pixels",
                             f"the image is over {MAX_PIXELS:,} pixels") from e
    w, h = im.size
    if w * h > MAX_PIXELS:  # from the header: nothing has been decoded yet
        raise _too_many(w, h)
    if kind == "jpeg":
        im.draft("RGB", (MAX_SIDE, MAX_SIDE))  # decode big JPEGs at 1/2, 1/4 or 1/8 scale
    im.load()
    return im


def _render_pdf(data: bytes) -> Any:
    try:
        import pypdfium2 as pdfium
    except ImportError as e:
        raise UploadRejected(415, "pdf_unavailable", "PDF uploads are not enabled on this "
                             "gateway (the 'pdf' extra is not installed)") from e
    with _PDF_LOCK:
        try:
            pdf = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as e:
            raise UploadRejected(422, "pdf_unreadable", "the PDF could not be opened (damaged "
                                 "or password-protected)") from e
        try:
            if len(pdf) != 1:
                raise UploadRejected(422, "pdf_pages", f"the PDF has {len(pdf)} pages; upload "
                                     "a single page")
            page = pdf[0]
            try:
                w, h = page.get_size()
                if not (0 < w <= MAX_PDF_POINTS and 0 < h <= MAX_PDF_POINTS):
                    raise UploadRejected(422, "pdf_page_size", "the PDF page size is out of "
                                         "range")
                bitmap = page.render(scale=min(PDF_MAX_SCALE, MAX_SIDE / max(w, h)))
                try:
                    return bitmap.to_pil().convert("RGB")  # a copy: the bitmap is closed next
                finally:
                    bitmap.close()
            finally:
                page.close()
        finally:
            pdf.close()


def _normalise(im: Any) -> Any:
    """Upright (EXIF orientation applied), RGB on white, long side at most MAX_SIDE, and no
    metadata carried over (im.info is dropped, so no EXIF, GPS or comments reach the miner)."""
    from PIL import Image, ImageOps

    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        im = Image.new("RGB", rgba.size, "white")
        im.paste(rgba, mask=rgba.getchannel("A"))
    elif im.mode != "RGB":
        im = im.convert("RGB")
    if max(im.size) > MAX_SIDE:
        im = im.copy()
        im.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    im.info = {}
    return im


def _encode(im: Any, prefer_png: bool) -> tuple[bytes, str]:
    if prefer_png:  # text stays crisp; a photo-like page may be too big and goes to JPEG
        buf = io.BytesIO()
        im.save(buf, "PNG")
        if buf.tell() <= MAX_IMAGE_BYTES:
            return buf.getvalue(), "image/png"
    for q in JPEG_QUALITIES:
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=q)
        if buf.tell() <= MAX_IMAGE_BYTES:
            return buf.getvalue(), "image/jpeg"
    raise UploadRejected(413, "too_detailed", "the image does not fit the miners' 3 MiB limit "
                         "even as a JPEG at quality 70")


def prepare_upload(data: bytes) -> Prepared:
    """Check and convert one upload. Raises UploadRejected; never writes anything."""
    if not data:
        raise UploadRejected(400, "empty", "no file was uploaded")
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadRejected(413, "too_large", f"the file is over {MAX_UPLOAD_BYTES:,} bytes")
    kind = sniff(data)
    if kind == "heif":
        raise UploadRejected(415, "heic", "HEIC/HEIF photos are not supported: upload a JPEG "
                             "(phone browsers convert to JPEG when you pick the photo here)")
    if kind == "unknown":
        raise UploadRejected(415, "unsupported_type", "upload a PNG or JPEG photo, or a "
                             "one-page PDF")
    try:
        im = _render_pdf(data) if kind == "pdf" else _open_image(data, kind)
        im = _normalise(im)
        out, mime = _encode(im, prefer_png=kind != "jpeg")
    except UploadRejected:
        raise
    except Exception as e:  # hostile input: any decoder failure is a 422
        raise UploadRejected(422, "undecodable", "the file could not be decoded as an image "
                             f"({type(e).__name__})") from e
    return Prepared(out, mime, kind, len(data), hashlib.sha256(data).hexdigest(), *im.size)
```

- [ ] **Step 5: Run the tests**

Run: `uv run pytest tests/gateway/test_inputs.py -q`
Expected: `18 passed` (the three PDF tests skip only if the `pdf` extra is missing).

- [ ] **Step 6: `pypdfium2` is imported lazily**

```diff
--- a/tests/test_boundaries.py
+++ b/tests/test_boundaries.py
@@ -10,7 +10,7 @@ SCRIPT = textwrap.dedent("""
     for m in pkgutil.walk_packages(ledgerline.__path__, "ledgerline."):
         importlib.import_module(m.name)
     heavy = [n for n in ("bittensor", "rapidocr", "onnxruntime", "playwright",
-                                   "anthropic") if n in sys.modules]
+                                   "anthropic", "pypdfium2") if n in sys.modules]
     print(",".join(heavy))
 """)
 
```

Run: `uv run pytest tests/test_boundaries.py -q`
Expected: `2 passed`.

- [ ] **Step 7: The deploy lock carries the extra (needs PyPI)**

```bash
uv export --frozen --no-dev --extra chain --extra ocr --extra deploy --extra claude --extra pdf --no-emit-project -o deploy/requirements.lock.txt
```

Then add one line to `test_lockfile_has_hashes_and_pins` in `tests/test_deploy_kit.py`, after the `anthropic` assertion:

```python
    assert re.search(r"^pypdfium2==4\.30\.0", text, re.MULTILINE)  # the pdf extra (gateway)
```

Run: `uv run pytest tests/test_deploy_kit.py -q`
Expected: all pass. (This line and the export were not run at plan time; the rest of the file was.)

- [ ] **Step 8: Full suite and lint**

Run: `uv run pytest -q && uv run ruff check .`
Expected: no failures; `All checks passed!`.

- [ ] **Step 9: Commit**

```bash
git add ledgerline/gateway/__init__.py ledgerline/gateway/inputs.py tests/gateway/test_inputs.py pyproject.toml uv.lock deploy/requirements.lock.txt tests/test_boundaries.py tests/test_deploy_kit.py
git commit -m "$(cat <<'EOF'
gateway: upload intake with caps before any miner call

PNG/JPEG/one-page PDF by magic bytes, 10 MiB, 50 MP from the header,
EXIF dropped, long side 2048, re-encoded under the validator's 3 MiB cap.
PDF through the new optional extra pdf (pypdfium2 4.30.0), lazily imported.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
```

---

### Task 2: The accuracy book: routing order and accuracy context from published logs

**Files:**
- Create: `ledgerline/gateway/accuracy.py`, `tests/gateway/test_accuracy.py`

**Interfaces:**
- Consumes: `validator.logs.load_index`, `read_log`, `log_name`, `leaderboard_rows`, `publish_due`/`write_log` (tests); round-log fields `docs[].schema_id`, `miners[].results[]` (`doc_id`, `score`, `valid`, `reason`, `f1_rows`, `field_values`), `validator.hotkey`, `registered`, `formula`.
- Produces: `Book` (`latest_round`, `rounds`, `formula`, `validator`, `registered`, `rows`, `stats`; `skill(hk)`, `order(trusted) -> list[str]`, `context(hk, schema_id) -> dict`), `load_book(public_dir, hotkeys, last=20)`, `BookCache(public_dir, hotkeys).get()`, `schema_stats(logs, hotkey)`, `BASIS`.

- [ ] **Step 1: Write the failing tests**

`tests/gateway/test_accuracy.py`:

```python
from ledgerline.gateway.accuracy import BASIS, BookCache, load_book, schema_stats
from ledgerline.validator.logs import log_name, publish_due, write_log

DOCS = [{"doc_id": "d1", "schema_id": "receipt.v1"}, {"doc_id": "d2", "schema_id": "receipt.v1"},
        {"doc_id": "d3", "schema_id": "commercial_invoice.v1"}]


def ok(doc_id, score=1.0, fields=None, f1=1.0):
    return {"doc_id": doc_id, "score": score, "valid": True, "reason": "", "latency_s": 2.0,
            "f1_rows": f1, "field_values": fields if fields is not None else {"total": 1.0}}


def failed(doc_id, reason="timeout"):
    return {"doc_id": doc_id, "score": 0.0, "valid": False, "reason": reason, "latency_s": 20.0,
            "f1_rows": 0.0, "field_values": {}}


def round_log(i, miners, validator="vali"):
    """miners: hotkey -> (uid, skill, results)."""
    return {
        "version": "ll-round/3", "round": i, "end_block": 100 * i, "formula": "v4-syn-llr",
        "validator": {"hotkey": validator, "uid": 0}, "registered": sorted([*miners, validator]),
        "docs": DOCS,
        "miners": [{"uid": uid, "hotkey": hk, "coldkey": "ck-" + hk, "results": res}
                   for hk, (uid, _s, res) in miners.items()],
        "skills": {hk: s for hk, (_u, s, _r) in miners.items()},
        "weights": {"status": "not_due"},
        "post_state": {"miners": {hk: {"n": {"syn": i}, "ema": {"syn": 0.9},
                                       "latencies": [[2.0]]} for hk in miners}},
    }


def publish(tmp_path, *logs):
    priv, pub = tmp_path / "data" / "rounds", tmp_path / "public"
    for lg in logs:
        write_log(priv, lg)
    publish_due(priv, pub, current_block=10**9, tempo=10)
    return pub


def fleet(i, *, a=0.8, b=0.9, off=0.99):
    good = [ok("d1"), ok("d2"), ok("d3")]
    return round_log(i, {"a": (11, a, good), "b": (12, b, good), "off": (8, off, good)})


def test_order_is_best_published_skill_among_the_trusted_only(tmp_path):
    book = load_book(publish(tmp_path, fleet(1)), ["a", "b", "c"])
    assert book.order(["a", "b", "c"]) == ["b", "a", "c"]  # c: no published skill, last
    assert "off" not in book.order(["a", "b", "c"])  # 0.99, but not trusted: never routed to
    assert book.order(["c", "a"]) == ["a", "c"]


def test_without_published_rounds_the_configured_order_stands(tmp_path):
    book = load_book(tmp_path / "public", ["a", "b"])
    assert book.latest_round is None and book.order(["b", "a"]) == ["b", "a"]
    ctx = book.context("a", "receipt.v1")
    assert ctx["miner"] is None and ctx["schema"] is None and ctx["basis"] == BASIS


def test_schema_stats_count_failures_as_zero_and_fields_over_valid_answers():
    lg = round_log(1, {"a": (11, 0.8, [
        ok("d1", score=0.9, fields={"total": 1.0, "seller.name": 0.5}, f1=0.8),
        failed("d2"),
        ok("d3", score=1.0, fields={"total": -3.0}),
    ])})
    s = schema_stats([lg], "a")
    r = s["receipt.v1"]
    assert (r["docs"], r["valid_docs"], r["mean_doc_acc"], r["line_items_f1"]) == (2, 1, 0.45, 0.8)
    assert r["fields"] == {"seller.name": {"n": 1, "exact": 0.0, "mean_value": 0.5},
                           "total": {"n": 1, "exact": 1.0, "mean_value": 1.0}}
    assert s["commercial_invoice.v1"]["fields"]["total"] == {"n": 1, "exact": 0.0,
                                                             "mean_value": -3.0}
    assert schema_stats([lg], "nobody") == {}


def test_context_names_its_basis_round_and_sample(tmp_path):
    pub = publish(tmp_path, fleet(1), fleet(2), fleet(3))
    book = load_book(pub, ["a", "b"], last=2)
    assert book.latest_round == 3 and book.rounds == (2, 3)
    assert book.validator == "vali" and "off" in book.registered
    ctx = book.context("b", "receipt.v1")
    assert ctx["basis"] == BASIS and ctx["published_round"] == 3
    assert ctx["formula"] == "v4-syn-llr"
    assert ctx["miner"]["uid"] == 12 and ctx["miner"]["skill"] == 0.9
    assert ctx["miner"]["rounds_scored"] == 3 and ctx["miner"]["median_latency_s"] == 2.0
    assert ctx["schema"]["rounds"] == [2, 3] and ctx["schema"]["docs"] == 4  # 2 docs x 2 rounds
    assert book.context("b", "vn_einvoice.v1")["schema"] is None
    assert "off" not in book.stats and "off" not in book.rows


def test_an_unreadable_log_is_skipped(tmp_path):
    pub = publish(tmp_path, fleet(1), fleet(2))
    (pub / "rounds" / log_name(2)).write_bytes(b"not gzip")
    book = load_book(pub, ["a"])
    assert book.latest_round == 1 and book.rounds == (1,)


def test_cache_reloads_when_a_round_is_published(tmp_path):
    pub = publish(tmp_path, fleet(1, a=0.5, b=0.4))
    cache = BookCache(pub, ["a", "b"])
    assert cache.get().latest_round == 1 and cache.get().order(["a", "b"]) == ["a", "b"]
    publish(tmp_path, fleet(1, a=0.5, b=0.4), fleet(2, a=0.1, b=0.6))
    assert cache.get().latest_round == 2 and cache.get().order(["a", "b"]) == ["b", "a"]
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/gateway/test_accuracy.py -q`
Expected: `ModuleNotFoundError: No module named 'ledgerline.gateway.accuracy'`.

- [ ] **Step 3: Implement**

`ledgerline/gateway/accuracy.py`:

```python
"""What the gateway may say about a miner's accuracy (spec §10, G4), and who it asks first (G2).

Only the validator's *published* round logs are read (public/rounds), the same files the
leaderboard is built from: nothing newer than the 2-tempo publication delay is shown, so the
gateway cannot leak scores that commit-reveal still hides.

There is no ground truth for an upload. What this module reports is the serving miner's
measured accuracy on the generated documents of the same schema:
- from the latest published round: skill, EMA, rounds scored, median latency, cluster
  (`validator.logs.leaderboard_rows`, the leaderboard's own numbers);
- over the newest LAST_ROUNDS published rounds, per schema: documents, valid answers, mean
  doc_acc (failures count 0), mean line-item F1 and, per header field, the share of exact
  answers (v_f = +1) and the mean field value v_f (spec §5: +1 best, -3 a wrong critical field).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..validator.logs import leaderboard_rows, load_index, log_name, read_log

log = logging.getLogger("ledgerline.gateway")

LAST_ROUNDS = 20  # ~10 h of published rounds at 30-minute rounds
BASIS = ("There is no ground truth for your upload, so nobody can score this answer. The "
         "figures shown are this miner's measured accuracy on generated documents of the same "
         "schema, taken from the validator's published round logs.")


def _r(x: float) -> float:
    return round(x, 4)


def schema_stats(logs: Iterable[Mapping[str, Any]], hotkey: str) -> dict[str, dict[str, Any]]:
    """Per-schema accuracy of `hotkey` over `logs` (round-log dicts), see the module doc."""
    acc: dict[str, dict[str, Any]] = {}
    for lg in logs:
        schema_of = {d.get("doc_id"): d.get("schema_id") for d in lg.get("docs") or []}
        for m in lg.get("miners") or []:
            if m.get("hotkey") != hotkey:
                continue
            for r in m.get("results") or []:
                sid = schema_of.get(r.get("doc_id"))
                if not isinstance(sid, str):
                    continue
                s = acc.setdefault(sid, {"docs": 0, "valid": 0, "score": 0.0, "f1": 0.0,
                                         "fields": {}})
                s["docs"] += 1
                s["score"] += float(r.get("score") or 0.0)
                if r.get("valid") is True and not r.get("reason"):
                    s["valid"] += 1
                    s["f1"] += float(r.get("f1_rows") or 0.0)
                    for path, v in (r.get("field_values") or {}).items():
                        f = s["fields"].setdefault(path, [0, 0, 0.0])
                        f[0] += 1
                        f[1] += v == 1.0
                        f[2] += float(v)
    return {sid: {"docs": s["docs"], "valid_docs": s["valid"],
                  "mean_doc_acc": _r(s["score"] / s["docs"]),
                  "line_items_f1": _r(s["f1"] / s["valid"]) if s["valid"] else None,
                  "fields": {p: {"n": n, "exact": _r(e / n), "mean_value": _r(t / n)}
                             for p, (n, e, t) in sorted(s["fields"].items())}}
            for sid, s in sorted(acc.items())}


@dataclass(frozen=True)
class Book:
    """A snapshot of the published logs, restricted to the trusted hotkeys."""

    latest_round: int | None = None
    rounds: tuple[int, ...] = ()  # the published rounds summarised, oldest first
    formula: str | None = None
    validator: str | None = None  # the validator hotkey of the latest published round
    registered: frozenset[str] = frozenset()  # its metagraph hotkeys
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)  # leaderboard row per hotkey
    stats: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)

    def skill(self, hotkey: str) -> float | None:
        row = self.rows.get(hotkey)
        return None if row is None else float(row["skill"])

    def order(self, trusted: Sequence[str]) -> list[str]:
        """The trusted hotkeys, best published skill first; ties and hotkeys with no published
        skill keep their configured order, the latter last. Nothing else is ever returned:
        a hotkey off the list is never routed to, however well it scores (G2)."""
        pos = {hk: k for k, hk in enumerate(trusted)}

        def key(hk: str) -> tuple[int, float, int]:
            s = self.skill(hk)
            return (1, 0.0, pos[hk]) if s is None else (0, -s, pos[hk])

        return sorted(dict.fromkeys(trusted), key=key)

    def context(self, hotkey: str, schema_id: str) -> dict[str, Any]:
        """The accuracy context returned with an answer served by `hotkey` (G4)."""
        row = self.rows.get(hotkey)
        miner = None if row is None else {
            "uid": row["uid"], "skill": _r(row["skill"]), "ema_syn": _r(row["ema_syn"]),
            "rounds_scored": row["rounds"],
            "median_latency_s": (None if row["median_latency_s"] is None
                                 else _r(row["median_latency_s"])),
            "cluster": row["cluster"], "cluster_size": row["cluster_size"],
            "latest_round_valid_docs": row["valid_docs"], "latest_round_docs": row["docs"]}
        schema = (self.stats.get(hotkey) or {}).get(schema_id)
        return {"basis": BASIS, "hotkey": hotkey, "published_round": self.latest_round,
                "formula": self.formula, "miner": miner,
                "schema": None if schema is None else {
                    "schema_id": schema_id,
                    "rounds": [self.rounds[0], self.rounds[-1]] if self.rounds else None,
                    **schema}}


def load_book(public_dir: Path, hotkeys: Sequence[str], last: int = LAST_ROUNDS) -> Book:
    """Read the newest `last` published logs. A log that cannot be read is skipped with a
    warning (the context then covers fewer rounds); nothing here raises for bad content."""
    rounds_dir = Path(public_dir) / "rounds"
    try:
        published = sorted(int(i) for i in load_index(rounds_dir))
    except (OSError, ValueError) as e:
        log.warning("gateway: published index unreadable: %s", type(e).__name__)
        return Book()
    logs: list[tuple[int, dict[str, Any]]] = []
    for i in published[-last:]:
        try:
            logs.append((i, read_log(rounds_dir / log_name(i))))
        except (OSError, ValueError, EOFError) as e:
            log.warning("gateway: round %d unreadable: %s", i, type(e).__name__)
    if not logs:
        return Book()
    latest_i, latest = logs[-1]
    want = set(hotkeys)
    try:
        rows = {r["hotkey"]: r for r in leaderboard_rows(latest) if r["hotkey"] in want}
    except (KeyError, TypeError, ValueError) as e:
        log.warning("gateway: round %d has no usable miner rows: %s", latest_i, type(e).__name__)
        rows = {}
    validator = (latest.get("validator") or {}).get("hotkey")
    return Book(latest_round=latest_i, rounds=tuple(i for i, _ in logs),
                formula=latest.get("formula"),
                validator=validator if isinstance(validator, str) else None,
                registered=frozenset(x for x in latest.get("registered") or []
                                     if isinstance(x, str)),
                rows=rows,
                stats={hk: schema_stats((lg for _, lg in logs), hk) for hk in hotkeys})


class BookCache:
    """The current Book, reloaded when public/rounds/index.json changes (thread-safe)."""

    def __init__(self, public_dir: Path, hotkeys: Sequence[str], last: int = LAST_ROUNDS):
        self.public_dir, self.hotkeys, self.last = Path(public_dir), tuple(hotkeys), last
        self._lock = threading.Lock()
        self._sig: tuple[int, int] | None = None
        self._book = Book()

    def _signature(self) -> tuple[int, int] | None:
        try:
            st = (self.public_dir / "rounds" / "index.json").stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def get(self) -> Book:
        with self._lock:
            sig = self._signature()
            if sig != self._sig:
                self._book = load_book(self.public_dir, self.hotkeys, self.last)
                self._sig = sig
            return self._book
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/gateway/test_accuracy.py -q`
Expected: `6 passed`.

- [ ] **Step 5: Full suite and lint**

Run: `uv run pytest -q && uv run ruff check .`
Expected: no failures; `All checks passed!`.

- [ ] **Step 6: Commit**

```bash
git add ledgerline/gateway/accuracy.py tests/gateway/test_accuracy.py
git commit -m "$(cat <<'EOF'
gateway: routing order and accuracy context from published logs

Trusted hotkeys by published skill (off-list never returned); per-schema
doc_acc, line-item F1 and per-field exact share over the last 20 rounds.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
```

---

### Task 3: Limits: per-IP window, daily usage, hashed API keys

**Files:**
- Create: `ledgerline/gateway/limits.py`, `tests/gateway/test_limits.py`

**Interfaces:**
- Consumes: `canon.canonical_json`, `canon.sha256_hex`, `validator.state.atomic_write(path, data, mode)`.
- Produces: `IpLimiter(per_hour, window_s=3600, max_ips=10_000, clock=...)`, `.allow(ip) -> bool`, `.per_hour`; `UsageLedger(path, daily_cap, today=utc_day)`, `.remaining()`, `.key_used(id)`, `.try_call(first=..., key_id=None, key_quota=None) -> "" | "daily_cap" | "key_quota"`; `KeyStore(path)`, `.add(label, daily) -> (key, id)`, `.revoke(id)`, `.entries()`, `.lookup(key) -> KeyEntry | None`; `KeyEntry(id, label, created, daily)`; `new_key()`, `key_id(key)`, `KEY_RE`.

- [ ] **Step 1: Write the failing tests**

`tests/gateway/test_limits.py`:

```python
import json
import os

import pytest

from ledgerline.gateway.limits import KEY_RE, IpLimiter, KeyStore, UsageLedger, key_id, new_key


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_ip_limit_is_a_sliding_hour_per_address():
    c = Clock()
    lim = IpLimiter(3, clock=c)
    assert [lim.allow("1.2.3.4") for _ in range(4)] == [True, True, True, False]
    assert lim.allow("5.6.7.8")  # another address has its own window
    c.t += 3599
    assert not lim.allow("1.2.3.4")
    c.t += 2  # the first three are now more than an hour old
    assert lim.allow("1.2.3.4")


def test_ip_limiter_memory_is_bounded():
    lim = IpLimiter(1, max_ips=2, clock=Clock())
    for ip in ("a", "b", "c"):
        assert lim.allow(ip)
    assert len(lim._hits) == 2 and "a" not in lim._hits


def test_daily_cap_counts_every_miner_call_and_persists(tmp_path):
    p = tmp_path / "usage.json"
    day = ["2026-12-12"]
    led = UsageLedger(p, 3, today=lambda: day[0])
    assert led.try_call(first=True) == "" and led.try_call(first=False) == ""  # a fallback
    assert led.remaining() == 1
    again = UsageLedger(p, 3, today=lambda: day[0])  # a restart keeps the day's count
    assert again.try_call(first=True) == "" and again.try_call(first=True) == "daily_cap"
    assert json.loads(p.read_text()) == {"calls": 3, "day": "2026-12-12", "keys": {}}
    day[0] = "2026-12-13"  # a new UTC day starts at zero
    assert again.remaining() == 3 and again.try_call(first=True) == ""
    if os.name != "nt":
        assert p.stat().st_mode & 0o777 == 0o600


def test_key_quota_counts_requests_not_fallbacks(tmp_path):
    led = UsageLedger(tmp_path / "usage.json", 100, today=lambda: "2026-12-12")
    assert led.try_call(first=True, key_id="k1", key_quota=2) == ""
    assert led.try_call(first=False, key_id="k1", key_quota=2) == ""  # same request
    assert led.try_call(first=True, key_id="k1", key_quota=2) == ""
    assert led.try_call(first=True, key_id="k1", key_quota=2) == "key_quota"
    assert led.key_used("k1") == 2 and led.remaining() == 97
    assert led.try_call(first=True, key_id="k2", key_quota=2) == ""


def test_keys_are_stored_hashed_and_shown_once(tmp_path):
    store = KeyStore(tmp_path / "gw" / "keys.json")
    key, kid = store.add("judge 1", 20)
    assert KEY_RE.fullmatch(key) and kid == key_id(key)
    text = (tmp_path / "gw" / "keys.json").read_text()
    assert key not in text and key[4:] not in text  # only the sha256
    e = store.lookup(key)
    assert (e.id, e.label, e.daily) == (kid, "judge 1", 20)
    assert store.lookup(new_key()) is None and store.lookup("llk_short") is None
    assert store.lookup(key[:-1] + ("A" if key[-1] != "A" else "B")) is None
    if os.name != "nt":
        assert (tmp_path / "gw" / "keys.json").stat().st_mode & 0o777 == 0o600


def test_a_revoked_key_stops_working_without_a_restart(tmp_path):
    path = tmp_path / "keys.json"
    running = KeyStore(path)  # the gateway's store
    key, kid = KeyStore(path).add("x", 5)  # `ledgerline gateway-key new`, another process
    assert running.lookup(key) is not None
    assert KeyStore(path).revoke(kid) and not KeyStore(path).revoke(kid)
    assert running.lookup(key) is None
    assert [e.id for e in running.entries()] == []


@pytest.mark.parametrize("label,daily", [("", 5), ("a" * 65, 5), ("bad\nlabel", 5), ("ok", 0)])
def test_key_labels_and_quotas_are_validated(tmp_path, label, daily):
    with pytest.raises(ValueError):
        KeyStore(tmp_path / "keys.json").add(label, daily)
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/gateway/test_limits.py -q`
Expected: `ModuleNotFoundError: No module named 'ledgerline.gateway.limits'`.

- [ ] **Step 3: Implement**

`ledgerline/gateway/limits.py`:

```python
"""Cost and abuse control for the gateway (G6): per-IP rate limit, daily call cap, API keys.

Every gateway extraction spends real API money at the miner (README section 8: $0.00093 per
call on ll-vlm, $0.00104 at peak on ll-vlmb), so the limits are counted where the money goes:
- IpLimiter: extraction requests per client IP per hour, page and API alike. In memory only:
  IP addresses are never written to disk or logs (G7).
- UsageLedger: per UTC day, miner calls (the global cap; a fallback is a second call) and
  extraction requests per API key (the key's free quota). Persisted in usage.json, so a
  restart does not reset the day.
- KeyStore: API keys, stored only as sha256 in keys.json (chmod 600). `new_key` makes a key that
  is shown once; the gateway logs only its id (the first 12 hex digits of its sha256).
"""

from __future__ import annotations

import datetime as dt
import hmac
import json
import re
import secrets
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..canon import canonical_json, sha256_hex
from ..validator.state import atomic_write

KEY_PREFIX = "llk_"
KEY_RE = re.compile(r"llk_[A-Za-z0-9_-]{32}")
LABEL_RE = re.compile(r"[A-Za-z0-9 ._-]{1,64}")


def utc_day() -> str:
    return dt.datetime.now(dt.UTC).date().isoformat()


def utc_now() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class IpLimiter:
    """At most `per_hour` requests per IP in any sliding `window_s`. Tracks at most `max_ips`
    addresses (the least recently seen is forgotten first), so memory stays bounded."""

    def __init__(self, per_hour: int, *, window_s: float = 3600.0, max_ips: int = 10_000,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.per_hour, self.window_s, self.max_ips = per_hour, window_s, max_ips
        self._clock = clock
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(self, ip: str) -> bool:
        """Count one request from `ip`; False (and nothing counted) when it is over its limit."""
        now = self._clock()
        q = self._hits.get(ip)
        if q is None:
            q = self._hits[ip] = deque()
            while len(self._hits) > self.max_ips:
                self._hits.popitem(last=False)
        else:
            self._hits.move_to_end(ip)
        while q and q[0] <= now - self.window_s:
            q.popleft()
        if len(q) >= self.per_hour:
            return False
        q.append(now)
        return True


class UsageLedger:
    """Daily counters (UTC): miner calls against `daily_cap`, extraction requests per key."""

    def __init__(self, path: Path, daily_cap: int, *,
                 today: Callable[[], str] = utc_day) -> None:
        self.path, self.daily_cap, self._today = Path(path), daily_cap, today
        self._lock = threading.Lock()
        self.day, self.calls, self.keys = today(), 0, {}
        try:
            d = json.loads(self.path.read_bytes())
        except FileNotFoundError:
            return
        if d.get("day") == self.day:  # another day's counts are simply not loaded
            self.calls, self.keys = int(d["calls"]), {str(k): int(v) for k, v in d["keys"].items()}

    def _roll(self) -> None:
        today = self._today()
        if today != self.day:
            self.day, self.calls, self.keys = today, 0, {}

    def _save(self) -> None:
        atomic_write(self.path, canonical_json(
            {"day": self.day, "calls": self.calls, "keys": self.keys}), 0o600)

    def remaining(self) -> int:
        with self._lock:
            self._roll()
            return max(0, self.daily_cap - self.calls)

    def key_used(self, key_id: str) -> int:
        with self._lock:
            self._roll()
            return self.keys.get(key_id, 0)

    def try_call(self, *, first: bool, key_id: str | None = None,
                 key_quota: int | None = None) -> str:
        """Count one miner call. `first` marks a request's first call, which also counts one
        request against the key's quota. Returns "" when the call may go ahead, else why not:
        "daily_cap" or "key_quota" (then nothing is counted)."""
        with self._lock:
            self._roll()
            if self.calls >= self.daily_cap:
                return "daily_cap"
            if first and key_id is not None:
                if key_quota is not None and self.keys.get(key_id, 0) >= key_quota:
                    return "key_quota"
                self.keys[key_id] = self.keys.get(key_id, 0) + 1
            self.calls += 1
            self._save()
            return ""


def new_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(24)  # 32 characters after the prefix


def key_id(key: str) -> str:
    return sha256_hex(key.encode())[:12]


@dataclass(frozen=True)
class KeyEntry:
    id: str
    label: str
    created: str
    daily: int


class KeyStore:
    """keys.json: {"keys": {id: {"sha256", "label", "created", "daily"}}}. Re-read whenever the
    file changes, so `ledgerline gateway-key new|revoke` takes effect without a restart."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._sig: tuple[int, int] | None = None
        self._keys: dict[str, dict] = {}
        self._lock = threading.Lock()

    def _load(self) -> dict[str, dict]:
        with self._lock:
            try:
                st = self.path.stat()
            except FileNotFoundError:
                self._sig, self._keys = None, {}
                return self._keys
            sig = (st.st_mtime_ns, st.st_size)
            if sig != self._sig:
                self._keys = dict(json.loads(self.path.read_bytes())["keys"])
                self._sig = sig
            return self._keys

    def _write(self, keys: dict[str, dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        atomic_write(self.path, canonical_json({"keys": keys}), 0o600)

    def add(self, label: str, daily: int) -> tuple[str, str]:
        """Create a key: returns (key, id). The key itself is never stored."""
        if not LABEL_RE.fullmatch(label):
            raise ValueError("a label is 1-64 letters, digits, spaces, '.', '_' or '-'")
        if daily < 1:
            raise ValueError("the daily quota must be at least 1")
        keys = dict(self._load())
        key = new_key()
        kid = key_id(key)
        keys[kid] = {"sha256": sha256_hex(key.encode()), "label": label, "created": utc_now(),
                     "daily": daily}
        self._write(keys)
        return key, kid

    def revoke(self, kid: str) -> bool:
        keys = dict(self._load())
        if keys.pop(kid, None) is None:
            return False
        self._write(keys)
        return True

    def entries(self) -> list[KeyEntry]:
        return [KeyEntry(k, v["label"], v["created"], int(v["daily"]))
                for k, v in sorted(self._load().items())]

    def lookup(self, key: str) -> KeyEntry | None:
        if not KEY_RE.fullmatch(key):
            return None
        h = sha256_hex(key.encode())
        v = self._load().get(h[:12])
        if v is None or not hmac.compare_digest(v["sha256"], h):
            return None
        return KeyEntry(h[:12], v["label"], v["created"], int(v["daily"]))
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/gateway/test_limits.py -q`
Expected: `10 passed` (the two mode checks run on Linux/macOS only).

- [ ] **Step 5: Full suite and lint**

Run: `uv run pytest -q && uv run ruff check .`
Expected: no failures; `All checks passed!`.

- [ ] **Step 6: Commit**

```bash
git add ledgerline/gateway/limits.py tests/gateway/test_limits.py
git commit -m "$(cat <<'EOF'
gateway: per-IP limit, daily call cap and hashed API keys

IP addresses stay in memory; usage.json counts miner calls per UTC day and
requests per key; keys.json keeps only sha256, re-read on change.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
```

---

### Task 4: Trusted-lane routing: sign, send, verify, fall back

**Files:**
- Create: `ledgerline/gateway/route.py`, `tests/gateway/conftest.py`, `tests/gateway/test_route.py`

**Interfaces:**
- Consumes: `validator.query._fetch(client, target, body, signer, timeout) -> Reply` and `Target(uid, hotkey, coldkey, url)` (private, already reused by `miner/backends/adversarial.py`), `protocol.models.build_request/to_body/new_request_id/envelope_problem`, `protocol.caps.check_response`, `schemas.validate`, `schemas.registry.MAX_ROWS`, `validator.judge.Verify`, `protocol.auth.RequestSigner`.
- Produces: `TrustedMiner(hotkey, url)`; `extract_trusted(order, schema_id, image, mime, *, signer, verify, try_call, timeout_s=20.0, transport=None) -> Served`; `Served(hotkey, request_id, result, confidence, latency_s, attempts)`; `Attempt(hotkey, outcome, latency_s)`; `NoAnswer(reason, attempts)` with reason `daily_cap`, `key_quota` or `all_failed`; `check_reply(...)`; `confidence_of(obj)`. Test fixture `fleet` (`Fleet`: `.add(hotkey, port, backend, allow=("gw",), signer=None) -> TrustedMiner`, `.router`, `.signer`, `.verify`, `.truth`, `.run_rounds(tmp_path, miners, n=3) -> ValidatorConfig`; backends `Fixed`, `Fails`, `Slow`, `Oracle`).

The conftest serves the real `ledgerline.miner.server.create_app` (its allowlist, its 413/401/403 order, its response signing) over `httpx.ASGITransport`, with the fake sr25519 of `tests/test_network_e2e.py`. `run_rounds` is used from Task 7 on.

- [ ] **Step 1: Write the failing tests**

`tests/gateway/conftest.py`:

```python
"""Gateway test fleet: real miner apps (ledgerline.miner.server) over ASGI, fake sr25519.

Shared through the `fleet` fixture: importlib mode gives conftest modules no importable name.
"""

import asyncio
import hashlib

import httpx
import pytest

from ledgerline.gateway.route import TrustedMiner
from ledgerline.gen.round import RenderedDoc, build_truth, doc_id, plan_round, truth_sha256
from ledgerline.miner.auth import Authorizer
from ledgerline.miner.server import create_app
from ledgerline.protocol.auth import AuthFailed
from ledgerline.protocol.caps import MAX_BODY
from ledgerline.protocol.signing import response_message
from ledgerline.validator.chain import Neuron
from ledgerline.validator.fakechain import FakeChain
from ledgerline.validator.logs import publish_due
from ledgerline.validator.loop import Validator, ValidatorConfig, init_validator
from ledgerline.validator.randomness import DELTA

GATEWAY = "gw"
TRUTH: dict[bytes, dict] = {}


class KeyedSigner:
    """Fake sr25519, as in tests/test_network_e2e.py: signatures bind hotkey + message."""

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
        self.apps, self.calls = {}, []

    async def handle_async_request(self, request):
        self.calls.append(request.url.port)
        return await self.apps[request.url.port].handle_async_request(request)


class Fixed:
    """Returns one fixed result (or raw body bytes) and records every job it got."""

    name = "fixed"

    def __init__(self, result):
        self.result, self.jobs = result, []

    async def extract(self, job):
        self.jobs.append(job)
        return self.result


class Fails:
    name = "fails"

    async def extract(self, job):
        raise RuntimeError("model down")


class Slow:
    name = "slow"

    async def extract(self, job):
        await asyncio.sleep(job.deadline_s + 5)
        return {}


def make_docs(seed):
    out = []
    for p in plan_round(seed, 4):
        truth = build_truth(p).truth
        did = doc_id(seed, p.doc_idx)
        img = b"img/" + did.encode()
        TRUTH[img] = truth
        out.append(RenderedDoc(did, p, truth, img, "image/png", hashlib.sha256(img).hexdigest(),
                               truth_sha256(truth)))
    return out


class Oracle:
    """The truth for validator documents (every `fail_every`-th one fails); a fixed answer for
    anything else, i.e. a gateway upload."""

    name = "oracle"

    def __init__(self, upload_answer, fail_every=0):
        self.upload_answer, self.fail_every = upload_answer, fail_every
        self.seen = self.uploads = 0

    async def extract(self, job):
        if job.image not in TRUTH:
            self.uploads += 1
            return self.upload_answer
        self.seen += 1
        if self.fail_every and self.seen % self.fail_every == 0:
            raise RuntimeError("weak miner")
        return TRUTH[job.image]


def receipt_truth():
    p = next(p for p in plan_round(b"\x05" * 32, 8) if p.schema_id == "receipt.v1")
    return build_truth(p).truth


class Fleet:
    Fixed, Fails, Slow, KeyedSigner, Oracle = Fixed, Fails, Slow, KeyedSigner, Oracle
    big_body = b'{"pad":"' + b"a" * (MAX_BODY * 2) + b'"}'

    def __init__(self):
        self.router = Router()
        self.signer = KeyedSigner(GATEWAY)
        self.verify = verify
        self.truth = receipt_truth()

    def add(self, hotkey, port, backend, *, allow=(GATEWAY,), signer=None):
        """Serve the real miner app for `hotkey` on `port`; its allowlist is `allow`."""
        app = create_app(backend=backend, verifier=HeaderVerifier(hotkey),
                         authorizer=Authorizer(allow), signer=signer or KeyedSigner(hotkey))
        self.router.apps[port] = httpx.ASGITransport(app=app)
        return TrustedMiner(hotkey, f"http://127.0.0.1:{port}")

    def run_rounds(self, tmp_path, miners, n=3):
        """Validator "vali" runs `n` rounds on FakeChain against `miners` (hotkey -> (uid,
        port, backend, allowlist)), then every round is published. Returns the config."""
        neurons = [Neuron(0, "owner", "ck", "127.0.0.1:9000", True, 1e3),
                   Neuron(1, "vali", "ck", None, True, 1e3)]
        for hk, (uid, port, backend, allow) in miners.items():
            self.add(hk, port, backend, allow=allow)
            neurons.append(Neuron(uid, hk, f"ck-{hk}", f"127.0.0.1:{port}", False, 0.0))
        chain = FakeChain(neurons, tempo=10)
        cfg = ValidatorConfig(data_dir=tmp_path / "data", public_dir=tmp_path / "public",
                              allow_local=True, timeout_s=10.0)
        init_validator(cfg, chain)
        v = Validator(cfg, chain, KeyedSigner("vali"), make_docs, lambda img, sid: {},
                      verify=verify, transport=self.router)
        for _ in range(n):
            chain.advance(DELTA)
            v.run_round()
        publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
        self.router.calls.clear()
        return cfg


@pytest.fixture
def fleet():
    return Fleet()
```

`tests/gateway/test_route.py`:

```python
import asyncio

import pytest

from ledgerline.gateway.route import NoAnswer, confidence_of, extract_trusted


def run(fleet, order, *, try_call=lambda first: "", timeout_s=10.0, schema_id="receipt.v1"):
    return asyncio.run(extract_trusted(order, schema_id, b"\x89PNG-test", "image/png",
                                       signer=fleet.signer, verify=fleet.verify,
                                       try_call=try_call, timeout_s=timeout_s,
                                       transport=fleet.router))


def test_the_first_usable_answer_is_served(fleet):
    backend = fleet.Fixed(fleet.truth)
    m = fleet.add("vlm", 9101, backend)
    s = run(fleet, [m])
    assert s.hotkey == "vlm" and s.result == fleet.truth and s.confidence == {}
    assert [a.outcome for a in s.attempts] == ["ok"] and len(s.request_id) == 32
    job = backend.jobs[0]
    assert (job.schema_id, job.image, job.mime) == ("receipt.v1", b"\x89PNG-test", "image/png")


def test_every_kind_of_failure_falls_back_to_the_next_trusted_miner(fleet):
    order = [
        fleet.add("down", 9101, fleet.Fails()),  # backend error: 500
        fleet.add("liar", 9102, fleet.Fixed(fleet.truth),
                  signer=fleet.KeyedSigner("someone-else")),  # signature by another key
        fleet.add("junk", 9103, fleet.Fixed({"total": "12"})),  # not schema-valid
        fleet.add("closed", 9104, fleet.Fixed(fleet.truth), allow=("vali",)),  # 403
        fleet.add("big", 9105, fleet.Fixed(fleet.big_body)),  # over the 256 KB response cap
        fleet.add("good", 9106, fleet.Fixed(fleet.truth)),
    ]
    s = run(fleet, order)
    assert s.hotkey == "good"
    assert [(a.hotkey, a.outcome) for a in s.attempts] == [
        ("down", "http_500"), ("liar", "bad_signature"), ("junk", "schema"),
        ("closed", "http_403"), ("big", "body_too_large"), ("good", "ok")]


def test_a_timeout_falls_back(fleet):
    order = [fleet.add("slow", 9101, fleet.Slow()), fleet.add("good", 9102,
                                                              fleet.Fixed(fleet.truth))]
    s = run(fleet, order, timeout_s=1.0)
    assert s.hotkey == "good" and s.attempts[0].outcome in ("http_504", "timeout")


def test_a_refused_call_sends_nothing(fleet):
    backend = fleet.Fixed(fleet.truth)
    m = fleet.add("vlm", 9101, backend)
    with pytest.raises(NoAnswer) as e:
        run(fleet, [m], try_call=lambda first: "daily_cap")
    assert e.value.reason == "daily_cap" and e.value.attempts == ()
    assert fleet.router.calls == [] and backend.jobs == []


def test_the_cap_is_asked_before_every_fallback(fleet):
    seen = []

    def try_call(first):
        seen.append(first)
        return "" if first else "daily_cap"

    order = [fleet.add("down", 9101, fleet.Fails()), fleet.add("good", 9102,
                                                               fleet.Fixed(fleet.truth))]
    with pytest.raises(NoAnswer) as e:
        run(fleet, order, try_call=try_call)
    assert seen == [True, False] and e.value.reason == "daily_cap"
    assert [a.hotkey for a in e.value.attempts] == ["down"] and fleet.router.calls == [9101]


def test_no_usable_answer_is_all_failed(fleet):
    with pytest.raises(NoAnswer) as e:
        run(fleet, [fleet.add("down", 9101, fleet.Fails())])
    assert e.value.reason == "all_failed" and e.value.attempts[0].outcome == "http_500"


def test_confidence_keeps_only_probabilities():
    assert confidence_of({"total": 0.9, "x": 1, "bad": 1.5, "neg": -0.1, "b": True,
                          "s": "0.5", "nan": float("nan")}) == {"total": 0.9, "x": 1.0}
    assert confidence_of(["total"]) == {} and confidence_of(None) == {}
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/gateway/test_route.py -q`
Expected: `ModuleNotFoundError: No module named 'ledgerline.gateway.route'` (raised from `conftest.py`).

- [ ] **Step 3: Implement**

`ledgerline/gateway/route.py`:

```python
"""Trusted-lane extraction (spec §10, G2, G3): sign, send, check, fall back.

The gateway sends an upload only to the miners in its trusted list (LEDGERLINE_GATEWAY_TRUSTED:
our own honest miners), best published skill first, and moves to the next one on any failure.
A reply is used only if it passes the validator's own gates (spec §5.1) minus scoring: the
miner's signature over the body, the §3.4 response caps, the envelope, and the schema. Requests
are signed with the gateway's own unregistered hotkey (btauth/1), never the validator's.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from ..protocol.auth import RequestSigner
from ..protocol.caps import check_response
from ..protocol.models import build_request, envelope_problem, new_request_id, to_body
from ..schemas import validate
from ..schemas.registry import MAX_ROWS
from ..validator.judge import Verify
from ..validator.query import Reply, Target, _fetch


@dataclass(frozen=True)
class TrustedMiner:
    hotkey: str
    url: str  # base URL, e.g. http://127.0.0.1:8091


@dataclass(frozen=True)
class Attempt:
    hotkey: str
    outcome: str  # "ok", or why this miner's reply was not used
    latency_s: float


@dataclass(frozen=True)
class Served:
    hotkey: str
    request_id: str
    result: dict[str, Any]
    confidence: dict[str, float]
    latency_s: float
    attempts: tuple[Attempt, ...]  # every miner asked, in order, the serving one last


class NoAnswer(Exception):
    """No trusted miner's answer can be returned. `reason`: "daily_cap" or "key_quota" (a limit
    stopped the call; nothing was sent), or "all_failed" (every trusted miner was tried)."""

    def __init__(self, reason: str, attempts: Sequence[Attempt] = ()) -> None:
        super().__init__(reason)
        self.reason, self.attempts = reason, tuple(attempts)


def confidence_of(obj: Any) -> dict[str, float]:
    """The envelope's per-field confidence, if the miner gave one: only str -> number in
    [0, 1] entries are kept (spec §3.2 makes it optional; our miners send {})."""
    if not isinstance(obj, dict):
        return {}
    return {k: float(v) for k, v in sorted(obj.items())
            if isinstance(k, str) and isinstance(v, int | float) and not isinstance(v, bool)
            and math.isfinite(v) and 0.0 <= v <= 1.0}


def check_reply(hotkey: str, request_id: str, schema_id: str, reply: Reply,
                verify: Verify) -> tuple[dict[str, Any], dict[str, float]] | str:
    """(result, confidence) when the reply is usable, else the reason it is not."""
    if reply.error:
        return reply.error
    body = reply.body or b""
    if not verify(hotkey, request_id, body, reply.sig):
        return "bad_signature"
    cap = check_response(body, MAX_ROWS)  # no ground truth: the absolute row cap (200)
    if not cap.ok:
        return "cap:" + cap.reason
    problem = envelope_problem(cap.obj, request_id, schema_id)
    if problem:
        return problem
    result = cap.obj["result"]
    if validate(schema_id, result):
        return "schema"
    return result, confidence_of(cap.obj.get("confidence"))


async def extract_trusted(order: Sequence[TrustedMiner], schema_id: str, image: bytes,
                          mime: str, *, signer: RequestSigner, verify: Verify,
                          try_call: Callable[[bool], str], timeout_s: float = 20.0,
                          transport: httpx.AsyncBaseTransport | None = None) -> Served:
    """Ask the miners in `order` one at a time until one answers usably. `try_call(first)` is
    asked before every call and may refuse it (a cap or a quota), which ends the request."""
    attempts: list[Attempt] = []
    async with httpx.AsyncClient(transport=transport, follow_redirects=False, trust_env=False,
                                 timeout=httpx.Timeout(timeout_s),
                                 headers={"accept-encoding": "identity"}) as client:
        for k, miner in enumerate(order):
            why = try_call(k == 0)
            if why:
                raise NoAnswer(why, attempts)
            rid = new_request_id()
            body = to_body(build_request(schema_id, image, mime, rid, int(timeout_s * 1000)))
            reply = await _fetch(client, Target(-1, miner.hotkey, "", miner.url.rstrip("/")),
                                 body, signer, timeout_s)
            got = check_reply(miner.hotkey, rid, schema_id, reply, verify)
            if isinstance(got, str):
                attempts.append(Attempt(miner.hotkey, got, round(reply.latency_s, 3)))
                continue
            attempts.append(Attempt(miner.hotkey, "ok", round(reply.latency_s, 3)))
            return Served(miner.hotkey, rid, got[0], got[1], round(reply.latency_s, 3),
                          tuple(attempts))
    raise NoAnswer("all_failed", attempts)
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/gateway -q`
Expected: `41 passed` (route 7 plus Tasks 1–3).

- [ ] **Step 5: Full suite and lint**

Run: `uv run pytest -q && uv run ruff check .`
Expected: no failures; `All checks passed!`.

- [ ] **Step 6: Commit**

```bash
git add ledgerline/gateway/route.py tests/gateway/conftest.py tests/gateway/test_route.py
git commit -m "$(cat <<'EOF'
gateway: trusted-lane routing with the validator's reply gates

Signs with the gateway hotkey, verifies the listed miner's signature, the
response caps, the envelope and the schema; any failure falls back to the
next trusted miner, and the daily cap is asked before every call.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
```

---

### Task 5: The app: upload page, `/v1/extract`, order of checks, escaping, privacy

**Files:**
- Create: `ledgerline/gateway/form.py`, `ledgerline/gateway/pages.py`, `ledgerline/gateway/app.py`, `tests/gateway/test_form.py`, `tests/gateway/test_app.py`

**Interfaces:**
- Consumes: Tasks 1–4; `schemas.SCHEMA_IDS`; `validator.logs.log_name`.
- Produces: `parse_multipart(body, content_type) -> dict[str, Part]`, `FormError`; `pages.BANNER`, `PRIVACY`, `upload_page`, `result_page`, `error_page`, `esc`; `Gateway` (dataclass: `trusted`, `book`, `keys`, `usage`, `ips`, `signer`, `verify`, `public_url`, `timeout_s=20`, `max_inflight=2`, `transport`, `clock`, `inflight`); `create_gateway_app(gw) -> FastAPI`; `identity_problem(hotkey, trusted, book) -> str` (used by Task 6); `GatewayError`; `read_capped`.

API answer (`POST /v1/extract`, 200):

```json
{"schema_id": "receipt.v1", "result": {"...": "..."}, "confidence": {},
 "served_by": {"hotkey": "5...", "uid": 11, "latency_s": 3.1, "request_id": "...",
               "attempts": [{"hotkey": "5...", "outcome": "ok", "latency_s": 3.1}]},
 "accuracy": {"basis": "There is no ground truth for your upload, ...", "hotkey": "5...",
              "published_round": 61, "formula": "v4-syn-llr",
              "miner": {"uid": 11, "skill": 0.9, "ema_syn": 0.93, "rounds_scored": 40,
                        "median_latency_s": 3.2, "cluster": 0, "cluster_size": 4,
                        "latest_round_valid_docs": 8, "latest_round_docs": 8},
              "schema": {"schema_id": "receipt.v1", "rounds": [42, 61], "docs": 50,
                         "valid_docs": 50, "mean_doc_acc": 0.95, "line_items_f1": 0.97,
                         "fields": {"total": {"n": 50, "exact": 0.98, "mean_value": 0.96}}}},
 "upload": {"bytes": 2311422, "sha256": "...", "kind": "jpeg", "sent_mime": "image/jpeg",
            "sent_width": 1536, "sent_height": 2048},
 "notice": "Demo service on Bittensor testnet: do not upload sensitive documents ..."}
```

(The numbers above only show the shape; they are not measurements.) Errors: `{"error": "<code>", "detail": "<sentence>"}` with 400, 401, 408, 413, 415, 422, 429, 502, 503 or 504.

- [ ] **Step 1: Write the failing tests**

`tests/gateway/test_form.py`:

```python
import pytest

from ledgerline.gateway.form import MAX_PARTS, FormError, parse_multipart

CT = "multipart/form-data; boundary=XyZ123"


def body(*parts, boundary=b"XyZ123"):
    out = b""
    for head, data in parts:
        out += b"--" + boundary + b"\r\n" + head + b"\r\n\r\n" + data + b"\r\n"
    return out + b"--" + boundary + b"--\r\n"


FILE = ((b'Content-Disposition: form-data; name="file"; filename="a.png"\r\n'
        b"Content-Type: image/png"), b"\x89PNG\r\n--XyZ12 not a boundary\r\n\x00")
SCHEMA = (b'Content-Disposition: form-data; name="schema_id"', b"receipt.v1")


def test_parses_fields_and_files_byte_exact():
    form = parse_multipart(body(SCHEMA, FILE), CT)
    assert form["schema_id"].data == b"receipt.v1" and not form["schema_id"].is_file
    assert form["file"].data == FILE[1] and form["file"].is_file


def test_quoted_boundary():
    assert parse_multipart(body(SCHEMA), 'multipart/form-data; boundary="XyZ123"')


@pytest.mark.parametrize("data,ct", [
    (body(SCHEMA), "application/x-www-form-urlencoded"),
    (body(SCHEMA), "multipart/form-data"),
    (body(SCHEMA)[:-12], CT),  # not terminated
    (b"junk" + body(SCHEMA), CT),
    (body(SCHEMA, SCHEMA), CT),  # duplicate name
    (body((b"Content-Type: text/plain", b"x")), CT),  # no name
    (body(*[(b'Content-Disposition: form-data; name="f%d"' % k, b"") for k in
            range(MAX_PARTS + 1)]), CT),
    (b"--XyZ123\r\nno header end--XyZ123--", CT),
])
def test_malformed_bodies_are_refused(data, ct):
    with pytest.raises(FormError):
        parse_multipart(data, ct)
```

`tests/gateway/test_app.py`:

```python
import asyncio
import base64
import copy
import io
import json
import logging
import tempfile

import httpx
import pytest
from PIL import Image, PngImagePlugin

from ledgerline.gateway.accuracy import BookCache
from ledgerline.gateway.app import Gateway, create_gateway_app
from ledgerline.gateway.inputs import MAX_UPLOAD_BYTES
from ledgerline.gateway.limits import IpLimiter, KeyStore, UsageLedger

MARKER = b"LL-PRIVATE-MARKER-7f3a9c"


def png_with_marker(w=600, h=400):
    info = PngImagePlugin.PngInfo()
    info.add_text("Comment", MARKER.decode())
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, "PNG", pnginfo=info)
    return buf.getvalue() + MARKER  # and once more after IEND


def multipart(schema_id, data, filename="doc.png", boundary="b0undary"):
    b = boundary.encode()
    body = (b"--" + b + b'\r\nContent-Disposition: form-data; name="schema_id"\r\n\r\n'
            + schema_id.encode() + b"\r\n--" + b
            + b'\r\nContent-Disposition: form-data; name="file"; filename="' + filename.encode()
            + b'"\r\nContent-Type: application/octet-stream\r\n\r\n' + data + b"\r\n--" + b
            + b"--\r\n")
    return body, {"content-type": f"multipart/form-data; boundary={boundary}"}


class Env:
    def __init__(self, tmp_path, fleet, *, backends=None, ip_per_hour=100, daily_cap=100,
                 public_url="http://203.0.113.7:8100"):
        self.fleet, self.dir = fleet, tmp_path / "gateway"
        self.backends = backends or [fleet.Fixed(fleet.truth)]
        trusted = tuple(fleet.add(f"hk{k}", 9101 + k, b) for k, b in enumerate(self.backends))
        self.keys = KeyStore(self.dir / "keys.json")
        self.gw = Gateway(trusted=trusted,
                          book=BookCache(tmp_path / "public", [m.hotkey for m in trusted]),
                          keys=self.keys, usage=UsageLedger(self.dir / "usage.json", daily_cap),
                          ips=IpLimiter(ip_per_hour), signer=fleet.signer, verify=fleet.verify,
                          public_url=public_url, transport=fleet.router, timeout_s=5.0)
        self.app = create_gateway_app(self.gw)

    def call(self, method, url, ip="198.51.100.1", **kw):
        async def go():
            t = httpx.ASGITransport(app=self.app, client=(ip, 5555))
            async with httpx.AsyncClient(transport=t, base_url="http://gw") as c:
                return await c.request(method, url, **kw)
        return asyncio.run(go())

    def page(self, data, schema_id="receipt.v1", **kw):
        body, headers = multipart(schema_id, data)
        return self.call("POST", "/extract", content=body, headers=headers, **kw)

    def api(self, data, key, schema_id="receipt.v1", **kw):
        return self.call("POST", f"/v1/extract?schema_id={schema_id}", content=data,
                         headers={"authorization": f"Bearer {key}"}, **kw)


@pytest.fixture
def env(tmp_path, fleet):
    return Env(tmp_path, fleet)


def test_upload_page_has_the_banner_privacy_note_and_no_scripts(env):
    r = env.call("GET", "/")
    assert r.status_code == 200 and "do not upload sensitive documents" in r.text
    assert "never written to disk" in r.text and 'name="file"' in r.text
    assert 'value="receipt.v1"' in r.text and "<script" not in r.text
    assert r.headers["content-security-policy"].startswith("default-src 'none'")


def test_page_upload_returns_the_answer_and_its_accuracy_basis(env):
    r = env.page(png_with_marker())
    assert r.status_code == 200, r.text
    assert env.fleet.truth["invoice_number"] in r.text
    assert "There is no ground truth for your upload" in r.text
    assert "No published round scores this miner yet" in r.text
    assert "do not upload sensitive documents" in r.text


def test_api_needs_a_key_and_returns_json(env):
    data = png_with_marker()
    assert env.api(data, "llk_" + "x" * 32).status_code == 401
    assert env.call("POST", "/v1/extract?schema_id=receipt.v1", content=data).status_code == 401
    key, kid = env.keys.add("judge", 5)
    r = env.api(data, key)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["result"] == env.fleet.truth and j["confidence"] == {}
    assert j["served_by"]["hotkey"] == "hk0" and j["served_by"]["attempts"][0]["outcome"] == "ok"
    assert j["accuracy"]["basis"].startswith("There is no ground truth")
    assert j["upload"]["bytes"] == len(data) and len(j["upload"]["sha256"]) == 64
    assert "do not upload sensitive documents" in j["notice"]
    assert env.gw.usage.key_used(kid) == 1


@pytest.mark.parametrize("data,status,code", [
    (b"\x00\x00\x00\x18ftypheic" + b"\x00" * 64, 415, "heic"),
    (b"GIF89a" + b"\x00" * 64, 415, "unsupported_type"),
    (b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, 422, "undecodable"),
])
def test_bad_uploads_never_reach_a_miner(env, data, status, code):
    key, _ = env.keys.add("judge", 50)
    r = env.api(data, key)
    assert (r.status_code, r.json()["error"]) == (status, code)
    assert env.fleet.router.calls == [] and env.gw.usage.remaining() == 100


def test_oversize_uploads_are_refused_before_reading(env):
    key, _ = env.keys.add("judge", 50)
    r = env.api(b"\x89PNG\r\n\x1a\n" + b"\x00" * MAX_UPLOAD_BYTES, key)
    assert (r.status_code, r.json()["error"]) == (413, "too_large")
    r = env.page(b"\xff\xd8\xff" + b"\x00" * MAX_UPLOAD_BYTES)
    assert r.status_code == 413 and env.fleet.router.calls == []


def test_unknown_schema_is_422_and_escaped(env):
    r = env.page(png_with_marker(), schema_id="<script>alert(1)</script>")
    assert r.status_code == 422 and "<script>alert" not in r.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in r.text and env.fleet.router.calls == []


def test_miner_strings_are_escaped_on_the_result_page(tmp_path, fleet):
    evil = copy.deepcopy(fleet.truth)
    evil["seller"]["name"] = '<img src=x onerror="alert(1)"><script>alert(2)</script>'
    e = Env(tmp_path, fleet, backends=[fleet.Fixed(evil)])
    r = e.page(png_with_marker())
    assert r.status_code == 200, r.text
    assert "<script>alert" not in r.text and "<img src=x" not in r.text
    assert "&lt;script&gt;alert(2)&lt;/script&gt;" in r.text


def test_per_ip_rate_limit(tmp_path, fleet):
    e = Env(tmp_path, fleet, ip_per_hour=2)
    assert [e.page(png_with_marker()).status_code for _ in range(3)] == [200, 200, 429]
    assert e.page(png_with_marker(), ip="198.51.100.2").status_code == 200
    assert len(fleet.router.calls) == 3


def test_key_quota_and_daily_cap(tmp_path, fleet):
    e = Env(tmp_path, fleet, daily_cap=3)
    k1, _ = e.keys.add("one", 1)
    k2, _ = e.keys.add("two", 10)
    assert e.api(png_with_marker(), k1).status_code == 200
    r = e.api(png_with_marker(), k1)
    assert (r.status_code, r.json()["error"]) == (429, "key_quota")
    assert e.api(png_with_marker(), k2).status_code == 200
    assert e.page(png_with_marker()).status_code == 200
    r = e.api(png_with_marker(), k2)
    assert (r.status_code, r.json()["error"]) == (503, "daily_cap")
    assert len(fleet.router.calls) == 3


def test_busy_gateway_is_503(env):
    env.gw.inflight = env.gw.max_inflight
    r = env.page(png_with_marker())
    assert r.status_code == 503 and "busy" in r.text and env.fleet.router.calls == []


def test_fallback_and_no_answer(tmp_path, fleet):
    e = Env(tmp_path, fleet, backends=[fleet.Fails(), fleet.Fixed(fleet.truth)])
    key, _ = e.keys.add("judge", 10)
    j = e.api(png_with_marker(), key).json()
    assert j["served_by"]["hotkey"] == "hk1"
    assert [a["outcome"] for a in j["served_by"]["attempts"]] == ["http_500", "ok"]
    assert e.gw.usage.remaining() == 98  # a fallback is a second paid call
    e2 = Env(tmp_path / "2", fleet, backends=[fleet.Fails()])
    r = e2.page(png_with_marker())
    assert r.status_code == 502 and "no trusted miner" in r.text


def test_upload_bytes_never_touch_disk_or_logs(tmp_path, fleet, monkeypatch, caplog):
    spool = tmp_path / "tmpdir"
    spool.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(spool))
    caplog.set_level(logging.DEBUG)
    backend = fleet.Fixed(fleet.truth)
    e = Env(tmp_path, fleet, backends=[backend])
    key, _ = e.keys.add("judge", 10)
    data = png_with_marker()
    big = data + b"\x00" * (2 * 1024 * 1024)  # over Starlette's 1 MiB spool threshold
    assert e.page(big).status_code == 200 and e.api(data, key).status_code == 200
    forms = [MARKER, MARKER.hex().encode(), base64.b64encode(MARKER)]
    for p in tmp_path.rglob("*"):
        if p.is_file():
            content = p.read_bytes()
            assert not any(f in content for f in forms), p
    assert list(spool.iterdir()) == []
    assert not any(f.decode() in caplog.text for f in forms)
    assert key not in caplog.text and "198.51.100.1" not in caplog.text
    assert all(MARKER not in job.image for job in backend.jobs)  # metadata stripped
    lines = [json.loads(r.getMessage()[len("gateway "):]) for r in caplog.records
             if r.name == "ledgerline.gateway" and r.getMessage().startswith("gateway {")]
    assert [ln["status"] for ln in lines] == [200, 200]
    assert lines[1]["miner"] == "hk0" and lines[1]["bytes"] == len(data)


def test_links_go_to_the_public_log_server(env, tmp_path, fleet):
    r = env.call("GET", "/rounds/7")
    assert r.status_code == 307
    assert r.headers["location"] == "http://203.0.113.7:8100/rounds/round-000007.html"
    assert env.call("GET", "/leaderboard").headers["location"] == "http://203.0.113.7:8100/"
    assert env.call("GET", "/health").json()["budget_left_today"] == 100
    bare = Env(tmp_path / "bare", fleet, public_url="")
    assert bare.call("GET", "/leaderboard").status_code == 404
    assert env.call("GET", "/docs").status_code == 404
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/gateway/test_form.py tests/gateway/test_app.py -q`
Expected: `ModuleNotFoundError: No module named 'ledgerline.gateway.form'` and `... 'ledgerline.gateway.app'`.

- [ ] **Step 3: The multipart parser**

`ledgerline/gateway/form.py`:

```python
"""A small multipart/form-data parser that works on bytes already in memory (G7).

Starlette's form parser (python-multipart) spools any file part over 1 MiB to a temporary
file on disk; an upload must never touch the disk, so the upload page's form is parsed here
instead. The body is read (and capped) by the caller before this runs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_PARTS = 8
# RFC 2046 boundary characters (a space is allowed inside, never last; not accepted here).
_BOUNDARY = re.compile(r"""boundary=(?:"([0-9A-Za-z'()+_,./:=?-]{1,70})"|"""
                       r"""([0-9A-Za-z'()+_,./:=?-]{1,70}))\s*(?:;|$)""")
_DISPOSITION = re.compile(rb"(?im)^content-disposition:[ \t]*form-data(.*)$")
_NAME = re.compile(rb'(?i);[ \t]*name="([^"\r\n]{1,64})"')
_FILENAME = re.compile(rb'(?i);[ \t]*filename="')


class FormError(ValueError):
    """The body is not a well-formed multipart/form-data body (HTTP 400)."""


@dataclass(frozen=True)
class Part:
    name: str
    data: bytes
    is_file: bool


def parse_multipart(body: bytes, content_type: str) -> dict[str, Part]:
    """The form's parts by name. Duplicate names, more than MAX_PARTS parts, a part without a
    form-data name, or anything malformed is a FormError."""
    if not content_type.lower().startswith("multipart/form-data"):
        raise FormError("expected a multipart/form-data body")
    m = _BOUNDARY.search(content_type)
    if m is None:
        raise FormError("the multipart boundary is missing or invalid")
    delim = b"--" + (m.group(1) or m.group(2)).encode("ascii")
    if not body.startswith(delim + b"\r\n"):
        raise FormError("the body does not start with the multipart boundary")
    end = body.find(b"\r\n" + delim + b"--")
    if end < 0:
        raise FormError("the multipart body is not terminated")
    raw_parts = body[len(delim) + 2:end].split(b"\r\n" + delim + b"\r\n")
    if len(raw_parts) > MAX_PARTS:
        raise FormError(f"more than {MAX_PARTS} form parts")
    out: dict[str, Part] = {}
    for raw in raw_parts:
        head, sep, data = raw.partition(b"\r\n\r\n")
        if not sep:
            raise FormError("a form part has no header block")
        disp = _DISPOSITION.search(head)
        name = _NAME.search(disp.group(1)) if disp else None
        if name is None:
            raise FormError("a form part has no form-data name")
        key = name.group(1).decode("utf-8", "replace")
        if key in out:
            raise FormError(f"the form field {key!r} appears twice")
        out[key] = Part(key, data, bool(_FILENAME.search(disp.group(1))))
    return out
```

- [ ] **Step 4: The pages**

`ledgerline/gateway/pages.py`:

```python
"""The gateway's HTML pages. Every value that reaches a page goes through `esc` (spec §7: miner
strings are HTML-escaped on every page); the pages load no scripts and nothing off-site."""

from __future__ import annotations

import html
import json
from collections.abc import Mapping, Sequence
from typing import Any

from .inputs import MAX_SIDE, MAX_UPLOAD_BYTES

BANNER = ("Demo service on Bittensor testnet: do not upload sensitive documents (no IDs, bank "
          "statements, medical or personal records).")
PRIVACY = (
    "Your file is handled in memory and is never written to disk or to logs on this server. "
    "We keep only the time, the schema, the file's size, type and SHA-256, which miner answered "
    "and how long it took. Your IP address is held in memory for the hourly limit and is never "
    "stored. Photo metadata (EXIF, GPS) is removed and the image is scaled to at most "
    f"{MAX_SIDE} pixels before it leaves this server. The miner sends that image to its "
    "third-party vision-model API to read it, and keeps the extracted JSON (not the image) in "
    "memory for up to 30 minutes, so the same upload again is answered from memory.")
CSS = ("body{font:15px/1.5 system-ui,sans-serif;max-width:56rem;margin:1rem auto;padding:0 1rem}"
       ".banner{background:#fff3cd;border:1px solid #e0c25c;padding:.6rem .8rem}"
       "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:.2rem .5rem;"
       "text-align:left}pre{background:#f6f6f6;padding:.6rem;overflow:auto}"
       ".err{color:#a00}code{background:#f0f0f0}")


def esc(x: Any) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def _num(x: Any, digits: int = 3) -> str:
    return "n/a" if x is None else esc(f"{x:.{digits}f}" if isinstance(x, float) else x)


def page(title: str, body: str) -> str:
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{esc(title)}</title>'
            f"<style>{CSS}</style></head><body><p class=\"banner\"><b>{esc(BANNER)}</b></p>"
            f"<h1>{esc(title)}</h1>{body}"
            '<p><a href="/">Upload</a> | <a href="/leaderboard">Leaderboard</a> | '
            '<a href="/rounds">Round logs and recompute</a></p></body></html>')


def upload_page(schema_ids: Sequence[str], miners: Sequence[Mapping[str, Any]],
                ip_per_hour: int) -> str:
    opts = "".join(f'<option value="{esc(s)}">{esc(s)}</option>' for s in schema_ids)
    rows = "".join(f"<tr><td><code>{esc(m['hotkey'])}</code></td><td>{_num(m['skill'])}</td>"
                   "</tr>" for m in miners)
    return page("Ledgerline document extraction", (
        "<p>Upload a photo (PNG or JPEG) or a one-page PDF of a receipt or invoice and get the "
        "fields back as JSON, read by a miner on the Ledgerline subnet.</p>"
        '<form method="post" action="/extract" enctype="multipart/form-data">'
        f'<p><label>Document type <select name="schema_id">{opts}</select></label></p>'
        '<p><input type="file" name="file" required '
        'accept="image/png,image/jpeg,application/pdf"></p>'
        '<p><button type="submit">Extract</button></p></form>'
        f"<p>Limits: {MAX_UPLOAD_BYTES // (1024 * 1024)} MB per file, one page, "
        f"{ip_per_hour} uploads per hour from one address, and a daily budget for the whole "
        "service.</p>"
        f"<h2>Privacy</h2><p>{esc(PRIVACY)}</p>"
        "<h2>Who answers</h2><p>Only the subnet operator's own miners (the trusted lane), the "
        "best published skill first. Skill comes from the validator's published rounds.</p>"
        f"<table><tr><th>Miner hotkey</th><th>Published skill</th></tr>{rows}</table>"
        "<h2>API</h2><p>With an API key (free daily quota):</p><pre>"
        + esc('curl -H "Authorization: Bearer $KEY" -H "Content-Type: image/jpeg" \\\n'
              '  --data-binary @photo.jpg \\\n'
              '  "http://HOST:8101/v1/extract?schema_id=receipt.v1"') + "</pre>"))


def _accuracy(ctx: Mapping[str, Any]) -> str:
    out = f"<h2>How accurate is this miner?</h2><p>{esc(ctx['basis'])}</p>"
    m = ctx.get("miner")
    if m is None:
        return out + "<p>No published round scores this miner yet.</p>"
    out += ("<table>"
            f"<tr><th>Published round</th><td>{_num(ctx['published_round'])} "
            f"(formula {esc(ctx['formula'])})</td></tr>"
            f"<tr><th>Skill</th><td>{_num(m['skill'])}</td></tr>"
            f"<tr><th>EMA on generated documents</th><td>{_num(m['ema_syn'])}</td></tr>"
            f"<tr><th>Rounds scored</th><td>{_num(m['rounds_scored'])}</td></tr>"
            f"<tr><th>Median latency (s)</th><td>{_num(m['median_latency_s'], 2)}</td></tr>"
            f"<tr><th>Latest round</th><td>{_num(m['latest_round_valid_docs'])} valid of "
            f"{_num(m['latest_round_docs'])} documents</td></tr></table>")
    s = ctx.get("schema")
    if s is None:
        return out + "<p>No published scores for this miner on this document type yet.</p>"
    fields = "".join(f"<tr><td><code>{esc(p)}</code></td><td>{_num(f['n'])}</td>"
                     f"<td>{_num(f['exact'], 2)}</td><td>{_num(f['mean_value'], 2)}</td></tr>"
                     for p, f in s["fields"].items())
    return out + (
        f"<p>On <code>{esc(s['schema_id'])}</code> in published rounds {_num(s['rounds'][0])} to "
        f"{_num(s['rounds'][-1])}: {_num(s['docs'])} documents, {_num(s['valid_docs'])} valid "
        f"answers, mean document accuracy {_num(s['mean_doc_acc'])}, line-item F1 "
        f"{_num(s['line_items_f1'])}.</p><p>Per field: how often the answer was exact, and the "
        "mean field value (+1 exact, down to -3 for a wrong critical field).</p>"
        "<table><tr><th>Field</th><th>Answers</th><th>Exact share</th><th>Mean value</th></tr>"
        f"{fields}</table>")


def result_page(schema_id: str, answer: Mapping[str, Any]) -> str:
    sb = answer["served_by"]
    conf = answer["confidence"]
    tried = "".join(f"<li><code>{esc(a['hotkey'])}</code>: {esc(a['outcome'])} "
                    f"({_num(a['latency_s'], 2)} s)</li>" for a in sb["attempts"])
    return page("Extraction result", (
        f"<p>Document type <code>{esc(schema_id)}</code>, answered by miner "
        f"<code>{esc(sb['hotkey'])}</code> (uid {_num(sb['uid'])}) in "
        f"{_num(sb['latency_s'], 2)} s.</p><p>Miners asked, in order:</p><ul>{tried}</ul>"
        "<h2>Extracted fields</h2><pre>"
        + esc(json.dumps(answer["result"], indent=2, ensure_ascii=False, sort_keys=True))
        + "</pre><h2>Confidence</h2>"
        + (f"<pre>{esc(json.dumps(conf, indent=2, sort_keys=True))}</pre>" if conf else
           "<p>The miner gave no per-field confidence.</p>")
        + _accuracy(answer["accuracy"])))


def error_page(status: int, code: str, detail: str) -> str:
    return page(f"Not extracted ({status})", f'<p class="err">{esc(detail)}</p>'
                f"<p>Reason code: <code>{esc(code)}</code></p>")
```

- [ ] **Step 5: The app**

`ledgerline/gateway/app.py`:

```python
"""The public gateway (spec §10): upload page, POST /v1/extract, links to the public logs.

Order of checks on an extraction, cheapest first, all before any miner call:
API key (401) -> per-IP limit (429) -> daily budget and key quota (503/429) -> in-flight
limit (503) -> body read with a size cap and a read deadline (413/408) -> form (400) ->
schema_id (422) -> upload caps and decoding (413/415/422) -> trusted miners (502/504).

The upload lives only in memory; the per-request log line carries sizes, the sha256, the
serving miner and timings, never the bytes, the IP address or the API key (G7).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from ..protocol.auth import RequestSigner
from ..schemas import SCHEMA_IDS
from ..validator.judge import Verify
from ..validator.logs import log_name
from .accuracy import Book, BookCache
from .form import FormError, parse_multipart
from .inputs import MAX_UPLOAD_BYTES, UploadRejected, prepare_upload
from .limits import IpLimiter, KeyEntry, KeyStore, UsageLedger
from .pages import BANNER, PRIVACY, error_page, result_page, upload_page
from .route import NoAnswer, TrustedMiner, extract_trusted

log = logging.getLogger("ledgerline.gateway")

READ_DEADLINE_S = 30.0  # the whole upload must arrive within this
FORM_OVERHEAD = 64 * 1024  # multipart headers and the schema field around the file
HTML_HEADERS = {"content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                           "form-action 'self'; base-uri 'none'",
                "x-content-type-options": "nosniff", "referrer-policy": "no-referrer",
                "cache-control": "no-store"}
NOTICE = BANNER + " " + PRIVACY


class GatewayError(Exception):
    def __init__(self, status: int, code: str, detail: str, headers: dict | None = None):
        super().__init__(detail)
        self.status, self.code, self.detail, self.headers = status, code, detail, headers


@dataclass
class Gateway:
    trusted: tuple[TrustedMiner, ...]
    book: BookCache
    keys: KeyStore
    usage: UsageLedger
    ips: IpLimiter
    signer: RequestSigner
    verify: Verify
    public_url: str = ""  # the public log server (port 8100), for the redirects
    timeout_s: float = 20.0  # per miner call: the validator's own deadline
    max_inflight: int = 2  # extractions at once; spec §3.4 allows 2 in flight per miner
    transport: httpx.AsyncBaseTransport | None = None  # tests: in-process miners
    clock: Callable[[], float] = time.monotonic
    inflight: int = 0


def identity_problem(hotkey: str, trusted: Sequence[str], book: Book) -> str:
    """Why `hotkey` must not sign gateway requests, or "" (G3). The gateway is internet-facing,
    so it runs on its own unregistered hotkey: never the validator's, never a miner's."""
    if hotkey in trusted:
        return "the gateway hotkey is one of the trusted miners"
    if hotkey == book.validator:
        return ("the gateway hotkey is the validator's hotkey; set LEDGERLINE_WALLET_HOTKEY to "
                "the dedicated 'gateway' hotkey")
    if hotkey in book.registered:
        return "the gateway hotkey is registered on the subnet; use an unregistered hotkey"
    return ""


def client_ip(request: Request) -> str:
    # uvicorn runs with proxy_headers=False: X-Forwarded-For cannot pick the address.
    return request.client.host if request.client else "unknown"


async def read_capped(request: Request, cap: int) -> bytes:
    cl = request.headers.get("content-length", "")
    if cl.isdigit() and int(cl) > cap:
        raise GatewayError(413, "too_large", f"the request is over {cap:,} bytes")
    buf = bytearray()

    async def read() -> None:
        async for chunk in request.stream():
            buf.extend(chunk)
            if len(buf) > cap:
                raise GatewayError(413, "too_large", f"the request is over {cap:,} bytes")

    try:
        await asyncio.wait_for(read(), READ_DEADLINE_S)
    except TimeoutError:
        raise GatewayError(408, "slow_upload", "the upload did not arrive in time") from None
    return bytes(buf)


def create_gateway_app(gw: Gateway) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    by_hotkey = {m.hotkey: m for m in gw.trusted}

    def admit(request: Request, key: KeyEntry | None) -> None:
        if not gw.ips.allow(client_ip(request)):
            raise GatewayError(429, "ip_rate", f"at most {gw.ips.per_hour} extractions per "
                               "hour from one address; try again later")
        if gw.usage.remaining() <= 0:
            raise GatewayError(503, "daily_cap", "today's extraction budget is used up; it "
                               "resets at 00:00 UTC")
        if key is not None and gw.usage.key_used(key.id) >= key.daily:
            raise GatewayError(429, "key_quota", f"this key's quota of {key.daily} extractions "
                               "per day is used up; it resets at 00:00 UTC")
        if gw.inflight >= gw.max_inflight:
            raise GatewayError(503, "busy", "the gateway is busy; try again in a minute")

    async def extract(schema_id: str, data: bytes, key: KeyEntry | None,
                      rec: dict[str, Any]) -> dict[str, Any]:
        if schema_id not in SCHEMA_IDS:
            raise GatewayError(422, "schema_id", f"unknown schema_id {schema_id[:64]!r}; use "
                               f"one of {', '.join(SCHEMA_IDS)}")
        rec["schema_id"] = schema_id
        try:
            prep = await asyncio.to_thread(prepare_upload, data)
        except UploadRejected as e:
            raise GatewayError(e.status, e.code, e.detail) from None
        rec.update(kind=prep.kind, sent=[prep.width, prep.height, len(prep.image)])
        book = await asyncio.to_thread(gw.book.get)
        order = [by_hotkey[hk] for hk in book.order(list(by_hotkey))]

        def try_call(first: bool) -> str:
            return gw.usage.try_call(first=first, key_id=key.id if key else None,
                                     key_quota=key.daily if key else None)

        try:
            served = await asyncio.wait_for(
                extract_trusted(order, schema_id, prep.image, prep.mime, signer=gw.signer,
                                verify=gw.verify, try_call=try_call, timeout_s=gw.timeout_s,
                                transport=gw.transport),
                gw.timeout_s * len(order) + 10)
        except NoAnswer as e:
            rec["attempts"] = [[a.hotkey, a.outcome, a.latency_s] for a in e.attempts]
            if e.reason == "daily_cap":
                raise GatewayError(503, "daily_cap", "today's extraction budget is used up; "
                                   "it resets at 00:00 UTC") from None
            if e.reason == "key_quota":
                raise GatewayError(429, "key_quota", "this key's daily quota is used up") \
                    from None
            raise GatewayError(502, "no_answer", "no trusted miner returned a usable answer; "
                               "try again later") from None
        except TimeoutError:
            raise GatewayError(504, "timeout", "the miners did not answer in time") from None
        rec.update(miner=served.hotkey,
                   attempts=[[a.hotkey, a.outcome, a.latency_s] for a in served.attempts])
        ctx = book.context(served.hotkey, schema_id)
        return {"schema_id": schema_id, "result": served.result,
                "confidence": served.confidence,
                "served_by": {"hotkey": served.hotkey,
                              "uid": (ctx["miner"] or {}).get("uid"),
                              "latency_s": served.latency_s, "request_id": served.request_id,
                              "attempts": [{"hotkey": a.hotkey, "outcome": a.outcome,
                                            "latency_s": a.latency_s}
                                           for a in served.attempts]},
                "accuracy": ctx,
                "upload": {"bytes": len(data), "sha256": rec["sha256"], "kind": prep.kind,
                           "sent_mime": prep.mime, "sent_width": prep.width,
                           "sent_height": prep.height},
                "notice": NOTICE}

    async def handle(request: Request, route: str, key: KeyEntry | None,
                     get_input: Callable[[bytes], tuple[str, bytes]],
                     cap: int) -> dict[str, Any]:
        """Admit, read, extract; logs one line whatever happens."""
        t0 = gw.clock()
        rec: dict[str, Any] = {"route": route, "key_id": key.id if key else None}
        try:
            admit(request, key)
            gw.inflight += 1
            try:
                body = await read_capped(request, cap)
                schema_id, data = get_input(body)
                rec.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
                answer = await extract(schema_id, data, key, rec)
            finally:
                gw.inflight -= 1
            rec["status"] = 200
            return answer
        except GatewayError as e:
            rec.update(status=e.status, code=e.code)
            raise
        finally:
            rec["latency_s"] = round(gw.clock() - t0, 3)
            log.info("gateway %s", json.dumps(rec, sort_keys=True))

    def html(text: str, status: int = 200) -> HTMLResponse:
        return HTMLResponse(text, status, headers=HTML_HEADERS)

    @app.get("/")
    async def index() -> HTMLResponse:
        book = await asyncio.to_thread(gw.book.get)
        miners = [{"hotkey": hk, "skill": book.skill(hk)}
                  for hk in book.order(list(by_hotkey))]
        return html(upload_page(SCHEMA_IDS, miners, gw.ips.per_hour))

    def form_input(request: Request) -> Callable[[bytes], tuple[str, bytes]]:
        def get(body: bytes) -> tuple[str, bytes]:
            try:
                form = parse_multipart(body, request.headers.get("content-type", ""))
            except FormError as e:
                raise GatewayError(400, "bad_form", str(e)) from None
            f, s = form.get("file"), form.get("schema_id")
            if f is None or not f.is_file or s is None:
                raise GatewayError(400, "bad_form", "the form needs a file and a schema_id")
            return s.data.decode("utf-8", "replace").strip(), f.data
        return get

    @app.post("/extract")
    async def page_extract(request: Request) -> HTMLResponse:
        try:
            answer = await handle(request, "page", None, form_input(request),
                                  MAX_UPLOAD_BYTES + FORM_OVERHEAD)
        except GatewayError as e:
            return html(error_page(e.status, e.code, e.detail), e.status)
        return html(result_page(answer["schema_id"], answer))

    @app.post("/v1/extract")
    async def api_extract(request: Request) -> JSONResponse:
        auth = request.headers.get("authorization", "")
        key = gw.keys.lookup(auth[7:].strip()) if auth[:7].lower() == "bearer " else None
        if key is None:
            return JSONResponse({"error": "api_key", "detail": "send a valid API key as "
                                 "'Authorization: Bearer <key>'"}, 401,
                                headers={"www-authenticate": "Bearer"})
        schema_id = request.query_params.get("schema_id", "")
        try:
            answer = await handle(request, "api", key, lambda body: (schema_id, body),
                                  MAX_UPLOAD_BYTES)
        except GatewayError as e:
            return JSONResponse({"error": e.code, "detail": e.detail}, e.status)
        return JSONResponse(answer)

    @app.get("/health")
    async def health() -> dict[str, Any]:
        book = await asyncio.to_thread(gw.book.get)
        return {"ok": True, "trusted_miners": len(gw.trusted),
                "published_round": book.latest_round, "budget_left_today": gw.usage.remaining()}

    def to_public(path: str) -> Response:
        if not gw.public_url:
            return JSONResponse({"error": "not_found"}, 404)
        return RedirectResponse(gw.public_url.rstrip("/") + path, 307)

    @app.get("/leaderboard")
    async def leaderboard() -> Response:
        return to_public("/")

    @app.get("/rounds")
    async def rounds() -> Response:
        return to_public("/rounds/index.html")

    @app.get("/rounds/{i:int}")
    async def round_page(i: int) -> Response:
        return to_public("/rounds/" + log_name(i).removesuffix(".json.gz") + ".html")

    return app
```

- [ ] **Step 6: Run the tests**

Run: `uv run pytest tests/gateway -q`
Expected: `66 passed`.

- [ ] **Step 7: Full suite and lint**

Run: `uv run pytest -q && uv run ruff check .`
Expected: no failures; `All checks passed!`.

- [ ] **Step 8: Commit**

```bash
git add ledgerline/gateway/form.py ledgerline/gateway/pages.py ledgerline/gateway/app.py tests/gateway/test_form.py tests/gateway/test_app.py
git commit -m "$(cat <<'EOF'
gateway: upload page and /v1/extract with every cap before a miner call

Key, IP limit, budget, in-flight limit, capped body read, in-memory form,
schema and upload caps run in that order; pages escape every value; one
log line per request without bytes, address or key.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
```

---

### Task 6: Settings, CLI and the deploy kit for the gateway

**Files:**
- Modify: `ledgerline/config.py`, `ledgerline/cli.py`, `deploy/supervisord.conf.template`, `tests/test_deploy_kit.py`
- Create: `deploy/env/gateway.env.example`, `tests/gateway/test_config_cli.py`

**Interfaces:**
- Consumes: `config._req/_csv/_url/_is_loopback/_int_range/SS58/wallet_settings/_clean_env`; `cli._wallet`, `cli._port`; `protocol.auth.BtRequestSigner`; `protocol.signing.verify_response`; Tasks 1–5.
- Produces: `GatewaySettings` and `gateway_settings(env)`, `gateway_dir(env)`, `gateway_key_daily(env)`; `ledgerline gateway [--host 127.0.0.1] [--port 8101]`; `ledgerline gateway-key new --label L [--daily N] | list | revoke ID`; supervisord program `gateway`; `deploy/env/gateway.env.example`.

Env (all in `gateway.env`): `LEDGERLINE_WALLET_NAME` (`ledgerline`), `LEDGERLINE_WALLET_HOTKEY` (required; `gateway`), `LEDGERLINE_WALLET_PATH`, `LEDGERLINE_GATEWAY_TRUSTED` (required), `LEDGERLINE_PUBLIC_DIR`, `LEDGERLINE_PUBLIC_URL` (optional), `LEDGERLINE_GATEWAY_DIR` (default `~/ledgerline/gateway`), `LEDGERLINE_GATEWAY_IP_PER_HOUR` (10, 1..10000), `LEDGERLINE_GATEWAY_DAILY_CALLS` (200, 1..100000), `LEDGERLINE_GATEWAY_KEY_DAILY` (20, 1..10000), `LEDGERLINE_GATEWAY_TIMEOUT_S` (20, 5..60), `LEDGERLINE_GATEWAY_MAX_INFLIGHT` (2, 1..8).

- [ ] **Step 1: Write the failing tests**

`tests/gateway/test_config_cli.py`:

```python
import types

import pytest

from ledgerline import cli
from ledgerline.config import ConfigError, gateway_dir, gateway_settings
from ledgerline.gateway.accuracy import Book
from ledgerline.gateway.app import identity_problem
from ledgerline.gateway.limits import KEY_RE, KeyStore
from ledgerline.validator.logs import publish_due, write_log

VLM = "5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau"
VLMB = "5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C"
VALI = "5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV"


def env(tmp_path, **kw):
    e = {"LEDGERLINE_WALLET_HOTKEY": "gateway",
         "LEDGERLINE_GATEWAY_TRUSTED": f"{VLM}@http://127.0.0.1:8091,{VLMB}@http://127.0.0.1:8092/",
         "LEDGERLINE_PUBLIC_DIR": str(tmp_path / "public"),
         "LEDGERLINE_GATEWAY_DIR": str(tmp_path / "gateway")}
    e.update(kw)
    return e


def test_settings_and_defaults(tmp_path):
    s = gateway_settings(env(tmp_path))
    assert s.trusted == ((VLM, "http://127.0.0.1:8091"), (VLMB, "http://127.0.0.1:8092"))
    assert (s.ip_per_hour, s.daily_calls, s.timeout_s, s.max_inflight) == (10, 200, 20.0, 2)
    assert s.public_url == ""


@pytest.mark.parametrize("trusted", [
    "", f"{VLM}", f"{VLM}@ftp://127.0.0.1:8091", "5abc@http://127.0.0.1:8091",
    f"{VLM}@http://203.0.113.9:8091",  # clear text across the internet
    f"{VLM}@http://127.0.0.1:8091/extract", f"{VLM}@http://127.0.0.1:99999",
    f"{VLM}@http://127.0.0.1:8091,{VLM}@http://127.0.0.1:8092",
])
def test_bad_trusted_lists_are_config_errors(tmp_path, trusted):
    with pytest.raises(ConfigError, match="LEDGERLINE_GATEWAY_TRUSTED"):
        gateway_settings(env(tmp_path, LEDGERLINE_GATEWAY_TRUSTED=trusted))


def test_https_remote_miner_is_allowed(tmp_path):
    s = gateway_settings(env(tmp_path, LEDGERLINE_GATEWAY_TRUSTED=f"{VLM}@https://m.example"))
    assert s.trusted == ((VLM, "https://m.example"),)


def test_gateway_dir_is_never_inside_the_public_dir(tmp_path):
    with pytest.raises(ConfigError, match="overlap"):
        gateway_dir(env(tmp_path, LEDGERLINE_GATEWAY_DIR=str(tmp_path / "public" / "gw")))


def test_identity_guard_refuses_validator_registered_and_miner_hotkeys():
    book = Book(validator=VALI, registered=frozenset({VALI, VLM, "other"}))
    assert "validator" in identity_problem(VALI, [VLM], book)
    assert "registered" in identity_problem("other", [VLM], book)
    assert "trusted" in identity_problem(VLM, [VLM], book)
    assert identity_problem("gw-unregistered", [VLM], book) == ""


def test_gateway_key_cli_prints_the_key_once(tmp_path, monkeypatch, capsys):
    for k, v in env(tmp_path).items():
        monkeypatch.setenv(k, v)
    assert cli.main(["gateway-key", "new", "--label", "judge 1", "--daily", "7"]) == 0
    out, err = capsys.readouterr()
    key = out.strip()
    assert KEY_RE.fullmatch(key) and key not in err
    entry = KeyStore(tmp_path / "gateway" / "keys.json").lookup(key)
    assert (entry.label, entry.daily) == ("judge 1", 7)
    assert cli.main(["gateway-key", "list"]) == 0
    out, _ = capsys.readouterr()
    assert entry.id in out and "0/7 today" in out and key not in out
    assert cli.main(["gateway-key", "revoke", entry.id]) == 0
    assert cli.main(["gateway-key", "revoke", entry.id]) == 1
    assert cli.main(["gateway-key", "new", "--label", "bad\tlabel"]) == 2


def test_cmd_gateway_wires_settings_and_refuses_the_validator_hotkey(tmp_path, monkeypatch):
    for k, v in env(tmp_path, LEDGERLINE_PUBLIC_URL="http://203.0.113.7:8100").items():
        monkeypatch.setenv(k, v)
    hotkey = types.SimpleNamespace(ss58_address="5" + "G" * 47)
    monkeypatch.setattr(cli, "_wallet", lambda ws: types.SimpleNamespace(hotkey=hotkey))
    ran = {}
    import uvicorn
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: ran.update(app=app, **kw))
    assert cli.main(["gateway"]) == 0
    assert (ran["host"], ran["port"], ran["access_log"], ran["proxy_headers"]) == (
        "127.0.0.1", 8101, False, False)
    assert (tmp_path / "gateway").is_dir()
    # A published round names this hotkey as the validator: the gateway must not start.
    log = {"version": "ll-round/3", "round": 1, "end_block": 100, "formula": "v4-syn-llr",
           "validator": {"hotkey": hotkey.ss58_address, "uid": 0},
           "registered": [hotkey.ss58_address], "docs": [], "miners": [], "skills": {},
           "post_state": {"miners": {}}}
    write_log(tmp_path / "rounds", log)
    publish_due(tmp_path / "rounds", tmp_path / "public", current_block=10**9, tempo=10)
    ran.clear()
    assert cli.main(["gateway"]) == 2 and ran == {}
```

And in `tests/test_deploy_kit.py` (the program set, 11 ports, the gateway's own env file, the example through the real config, 12 programs with expected non-zero exits):

```diff
--- a/tests/test_deploy_kit.py
+++ b/tests/test_deploy_kit.py
@@ -10,6 +10,7 @@ import pytest
 from ledgerline.cli import check_public_dir
 from ledgerline.config import (
     ConfigError,
+    gateway_settings,
     miner_settings,
     result_cache_settings,
     round_delta,
@@ -46,7 +47,7 @@ def parse_env(path: Path) -> dict[str, str]:
 def test_every_process_is_defined_and_confined():
     c = conf()
     names = {s.split(":", 1)[1] for s in c.sections() if s.startswith("program:")}
-    assert names == {"validator", "public"} | {f"miner-{m}" for m in MINERS}
+    assert names == {"validator", "public", "gateway"} | {f"miner-{m}" for m in MINERS}
     ports = []
     for s in c.sections():
         if not s.startswith("program:"):
@@ -56,7 +57,7 @@ def test_every_process_is_defined_and_confined():
         assert f'HOME="{ROOT_DIR}/home"' in env
         ports += [int(p) for p in re.findall(r"LEDGERLINE_PORT=\"(\d+)\"|--port (\d+)", cmd + env)
                   for p in p if p]
-    assert len(ports) == 10 and len(ports) == len(set(ports))
+    assert len(ports) == 11 and len(ports) == len(set(ports))
     assert all(not 11000 <= p <= 22999 for p in ports)
     assert c.get("unix_http_server", "file").startswith(f"{ROOT_DIR}/")
     for key in ("logfile", "pidfile", "childlogdir"):
@@ -73,11 +74,15 @@ def test_programs_use_known_backends_and_their_own_env_files():
         assert backend == ("copy" if m.startswith("copy") else m)
     assert f". {ROOT_DIR}/env/validator.env || exit 1;" in c.get("program:validator", "command")
     assert "--host 127.0.0.1 --port 8100" in c.get("program:public", "command")
+    gw = c.get("program:gateway", "command")
+    assert f". {ROOT_DIR}/env/gateway.env || exit 1;" in gw and "validator.env" not in gw
+    assert "ledgerline gateway --host 127.0.0.1 --port 8101'" in gw
 
 
 def test_env_examples_hold_no_secrets():
     files = list(ENV_DIR.glob("*.env.example"))
-    assert {f.name for f in files} == {"validator.env.example", "miner.env.example"}
+    assert {f.name for f in files} == {"validator.env.example", "miner.env.example",
+                                       "gateway.env.example"}
     for f in files:
         for line in f.read_text().splitlines():
             if line.lstrip().startswith("#"):
@@ -104,6 +109,15 @@ def test_validator_example_loads_through_config():
     assert round_delta(env) == 600  # the deployment opts in to 30-min rounds (spec default 200)
 
 
+def test_gateway_example_loads_through_config():
+    env = parse_env(ENV_DIR / "gateway.env.example")
+    s = gateway_settings(env)
+    assert s.wallet.hotkey == "gateway" and s.wallet.path == f"{ROOT_DIR}/wallets"
+    assert [url for _, url in s.trusted] == ["http://127.0.0.1:8091", "http://127.0.0.1:8092"]
+    assert str(s.gateway_dir).replace("\\", "/").endswith("/root/ledgerline/gateway")
+    assert (s.ip_per_hour, s.daily_calls, s.max_inflight) == (10, 200, 2)
+
+
 @pytest.mark.parametrize("backend", ["vlm", "vlm-b", "baseline", "copy", "perturb"])
 def test_miner_example_loads_through_config(backend):
     env = parse_env(ENV_DIR / "miner.env.example")
@@ -258,7 +272,7 @@ def test_expected_exit_codes_need_a_tiny_startsecs():
             if any(codes):
                 assert int(c.get(s, "startsecs", fallback="1")) <= 1, s
                 checked += 1
-    assert checked == 11
+    assert checked == 12
 
 
 def test_deploy_archive_has_no_carriage_returns():
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/gateway/test_config_cli.py tests/test_deploy_kit.py -q`
Expected: `ImportError: cannot import name 'gateway_dir' from 'ledgerline.config'` (test_config_cli) and `... 'gateway_settings' ...` (test_deploy_kit).

- [ ] **Step 3: Settings**

Append to `ledgerline/config.py`:

```diff
--- a/ledgerline/config.py
+++ b/ledgerline/config.py
@@ -368,3 +368,81 @@ def round_delta(env: Mapping[str, str]) -> int:
     `validator run` takes Δ from the committed anchor."""
     return _int_range(env, ROUND_DELTA_ENV, str(DEFAULT_ROUND_DELTA), MIN_ROUND_DELTA,
                       MAX_ROUND_DELTA)
+
+
+# --- Public gateway (Plan 4, spec §10) ---------------------------------------------------------
+
+
+@dataclass(frozen=True)
+class GatewaySettings:
+    wallet: WalletSettings
+    trusted: tuple[tuple[str, str], ...]  # (miner hotkey, base URL), in fallback order
+    public_dir: Path
+    gateway_dir: Path
+    public_url: str
+    ip_per_hour: int
+    daily_calls: int
+    timeout_s: float
+    max_inflight: int
+
+
+def _overlap(a: Path, b: Path) -> bool:
+    a, b = a.expanduser().resolve(), b.expanduser().resolve()
+    return a == b or a in b.parents or b in a.parents
+
+
+@_clean_env
+def gateway_dir(env: Mapping[str, str]) -> Path:
+    """Where keys.json and usage.json live. Never inside the public dir, which port 8100 serves
+    (it serves any .json file there)."""
+    d = Path(env.get("LEDGERLINE_GATEWAY_DIR", "~/ledgerline/gateway")).expanduser()
+    pub = Path(env.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")).expanduser()
+    if _overlap(d, pub):
+        raise ConfigError("LEDGERLINE_GATEWAY_DIR must not overlap LEDGERLINE_PUBLIC_DIR")
+    return d
+
+
+@_clean_env
+def gateway_key_daily(env: Mapping[str, str]) -> int:
+    return _int_range(env, "LEDGERLINE_GATEWAY_KEY_DAILY", "20", 1, 10_000)
+
+
+def _trusted(env: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
+    """LEDGERLINE_GATEWAY_TRUSTED: comma-separated <ss58 hotkey>@<base URL>. A URL is http only
+    on a loopback host: an upload never crosses the internet in clear text."""
+    key = "LEDGERLINE_GATEWAY_TRUSTED"
+    out: list[tuple[str, str]] = []
+    for item in _csv(_req(env, key)):
+        hk, sep, url = item.partition("@")
+        bad = ConfigError(f"{key} entries must be <ss58 hotkey>@<http(s) URL>")
+        try:
+            u = urlsplit(url)
+            host, _ = u.hostname, u.port  # .port raises on a bad port
+        except ValueError:
+            raise bad from None
+        if not sep or not SS58.match(hk) or u.scheme not in ("http", "https") or not host:
+            raise bad
+        if u.scheme == "http" and not _is_loopback(host):
+            raise ConfigError(f"{key}: a URL must be https unless the host is loopback")
+        if u.path not in ("", "/") or u.query or u.fragment or u.username:
+            raise ConfigError(f"{key}: a URL is a base URL (scheme, host, port) only")
+        out.append((hk, url.rstrip("/")))
+    if len({hk for hk, _ in out}) != len(out):
+        raise ConfigError(f"{key} lists a hotkey twice")
+    return tuple(out)
+
+
+@_clean_env
+def gateway_settings(env: Mapping[str, str]) -> GatewaySettings:
+    public_url = env.get("LEDGERLINE_PUBLIC_URL", "").strip()
+    if public_url:
+        _url(env, "LEDGERLINE_PUBLIC_URL")
+    return GatewaySettings(
+        wallet=wallet_settings(env), trusted=_trusted(env),
+        public_dir=Path(env.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")).expanduser(),
+        gateway_dir=gateway_dir(env), public_url=public_url.rstrip("/"),
+        ip_per_hour=_int_range(env, "LEDGERLINE_GATEWAY_IP_PER_HOUR", "10", 1, 10_000),
+        daily_calls=_int_range(env, "LEDGERLINE_GATEWAY_DAILY_CALLS", "200", 1, 100_000),
+        timeout_s=float(_int_range(env, "LEDGERLINE_GATEWAY_TIMEOUT_S", "20", 5, 60)),
+        max_inflight=_int_range(env, "LEDGERLINE_GATEWAY_MAX_INFLIGHT", "2", 1, 8))
+
```

- [ ] **Step 4: CLI**

```diff
--- a/ledgerline/cli.py
+++ b/ledgerline/cli.py
@@ -24,6 +24,9 @@ from .config import (
     ConfigError,
     chain_read_target,
     check_env_clean,
+    gateway_dir,
+    gateway_key_daily,
+    gateway_settings,
     miner_settings,
     round_delta,
     validator_settings,
@@ -386,6 +389,69 @@ def cmd_serve_public(args: argparse.Namespace) -> int:
     return 0
 
 
+def cmd_gateway(args: argparse.Namespace) -> int:
+    import uvicorn
+
+    from .gateway.accuracy import BookCache
+    from .gateway.app import Gateway, create_gateway_app, identity_problem
+    from .gateway.limits import IpLimiter, KeyStore, UsageLedger
+    from .gateway.route import TrustedMiner
+    from .protocol.auth import BtRequestSigner
+    from .protocol.signing import verify_response
+
+    s = gateway_settings(os.environ)
+    wallet = _wallet(s.wallet)
+    me = wallet.hotkey.ss58_address
+    trusted = tuple(TrustedMiner(hk, url) for hk, url in s.trusted)
+    book = BookCache(s.public_dir, [m.hotkey for m in trusted])
+    problem = identity_problem(me, [m.hotkey for m in trusted], book.get())
+    if problem:
+        raise ConfigError(problem)
+    s.gateway_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
+    gw = Gateway(trusted=trusted, book=book, keys=KeyStore(s.gateway_dir / "keys.json"),
+                 usage=UsageLedger(s.gateway_dir / "usage.json", s.daily_calls),
+                 ips=IpLimiter(s.ip_per_hour), signer=BtRequestSigner(wallet),
+                 verify=verify_response, public_url=s.public_url, timeout_s=s.timeout_s,
+                 max_inflight=s.max_inflight)
+    log.info("gateway %s on %s:%d: %d trusted miners, %d miner calls a day, %d uploads an hour "
+             "per address", me, args.host, args.port, len(trusted), s.daily_calls,
+             s.ip_per_hour)
+    # No access log (it would hold client addresses); no proxy headers (X-Forwarded-For must
+    # not choose the rate-limited address); connections beyond 256 get a 503.
+    uvicorn.run(create_gateway_app(gw), host=args.host, port=args.port, log_level="info",
+                access_log=False, proxy_headers=False, server_header=False,
+                limit_concurrency=256, timeout_keep_alive=5)
+    return 0
+
+
+def cmd_gateway_key(args: argparse.Namespace) -> int:
+    """API keys for /v1/extract. A new key is printed once, on stdout; only its sha256 is kept."""
+    from .gateway.limits import KeyStore, UsageLedger
+
+    d = gateway_dir(os.environ)
+    store = KeyStore(d / "keys.json")
+    if args.key_cmd == "new":
+        daily = args.daily or gateway_key_daily(os.environ)
+        try:
+            key, kid = store.add(args.label, daily)
+        except ValueError as e:
+            raise ConfigError(str(e)) from None
+        print(f"created key {kid} ({args.label!r}, {daily} extractions a day); it is shown "
+              "only now:", file=sys.stderr)
+        print(key)
+        return 0
+    if args.key_cmd == "revoke":
+        if not store.revoke(args.id):
+            print(f"no key with id {args.id!r}", file=sys.stderr)
+            return 1
+        print(f"revoked {args.id}")
+        return 0
+    usage = UsageLedger(d / "usage.json", 1)  # read-only here: try_call is never called
+    for e in store.entries():
+        print(f"{e.id}  {e.label!r}  created {e.created}  {usage.key_used(e.id)}/{e.daily} today")
+    return 0
+
+
 def cmd_chain_info(args: argparse.Namespace) -> int:
     from .validator.chain import BittensorChain
 
@@ -558,6 +624,20 @@ def build_parser() -> argparse.ArgumentParser:
     sp.add_argument("--host", default="0.0.0.0")
     sp.add_argument("--port", type=_port, default=8100)  # 8091-8099 are the miners
     sp.set_defaults(fn=cmd_serve_public)
+    gw = sub.add_parser("gateway", help="public gateway: upload page and /v1/extract")
+    gw.add_argument("--host", default="127.0.0.1")
+    gw.add_argument("--port", type=_port, default=8101)
+    gw.set_defaults(fn=cmd_gateway)
+    gk = sub.add_parser("gateway-key", help="API keys for the gateway's /v1/extract")
+    gks = gk.add_subparsers(dest="key_cmd", required=True)
+    new = gks.add_parser("new", help="create a key (printed once)")
+    new.add_argument("--label", required=True)
+    new.add_argument("--daily", type=int, help="extractions a day (default "
+                                               "$LEDGERLINE_GATEWAY_KEY_DAILY, else 20)")
+    gks.add_parser("list", help="key ids, labels and today's use")
+    rv = gks.add_parser("revoke", help="delete a key")
+    rv.add_argument("id")
+    gk.set_defaults(fn=cmd_gateway_key)
     sub.add_parser("chain-info", help="print hyperparameters and neurons").set_defaults(
         fn=cmd_chain_info)
     rc = sub.add_parser("recompute", help="replay published round logs into the same weights")
```

- [ ] **Step 5: Deploy kit**

`deploy/env/gateway.env.example`:

```bash
# Public gateway (Plan 4, spec section 10). Copy to /root/ledgerline/env/gateway.env, chmod 600.
# Single-quoted KEY='value' lines only (sourced by bash with `set -a`).
#
# The gateway is internet-facing, so it signs miner requests with its own UNREGISTERED hotkey
# 'gateway' in the owner wallet (deploy/README.md section 14 creates it). It never sources
# validator.env and refuses to start (exit 2) on the validator's or any registered hotkey.
LEDGERLINE_WALLET_NAME='ledgerline'
LEDGERLINE_WALLET_HOTKEY='gateway'
LEDGERLINE_WALLET_PATH='/root/ledgerline/wallets'
# Trusted lane: our honest miners only, as <ss58 hotkey>@<base URL>, http on loopback only.
# ll-vlm (uid 11, port 8091) and ll-vlmb (uid 12, port 8092). Never the copy, perturb or floor
# miners. Each listed miner must have the gateway hotkey in its LEDGERLINE_ALLOWLIST.
LEDGERLINE_GATEWAY_TRUSTED='5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau@http://127.0.0.1:8091,5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C@http://127.0.0.1:8092'
# Published round logs (read only): routing order and the accuracy shown with each answer.
LEDGERLINE_PUBLIC_DIR='/root/ledgerline/public'
# The public log server (port 8100), for the /leaderboard and /rounds links.
LEDGERLINE_PUBLIC_URL='http://77.216.230.5:8100'
# keys.json (sha256 of API keys) and usage.json (today's counts). Not inside the public dir.
LEDGERLINE_GATEWAY_DIR='/root/ledgerline/gateway'
# Abuse and cost limits. A miner call costs $0.00093 (ll-vlm) to $0.00104 (ll-vlmb, at peak),
# so 200 calls a day is at most about $0.21 a day.
LEDGERLINE_GATEWAY_IP_PER_HOUR='10'
LEDGERLINE_GATEWAY_DAILY_CALLS='200'
LEDGERLINE_GATEWAY_KEY_DAILY='20'
LEDGERLINE_GATEWAY_TIMEOUT_S='20'
LEDGERLINE_GATEWAY_MAX_INFLIGHT='2'
```

```diff
--- a/deploy/supervisord.conf.template
+++ b/deploy/supervisord.conf.template
@@ -64,6 +64,23 @@ stdout_logfile_backups=3
 stopasgroup=true
 killasgroup=true
 
+[program:gateway]
+; Public gateway (Plan 4): its own env file and its own unregistered 'gateway' hotkey; it never
+; reads validator.env. Binds loopback here; deploy/README.md section 14 opens it to the internet.
+command=/bin/bash -c 'set -a; . /root/ledgerline/env/gateway.env || exit 1; exec /root/ledgerline/.venv/bin/ledgerline gateway --host 127.0.0.1 --port 8101'
+environment=HOME="/root/ledgerline/home"
+directory=/root/ledgerline
+; exit 2 (bad config, or the validator's hotkey configured) stays EXITED; any other exit restarts
+autorestart=unexpected
+exitcodes=0,2
+startsecs=1
+startretries=1000
+redirect_stderr=true
+stdout_logfile_maxbytes=10MB
+stdout_logfile_backups=3
+stopasgroup=true
+killasgroup=true
+
 [program:miner-vlm]
 command=/bin/bash -c 'set -a; . /root/ledgerline/env/miner-vlm.env || exit 1; exec /root/ledgerline/.venv/bin/ledgerline miner --backend vlm'
 environment=HOME="/root/ledgerline/home",LEDGERLINE_PORT="8091"
```

- [ ] **Step 6: Run the tests**

Run: `uv run pytest tests/gateway tests/test_deploy_kit.py -q`
Expected: no failures (`80 passed` in `tests/gateway`; in `tests/test_deploy_kit.py` the four tests that need bash or git skip on Windows, as before).

- [ ] **Step 7: Full suite and lint**

Run: `uv run pytest -q && uv run ruff check .`
Expected: no failures; `All checks passed!`.

- [ ] **Step 8: Commit**

```bash
git add ledgerline/config.py ledgerline/cli.py deploy/env/gateway.env.example deploy/supervisord.conf.template tests/gateway/test_config_cli.py tests/test_deploy_kit.py
git commit -m "$(cat <<'EOF'
gateway: settings, CLI and supervisord program

ledgerline gateway (127.0.0.1:8101, own env file, refuses the validator's
or any registered hotkey) and ledgerline gateway-key new|list|revoke.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
```

---

### Task 7: End to end: published rounds to gateway to real miners

**Files:**
- Create: `tests/gateway/test_e2e.py`

**Interfaces:**
- Consumes: `fleet.run_rounds` (Task 4): a real `Validator` on `FakeChain` runs 3 rounds against real miner apps, then every round is published with `publish_due`; Tasks 1–6.
- Produces: the end-to-end proof for Review Focus 1 and 4.

The fleet: `star` (uid 5) scores best but is not trusted, and even allowlists the gateway; `vlmb` (uid 3) is trusted and scores better than `vlm` but lacks the gateway in its allowlist (403); `vlm` (uid 2) is trusted, fails every second validator document (lower skill) and allowlists the gateway. The gateway must order `vlmb` before `vlm` from the published skills, fall back from `vlmb`'s 403 to `vlm`, never contact `star`, and return `vlm`'s leaderboard numbers.

- [ ] **Step 1: Write the test**

`tests/gateway/test_e2e.py`:

```python
"""Validator rounds on FakeChain -> published logs -> gateway -> real miner apps over ASGI.

The fleet: "star" scores best but is not on the trusted list (it would even accept the
gateway); "vlmb" is trusted and scores better than "vlm" but forgot to allowlist the gateway
(403); "vlm" is trusted and allowlists it. The gateway must try vlmb, fall back to vlm, and
never call star; its accuracy context must be vlm's numbers from the published logs.
"""

import asyncio
import io

import httpx
from PIL import Image

from ledgerline.gateway.accuracy import BookCache
from ledgerline.gateway.app import Gateway, create_gateway_app, identity_problem
from ledgerline.gateway.limits import IpLimiter, KeyStore, UsageLedger
from ledgerline.gateway.route import TrustedMiner
from ledgerline.validator.logs import leaderboard_rows, load_index, log_name, read_log


def upload_png():
    buf = io.BytesIO()
    Image.new("RGB", (900, 1200), "white").save(buf, "PNG")
    return buf.getvalue()


def test_gateway_routes_on_published_skill_within_the_trusted_lane_only(tmp_path, fleet):
    answer = fleet.truth
    b = {"vlm": fleet.Oracle(answer, fail_every=2), "vlmb": fleet.Oracle(answer),
         "star": fleet.Oracle(answer)}
    cfg = fleet.run_rounds(tmp_path, {"vlm": (2, 9102, b["vlm"], ("vali", "gw")),
                                      "vlmb": (3, 9103, b["vlmb"], ("vali",)),
                                      "star": (5, 9105, b["star"], ("vali", "gw"))})
    latest = max(int(i) for i in load_index(cfg.public_dir / "rounds"))
    log = read_log(cfg.public_dir / "rounds" / log_name(latest))
    assert log["skills"]["star"] > log["skills"]["vlm"]  # off-list scores best
    assert log["skills"]["vlmb"] > log["skills"]["vlm"]

    book = BookCache(cfg.public_dir, ["vlm", "vlmb"])
    assert identity_problem("vali", ["vlm", "vlmb"], book.get())  # the validator's hotkey
    assert identity_problem("gw", ["vlm", "vlmb"], book.get()) == ""
    trusted = (TrustedMiner("vlm", "http://127.0.0.1:9102"),
               TrustedMiner("vlmb", "http://127.0.0.1:9103"))
    gw = Gateway(trusted=trusted, book=book, keys=KeyStore(tmp_path / "gateway" / "keys.json"),
                 usage=UsageLedger(tmp_path / "gateway" / "usage.json", 50), ips=IpLimiter(10),
                 signer=fleet.signer, verify=fleet.verify, transport=fleet.router, timeout_s=5.0)
    key, _ = gw.keys.add("e2e", 5)

    async def call():
        t = httpx.ASGITransport(app=create_gateway_app(gw), client=("198.51.100.9", 1))
        async with httpx.AsyncClient(transport=t, base_url="http://gw") as c:
            return await c.post("/v1/extract?schema_id=receipt.v1", content=upload_png(),
                                headers={"authorization": f"Bearer {key}"})

    r = asyncio.run(call())
    assert r.status_code == 200, r.text
    j = r.json()
    assert [(a["hotkey"], a["outcome"]) for a in j["served_by"]["attempts"]] == [
        ("vlmb", "http_403"), ("vlm", "ok")]
    assert j["result"] == answer and j["served_by"]["uid"] == 2
    assert fleet.router.calls == [9103, 9102]  # star (9105): never
    assert b["star"].uploads == 0 and b["vlm"].uploads == 1
    row = next(x for x in leaderboard_rows(log) if x["hotkey"] == "vlm")
    acc = j["accuracy"]
    assert acc["published_round"] == latest and acc["formula"] == log["formula"]
    assert acc["miner"]["skill"] == round(row["skill"], 4)
    assert acc["miner"]["rounds_scored"] == row["rounds"]
    assert gw.usage.remaining() == 48  # the 403 attempt counts: it was a call
```

- [ ] **Step 2: Run it**

Run: `uv run pytest tests/gateway/test_e2e.py -q`
Expected: `1 passed`. (No production code changes in this task: Tasks 1–6 already carry the behaviour. If it fails, the bug is in them: debug with superpowers:systematic-debugging, fix test-first in the owning module.)

- [ ] **Step 3: Full suite and lint**

Run: `uv run pytest -q && uv run ruff check .`
Expected: no failures; `All checks passed!`.

- [ ] **Step 4: Commit**

```bash
git add tests/gateway/test_e2e.py
git commit -m "$(cat <<'EOF'
gateway: end to end from published rounds to real miner apps

A better-scoring off-list miner is never called; a trusted miner's 403
falls back; the accuracy context equals the published leaderboard row.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
```

---

### Task 8: `ledgerline selfcheck` and the round pages

**Files:**
- Create: `ledgerline/selfcheck.py`, `tests/gateway/test_selfcheck.py`
- Modify: `ledgerline/config.py`, `ledgerline/cli.py`, `deploy/supervisord.conf.template`, `deploy/env/validator.env.example`, `tests/test_deploy_kit.py`

**Interfaces:**
- Consumes: `ledgerline recompute` (its exit codes 0/1/2/3 and `Report.lines()`: `  ok  name`, `  FAIL name: ...`, `  skip name: ...`, last line `MATCH`/`MISMATCH`); `config.chain_read_target`; `cli.code_sha`; `validator.logs.load_index/log_name`; `validator.state.atomic_write`; `ledgerline.__version__`.
- Produces: `selfcheck.recompute_argv(public, i, network, netuid)`, `run_check(public, i, argv, *, code_sha, runner=subprocess.run, timeout_s=600, now=...) -> dict`, `parse_output(code, out)`, `due(public, now) -> list[int]`, `current_check`, `badge(c) -> (css class, text)`, `round_page`, `index_page`, `write_pages(public, public_url, network, netuid) -> int`, `run_forever(...)`; `SelfcheckSettings`/`selfcheck_settings(env)`; `ledgerline selfcheck [--once] [--poll-s 60]`; supervisord program `selfcheck`; `LEDGERLINE_PUBLIC_URL` in `validator.env.example`.

The real-run test calls `ledgerline recompute` in a subprocess on published logs from `fleet.run_rounds`, without `--chain` and with `--skip-signatures` (the `recompute_argv` override): CI has no chain and Windows has no bittensor. On the VPS the argv is the `--chain` one that `test_chain_command_is_the_judges_command` pins.

- [ ] **Step 1: Write the failing tests**

`tests/gateway/test_selfcheck.py`:

```python
import datetime as dt
import gzip
import json
import subprocess
import sys

import pytest

from ledgerline import cli
from ledgerline import selfcheck as sc
from ledgerline.validator.logs import log_name, publish_due, write_log

NOW = dt.datetime(2026, 12, 12, 12, 0, tzinfo=dt.UTC)


def local_argv(public, i, *_):
    """recompute without --chain (no bittensor on Windows/CI): a real run, real verdict."""
    return [sys.executable, "-m", "ledgerline.cli", "recompute", "--public", str(public),
            "--skip-signatures", "--round", str(i)]


@pytest.fixture
def published(tmp_path, fleet):
    honest = {"vlm": (2, 9102, fleet.Oracle(fleet.truth), ("vali",)),
              "vlmb": (3, 9103, fleet.Oracle(fleet.truth), ("vali",))}
    return fleet.run_rounds(tmp_path, honest).public_dir


def test_chain_command_is_the_judges_command(tmp_path):
    argv = sc.recompute_argv(tmp_path, 7, "test", 697)
    assert argv[1:] == ["-m", "ledgerline.cli", "recompute", "--chain", "--network", "test",
                        "--netuid", "697", "--public", str(tmp_path), "--round", "7"]


def test_a_real_recompute_gives_the_badge_and_a_changed_log_takes_it_away(published, monkeypatch):
    pub = published
    rounds = sc.published(pub)
    i = rounds[-1]
    assert sc.due(pub, NOW)[0] == i
    for k, v in {"LEDGERLINE_PUBLIC_DIR": str(pub), "LEDGERLINE_NETUID": "697",
                 "LEDGERLINE_PUBLIC_URL": "http://203.0.113.7:8100"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(sc, "recompute_argv", local_argv)
    assert cli.main(["selfcheck", "--once"]) == 0  # runs recompute in a subprocess
    c = sc.current_check(pub, i)
    assert c["verdict"] == "MATCH" and c["exit_code"] == 0 and c["attempts"] == 1
    assert c["counts"]["ok"] > 0 and c["counts"]["fail"] == 0
    assert c["counts"]["skip"] == len(c["skipped"]) and c["skipped"]  # listed, never "ok"
    assert c["command"][:2] == ["ledgerline", "recompute"] and c["output"][-1] == "MATCH"
    assert i not in sc.due(pub, NOW)
    page = (pub / "rounds" / f"{sc.stem(i)}.html").read_text()
    assert 'class="MATCH">MATCH (' in page and "Skipped (not counted as passed)" in page
    assert all(name in page for name in c["skipped"])
    assert f"--netuid 697 --public public --round {i}" in page
    assert "U=http://203.0.113.7:8100" in page
    assert f"for n in {' '.join(str(j) for j in rounds if j > i - sc.WINDOW)}; do" in page
    index = (pub / "rounds" / "index.html").read_text()
    assert f'href="{sc.stem(i)}.html"' in index and f'href="{log_name(i)}"' in index

    # The log changes after the check: the result is stale, the badge goes, it is due again.
    path = pub / "rounds" / log_name(i)
    lg = json.loads(gzip.decompress(path.read_bytes()))
    lg["skills"]["vlm"] = 0.5
    path.write_bytes(gzip.compress(json.dumps(lg).encode()))
    assert sc.current_check(pub, i) is None and sc.due(pub, NOW)[0] == i
    sc.write_pages(pub, "", "test", 697)
    assert "not checked yet" in (pub / "rounds" / f"{sc.stem(i)}.html").read_text()


def fake(code=0, out="", err="", exc=None):
    def run(argv, **kw):
        if exc is not None:
            raise exc
        return subprocess.CompletedProcess(argv, code, out, err)
    return run


def one_round(tmp_path, skills=None):
    pub = tmp_path / "public"
    lg = {"version": "ll-round/3", "round": 1, "end_block": 100, "formula": "v4-syn-llr",
          "validator": {"hotkey": "vali", "uid": 0}, "registered": [], "docs": [],
          "miners": [], "skills": skills or {}, "post_state": {"miners": {}}}
    write_log(tmp_path / "rounds", lg)
    publish_due(tmp_path / "rounds", pub, current_block=10**9, tempo=10)
    return pub


@pytest.mark.parametrize("run,verdict,error", [
    (fake(0, "round 1\n  ok   a\nMATCH\n"), "MATCH", None),
    (fake(1, "round 1\n  FAIL a: x\nMISMATCH\n"), "MISMATCH", None),
    (fake(0, "round 1\n  ok   a\n"), None, "exit 0: (no output)"),  # no verdict line
    (fake(1, "MATCH\n"), None, "exit 1: (no output)"),  # exit and line disagree
    (fake(3, "", "error: inconclusive: not on chain yet\n"), None,
     "exit 3: error: inconclusive: not on chain yet"),
    (fake(exc=subprocess.TimeoutExpired("x", 600)), None, "timed out after 600 s"),
])
def test_only_a_real_verdict_makes_a_badge(tmp_path, run, verdict, error):
    pub = one_round(tmp_path)
    c = sc.run_check(pub, 1, ["py", "-m", "ledgerline.cli", "recompute"], code_sha="abc",
                     runner=run, now=lambda: NOW)
    assert (c["verdict"], c["error"]) == (verdict, error)
    cls, text = sc.badge(sc.current_check(pub, 1))
    if verdict is None:
        assert cls == "none" and text.startswith("no verdict yet (attempt 1 of 4")
    else:
        assert cls == verdict and text.startswith(verdict)


def test_no_verdict_is_retried_later_and_then_given_up(tmp_path):
    pub = one_round(tmp_path)
    for k in range(1, sc.MAX_ATTEMPTS + 1):
        c = sc.run_check(pub, 1, ["py"], code_sha="abc", runner=fake(3), now=lambda: NOW)
        assert c["attempts"] == k
        assert sc.due(pub, NOW) == []  # just tried
        later = NOW + dt.timedelta(seconds=sc.RETRY_S)
        assert sc.due(pub, later) == ([1] if k < sc.MAX_ATTEMPTS else [])


def test_round_pages_escape_log_strings(tmp_path):
    pub = one_round(tmp_path, skills={"<script>alert(1)</script>": 0.5})
    sc.write_pages(pub, "", "test", 697)
    page = (pub / "rounds" / f"{sc.stem(1)}.html").read_text()
    assert "<script>" not in page and "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "not checked yet" in page and "U=http://HOST:8100" in page
```

```diff
--- a/tests/test_deploy_kit.py
+++ b/tests/test_deploy_kit.py
@@ -14,6 +14,7 @@ from ledgerline.config import (
     miner_settings,
     result_cache_settings,
     round_delta,
+    selfcheck_settings,
     validator_settings,
     vlm_config,
 )
@@ -47,7 +48,8 @@ def parse_env(path: Path) -> dict[str, str]:
 def test_every_process_is_defined_and_confined():
     c = conf()
     names = {s.split(":", 1)[1] for s in c.sections() if s.startswith("program:")}
-    assert names == {"validator", "public", "gateway"} | {f"miner-{m}" for m in MINERS}
+    assert names == {"validator", "public", "gateway", "selfcheck"} | {
+        f"miner-{m}" for m in MINERS}
     ports = []
     for s in c.sections():
         if not s.startswith("program:"):
@@ -77,6 +79,8 @@ def test_programs_use_known_backends_and_their_own_env_files():
     gw = c.get("program:gateway", "command")
     assert f". {ROOT_DIR}/env/gateway.env || exit 1;" in gw and "validator.env" not in gw
     assert "ledgerline gateway --host 127.0.0.1 --port 8101'" in gw
+    sc = c.get("program:selfcheck", "command")
+    assert f". {ROOT_DIR}/env/validator.env || exit 1;" in sc and sc.endswith("selfcheck'")
 
 
 def test_env_examples_hold_no_secrets():
@@ -107,6 +111,8 @@ def test_validator_example_loads_through_config():
     assert s.netuid <= 65535 and not s.allow_local and s.poll_s >= 1
     assert env["LEDGERLINE_NETWORK"] == "test"
     assert round_delta(env) == 600  # the deployment opts in to 30-min rounds (spec default 200)
+    sc = selfcheck_settings({**env, "LEDGERLINE_NETUID": "697"})
+    assert (sc.network, sc.netuid, sc.public_url) == ("test", 697, "http://77.216.230.5:8100")
 
 
 def test_gateway_example_loads_through_config():
@@ -272,7 +278,7 @@ def test_expected_exit_codes_need_a_tiny_startsecs():
             if any(codes):
                 assert int(c.get(s, "startsecs", fallback="1")) <= 1, s
                 checked += 1
-    assert checked == 12
+    assert checked == 13
 
 
 def test_deploy_archive_has_no_carriage_returns():
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/gateway/test_selfcheck.py tests/test_deploy_kit.py -q`
Expected: `ImportError: cannot import name 'selfcheck' from 'ledgerline'` and `ImportError: cannot import name 'selfcheck_settings' from 'ledgerline.config'`.

- [ ] **Step 3: The self-check**

`ledgerline/selfcheck.py`:

```python
"""Self-check and round pages (spec §10 `/rounds/<i>`, G8).

`ledgerline selfcheck` runs beside the validator (supervisord program `selfcheck`; it is not
internet-facing). Every poll it:
1. runs the validator's own recompute of the newest published round that has no current result:
   `ledgerline recompute --chain --network N --netuid U --public <dir> --round i`, and stores
   the outcome in public/rounds/round-NNNNNN.check.json;
2. writes public/rounds/round-NNNNNN.html for each published round and public/rounds/index.html.
Port 8100 serves both, next to the logs; they move with public/rounds on a re-anchor.

A badge comes only from a check that actually ran on the current bytes of the round's log:
MATCH (exit 0, last line MATCH) or MISMATCH (exit 1, last line MISMATCH). Anything else (an
input error, inconclusive, a timeout, a crash) is "no verdict", retried RETRY_S later at most
MAX_ATTEMPTS times. A result for other log bytes is stale and shows as "not checked yet".
Checks that recompute marks skip are listed as skipped, never as passed.
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import html
import json
import logging
import re
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from . import __version__
from .canon import canonical_json
from .validator.logs import load_index, log_name
from .validator.state import atomic_write

log = logging.getLogger("ledgerline.selfcheck")

VERSION = "ll-selfcheck/1"
WINDOW = 50  # recompute reads the rounds in (i - 50, i] (mechanism window, spec §6.5)
BACKLOG = 48  # only the newest 48 published rounds (a day at 30-minute rounds) are checked
MAX_ATTEMPTS = 4
RETRY_S = 900.0
TIMEOUT_S = 600.0
MAX_OUTPUT_LINES = 400
_LINE = re.compile(r"^  (ok  |FAIL|skip) ([^:]+?)(?::|$)")


def _esc(x: Any) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def stem(i: int) -> str:
    return log_name(i).removesuffix(".json.gz")


def check_path(public: Path, i: int) -> Path:
    return Path(public) / "rounds" / f"{stem(i)}.check.json"


def published(public: Path) -> list[int]:
    return sorted(int(k) for k in load_index(Path(public) / "rounds"))


def log_sha256(public: Path, i: int) -> str:
    return hashlib.sha256((Path(public) / "rounds" / log_name(i)).read_bytes()).hexdigest()


def read_check(public: Path, i: int) -> dict[str, Any] | None:
    try:
        c = json.loads(check_path(public, i).read_bytes())
    except (OSError, ValueError):
        return None
    return c if isinstance(c, dict) and c.get("version") == VERSION else None


def current_check(public: Path, i: int) -> dict[str, Any] | None:
    """The stored result if it is for the log's current bytes, else None."""
    c = read_check(public, i)
    try:
        return c if c is not None and c.get("log_sha256") == log_sha256(public, i) else None
    except OSError:
        return None


def _age_s(c: dict[str, Any], now: dt.datetime) -> float:
    try:
        t = dt.datetime.strptime(c["checked_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.UTC)
    except (KeyError, TypeError, ValueError):
        return float("inf")
    return (now - t).total_seconds()


def due(public: Path, now: dt.datetime) -> list[int]:
    """Rounds to check, newest first: no current result, or no verdict yet with attempts left
    and the last attempt at least RETRY_S ago."""
    out = []
    for i in reversed(published(public)[-BACKLOG:]):
        c = current_check(public, i)
        if c is None or (c.get("verdict") is None and c.get("attempts", 0) < MAX_ATTEMPTS
                         and _age_s(c, now) >= RETRY_S):
            out.append(i)
    return out


def recompute_argv(public: Path, i: int, network: str, netuid: int) -> list[str]:
    return [sys.executable, "-m", "ledgerline.cli", "recompute", "--chain", "--network", network,
            "--netuid", str(netuid), "--public", str(public), "--round", str(i)]


def parse_output(code: int, out: str) -> dict[str, Any]:
    lines = out.splitlines()
    last = lines[-1].strip() if lines else ""
    verdict = ("MATCH" if code == 0 and last == "MATCH" else
               "MISMATCH" if code == 1 and last == "MISMATCH" else None)
    marks: dict[str, list[str]] = {"ok  ": [], "FAIL": [], "skip": []}
    for ln in lines:
        m = _LINE.match(ln)
        if m:
            marks[m.group(1)].append(m.group(2))
    return {"verdict": verdict, "counts": {"ok": len(marks["ok  "]), "fail": len(marks["FAIL"]),
                                           "skip": len(marks["skip"])},
            "failed": marks["FAIL"], "skipped": marks["skip"]}


Runner = Callable[..., subprocess.CompletedProcess]


def run_check(public: Path, i: int, argv: Sequence[str], *, code_sha: str,
              runner: Runner = subprocess.run, timeout_s: float = TIMEOUT_S,
              now: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.UTC)) -> dict[str, Any]:
    """Run one recompute and store its result. The log's sha256 is taken before the run; if the
    log changed during it, the result is stored for the old bytes and so shows as stale."""
    sha = log_sha256(public, i)
    prev = read_check(public, i)
    attempts = (prev.get("attempts", 0) if prev and prev.get("log_sha256") == sha else 0) + 1
    t0 = time.monotonic()
    error = None
    try:
        p = runner(list(argv), capture_output=True, text=True, timeout=timeout_s, check=False)
        code, out, err = p.returncode, p.stdout or "", p.stderr or ""
    except subprocess.TimeoutExpired:
        code, out, err, error = None, "", "", f"timed out after {timeout_s:g} s"
    except OSError as e:
        code, out, err, error = None, "", "", f"did not start: {type(e).__name__}"
    parsed = parse_output(code if code is not None else -1, out)
    if parsed["verdict"] is None and error is None:
        tail = (err.strip().splitlines() or ["(no output)"])[-1]
        error = f"exit {code}: {tail[:300]}"
    shown = ["ledgerline", *list(argv)[3:]]  # `python -m ledgerline.cli` -> `ledgerline`
    result = {"version": VERSION, "round": i, "log_sha256": sha, "verdict": parsed["verdict"],
              "exit_code": code, "checked_at": now().strftime("%Y-%m-%dT%H:%M:%SZ"),
              "duration_s": round(time.monotonic() - t0, 1),
              "tool": {"ledgerline": __version__, "code_sha": code_sha},
              "command": shown, "counts": parsed["counts"], "failed": parsed["failed"],
              "skipped": parsed["skipped"], "output": out.splitlines()[-MAX_OUTPUT_LINES:],
              "attempts": attempts, "error": error}
    atomic_write(check_path(public, i), canonical_json(result), 0o644)
    return result


# --- pages -------------------------------------------------------------------------------------

CSS = ("body{font:15px/1.5 system-ui,sans-serif;max-width:60rem;margin:1rem auto;padding:0 1rem}"
       "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:.2rem .5rem}"
       "pre{background:#f6f6f6;padding:.6rem;overflow:auto}.MATCH{color:#060}"
       ".MISMATCH{color:#a00}.none{color:#666}")


def badge(c: dict[str, Any] | None) -> tuple[str, str]:
    """(css class, text) for a round's current check result."""
    if c is None:
        return "none", "not checked yet"
    if c.get("verdict") in ("MATCH", "MISMATCH"):
        n = c["counts"]
        return c["verdict"], (f"{c['verdict']} ({n['ok']} checks ok, {n['skip']} skipped, "
                              f"{n['fail']} failed; {c['checked_at']})")
    return "none", (f"no verdict yet (attempt {c.get('attempts')} of {MAX_ATTEMPTS}: "
                    f"{c.get('error')})")


def _download(public_url: str, i: int, rounds: Sequence[int], network: str, netuid: int) -> str:
    need = " ".join(str(j) for j in rounds if i - WINDOW < j <= i)
    return (f"U={public_url or 'http://HOST:8100'}\n"
            "mkdir -p public/rounds\n"
            'curl -fsS -o public/rounds/index.json "$U/rounds/index.json"\n'
            f"for n in {need}; do\n"
            '  f=$(printf "round-%06d.json.gz" "$n")\n'
            '  curl -fsS -o "public/rounds/$f" "$U/rounds/$f"\n'
            "done\n"
            f"ledgerline recompute --chain --network {network} --netuid {netuid} "
            f"--public public --round {i}")


def round_page(lg: dict[str, Any], i: int, c: dict[str, Any] | None, rounds: Sequence[int],
               public_url: str, network: str, netuid: int) -> str:
    cls, text = badge(c)
    uid = {m.get("hotkey"): m.get("uid") for m in lg.get("miners") or []}
    skills = sorted((lg.get("skills") or {}).items(), key=lambda kv: (-kv[1], kv[0]))
    rows = "".join(f"<tr><td>{_esc(uid.get(hk))}</td><td><code>{_esc(hk)}</code></td>"
                   f"<td>{_esc(f'{s:.4f}')}</td></tr>" for hk, s in skills)
    detail = ""
    if c is not None:
        skipped = ", ".join(c.get("skipped") or []) or "none"
        failed = ", ".join(c.get("failed") or []) or "none"
        detail = (f"<p>Command: <code>{_esc(' '.join(c['command']))}</code>, exit "
                  f"{_esc(c['exit_code'])}, {_esc(c['duration_s'])} s, ledgerline "
                  f"{_esc(c['tool']['ledgerline'])} at commit {_esc(c['tool']['code_sha'])}.</p>"
                  f"<p>Skipped (not counted as passed): {_esc(skipped)}. Failed: "
                  f"{_esc(failed)}.</p><pre>{_esc(chr(10).join(c.get('output') or []))}</pre>")
    v = lg.get("validator") or {}
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Round {i}'
            f"</title><style>{CSS}</style></head><body><h1>Round {i}</h1>"
            f"<p>End block {_esc(lg.get('end_block'))}, formula {_esc(lg.get('formula'))}, "
            f"validator <code>{_esc(v.get('hotkey'))}</code> (uid {_esc(v.get('uid'))}), "
            f"{len(lg.get('docs') or [])} documents, {len(lg.get('miners') or [])} miners, "
            f"weights {_esc((lg.get('weights') or {}).get('status'))}.</p>"
            f'<p><a href="{_esc(log_name(i))}">Raw round log</a> | '
            f'<a href="index.html">All rounds</a> | <a href="../">Leaderboard</a></p>'
            f'<h2>Validator self-check: <span class="{cls}">{_esc(text)}</span></h2>{detail}'
            "<h2>Check it yourself</h2><p>Download this round, the rounds it depends on and the "
            "index, then recompute against the chain (in a checkout of the Ledgerline "
            "repository with the <code>chain</code> extra, <code>uv sync --extra chain</code>, "
            "on Linux or macOS; without chain access, drop "
            "<code>--chain --network ... --netuid ...</code> and add "
            "<code>--skip-signatures</code>):</p>"
            f"<pre>{_esc(_download(public_url, i, rounds, network, netuid))}</pre>"
            "<h2>Skills</h2><table><tr><th>uid</th><th>Hotkey</th><th>Skill</th></tr>"
            f"{rows}</table></body></html>")


def index_page(entries: Sequence[tuple[int, dict[str, Any] | None]]) -> str:
    rows = ""
    for i, c in entries:
        cls, text = badge(c)
        rows += (f'<tr><td><a href="{stem(i)}.html">{i}</a></td><td class="{cls}">'
                 f'{_esc(text)}</td><td><a href="{log_name(i)}">log</a></td></tr>')
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Rounds</title>'
            f"<style>{CSS}</style></head><body><h1>Published rounds</h1>"
            '<p><a href="../">Leaderboard</a></p><table><tr><th>Round</th>'
            f"<th>Validator self-check</th><th>Raw</th></tr>{rows}</table></body></html>")


def write_pages(public: Path, public_url: str, network: str, netuid: int) -> int:
    """Rewrite every round page whose content changed, and the index. Returns pages written."""
    public, rounds = Path(public), published(public)
    written, entries = 0, []
    for i in rounds:
        try:
            lg = json.loads(gzip.decompress((public / "rounds" / log_name(i)).read_bytes()))
        except (OSError, ValueError, EOFError) as e:
            log.warning("selfcheck: round %d unreadable: %s", i, type(e).__name__)
            continue
        c = current_check(public, i)
        entries.append((i, c))
        text = round_page(lg, i, c, rounds, public_url, network, netuid).encode()
        path = public / "rounds" / f"{stem(i)}.html"
        if not path.exists() or path.read_bytes() != text:
            atomic_write(path, text, 0o644)
            written += 1
    atomic_write(public / "rounds" / "index.html", index_page(entries[::-1]).encode(), 0o644)
    return written


def run_forever(public: Path, *, public_url: str, network: str, netuid: int, code_sha: str,
                poll_s: float = 60.0) -> None:
    while True:
        todo: list[int] = []
        try:
            todo = due(public, dt.datetime.now(dt.UTC))
            if todo:
                i = todo[0]
                r = run_check(public, i, recompute_argv(public, i, network, netuid),
                              code_sha=code_sha)
                log.info("selfcheck round %d: %s (exit %s, %.1f s)", i, r["verdict"] or
                         "no verdict", r["exit_code"], r["duration_s"])
            write_pages(public, public_url, network, netuid)
        except (OSError, ValueError) as e:  # a half-published round: try again next poll
            log.warning("selfcheck: %s: %s", type(e).__name__, e)
        time.sleep(poll_s if not todo else 1.0)
```

- [ ] **Step 4: Settings and CLI**

```diff
--- a/ledgerline/config.py
+++ b/ledgerline/config.py
@@ -446,3 +446,25 @@ def gateway_settings(env: Mapping[str, str]) -> GatewaySettings:
         timeout_s=float(_int_range(env, "LEDGERLINE_GATEWAY_TIMEOUT_S", "20", 5, 60)),
         max_inflight=_int_range(env, "LEDGERLINE_GATEWAY_MAX_INFLIGHT", "2", 1, 8))
 
+
+@dataclass(frozen=True)
+class SelfcheckSettings:
+    public_dir: Path
+    public_url: str
+    network: str
+    netuid: int
+    code_sha_file: Path | None
+
+
+@_clean_env
+def selfcheck_settings(env: Mapping[str, str]) -> SelfcheckSettings:
+    """`ledgerline selfcheck` reads validator.env: the same public dir, network and netuid."""
+    public_url = env.get("LEDGERLINE_PUBLIC_URL", "").strip()
+    if public_url:
+        _url(env, "LEDGERLINE_PUBLIC_URL")
+    network, netuid = chain_read_target(env, None, None)
+    sha = env.get("LEDGERLINE_CODE_SHA_FILE", "").strip()
+    return SelfcheckSettings(
+        public_dir=Path(env.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")).expanduser(),
+        public_url=public_url.rstrip("/"), network=network, netuid=netuid,
+        code_sha_file=Path(sha).expanduser() if sha else None)
```

```diff
--- a/ledgerline/cli.py
+++ b/ledgerline/cli.py
@@ -29,6 +29,7 @@ from .config import (
     gateway_settings,
     miner_settings,
     round_delta,
+    selfcheck_settings,
     validator_settings,
 )
 from .miner.backends import BACKENDS, make_backend
@@ -452,6 +453,29 @@ def cmd_gateway_key(args: argparse.Namespace) -> int:
     return 0
 
 
+def cmd_selfcheck(args: argparse.Namespace) -> int:
+    """The validator's own recompute of each published round, and the round pages (G8)."""
+    import datetime as dt
+
+    from . import selfcheck as sc
+
+    s = selfcheck_settings(os.environ)
+    sha = code_sha(s.code_sha_file)
+    if args.once:
+        todo = sc.due(s.public_dir, dt.datetime.now(dt.UTC))
+        if todo:
+            r = sc.run_check(s.public_dir, todo[0], sc.recompute_argv(
+                s.public_dir, todo[0], s.network, s.netuid), code_sha=sha)
+            print(f"round {todo[0]}: {r['verdict'] or 'no verdict'} (exit {r['exit_code']})")
+        sc.write_pages(s.public_dir, s.public_url, s.network, s.netuid)
+        return 0
+    log.info("selfcheck of %s (%s, netuid %d) every %g s", s.public_dir, s.network, s.netuid,
+             args.poll_s)
+    sc.run_forever(s.public_dir, public_url=s.public_url, network=s.network, netuid=s.netuid,
+                   code_sha=sha, poll_s=args.poll_s)
+    return 0
+
+
 def cmd_chain_info(args: argparse.Namespace) -> int:
     from .validator.chain import BittensorChain
 
@@ -638,6 +662,10 @@ def build_parser() -> argparse.ArgumentParser:
     rv = gks.add_parser("revoke", help="delete a key")
     rv.add_argument("id")
     gk.set_defaults(fn=cmd_gateway_key)
+    sc = sub.add_parser("selfcheck", help="recompute each published round; write round pages")
+    sc.add_argument("--once", action="store_true", help="check one due round, write the pages")
+    sc.add_argument("--poll-s", type=float, default=60.0)
+    sc.set_defaults(fn=cmd_selfcheck)
     sub.add_parser("chain-info", help="print hyperparameters and neurons").set_defaults(
         fn=cmd_chain_info)
     rc = sub.add_parser("recompute", help="replay published round logs into the same weights")
```

- [ ] **Step 5: Deploy kit**

```diff
--- a/deploy/supervisord.conf.template
+++ b/deploy/supervisord.conf.template
@@ -64,6 +64,22 @@ stdout_logfile_backups=3
 stopasgroup=true
 killasgroup=true
 
+[program:selfcheck]
+; Plan 4: the validator's own recompute of each published round, and the round pages
+; (public/rounds/round-NNNNNN.html, served by port 8100). Reads the chain; no wallet, no port.
+command=/bin/bash -c 'set -a; . /root/ledgerline/env/validator.env || exit 1; exec /root/ledgerline/.venv/bin/ledgerline selfcheck'
+environment=HOME="/root/ledgerline/home"
+directory=/root/ledgerline
+autorestart=unexpected
+exitcodes=0,2
+startsecs=1
+startretries=1000
+redirect_stderr=true
+stdout_logfile_maxbytes=10MB
+stdout_logfile_backups=3
+stopasgroup=true
+killasgroup=true
+
 [program:gateway]
 ; Public gateway (Plan 4): its own env file and its own unregistered 'gateway' hotkey; it never
 ; reads validator.env. Binds loopback here; deploy/README.md section 14 opens it to the internet.
```

```diff
--- a/deploy/env/validator.env.example
+++ b/deploy/env/validator.env.example
@@ -50,6 +50,9 @@ LEDGERLINE_NETWORK='test'
 LEDGERLINE_NETUID='65535'
 LEDGERLINE_DATA_DIR='/root/ledgerline/data'
 LEDGERLINE_PUBLIC_DIR='/root/ledgerline/public'
+# The public log server's address (port 8100), for the download commands on the round
+# pages that `ledgerline selfcheck` writes (Plan 4). Empty: pages show HOST.
+LEDGERLINE_PUBLIC_URL='http://77.216.230.5:8100'
 LEDGERLINE_ALLOW_LOCAL='0'
 LEDGERLINE_EXCLUDE_HOTKEYS=''
 LEDGERLINE_POLL_S='12'
```

- [ ] **Step 6: Run the tests**

Run: `uv run pytest tests/gateway tests/test_deploy_kit.py -q`
Expected: no failures (`91 passed` in `tests/gateway`).

- [ ] **Step 7: Full suite and lint**

Run: `uv run pytest -q && uv run ruff check .`
Expected: no failures; `All checks passed!`.

- [ ] **Step 8: Commit**

```bash
git add ledgerline/selfcheck.py ledgerline/config.py ledgerline/cli.py deploy/supervisord.conf.template deploy/env/validator.env.example tests/gateway/test_selfcheck.py tests/test_deploy_kit.py
git commit -m "$(cat <<'EOF'
selfcheck: the validator's own recompute badge on round pages

A badge only from a run that exited 0 with MATCH or 1 with MISMATCH on the
log's current bytes; skips listed as skips; pages with the judge's exact
download loop and command, served by port 8100.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
```

---

### Task 9: GATED deploy: hotkey, miner allowlists, programs, public bind

Same discipline as Plan 3 Tasks 11 and 15. Each step marked **GATE** stops for the user's explicit yes: in one message, name the action, the files or programs, what changes and how to roll back, then wait. Read-only steps need no gate. Never `cat` an env file (miner env files hold API keys); edit exactly the named keys and print only counts. `docs/gateway.md` (Task 10) holds only values copied from real output.

Live facts this task relies on (from the brief, 2026-12-11; re-read in Step 2, never assumed):
- `ssh ledgerline-vps`; everything under `/root/ledgerline`; supervisorctl as `HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf` (written `SCTL` below; type it out in each command).
- Programs: `validator`, `public` (0.0.0.0:8100), `miner-vlm` (8091, `ll-vlm`, uid 11, `5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau`), `miner-vlm-b` (8092, `ll-vlmb`, uid 12, `5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C`), `miner-baseline`, `miner-random`, `miner-prior`, `miner-oversize`, `miner-copy-1`, `miner-copy-2`, `miner-perturb`. Port 8101 free. Rounds every 30 min; publication lags 2 tempos.

- [ ] **Step 1: The runbook (local)**

````diff
--- a/deploy/README.md
+++ b/deploy/README.md
@@ -1,12 +1,12 @@
 # Ledgerline VPS deploy runbook
 
-The ordered checklist for putting the validator, the public leaderboard and nine miners on
-the shared VPS. The VPS runs other people's workloads, so:
+The ordered checklist for putting the validator, the public leaderboard, nine miners, the
+public gateway and the self-check on the shared VPS. The VPS runs other people's workloads, so:
 
 - Everything lives under `/root/ledgerline`. Nothing is installed system-wide: no apt, no global
   pip, no systemd units. Do not touch other services, containers or SSH keys.
 - Every process runs with `HOME=/root/ledgerline/home`.
-- Ports 8091-8100 (outside 11000-22999). Re-check with `ss -tlnp` before starting.
+- Ports 8091-8101 (outside 11000-22999). Re-check with `ss -tlnp` before starting.
 - Steps marked **USER GATE** need the user's explicit yes in chat first, stating names and amounts.
 
 Layout on the VPS:
@@ -14,7 +14,7 @@ Layout on the VPS:
 ```
 /root/ledgerline/
   .venv/  app/  app.prev/  home/  run/  logs/  supervisord.conf
-  wallets/  secrets/  env/  data/  public/
+  wallets/  secrets/  env/  data/  public/  gateway/
 ```
 
 `public/` is a sibling of `data/`, `wallets/` and `env/` on purpose: `serve-public` refuses a
@@ -26,13 +26,13 @@ or that holds `secret.bin`, `anchor.json`, `anchor_commit.json`, `state.json`, `
 
 | File | Purpose |
 |---|---|
-| `supervisord.conf.template` | programs `validator`, `public` (8100), `miner-<name>` x9 (8091-8099) |
-| `env/validator.env.example`, `env/miner.env.example` | env templates (placeholders only) |
+| `supervisord.conf.template` | programs `validator`, `public` (8100), `miner-<name>` x9 (8091-8099), `selfcheck`, `gateway` (8101) |
+| `env/validator.env.example`, `env/miner.env.example`, `env/gateway.env.example` | env templates (placeholders only) |
 | `requirements.lock.txt` | hashed lock, installed with `pip --require-hashes` |
 | `../scripts/deploy_push.sh` | ships a committed tree to the VPS (host argument + confirm variable required) |
 
 Ports: `miner-vlm` 8091, `vlm-b` 8092, `baseline` 8093, `random` 8094, `prior` 8095,
-`oversize` 8096, `copy-1` 8097, `copy-2` 8098, `perturb` 8099, `public` 8100.
+`oversize` 8096, `copy-1` 8097, `copy-2` 8098, `perturb` 8099, `public` 8100, `gateway` 8101.
 
 ### The lock
 
@@ -41,12 +41,13 @@ Regenerate with (Linux, Python 3.12 targets; Windows-only packages carry
 `sys_platform != 'win32'`):
 
 ```
-uv export --frozen --no-dev --extra chain --extra ocr --extra deploy --extra claude --no-emit-project -o deploy/requirements.lock.txt
+uv export --frozen --no-dev --extra chain --extra ocr --extra deploy --extra claude --extra pdf --no-emit-project -o deploy/requirements.lock.txt
 ```
 
 It includes `bittensor==11.3.8` (with `btcli`), `supervisor`, `playwright` (a core dependency),
 the `claude` extra (`anthropic`, the SDK behind `LEDGERLINE_VLM_PROVIDER='anthropic'`; it brings
 `httpx2`, which sits beside the project's `httpx` without replacing it)
+the `pdf` extra (`pypdfium2==4.30.0`, PDFium wheels, for the gateway's one-page PDF uploads)
 and the `ocr` extra (`rapidocr==3.10.1`, `onnxruntime==1.32.0`), which the baseline miner needs.
 So the baseline miner gets its OCR stack from this lock; no extra install step. The project
 itself is installed afterwards with `pip install --no-deps`.
@@ -449,3 +450,85 @@ logged as another `formula_change`. Before rolling back the code as well, switch
 first and let one round complete (section 12): an older SHA cannot load a formula it does not
 know. With `LEDGERLINE_FORMULA` empty, a stored formula that has no weight mechanism
 (`v2-syn-photo`) is refused at start (exit 3) instead of falling back every round.
+
+## 14. Public gateway (Plan 4)
+
+The `gateway` program serves the upload page and `POST /v1/extract` on port 8101 (spec 10). It
+sends an upload only to the miners in `LEDGERLINE_GATEWAY_TRUSTED` (the trusted lane: `ll-vlm`
+and `ll-vlmb`), best published skill first, and falls back to the next one on any failure. A
+miner off that list is never contacted. Every answer must carry a valid signature from the
+listed hotkey, pass the response caps and validate against the schema.
+
+**Identity (USER GATE).** The gateway signs its requests with its own hotkey `gateway` under
+the `ledgerline` coldkey. It is never registered, holds nothing, and is the only key the
+internet-facing process loads: the validator's `owner` hotkey stays out of it. Create it once
+as in section 4 (`btcli wallet new-hotkey`, hotkey name `gateway`,
+`--wallet-path /root/ledgerline/wallets`, mnemonic to a `chmod 600` file in
+`/root/ledgerline/secrets/`). Read its ss58 (public) with:
+
+    ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/python -c "import bittensor as bt; print(bt.Wallet(\"ledgerline\", \"gateway\", path=\"/root/ledgerline/wallets\").hotkey.ss58_address)"'
+
+`ledgerline gateway` refuses to start (exit 2, the program stays EXITED) if its hotkey is the
+validator's or any registered hotkey in the latest published round, or one of the trusted miners.
+
+**The miners accept it (USER GATE).** Append the gateway ss58 to `LEDGERLINE_ALLOWLIST` in
+`env/miner-vlm.env` and `env/miner-vlm-b.env` only (comma list; the existing entries stay), and
+set `LEDGERLINE_MAX_CONCURRENCY='10'` in `env/miner-vlm.env` (validator 2 + copies 6 + gateway
+2). Then restart `miner-vlm` and `miner-vlm-b`. Never add the gateway to the copy, perturb or
+floor miners. No miner code changes: an allowlisted hotkey needs no registration or stake.
+
+**Env file.** `cp /root/ledgerline/app/deploy/env/gateway.env.example /root/ledgerline/env/gateway.env`
+and `chmod 600` it. Check that the two hotkeys in `LEDGERLINE_GATEWAY_TRUSTED` are the
+`ll-vlm/default` and `ll-vlmb/default` ss58s and the ports are their supervisord ports. The
+gateway never reads `validator.env`.
+
+**Program.** Append the template's `[program:gateway]` block to
+`/root/ledgerline/supervisord.conf`, then `supervisorctl ... reread` and `supervisorctl ...
+update gateway`: this adds and starts the new program and leaves the running ones alone. The
+template binds `127.0.0.1:8101`. To go public (USER GATE, like D4 in section 11): change
+`--host 127.0.0.1` to `--host 0.0.0.0` in that block, then `reread` and `update gateway`. The
+firewall stays as it is: the `LEDGERLINE-MINERS` chain covers 8091-8099 only.
+
+**API keys.** One per judge or tester; the key is printed once and only its sha256 is kept in
+`/root/ledgerline/gateway/keys.json` (`chmod 600`). New, list and revoke take effect without a
+restart:
+
+    ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/gateway.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline gateway-key new --label judges'
+    ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/gateway.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline gateway-key list'
+
+**Limits** (env, default): `LEDGERLINE_GATEWAY_IP_PER_HOUR` 10 extractions per address per
+hour (memory only); `LEDGERLINE_GATEWAY_DAILY_CALLS` 200 miner calls per UTC day, a fallback
+counting as a second call, so at the measured $0.00093 (`ll-vlm`) to $0.00104 (`ll-vlmb`, at
+peak) per call at most about $0.21 a day; `LEDGERLINE_GATEWAY_KEY_DAILY` 20 extractions per key
+per day; `LEDGERLINE_GATEWAY_MAX_INFLIGHT` 2 at a time (503 beyond); uploads at most 10 MiB,
+50 megapixels and one PDF page, all checked before any miner call. Today's counts are in
+`/root/ledgerline/gateway/usage.json`.
+
+**What is kept.** Uploads stay in memory. Each request logs one line (`supervisorctl ... tail
+gateway`): route, status, schema, upload size and sha256, the size sent to the miner, the
+miners tried and their outcomes, the latency and the key id. Never the bytes, the client
+address or the key.
+
+**Roll back.** `supervisorctl ... stop gateway`, delete its block from `supervisord.conf`,
+`reread` and `update`. Remove the gateway ss58 from the two allowlists, set
+`LEDGERLINE_MAX_CONCURRENCY` back (or delete the line: default 8) and restart `miner-vlm` and
+`miner-vlm-b`. The unregistered hotkey can stay.
+
+## 15. Self-check and round pages (Plan 4)
+
+The `selfcheck` program runs `ledgerline recompute --chain --network test --netuid 697
+--public /root/ledgerline/public --round <i>` on each newly published round, newest first (the
+latest 48 published rounds), and writes next to the logs: `public/rounds/round-NNNNNN.html`
+(summary, badge, the commands a judge runs), `round-NNNNNN.check.json` (the result) and
+`rounds/index.html`. Port 8100 serves them; the gateway's `/rounds` links point there. It sources
+`validator.env` for `LEDGERLINE_PUBLIC_DIR`, `LEDGERLINE_NETWORK`, `LEDGERLINE_NETUID` (must be
+set: 697) and `LEDGERLINE_PUBLIC_URL`, loads no wallet and opens no port.
+
+The badge says `MATCH` or `MISMATCH` only when a run exited 0 with `MATCH` or 1 with
+`MISMATCH` as its last line, on the current bytes of that round's log. Anything else (input
+error, inconclusive, a 600 s timeout) is "no verdict yet", retried 15 minutes later, at most 4
+times. A round without a result says "not checked yet". `skip` checks are listed as skipped.
+
+Add it like the gateway: append the template's `[program:selfcheck]` block, `reread`, `update
+selfcheck`. Roll back: `stop selfcheck` and delete the block. Its files can stay (port 8100
+keeps serving the last pages). A re-anchor (section 10) moves them aside with `public/rounds`.
````

Run: `uv run pytest -q && uv run ruff check .` (`tests/test_deploy_kit.py` runs the README's re-anchor command; section 10 is unchanged).

```bash
git add deploy/README.md
git commit -m "$(cat <<'EOF'
deploy: runbook sections for the gateway and the self-check

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
```

- [ ] **Step 2: Preflight (read-only)**

```bash
ssh ledgerline-vps 'ss -tlnp | grep -E ":(8100|8101) " || true; free -m | head -2; cat /root/ledgerline/app/DEPLOYED_SHA; ls /root/ledgerline/public/rounds | tail -2; HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf status'
ssh ledgerline-vps 'cd /root/ledgerline && .venv/bin/python -c "import json; b = json.load(open(\"public/leaderboard.json\")); print(b[\"round\"], [(r[\"uid\"], r[\"hotkey\"], round(r[\"skill\"], 4)) for r in b[\"rows\"] if r[\"uid\"] in (11, 12)])"'
```

Expected: something listens on 8100, nothing on 8101; 11 programs `RUNNING`; the leaderboard's uids 11 and 12 carry the two hotkeys above (if not, stop: `LEDGERLINE_GATEWAY_TRUSTED` in Gate 3 must use the live ones). Record the deployed SHA, the latest published round and the free memory in `docs/gateway.md` "Before".

- [ ] **Step 3: GATE 1: create the `gateway` hotkey**

Ask: "Create hotkey `gateway` under the `ledgerline` coldkey in /root/ledgerline/wallets (deploy/README sections 4 and 14). It is never registered and holds nothing. The mnemonic goes to a `chmod 600` file in /root/ledgerline/secrets/ and is never printed. Roll back: nothing to undo; an unused unregistered hotkey is inert."

On yes, follow deploy/README section 4 with hotkey name `gateway`, then read its ss58 (public):

```bash
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/python -c "import bittensor as bt; print(bt.Wallet(\"ledgerline\", \"gateway\", path=\"/root/ledgerline/wallets\").hotkey.ss58_address)"'
```

Expected: one ss58 starting with `5`, not in the Step 2 leaderboard. Record it as `<GATEWAY_SS58>` in `docs/gateway.md`.

- [ ] **Step 4: GATE 2: the honest miners accept the gateway**

Ask: "Edit two env files under /root/ledgerline/env (backups `*.bak-plan4`, same mode): append `<GATEWAY_SS58>` to `LEDGERLINE_ALLOWLIST` in `miner-vlm.env` and `miner-vlm-b.env`, and set `LEDGERLINE_MAX_CONCURRENCY='10'` in `miner-vlm.env`. Then restart `miner-vlm` and `miner-vlm-b` right after a round finishes. Nothing else changes; the copy, perturb and floor miners do not get the gateway. Roll back: restore the two backups and restart the two miners."

On yes:

```bash
ssh ledgerline-vps 'cd /root/ledgerline/env && cp -p miner-vlm.env miner-vlm.env.bak-plan4 && cp -p miner-vlm-b.env miner-vlm-b.env.bak-plan4 && GW=<GATEWAY_SS58> /root/ledgerline/.venv/bin/python - miner-vlm.env miner-vlm-b.env' <<'EOF'
import os, re, sys
gw = os.environ["GW"]
assert re.fullmatch(r"5[1-9A-HJ-NP-Za-km-z]{47}", gw), "GW is not an ss58"
for name in sys.argv[1:]:
    out, n = [], None
    for ln in open(name).read().splitlines():
        m = re.fullmatch(r"LEDGERLINE_ALLOWLIST='([^']*)'", ln)
        if m:
            items = [x for x in m.group(1).split(",") if x]
            items += [] if gw in items else [gw]
            ln, n = "LEDGERLINE_ALLOWLIST='" + ",".join(items) + "'", len(items)
        elif name == "miner-vlm.env" and ln.startswith("LEDGERLINE_MAX_CONCURRENCY="):
            continue
        out.append(ln)
    assert n is not None, name + ": no LEDGERLINE_ALLOWLIST line"
    if name == "miner-vlm.env":
        out.append("LEDGERLINE_MAX_CONCURRENCY='10'")
    open(name, "w").write("\n".join(out) + "\n")  # an existing file keeps its mode (600)
    print(name, "allowlist entries:", n)
EOF
ssh ledgerline-vps 'cat /root/ledgerline/data/heartbeat.json'   # wait until last_round has just advanced
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf restart miner-vlm miner-vlm-b && HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf status'
```

Expected: `miner-vlm.env allowlist entries: 5` (validator + copy-1 + copy-2 + perturb + gateway; record the real count) and `miner-vlm-b.env allowlist entries: 2`; both programs `RUNNING`. After the next round (read-only):

```bash
ssh ledgerline-vps 'cd /root/ledgerline && HOME=/root/ledgerline/home .venv/bin/python app/scripts/check_ordering.py data roles.json'
```

Expected: E1–E5 hold as before; `vlm` and `vlm-b` keep positive skill. Copy the output to `docs/evidence/plan4/gate2-check-ordering.txt`.

- [ ] **Step 5: GATE 3: deploy, env file, and the two new programs on loopback**

Ask: "Deploy `<sha>` to /root/ledgerline with `deploy_push.sh` (the lock now also installs pypdfium2 into our venv; running programs keep their loaded code and are not restarted). Create `env/gateway.env` from the example (mode 600; no secrets in it). Append `LEDGERLINE_PUBLIC_URL='http://77.216.230.5:8100'` to `env/validator.env` (backup first; only the self-check reads it; the validator is not restarted). Append the `[program:selfcheck]` and `[program:gateway]` blocks to `supervisord.conf` (backup first), `reread` and `update selfcheck gateway`: this starts the two new programs and restarts nothing else. The gateway binds 127.0.0.1:8101. Roll back: `stop gateway selfcheck`, restore `supervisord.conf.bak-plan4` and `env/validator.env.bak-plan4`, `reread` and `update`; redeploy the previous SHA if needed."

On yes:

```bash
LEDGERLINE_DEPLOY_CONFIRM=ledgerline-vps bash scripts/deploy_push.sh ledgerline-vps <sha>
ssh ledgerline-vps 'cd /root/ledgerline && install -m 600 app/deploy/env/gateway.env.example env/gateway.env && set -a && . env/gateway.env && set +a && HOME=/root/ledgerline/home .venv/bin/python -c "import os; from ledgerline.config import gateway_settings; s = gateway_settings(os.environ); print(s.wallet.hotkey, s.trusted, s.gateway_dir, s.public_url, s.daily_calls)"'
ssh ledgerline-vps 'cd /root/ledgerline && cp -p env/validator.env env/validator.env.bak-plan4 && grep -c "^LEDGERLINE_PUBLIC_URL=" env/validator.env || cat >> env/validator.env' <<'EOF'
LEDGERLINE_PUBLIC_URL='http://77.216.230.5:8100'
EOF
ssh ledgerline-vps 'cd /root/ledgerline && cp -p supervisord.conf supervisord.conf.bak-plan4 && .venv/bin/python - app/deploy/supervisord.conf.template supervisord.conf' <<'EOF'
import sys
template, conf = (open(p).read() for p in sys.argv[1:3])
for name in ("selfcheck", "gateway"):
    if f"[program:{name}]" in conf:
        print(name, "already present")
        continue
    start = template.index(f"[program:{name}]")
    end = template.find("\n[", start)
    block = template[start:] if end < 0 else template[start:end + 1]
    with open(sys.argv[2], "a") as f:
        f.write("\n" + block.rstrip("\n") + "\n")
    print("appended", name)
EOF
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf reread && HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf update selfcheck gateway && sleep 5 && HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf status'
```

Expected: `deployed <sha>`; the settings line shows `gateway`, the two trusted `(ss58, 'http://127.0.0.1:809x')` pairs, `/root/ledgerline/gateway`, `http://77.216.230.5:8100`, `200`; `0` from the `grep -c` (then the line is appended); `appended selfcheck`, `appended gateway`; `selfcheck: available`, `gateway: available`, `added process group` twice; 13 programs `RUNNING`. Then (read-only):

```bash
ssh ledgerline-vps 'cd /root/ledgerline && .venv/bin/python -c "import httpx; r = httpx.get(\"http://127.0.0.1:8101/health\"); print(r.status_code, r.text); print(httpx.get(\"http://127.0.0.1:8101/\").status_code)"; .venv/bin/python -c "import pypdfium2 as p; print(p.V_PYPDFIUM2)"'
ssh ledgerline-vps 'HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf tail -3000 gateway | grep -E "trusted miners|config error|Traceback" | tail -3'
```

Expected: `200 {"ok":true,"trusted_miners":2,"published_round":<n>,"budget_left_today":200}`, `200`, `4.30.0`; the start line `gateway <GATEWAY_SS58> on 127.0.0.1:8101: 2 trusted miners, 200 miner calls a day, 10 uploads an hour per address`. If the program is `EXITED` with `config error: the gateway hotkey is ...`, the identity guard did its job: fix `env/gateway.env`, never weaken the guard.

Self-check, read-only, 10 minutes later (it works newest first through up to 48 rounds):

```bash
ssh ledgerline-vps 'cd /root/ledgerline/public/rounds && ls *.check.json | wc -l && /root/ledgerline/.venv/bin/python -c "import json, glob; c = json.load(open(sorted(glob.glob(\"*.check.json\"))[-1])); print(c[\"round\"], c[\"verdict\"], c[\"exit_code\"], c[\"duration_s\"], c[\"counts\"], c[\"skipped\"], c[\"error\"])"'
```

Expected: at least one result; the newest round `MATCH`, exit 0, `fail` 0, the skipped names listed (record them all, for example `chain_log_hash` and `images`). Any `MISMATCH` is a stop: debug with superpowers:systematic-debugging before Gate 4. Copy the output to `docs/evidence/plan4/gate3-selfcheck.txt`.

- [ ] **Step 6: GATE 4: open port 8101 to the internet**

Ask: "In /root/ledgerline/supervisord.conf change the gateway command's `--host 127.0.0.1` to `--host 0.0.0.0`, `reread` and `update gateway` (restarts only the gateway). Port 8101 becomes public; the firewall is not changed. Roll back: change it back to 127.0.0.1, `reread`, `update gateway`."

On yes:

```bash
ssh ledgerline-vps 'cd /root/ledgerline && sed -i "/ledgerline gateway --host 127.0.0.1 --port 8101/s/--host 127.0.0.1/--host 0.0.0.0/" supervisord.conf && grep -c "ledgerline gateway --host 0.0.0.0 --port 8101" supervisord.conf && HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf reread && HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf update gateway'
curl -s -m 10 http://77.216.230.5:8101/health
```

Expected: `1`, `gateway: changed`, `gateway: stopped`, `gateway: updated process group`; from this machine `{"ok":true,...}`. If the outside `curl` times out while the VPS-local check works, a provider firewall is in the way: stop and ask (opening it is a separate gate, as for 8100 under D4).

---

### Task 10: Outside checks, `docs/gateway.md` and the README

Measured from a machine outside the VPS. Every number in `docs/gateway.md` is copied from these outputs; raw outputs go to `docs/evidence/plan4/` (excluded from ruff). The API key never appears in a file in the repo, in a command line or in output: it lives in `ops/plan4-key.txt` (`ops/` is gitignored) and in `$KEY`.

- [ ] **Step 1: Test documents (local)**

```bash
uv run python scripts/demo_round.py --seed 4c4c34000000000000000000000000000000000000000000000000000000beef --out out/plan4
ls out/plan4
uv run python - <<'EOF'
import glob, secrets
from PIL import Image, PngImagePlugin
src = sorted(glob.glob("out/plan4/*_receipt_*.png"))[0]
marker = "LL-PRIVACY-" + secrets.token_hex(8)
info = PngImagePlugin.PngInfo()
info.add_text("Comment", marker)
Image.open(src).save("out/plan4/marked-receipt.png", pnginfo=info)
print(src, marker)
EOF
```

Expected: 8 documents with their `.json` ground truth; one receipt copied with a private marker (record the marker; it is not secret). If the round has no clean PNG receipt, use any `*_receipt_*` file and keep its type in the `Content-Type` below.

- [ ] **Step 2: GATE: an API key and about 15 paid test extractions**

Ask: "Create one API key labelled `plan4-check` (20 a day) in /root/ledgerline/gateway/keys.json, and run about 15 extractions from this machine against the live gateway: at most ~30 miner calls, about $0.03 at the measured $0.00093–$0.00104 per call, all within the 200-call daily cap. If you have a phone photo of a printed receipt or invoice that you are happy to send to the miners' model providers, put it at `out/plan4/photo.jpg`; without it, the real-photo row stays 'not recorded'. Roll back: `ledgerline gateway-key revoke <id>`."

On yes:

```bash
mkdir -p ops && ssh ledgerline-vps 'cd /root/ledgerline && set -a && . env/gateway.env && set +a && HOME=/root/ledgerline/home .venv/bin/ledgerline gateway-key new --label plan4-check --daily 20' > ops/plan4-key.txt && chmod 600 ops/plan4-key.txt
KEY=$(cat ops/plan4-key.txt)
```

Expected: stderr `created key <id> ('plan4-check', 20 extractions a day); it is shown only now:`; `ops/plan4-key.txt` holds one line. Record the key id only.

- [ ] **Step 3: Measure (paid calls approved in Step 2)**

```bash
G=http://77.216.230.5:8101
mkdir -p docs/evidence/plan4
{
curl -s -o out/plan4/page.html -w "page receipt %{http_code} %{time_total}s\n" -F schema_id=receipt.v1 -F "file=@out/plan4/marked-receipt.png" $G/extract
for s in receipt commercial_invoice vn_einvoice; do
  f=$(ls out/plan4/*_${s}_*.png out/plan4/*_${s}_*.jpg 2>/dev/null | head -1); [ -n "$f" ] || continue
  echo "$f" > "out/plan4/picked-$s.txt"
  t=$([ "${f##*.}" = jpg ] && echo image/jpeg || echo image/png)
  curl -s -o "out/plan4/api-$s.json" -w "api $s $(basename $f) %{http_code} %{time_total}s\n" -H "Authorization: Bearer $KEY" -H "Content-Type: $t" --data-binary "@$f" "$G/v1/extract?schema_id=$s.v1"
done
[ -f out/plan4/photo.jpg ] && curl -s -o out/plan4/api-photo.json -w "api photo %{http_code} %{time_total}s\n" -H "Authorization: Bearer $KEY" -H "Content-Type: image/jpeg" --data-binary @out/plan4/photo.jpg "$G/v1/extract?schema_id=receipt.v1"
curl -s -o /dev/null -w "no key %{http_code}\n" --data-binary @out/plan4/marked-receipt.png "$G/v1/extract?schema_id=receipt.v1"
curl -s -o /dev/null -w "bad schema %{http_code}\n" -H "Authorization: Bearer $KEY" --data-binary @out/plan4/marked-receipt.png "$G/v1/extract?schema_id=nope.v1"
head -c 11000000 /dev/zero > out/plan4/big.bin
curl -s -o /dev/null -w "11 MB %{http_code}\n" -H "Authorization: Bearer $KEY" --data-binary @out/plan4/big.bin "$G/v1/extract?schema_id=receipt.v1"
printf '\000\000\000\030ftypheic\000\000\000\000' > out/plan4/fake.heic
for n in $(seq 1 11); do curl -s -o /dev/null -w "heic page $n %{http_code}\n" -F schema_id=receipt.v1 -F "file=@out/plan4/fake.heic" $G/extract; done
} | tee docs/evidence/plan4/task10-outside.txt
grep -c "There is no ground truth" out/plan4/page.html
```

Expected (record what is observed, not this list): `page receipt 200`; `api ... 200` per schema; `no key 401`; `bad schema 422`; `11 MB 413`; with this address's earlier requests counted, the HEIC page uploads give `415` until the 10-per-hour limit and `429` after it (which request turns 429 depends on how many extractions this address already made this hour: record it). `1` from the grep. The `11 MB`, HEIC and 429 lines make no miner call.

Score each API answer against its generated ground truth (a real accuracy figure for these documents, not a claim about uploads in general):

```bash
for s in receipt commercial_invoice vn_einvoice; do
  [ -f "out/plan4/api-$s.json" ] || continue
  f=$(cat "out/plan4/picked-$s.txt"); t="${f%.*}.json"   # the ground truth of the uploaded file
  uv run python -c "import json, sys; from ledgerline.score.document import score_document; a = json.load(open(sys.argv[1])); t = json.load(open(sys.argv[2])); sb = a['served_by']; print(sys.argv[3], sb['hotkey'], sb['uid'], sb['latency_s'], [x['outcome'] for x in sb['attempts']], 'doc_acc', round(score_document(a['schema_id'], t, a['result']).doc_acc, 4), 'skill', a['accuracy']['miner'] and a['accuracy']['miner']['skill'])" "out/plan4/api-$s.json" "$t" "$s"
done | tee -a docs/evidence/plan4/task10-outside.txt
```

Privacy and cost on the VPS (read-only):

```bash
ssh ledgerline-vps 'grep -rIl --binary-files=text <MARKER> /root/ledgerline/gateway /root/ledgerline/logs | wc -l; cat /root/ledgerline/gateway/usage.json; echo; HOME=/root/ledgerline/home /root/ledgerline/.venv/bin/supervisorctl -c /root/ledgerline/supervisord.conf tail -20000 gateway | grep -c "\"route\": \"api\""' | tee -a docs/evidence/plan4/task10-outside.txt
```

Expected: `0` files hold the marker; `usage.json` shows today's `calls` and the key id's count; the log has one line per API request (the positive control: the sha256 of `marked-receipt.png`, `sha256sum out/plan4/marked-receipt.png`, appears in the page request's line).

Round pages and a judge-style recompute (read-only; on the VPS, in a fresh directory under our home, with the round page's own commands):

```bash
curl -s http://77.216.230.5:8100/rounds/index.html | grep -o 'class="[A-Z]*">[A-Z]*' | sort | uniq -c | tee -a docs/evidence/plan4/task10-outside.txt
```

Open the newest round page, copy its "Check it yourself" block, and run it on the VPS in `/root/ledgerline/home/judge-plan4` with `/root/ledgerline/.venv/bin/ledgerline` in place of `ledgerline`. Expected: the same verdict as the badge; copy the output to `docs/evidence/plan4/task10-judge.txt`.

- [ ] **Step 4: `docs/gateway.md`**

Write it from the outputs above, in the style of `docs/mechanism-deploy.md`: "Observed on <date>, <first> to <last> UTC", tables, verbatim outputs, links to `docs/evidence/plan4/`. Anything not observed is "not recorded". Skeleton:

````markdown
# Ledgerline: public gateway evidence (Plan 4)

Observed on <date>, from <time> to <time> UTC. Every value below was copied from command output (raw outputs in [evidence/plan4/](evidence/plan4/)). Anything not observed is marked "not recorded".

## What is live

| Item | Value |
|---|---|
| Upload page | http://77.216.230.5:8101/ |
| API | `POST http://77.216.230.5:8101/v1/extract?schema_id=<id>` (Bearer key) |
| Round pages | http://77.216.230.5:8100/rounds/index.html |
| Code | `<sha>` (`DEPLOYED_SHA`), tests at that commit: <counts> |
| Gateway hotkey (unregistered) | `<GATEWAY_SS58>` |
| Trusted lane | `ll-vlm` uid 11 (8091), `ll-vlmb` uid 12 (8092) |
| Limits | 10 per address per hour, 200 miner calls per UTC day, 20 per key per day, 2 in flight, 10 MiB, 50 MP, one PDF page |

## Deploy (four gates)

| Gate | What changed | When (UTC) | Output |
|---|---|---|---|
| 1 | hotkey `gateway` created | | |
| 2 | gateway allowlisted on `miner-vlm`, `miner-vlm-b`; `miner-vlm` concurrency 10 | | allowlist entries <n>, <n>; check_ordering E1-E5 |
| 3 | deploy `<sha>`, `gateway` (loopback) and `selfcheck` started | | health line |
| 4 | gateway bound to 0.0.0.0:8101 | | outside health line |

## Outside checks

| Check | Request | Status | Time |
|---|---|---|---|
| page upload, generated receipt | | | |
| API, receipt.v1 | | | |
| API, commercial_invoice.v1 | | | |
| API, vn_einvoice.v1 | | | |
| API, real phone photo | | not recorded | |
| no key | | | |
| unknown schema | | | |
| 11 MB upload | | | |
| HEIC upload | | | |
| per-address limit | | | |

## Answers against ground truth

| Document | Served by | Attempts | Latency (s) | doc_acc vs truth | Published skill shown |
|---|---|---|---|---|---|

## Privacy

Marker `<MARKER>` uploaded once; files under `/root/ledgerline/gateway` and `/root/ledgerline/logs` holding it: <n>. Log lines per request: <n>. Usage file: <usage.json>.

## Cost

Miner calls today per `usage.json`: <n>, at $0.00093 (`ll-vlm`) to $0.00104 (`ll-vlmb`) per call: $<low>–$<high>.

## Self-check

| Round | Badge | Skipped checks | Duration (s) |
|---|---|---|---|

Judge-style run of round <i> from its page: <verdict>, exit <code> ([evidence/plan4/task10-judge.txt](evidence/plan4/task10-judge.txt)).

## Not recorded

- <every planned measurement that did not happen, and why>
````

- [ ] **Step 5: README**

````diff
--- a/README.md
+++ b/README.md
@@ -43,3 +43,45 @@ uv run ledgerline recompute --public <dir> --chain --netuid 697     # and agains
   the checks it prints are checks of the log itself (hash chain, drand, rescore, ...) and a
   `FAIL` among them is exit 1. With `--chain` it needs `--round`.
 - `--skip-signatures` takes the signature outcomes from the log (no bittensor; Windows).
+
+## Public gateway (Plan 4)
+
+The product surface (spec §10): upload a photo (PNG or JPEG) or a one-page PDF of a receipt or
+invoice and get the fields back as JSON from a miner, together with that miner's measured
+accuracy. Live address, latency and sample answers: [docs/gateway.md](docs/gateway.md).
+
+- Page: `http://77.216.230.5:8101/`. It says: demo, do not upload sensitive documents.
+- API (an API key from the operator, `ledgerline gateway-key new`; 20 extractions a day each):
+
+```bash
+curl -H "Authorization: Bearer $KEY" -H "Content-Type: image/jpeg" \
+  --data-binary @photo.jpg "http://77.216.230.5:8101/v1/extract?schema_id=receipt.v1"
+```
+
+- The answer: `result` (the schema's JSON), `confidence` (only if the miner gives one; ours do
+  not), `served_by` (hotkey, uid, latency and every miner tried), `accuracy` and `upload` (size
+  and sha256). `accuracy` is measured, not promised: there is no ground truth for an upload, so
+  it is the serving miner's record on generated documents of the same schema from the published
+  round logs (skill, EMA, rounds scored, median latency; per schema the mean document accuracy,
+  line-item F1 and, per field, how often it was exact).
+- Round pages with the validator's own recompute badge and the commands to check it yourself:
+  `http://77.216.230.5:8100/rounds/index.html`.
+
+### Gateway threat model
+
+- **Cost abuse.** Every extraction is a paid model call. Before any miner call the gateway
+  checks size (10 MiB, 50 megapixels, one PDF page), the per-address limit (10 an hour) and the
+  key's quota; a global cap of 200 miner calls a UTC day bounds the spend at about $0.21 a day
+  at the measured per-call cost, and at most 2 run at once. A flood from many addresses can use
+  up the day's budget (the page then says so until 00:00 UTC); it cannot raise the spend.
+- **Privacy.** Uploads stay in memory and are never written to disk or logs; the gateway keeps
+  the time, schema, size, sha256, serving miner and latency. Client addresses live in memory
+  for the hourly limit only. EXIF (GPS) is removed and the image is scaled to 2048 px before it
+  leaves. The miner sends the image to its vision-model provider's API (a third party) and
+  keeps the extracted JSON, not the image, in memory for up to 30 minutes. The port is plain
+  HTTP, so an upload crosses the network unencrypted.
+- **Trusted lane.** Uploads reach only the listed hotkeys at the listed loopback URLs (our two
+  honest miners); a miner off the list is never contacted, however well it scores. The gateway
+  signs with its own unregistered hotkey and refuses to start with the validator's or any
+  registered hotkey, so a compromise of the internet-facing process exposes uploads and the
+  daily budget, not a stake or validator key.
````

- [ ] **Step 6: Suite, lint, commit**

Run: `uv run pytest -q && uv run ruff check .`
Expected: no failures; `All checks passed!`. Then check that no key reached the repo: `git grep -n "llk_" -- docs README.md` must print only the documentation's `llk_` prefix mentions, never a 36-character key.

```bash
git add docs/gateway.md docs/evidence/plan4 README.md
git commit -m "$(cat <<'EOF'
docs: gateway evidence and README gateway section with threat model

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
```

---

## Merging with Plan 5

Plan 5 (photo anchors) is being written in parallel and edits some of the same files. Every Plan 4 change to them is an addition, so a conflict resolves by keeping both sides:
- `ledgerline/cli.py`: three imports (`gateway_dir`, `gateway_key_daily`, `gateway_settings`, plus `selfcheck_settings`), three functions (`cmd_gateway`, `cmd_gateway_key`, `cmd_selfcheck`) before `cmd_chain_info`, and three subparsers before `chain-info`.
- `ledgerline/config.py`: one appended section (`GatewaySettings` ... `selfcheck_settings`) at the end.
- `pyproject.toml`: one extra (`pdf`) after `claude`; `uv.lock` and `deploy/requirements.lock.txt` must be regenerated after the merge, never hand-merged.
- `deploy/supervisord.conf.template`: two blocks after `[program:public]`.
- `tests/test_deploy_kit.py`: the program-name set, `len(ports)`, the env-example set and `checked` are counts over the union of both plans' programs; recompute them after the merge rather than taking either side's number.
- If Plan 5 adds HEIC decoding, `gateway/inputs.py` refuses HEIC in one place (`sniff` → `"heif"` → 415); switching it on is a one-branch change with its own test.

---

## Self-Review

**Spec coverage (§10 and the brief):**

| Requirement | Where |
|---|---|
| §10 `/`: upload a photo or PDF page, pick `schema_id`, JSON, confidence if provided, serving miner's current accuracy | Tasks 1, 2, 5 |
| §10 `/v1/extract`: API key, free quota | Tasks 3, 5, 6 |
| §10 `/leaderboard` | Task 5 (redirect to the validator's leaderboard on 8100; D14, D17). ANLS\*, field-F1 and strata columns do not exist in the code base (report: spec gaps) |
| §10 `/rounds/<i>`: logs, recompute instructions, badge from the validator's own self-check | Tasks 5, 8 |
| §10 trusted lane only; banner | Tasks 2, 4, 5, 7; `pages.BANNER` |
| §7 HTML escaping on every page | Tasks 5, 8 (tests) |
| §3.4 caps on replies; no redirects; ≤ 2 in flight | Task 4 (`check_response`, `follow_redirects=False`), Task 5 (`max_inflight=2`) |
| G1 program, port, bounds | Tasks 5, 6, 9 |
| G2 allowlist env, config not chain, best skill, fallback, never off-list | Tasks 2, 4, 6, 7 |
| G3 dedicated unregistered hotkey, miners accept it | Tasks 6, 9 (Gates 1, 2) |
| G4 JSON, confidence, measured accuracy, no ground truth, banner | Tasks 2, 5 |
| G5 PNG/JPEG/1-page PDF, caps before any miner call, schema from the registry | Tasks 1, 5 |
| G6 per-IP, daily cap with $ at measured cost, max size, keys hashed, printed once, never logged | Tasks 3, 5, 6; D11 |
| G7 no disk, no logs, only counts/sizes/latency/miner/sha256; said on the page | Task 5; `pages.PRIVACY` |
| G8 round pages, badge only from a real run, skip never a pass, where the job lives | Task 8; D15, D16 |
| G9 tests: caps, limits, quota, allowlist, fallback, no-disk, escaping | Tasks 1–8 |
| G10 gates 1–7 | Task 9 (Gates 1–4), Task 10 (outside checks, `docs/gateway.md`, README) |

**Placeholder scan:** every code step shows a full file or an exact diff against `46bd748`. The only `<...>` values are live outputs a step produces (`<sha>`, `<GATEWAY_SS58>`, `<MARKER>`, round numbers) and the `docs/gateway.md` skeleton, which Task 10 fills from real output.

**Type consistency:** `Gateway`, `TrustedMiner`, `Book`, `BookCache`, `KeyEntry`, `UsageLedger.try_call` and `extract_trusted(..., try_call=...)` keep one signature across Tasks 2–8; `identity_problem` is defined in Task 5 and used in Tasks 6 and 7; `selfcheck.recompute_argv` is overridden by the same four-argument signature in Task 8's test.

**Every VPS write is a GATE:** Task 9 Gates 1–4 and Task 10 Step 2. All other VPS commands are reads.

**Verification at plan time** (scratch worktree of `46bd748`, Windows, Python 3.12, `uv sync --offline --locked --all-extras` plus the cached `pypdfium2-4.30.0` wheel; full suite with `--import-mode=importlib`):

| State | Files in the worktree | `ruff check .` | Full suite |
|---|---|---|---|
| After Task 1 | inputs, `pdf` extra in `pyproject.toml`, boundaries | All checks passed! | 923 passed, 11 skipped |
| After Task 2 | + accuracy | All checks passed! | 929 passed, 11 skipped |
| After Task 3 | + limits | All checks passed! | 939 passed, 11 skipped |
| After Task 4 | + route, conftest | All checks passed! | 946 passed, 11 skipped |
| After Task 5 | + form, pages, app | All checks passed! | 971 passed, 11 skipped |
| After Task 6 | + config, CLI, deploy kit (gateway) | All checks passed! | 986 passed, 11 skipped |
| After Task 7 | + e2e | All checks passed! | 987 passed, 11 skipped |
| After Task 8, with the Task 9 Step 1 and Task 10 Step 5 doc diffs | + selfcheck, config, CLI, deploy kit (selfcheck), deploy/README.md, README.md | All checks passed! | 997 passed, 11 skipped |

The base `46bd748` itself: 905 passed, 11 skipped (the Task 1 state minus its 18 new tests; ruff clean). Each state ran in 6–7 minutes. Not covered by any run: `uv lock`, the deploy-lock export and the one `pypdfium2==4.30.0` lock assertion of Task 1 Step 7 (need PyPI), and every VPS command (Tasks 9–10; the Gate 2 env edit, the Gate 3 supervisord block append, the Gate 4 `sed` and the HEIC probe bytes were dry-run on local copies).

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-12-11-ledgerline-plan4-gateway.md`. Two execution options:

1. **Subagent-Driven (recommended)**: a fresh subagent per task, review between tasks, fast iteration (superpowers:subagent-driven-development).
2. **Inline Execution**: tasks in this session with checkpoints (superpowers:executing-plans).

Tasks 1–8 need no VPS. Task 9 and Task 10 Step 2 stop at every GATE for the user's yes.
