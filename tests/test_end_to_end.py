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
