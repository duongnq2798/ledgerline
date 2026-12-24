"""The public site's /try page restates the gateway's limits, error codes and notices
(site/content/gateway.json) and shows one example result (site/content/receipt-example.json).
These tests fail when the copy drifts from the code (Plan 6 D18)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ledgerline.config import gateway_key_daily, gateway_settings
from ledgerline.gateway import app, decode, inputs, pages, pdfrender
from ledgerline.gen.round import build_truth, plan_round, truth_sha256
from ledgerline.protocol.models import MAX_IMAGE_BYTES
from ledgerline.schemas.registry import CURRENCY_EXP, SCHEMA_IDS

ROOT = Path(__file__).resolve().parents[1]
FACTS = ROOT / "site" / "content" / "gateway.json"
VLM = "5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau"


def _defaults(tmp_path):
    return gateway_settings({"LEDGERLINE_WALLET_HOTKEY": "gateway",
                             "LEDGERLINE_GATEWAY_TRUSTED": f"{VLM}@http://127.0.0.1:8091",
                             "LEDGERLINE_PUBLIC_DIR": str(tmp_path / "public"),
                             "LEDGERLINE_GATEWAY_DIR": str(tmp_path / "gateway")})


def test_gateway_facts_match_the_gateway(tmp_path):
    f = json.loads(FACTS.read_text(encoding="utf-8"))
    assert f["banner"] == pages.BANNER and f["privacy"] == pages.PRIVACY
    assert f["schemaIds"] == list(SCHEMA_IDS)
    assert f["currencyExp"] == CURRENCY_EXP
    assert (f["maxUploadBytes"], f["maxPixels"], f["maxSide"], f["maxAspect"]) == (
        inputs.MAX_UPLOAD_BYTES, inputs.MAX_PIXELS, inputs.MAX_SIDE, inputs.MAX_ASPECT)
    assert f["maxImageBytes"] == MAX_IMAGE_BYTES
    s = _defaults(tmp_path)
    assert f["defaults"] == {"ipPerHour": s.ip_per_hour, "keyDaily": gateway_key_daily({}),
                             "dailyCalls": s.daily_calls, "keyedReserve": s.keyed_reserve,
                             "maxInflight": s.max_inflight}


def test_error_codes_match_the_gateway():
    f = json.loads(FACTS.read_text(encoding="utf-8"))
    site = {(status, code) for status, code, _ in f["errors"]}
    src = "".join(p.read_text(encoding="utf-8")
                  for p in (ROOT / "ledgerline" / "gateway").glob("*.py"))
    raised = {(int(s), c) for s, c in re.findall(r"\((4\d\d|5\d\d), \"([a-z_]+)\"", src)}
    responded = {(int(s), c) for c, s in re.findall(
        r"\{\"error\": \"([a-z_]+)\", \"detail\": [^}]*\}, (\d{3})", src, flags=re.DOTALL)}
    # the decode child's refusals are a code -> status map, not (status, "code") pairs
    refused = {(status, code) for code, status in decode.REFUSALS.items()}
    # bad_form is the upload page's own form error; the site documents the JSON API
    assert site == (raised | responded | refused) - {(400, "bad_form")}
    assert len(f["errors"]) == len(site)


def test_numbers_in_the_error_prose_match_the_gateway(tmp_path):
    when = {code: text for _, code, text in json.loads(FACTS.read_text(encoding="utf-8"))["errors"]}
    words = {1: "one", 2: "two", 3: "three", 4: "four"}
    assert MAX_IMAGE_BYTES % 2**20 == 0 and pdfrender.MAX_PDF_POINTS % 72 == 0
    pinned = {
        "busy": f"{words[_defaults(tmp_path).max_inflight]} extractions are already running",
        "slow_upload": f"within {app.READ_DEADLINE_S:g} s",
        "jpeg_structure": (f"more than {inputs.MAX_JPEG_SCANS} scans or "
                           f"{inputs.MAX_JPEG_SEGMENTS} marker segments"),
        "bad_aspect": f"more than {inputs.MAX_ASPECT} times longer",
        "too_detailed": f"{MAX_IMAGE_BYTES // 2**20} MiB limit",
        "pdf_page_size": f"larger than {pdfrender.MAX_PDF_POINTS / 72:g} inches",
    }
    for code, phrase in pinned.items():
        assert phrase in when[code], (code, phrase, when[code])
    # no other row states a number ("one" is also a pronoun there), except the 00:00 UTC reset
    for code, text in when.items():
        if code not in pinned:
            assert not re.search(r"\d|\b(two|three|four|five|six|seven|eight|nine|ten)\b",
                                 text.replace("00:00 UTC", "")), (code, text)


def test_the_example_result_is_generator_truth():
    # /try labels it "the true fields of a document the generator makes from seed 00...00
    # (document 4, receipt.v1)"; its hash is pinned in tests/golden/truth_v1.json
    example = json.loads((ROOT / "site" / "content" / "receipt-example.json").read_text(
        encoding="utf-8"))
    doc = plan_round(bytes(32), 8)[4]
    assert doc.schema_id == "receipt.v1"
    assert json.loads(json.dumps(build_truth(doc).truth)) == example
    assert truth_sha256(example) == (
        "4b1ccb9b63ec4a4a4357a3643ec7213b89fac11d9ebe3eb682e51fefe06fff26")
