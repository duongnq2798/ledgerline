import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "site_specimen", Path(__file__).resolve().parents[1] / "scripts" / "site_specimen.py")
sp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sp)

PORTS = {8091: "honest VLM", 8092: "honest VLM-b", 8097: "exact copy", 8102: "noisy copy"}


def _log(weights, clusters, axons):
    return {"payout": {"weights": weights}, "clusters": {"clusters": clusters},
            "miners": [{"hotkey": h, "axon": f"1.2.3.4:{p}"} for h, p in axons.items()]}


def test_roles_from_log_maps_ports_and_skips_unknown():
    log = _log({}, [], {"A": 8091, "B": 8092, "C": 8097, "Z": 9999})
    assert sp.roles_from_log(log, PORTS, host="1.2.3.4") == {
        "A": "honest VLM", "B": "honest VLM-b", "C": "exact copy"}


def test_choose_doc_prefers_mixed_right_and_wrong():
    results = [
        {"field_values": {f"f{i}": 1.0 for i in range(9)}},                    # all right
        {"field_values": {**{f"f{i}": 1.0 for i in range(6)}, "x": 0.0}},     # mixed
        {"field_values": {"a": 0.0, "b": 0.0}},
    ]
    assert sp.choose_doc(results) == 1


def test_choose_doc_falls_back_to_most_fields():
    results = [{"field_values": {"a": 1.0}}, {"field_values": {"a": 1.0, "b": 1.0, "c": 1.0}}]
    assert sp.choose_doc(results) == 1


def test_field_rows_use_logged_scores_and_display_values():
    result = {"field_values": {"invoice_number": 1.0, "seller.name": 0.0}}
    truth = {"invoice_number": "INV-1", "seller": {"name": "Harbor Ltd."}}
    answer = {"invoice_number": "INV-1", "seller": {"name": None}}
    rows = sp.field_rows(result, truth, answer)
    assert rows == [
        {"name": "invoice_number", "miner": "INV-1", "truth": "INV-1", "score": 1.0},
        {"name": "seller.name", "miner": None, "truth": "Harbor Ltd.", "score": 0.0},
    ]


def test_share_story_totals():
    roles = {"V": "honest VLM", "C": "exact copy", "N": "noisy copy", "B": "honest VLM-b"}
    before = _log({"V": 30, "C": 30, "N": 20, "B": 20}, [["V", "C"], ["N"], ["B"]],
                  {"V": 8091, "C": 8097, "N": 8102, "B": 8092})
    before["round"] = 132
    after = _log({"V": 25, "C": 25, "N": 20, "B": 30}, [["V", "C", "N"], ["B"]],
                 {"V": 8091, "C": 8097, "N": 8102, "B": 8092})
    after["round"] = 135
    s = sp.share_story(before, after, roles)
    assert s["before"]["round"] == 132 and s["before"]["operator_share"] == 0.8
    assert s["before"]["vlm_b_share"] == 0.2 and s["before"]["noisy_linked"] is False
    assert s["after"]["operator_share"] == 0.7 and s["after"]["noisy_linked"] is True
    assert abs(sum(r["share"] for r in s["after"]["rows"]) - 1.0) < 1e-9


def test_display_writes_booleans_json_style():
    assert sp._display(True) == "true" and sp._display(False) == "false"
    assert sp._display(None) is None and sp._display(0) == "0" and sp._display("True") == "True"
    rows = sp.field_rows({"field_values": {"arithmetic_consistent": 1.0}},
                         {"arithmetic_consistent": True}, {"arithmetic_consistent": False})
    assert rows == [{"name": "arithmetic_consistent", "miner": "false", "truth": "true",
                     "score": 1.0}]


class _Rendered:
    def __init__(self, sha):
        self.truth_sha256 = sha


def test_check_truth_passes_when_every_document_matches_the_log():
    docs = [{"truth_sha256": "a" * 64}, {"truth_sha256": "b" * 64}]
    sp.check_truth([_Rendered("a" * 64), _Rendered("b" * 64)], docs)


def test_check_truth_raises_on_the_first_mismatch_naming_the_document():
    import pytest

    docs = [{"truth_sha256": "a" * 64}, {"truth_sha256": "b" * 64}]
    with pytest.raises(sp.TruthMismatch, match="document 1"):
        sp.check_truth([_Rendered("a" * 64), _Rendered("c" * 64)], docs)


def test_check_truth_raises_when_the_counts_differ():
    import pytest

    with pytest.raises(sp.TruthMismatch, match="2 documents"):
        sp.check_truth([_Rendered("a" * 64)], [{"truth_sha256": "a" * 64}] * 2)


def test_roles_from_log_gives_no_role_to_an_outside_miner_on_a_fleet_port():
    log = _log({}, [], {"A": 8091})
    log["miners"].append({"hotkey": "OUT", "axon": "5.6.7.8:8091"})
    assert sp.roles_from_log(log, PORTS, host="1.2.3.4") == {"A": "honest VLM"}


def test_the_specimen_draws_the_tiers_and_schemas_of_the_rounds_own_formula(monkeypatch):
    from ledgerline.gen.round import families_for, tiers_for

    calls = []
    monkeypatch.setattr(sp, "render_round", lambda *a: calls.append(a) or [])
    for formula in ("v4-syn-llr", "v5-hard-docs", "v6-service-charge"):
        sp.render_logged({"seed": "05" * 32, "formula": formula, "docs": [{}] * 8}, "renderer")
        assert calls[-1] == (b"\x05" * 32, "renderer", 8, tiers_for(formula),
                             families_for(formula))
