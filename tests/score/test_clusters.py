from ledgerline.score.aggregate import FORMULAS
from ledgerline.score.clusters import (
    Link,
    coldkey_links,
    components,
    find_clusters,
    identity_links,
)
from ledgerline.score.mechanism import MECHANISMS, mechanism
from ledgerline.score.window import DocObs

V3 = mechanism("v3-syn-hard")


def obs(i, fps, scores=None):
    """One document: fps = {hotkey: fingerprint or None (failed response)}."""
    ok = {h: f for h, f in fps.items() if f is not None}
    return DocObs(i, f"d{i}", ("total",), scores or {h: 1.0 for h in fps}, ok,
                  {h: (f,) for h, f in ok.items()}, {h: (False,) for h in ok})


def window(n, **fps_by_hk):
    """n documents; fps_by_hk[h] is a function doc index -> fingerprint (or None)."""
    return [obs(i, {h: f(i) for h, f in fps_by_hk.items()}) for i in range(n)]


def test_registry_formulas_exist_in_aggregate():
    assert set(MECHANISMS) <= set(FORMULAS)
    assert V3.clusters and not mechanism("v1-syn").clusters
    assert (V3.window, V3.identity_share, V3.identity_min_docs) == (50, 0.9, 20)
    assert (V3.winner_share, V3.delta_floor, V3.se_mult, V3.power) == (0.4, 0.01, 2.0, 3)


def test_coldkey_links_and_exemption():
    cks = {"a": "ck1", "b": "ck1", "c": "ck2", "d": "ck1", "e": ""}
    got = {(lk.a, lk.b) for lk in coldkey_links(cks)}
    assert got == {("a", "b"), ("a", "d"), ("b", "d")}
    assert coldkey_links(cks, frozenset({"ck1"})) == []


def test_identity_needs_20_shared_docs_and_90_percent():
    same = window(20, a=lambda i: f"x{i}", b=lambda i: f"x{i}")
    assert [(lk.a, lk.b, lk.docs, lk.same) for lk in identity_links(same, ["a", "b"], 20, 0.9)] \
        == [("a", "b", 20, 20)]
    assert identity_links(same[:19], ["a", "b"], 20, 0.9) == []
    # exactly 90% identical links; one more difference does not
    w = window(20, a=lambda i: f"x{i}", b=lambda i: f"x{i}" if i >= 2 else "other")
    assert len(identity_links(w, ["a", "b"], 20, 0.9)) == 1
    w = window(20, a=lambda i: f"x{i}", b=lambda i: f"x{i}" if i >= 3 else "other")
    assert identity_links(w, ["a", "b"], 20, 0.9) == []


def test_failed_responses_are_not_shared_documents():
    # both time out on 30 docs (no fingerprint): never "identical"
    dead = window(30, a=lambda i: None, b=lambda i: None)
    assert identity_links(dead, ["a", "b"], 20, 0.9) == []


def test_components_are_transitive_and_sorted():
    links = [Link("c", "d", "identity"), Link("a", "c", "coldkey"), Link("x", "y", "coldkey")]
    assert components(["d", "c", "b", "a"], links) == (("a", "c", "d"), ("b",))


def test_find_clusters_on_copies():
    w = window(24, vlm=lambda i: f"v{i}", copy=lambda i: f"v{i}", honest=lambda i: f"h{i}")
    cl = find_clusters(w, ["vlm", "copy", "honest"],
                       {"vlm": "ck1", "copy": "ck2", "honest": "ck3"}, V3)
    assert cl.clusters == (("copy", "vlm"), ("honest",))
    assert cl.cluster_of("vlm") == ("copy", "vlm") and cl.cluster_of("zzz") is None
    assert cl.to_dict()["clusters"] == [["copy", "vlm"], ["honest"]]
    assert [lk["kind"] for lk in cl.to_dict()["links"]] == ["identity"]


def test_v4_tau_is_pinned_to_its_calibration():
    """A different tau is a different formula: add v5-..., never edit calibration.json."""
    import json

    from ledgerline.score.mechanism import CALIBRATION

    v4 = mechanism("v4-syn-llr")
    cal = json.loads(CALIBRATION.read_bytes())
    assert v4.llr_tau == cal["tau"] == 6.907756
    assert (cal["formula"], cal["quantile"], cal["ip_bonus_included"]) == ("v4-syn-llr", 0.999,
                                                                           True)
    assert v4.to_dict() | {"formula": "v3-syn-hard", "llr_tau": None} == V3.to_dict()


def test_bad_calibration_is_refused(tmp_path):
    import pytest

    from ledgerline.score.mechanism import calibrated_tau

    for bad in ('{"formula": "v4-syn-llr", "tau": "7"}', '{"formula": "v5", "tau": 7.0}', "[]",
                "not json", '{"formula": "v4-syn-llr"}'):
        p = tmp_path / "c.json"
        p.write_text(bad)
        with pytest.raises(ValueError, match="not a v4-syn-llr calibration"):
            calibrated_tau(p)


def test_missing_calibration_is_refused_with_the_recovery(tmp_path):
    import pytest

    from ledgerline.score.mechanism import calibrated_tau

    with pytest.raises(ValueError, match="git checkout ledgerline/score/calibration.json"):
        calibrated_tau(tmp_path / "absent.json")
