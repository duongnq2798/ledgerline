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
        payload = json.dumps({"request_id": "ab" * 16, "schema_id": "receipt.v1",
                              "result": {"total": 7, "seller": {"name": "Hòa"}},
                              "confidence": {}}).encode()

        async def stream():
            yield payload  # streamed: the capped fetch reads with aiter_raw

        return httpx.Response(200, content=stream())

    class S:
        hotkey = "copy1"

        def headers(self, *, path, body, receiver):
            return {"x-test-receiver": receiver}

    copy_b = ProxyBackend("copy", "http://up.test:1", "vlm-hk", S(),
                          transport=httpx.MockTransport(upstream))
    out = asyncio.run(copy_b.extract(job()))
    assert out == {"total": 7, "seller": {"name": "Hòa"}}
    assert seen["receiver"] == "vlm-hk" and seen["body"]["request_id"] == "ab" * 16
    # review I6: the upstream gets our remaining deadline minus a margin, never all of it
    assert seen["body"]["deadline_ms"] == int(job().deadline_s * 1000) - 1_500
    pert = ProxyBackend("perturb", "http://up.test:1", "vlm-hk", S(), perturb=True,
                        transport=httpx.MockTransport(upstream))
    p = asyncio.run(pert.extract(job()))
    assert p["total"] == 7 and p["seller"]["name"] != "Hòa"


def test_proxy_forward_deadline_has_a_floor():
    import dataclasses

    import pytest

    seen = {}

    async def upstream(req):
        seen["deadline_ms"] = json.loads(req.content)["deadline_ms"]
        return httpx.Response(504)

    class S:
        hotkey = "copy1"

        def headers(self, *, path, body, receiver):
            return {}

    b = ProxyBackend("copy", "http://up.test:1", "vlm-hk", S(),
                     transport=httpx.MockTransport(upstream))
    with pytest.raises(RuntimeError, match="http_504"):
        asyncio.run(b.extract(dataclasses.replace(job(), deadline_s=1.2)))
    assert seen["deadline_ms"] == 1_000  # the protocol minimum
