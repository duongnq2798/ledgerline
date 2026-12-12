import copy
import json
import math
import time

import pytest

from ledgerline.gen.round import RenderedDoc, build_truth, doc_id, plan_round
from ledgerline.protocol.caps import MAX_BODY, max_rows
from ledgerline.protocol.signing import sign_response, verify_response
from ledgerline.schemas.registry import MAX_STR, get_schema
from ledgerline.validator.judge import CPU_BUDGET_S, judge, judge_result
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


def test_verify_receives_raw_body_and_sig():
    d = doc()
    b = body(d, copy.deepcopy(d.truth))
    seen = []

    def rec(hk, rid, raw, sig):
        seen.append((hk, rid, raw, sig))
        return True

    judge(d, "m1", RID, reply(b, sig="sig-xyz"), verify=rec)
    assert seen == [("m1", RID, b, "sig-xyz")]


@pytest.mark.chain
def test_real_verify_response_wiring():
    bt = pytest.importorskip("bittensor")
    kp = bt.sp_core.Keypair.create_from_uri("//Alice")
    d = doc()
    b = body(d, copy.deepcopy(d.truth))
    good = sign_response(kp, RID, b)
    assert judge(d, kp.ss58_address, RID, reply(b, sig=good), verify=verify_response).valid
    other = sign_response(kp, "cd" * 16, b)
    j = judge(d, kp.ss58_address, RID, reply(b, sig=other), verify=verify_response)
    assert j.reason == "bad_signature" and j.score == 0.0


@pytest.mark.parametrize("lat", [float("nan"), -1.0, float("inf"), 99.0])
def test_latency_is_clamped_finite(lat):
    d = doc()
    j = judge(d, "m1", RID, reply(body(d, copy.deepcopy(d.truth)), latency=lat), verify=ok_verify)
    assert math.isfinite(j.latency_s) and 0.0 <= j.latency_s <= 20.0
    json.dumps(j.to_dict(), allow_nan=False)


def _text_paths(fields):
    return [f.path for f in fields if f.type in ("text", "id")]


def _fill(target, paths):
    for path in paths:
        *parents, leaf = path.split(".")
        node = target
        for p in parents:
            node = node.get(p)
            if not isinstance(node, dict):
                break
        else:
            node[leaf] = "Đ" * MAX_STR


def test_worst_case_within_caps_scores_under_budget():
    """Spec 3.4 budget: the caps bound the work. A schema-VALID result with max rows and
    max-length free-text strings must score fully (not exit early) in under 2 s of CPU."""
    d = doc()
    spec = get_schema(d.plan.schema_id)
    n_gt = len(d.truth.get("line_items") or [])
    result = copy.deepcopy(d.truth)
    _fill(result, _text_paths(spec.header))
    template = (d.truth.get("line_items") or [{}])[0]
    rows = []
    for _ in range(max_rows(n_gt)):
        r = copy.deepcopy(template)
        _fill(r, _text_paths(spec.line))
        rows.append(r)
    result["line_items"] = rows
    b = json.dumps({"request_id": RID, "schema_id": d.plan.schema_id, "result": result,
                    "confidence": {}}, ensure_ascii=False).encode()
    assert len(b) <= MAX_BODY, len(b)
    t0 = time.perf_counter()
    j = judge(d, "m1", RID, reply(b), verify=ok_verify)
    wall = time.perf_counter() - t0
    print(f"worst-case cpu_s={j.cpu_s:.4f} wall={wall:.4f} bytes={len(b)} rows={len(rows)}")
    assert j.valid and j.reason == "" and j.flags == ()
    assert 0.0 < j.cpu_s < CPU_BUDGET_S
    assert wall < 2.0


# -- Minor 3: one malformed reply never aborts the round --------------------------------------


