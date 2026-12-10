import math

import pytest

from ledgerline.score.clusters import Clustering
from ledgerline.score.mechanism import mechanism
from ledgerline.score.payout import (
    choose_top,
    paired_stats,
    representative,
    run_mechanism,
)
from ledgerline.score.weights import pool_weights
from ledgerline.score.window import DocObs

V3 = mechanism("v3-syn-hard")


def doc(i, scores, fps=None):
    fps = fps if fps is not None else {h: f"{h}{i}" for h in scores}
    return DocObs(i, f"d{i}", ("total",), dict(scores), fps, {h: (f,) for h, f in fps.items()},
                  {h: (False,) for h in fps})


def test_paired_stats():
    w = [doc(0, {"a": 0.5, "b": 0.7}), doc(1, {"a": 0.5, "b": 0.9}), doc(2, {"a": 0.4})]
    n, mean, se = paired_stats(w, "a", "b")
    assert n == 2 and mean == pytest.approx(0.3)
    assert se == pytest.approx(math.sqrt(0.02) / math.sqrt(2))
    assert paired_stats(w[:1], "a", "b")[2] is None
    assert paired_stats([], "a", "b") == (0, 0.0, None)


def test_representative_is_max_skill_then_smallest_hotkey():
    assert representative(("b", "a", "c"), {"a": 0.5, "b": 0.7, "c": 0.7}) == "b"


def clustering(*groups):
    return Clustering(tuple(tuple(sorted(g)) for g in sorted(groups)), ())


def test_no_incumbent_takes_the_best_cluster():
    top, inc, ch = choose_top(clustering(["a"], ["b"]), {"a": 0.5, "b": 0.6}, [], None, V3)
    assert top == ("b",) and inc == "b" and ch is None


def test_near_tie_does_not_flip_incumbent():
    """Review Focus 5: a challenger that is better by noise keeps losing the paired test."""
    sk = {"a": 0.80, "b": 0.81}
    w = [doc(i, {"a": 0.8 + (0.05 if i % 2 else -0.05), "b": 0.805}) for i in range(40)]
    top, inc, ch = choose_top(clustering(["a"], ["b"]), sk, w, "a", V3)
    assert top == ("a",) and inc == "a"
    assert ch.challenger == "b" and not ch.replaced and ch.mean <= ch.delta
    assert ch.delta == max(0.01, 2 * ch.se)


def test_clearly_better_challenger_replaces_incumbent():
    sk = {"a": 0.70, "b": 0.90}
    w = [doc(i, {"a": 0.7, "b": 0.9 + (0.001 if i % 2 else 0.0)}) for i in range(40)]
    top, inc, ch = choose_top(clustering(["a"], ["b"]), sk, w, "a", V3)
    assert top == ("b",) and inc == "b" and ch.replaced and ch.n == 40


def test_vanished_or_zero_incumbent_is_replaced_without_a_test():
    """Review Focus 5: a deregistered/excluded or zero-skill incumbent loses the pool at once."""
    for inc, sk in (("gone", {"a": 0.5, "b": 0.6}), ("a", {"a": 0.0, "b": 0.6})):
        top, new, ch = choose_top(clustering(["a"], ["b"]), sk, [], inc, V3)
        assert top == ("b",) and new == "b" and ch is None


def test_lower_skill_challenger_never_challenges():
    top, inc, ch = choose_top(clustering(["a"], ["b"]), {"a": 0.6, "b": 0.5}, [], "a", V3)
    assert top == ("a",) and inc == "a" and ch is None


def test_single_paired_doc_never_replaces():
    w = [doc(0, {"a": 0.0, "b": 1.0})]
    _top, inc, ch = choose_top(clustering(["a"], ["b"]), {"a": 0.5, "b": 0.6}, w, "a", V3)
    assert inc == "a" and ch.n == 1 and ch.se is None and ch.delta is None and not ch.replaced


def copies_window(n=24):
    return [doc(i, {"vlm": 0.99, "copy": 0.99, "perturb": 0.99, "vlmb": 0.9},
                fps={"vlm": f"v{i}", "copy": f"v{i}", "perturb": f"v{i}", "vlmb": f"b{i}"})
            for i in range(n)]


def test_run_mechanism_v3_clusters_copies_and_splits():
    sk = {"vlm": 0.99, "copy": 0.99, "perturb": 0.99, "vlmb": 0.9}
    cks = {"vlm": "c1", "copy": "c2", "perturb": "c3", "vlmb": "c4"}
    r = run_mechanism("v3-syn-hard", sk, cks, copies_window(), None)
    assert r.clustering.clusters == (("copy", "perturb", "vlm"), ("vlmb",))
    assert r.top == ("copy", "perturb", "vlm") and r.incumbent == "copy"
    s_top, s_b = 0.99 ** 3, 0.9 ** 3
    cluster_w = 0.4 + 0.6 * s_top / (s_top + s_b)
    for hk in ("vlm", "copy", "perturb"):
        assert r.weights[hk] == pytest.approx(cluster_w / 3)
    assert r.weights["vlmb"] == pytest.approx(0.6 * s_b / (s_top + s_b))
    assert math.fsum(r.weights.values()) == pytest.approx(1.0)
    log = r.log_fields()
    assert log["clusters"]["clusters"] == [["copy", "perturb", "vlm"], ["vlmb"]]
    assert log["payout"]["top"] == ["copy", "perturb", "vlm"]
    assert log["payout"]["incumbent"] == "copy" and log["payout"]["challenge"] is None


def test_run_mechanism_v1_is_the_plan2_pool():
    sk = {"a": 0.5, "b": 0.25}
    r = run_mechanism("v1-syn", sk, {"a": "c", "b": "c"}, [], None)
    assert r.weights == pool_weights(sk) and r.clustering is None and r.incumbent is None
    assert r.log_fields() == {"clusters": None, "payout": {
        "weights": pool_weights(sk), "top": [], "incumbent": None, "challenge": None}}


def test_run_mechanism_all_zero_and_unknown_formula():
    r = run_mechanism("v3-syn-hard", {"a": 0.0, "b": 0.0}, {}, [], "a")
    assert r.weights == {"a": 0.0, "b": 0.0} and r.top == () and r.incumbent is None
    with pytest.raises(ValueError, match="no weight mechanism"):
        run_mechanism("v2-syn-photo", {"a": 1.0}, {}, [], None)
