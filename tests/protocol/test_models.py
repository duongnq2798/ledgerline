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