def test_an_unexpected_error_scores_that_reply_zero(monkeypatch):
    import ledgerline.validator.judge as judge_mod

    d = doc()

    def boom(*a, **k):
        raise KeyError("line_items")

    monkeypatch.setattr(judge_mod, "score_document", boom)
    j = judge(d, "m1", RID, reply(body(d, copy.deepcopy(d.truth))), verify=ok_verify)
    assert (j.score, j.valid, j.reason) == (0.0, False, "judge_error:KeyError")
    assert j.latency_s == 1.5 and j.hotkey == "m1" and j.doc_id == d.doc_id
    json.dumps(j.to_dict(), allow_nan=False)


def test_a_verifier_that_raises_scores_that_reply_zero():
    d = doc()

    def broken(hk, rid, b, sig):
        raise RuntimeError("decoder blew up")

    j = judge(d, "m1", RID, reply(body(d, copy.deepcopy(d.truth)), latency=float("nan")),
              verify=broken)
    assert j.score == 0.0 and j.reason == "judge_error:RuntimeError" and j.latency_s == 20.0


class PanicException(BaseException):
    """Stands in for pyo3's PanicException (a BaseException) from the sr25519 binding."""


def _fake_bt(monkeypatch, exc):
    import sys
    import types

    def verify_strict(*a):
        raise exc

    bt = types.SimpleNamespace(sp_core=types.SimpleNamespace(verify_strict=verify_strict),
                               CRYPTO_SR25519=1)
    monkeypatch.setitem(sys.modules, "bittensor", bt)


@pytest.mark.parametrize("exc", [RuntimeError("bad point"), OverflowError(), KeyError("x"),
                                 PanicException("index out of bounds")])
def test_verify_response_treats_any_failure_as_unverified(monkeypatch, exc):
    _fake_bt(monkeypatch, exc)
    assert verify_response("5Grw", RID, b"{}", "0x" + "ab" * 64) is False


def test_verify_response_lets_interrupts_through(monkeypatch):
    _fake_bt(monkeypatch, KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        verify_response("5Grw", RID, b"{}", "0x" + "ab" * 64)


# -- Plan 2 residuals: review minors A and B ----------------------------------------------------


@pytest.mark.parametrize("sdk", [None, "no sp_core"])
def test_a_missing_or_changed_sdk_fails_the_round(monkeypatch, sdk):
    """Minor A: the SDK's absence is not this reply's fault. Scored as a failed signature it
    would give every miner 0 without a word, so it is raised instead."""
    import sys
    import types

    from ledgerline.protocol.signing import VerifierUnavailable

    fake = None if sdk is None else types.SimpleNamespace(CRYPTO_SR25519=1)
    monkeypatch.setitem(sys.modules, "bittensor", fake)  # None: `import bittensor` fails
    d = doc()
    r = reply(body(d, copy.deepcopy(d.truth)), sig="0x" + "ab" * 64)
    with pytest.raises(VerifierUnavailable, match="halted" if sdk is None else "sp_core"):
        verify_response("5Grw", RID, r.body, r.sig)
    with pytest.raises(VerifierUnavailable):
        judge(d, "m1", RID, r, verify=verify_response)


def test_a_judge_warning_is_one_short_printable_line(monkeypatch, caplog):
    """Minor B: the exception text can come from what a miner sent."""
    import logging

    import ledgerline.validator.judge as judge_mod

    d = doc()

    def boom(*a, **k):
        raise ValueError("line one\nline two\r\x1b[2J" + "x" * 1000)

    monkeypatch.setattr(judge_mod, "score_document", boom)
    with caplog.at_level(logging.WARNING, logger=judge_mod.log.name):
        j = judge(d, "m1", RID, reply(body(d, copy.deepcopy(d.truth))), verify=ok_verify)
    assert j.reason == "judge_error:ValueError"
    (msg,) = [r.getMessage() for r in caplog.records if r.name == judge_mod.log.name]
    head = f"judge: ValueError on {d.doc_id} from m1: "
    assert msg.startswith(head + "line one line two ?[2Jxxx") and msg.endswith("...")
    assert len(msg) == len(head) + 200 and msg.isprintable()
    assert judge_mod.brief(KeyError("k")) == "'k'"
