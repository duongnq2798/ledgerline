import base64
import copy

import pytest

from ledgerline.canon import canonical_json
from ledgerline.gen.round import build_truth, doc_id, plan_round
from ledgerline.score.document import score_document
from ledgerline.score.fingerprint import LINE_FIELD, field_names, fingerprint
from ledgerline.score.window import obs_from_record

SEED = b"\x05" * 32


def result_entry(did, sid, truth, result, rid="ab" * 16):
    ds = score_document(sid, truth, result)
    body = canonical_json({"request_id": rid, "schema_id": sid, "result": result,
                           "confidence": {}})
    return {"doc_id": did, "score": ds.doc_acc, "valid": ds.valid, "reason": ds.reason,
            "field_values": dict(ds.field_values), "f1_rows": ds.f1_rows,
            "body_b64": base64.b64encode(body).decode(), "sig": "0x00", "status": 200}


def record(results_by_hotkey, k=2, i=7):
    plans = plan_round(SEED, k)
    docs = [{"doc_id": doc_id(SEED, p.doc_idx), "schema_id": p.schema_id} for p in plans]
    truths = [build_truth(p).truth for p in plans]
    miners = []
    for hk, make in results_by_hotkey.items():
        miners.append({"hotkey": hk, "results": [
            make(d["doc_id"], d["schema_id"], t) for d, t in zip(docs, truths)]})
    return {"round": i, "docs": docs, "miners": miners}, truths


def test_obs_from_a_round_record():
    def good(did, sid, t):
        return result_entry(did, sid, t, copy.deepcopy(t))

    def wrong_total(did, sid, t):
        r = copy.deepcopy(t)
        r["total"] = (t["total"] or 0) + 1
        return result_entry(did, sid, t, r)

    def timeout(did, sid, t):
        return {"doc_id": did, "score": 0.0, "valid": False, "reason": "timeout",
                "field_values": {}, "f1_rows": 0.0, "body_b64": None, "sig": None,
                "status": None}

    rec, truths = record({"a": good, "b": wrong_total, "c": timeout})
    obs = obs_from_record(rec)
    assert [o.doc_id for o in obs] == [d["doc_id"] for d in rec["docs"]]
    o, sid = obs[0], rec["docs"][0]["schema_id"]
    assert o.round == 7 and o.fields == field_names(sid)
    assert set(o.scores) == {"a", "b", "c"} and o.scores["c"] == 0.0
    assert set(o.fps) == {"a", "b"} and "c" not in o.values and "c" not in o.errors
    assert o.fps["a"] == fingerprint(sid, truths[0]) != o.fps["b"]
    assert not any(o.errors["a"])
    assert [n for n, e in zip(o.fields, o.errors["b"]) if e] == ["total"]
    assert o.fields[-1] == LINE_FIELD


@pytest.mark.parametrize("mutate", [
    lambda r: r["miners"][0]["results"][0].update(body_b64="!!notbase64!!"),
    lambda r: r["miners"][0]["results"][0].update(doc_id="nope"),
    lambda r: r.pop("docs"),
])
def test_malformed_record_is_a_value_error(mutate):
    rec, _ = record({"a": lambda did, sid, t: result_entry(did, sid, t, copy.deepcopy(t))})
    mutate(rec)
    with pytest.raises(ValueError):
        obs_from_record(rec)
