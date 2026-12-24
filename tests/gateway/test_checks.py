import pytest

from ledgerline.gateway.checks import check_result
from ledgerline.gen.round import FAMILIES_V2, build_truth, plan_round

GOOD = {"issue_date": "2026-12-24", "subtotal": 300, "service_charge": 30, "tax_total": 33,
        "total": 363, "line_items": [
            {"quantity": 2, "unit_price": 100, "amount": 200},
            {"quantity": 0.333, "unit_price": 300, "amount": 100}]}


def status(result):
    return {c["check"]: c["status"] for c in check_result(result)}


def test_a_consistent_answer_passes_every_check():
    assert status(GOOD) == {"row_amounts": "pass", "rows_to_subtotal": "pass",
                            "subtotal_to_total": "pass", "issue_date": "pass"}


@pytest.mark.parametrize("change,check,words", [
    ({"total": 333}, "subtotal_to_total", "subtotal + tax_total + service_charge is 363, but total is 333"),
    ({"subtotal": 301}, "rows_to_subtotal", "the sum of the rows is 300, but subtotal is 301"),
    ({"issue_date": "2026-02-30"}, "issue_date", "not a real calendar date"),
    ({"line_items": [{"quantity": 2, "unit_price": 100, "amount": 210}]}, "row_amounts", "row 1"),
])
def test_a_wrong_number_fails_and_says_which(change, check, words):
    row = next(c for c in check_result({**GOOD, **change}) if c["check"] == check)
    assert row["status"] == "fail" and words in row["detail"]


def test_a_failed_check_carries_what_it_compared():
    row = next(c for c in check_result({**GOOD, "total": 333}) if c["check"] == "subtotal_to_total")
    assert (row["computed"], row["printed"]) == (363, 333)
    bad = {**GOOD, "line_items": [{"quantity": 2, "unit_price": 100, "amount": 210}]}
    assert check_result(bad)[0]["rows"] == [1]


def test_missing_values_are_not_checkable_never_a_pass():
    assert set(status({}).values()) == {"not_checkable"}
    assert set(status({"line_items": None, "subtotal": 5}).values()) == {"not_checkable"}
    assert status({**GOOD, "service_charge": None, "total": 333})["subtotal_to_total"] == "pass"


def test_generated_documents_agree_with_their_own_truth():
    seen = set()
    for k in range(40):
        for p in plan_round(bytes([k]) * 32, 8, families=FAMILIES_V2):
            truth = build_truth(p).truth
            got = set(status(truth).values())
            # A document may print no tax line: its broken total then cannot be checked.
            assert "fail" not in got or p.defective, (p, check_result(truth))
            assert not p.defective or got != {"pass"}, (p, check_result(truth))
            seen.add((p.schema_id, "fail" in got))
    assert seen == {(s, f) for s in FAMILIES_V2 for f in (True, False)}
