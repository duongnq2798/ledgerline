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
