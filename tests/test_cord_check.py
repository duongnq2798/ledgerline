import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "cord_check", Path(__file__).parents[1] / "scripts" / "cord_check.py")
cc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cc)


@pytest.mark.parametrize("label,want", [
    ("60.000", 60000), ("45,000", 45000), ("17500", 17500), ("@11000", 11000),
    ("Rp. 111,000", 111000), ("1,234,000.00", 1234000), ("-19,400", -19400), ("0", 0),
    ("45,000.50", None), ("2 x 5000", None), ("", None), (["1", "2"], None), ("1,23,000", None)])
def test_rupiah(label, want):
    assert cc.rupiah(label) == want


@pytest.mark.parametrize("label,want", [
    ("2", 2), ("1X", 1), ("1 x", 1), ("2.00", 2), ("0.5", 0.5), ("a", None), ("1 2", None)])
def test_quantity(label, want):
    assert cc.quantity(label) == want


PARSE = {"menu": [{"nm": "EGG TART", "cnt": "1", "price": "13,000"},
                  {"nm": "BUN", "cnt": "2", "price": "24,000", "unitprice": "12,000"}],
         "sub_total": {"tax_price": "3,700"}, "total": {"total_price": "40,700", "cashprice": "50,000"}}


def test_truth_keeps_only_labelled_fields():
    truth, fields = cc.truth_from_cord(PARSE)
    assert fields == ("description", "amount", "quantity")  # one line has no unit price
    assert "subtotal" not in truth
    assert (truth["total"], truth["tax_total"], truth["payment_method"]) == (40700, 3700, "cash")


def test_receipts_with_sub_items_are_not_scored_on_lines():
    p = {**PARSE, "menu": {"nm": "TEA", "price": "24,000", "sub": {"nm": "JELLY", "price": "4,000"}}}
    truth, fields = cc.truth_from_cord(p)
    assert fields == () and "line_items" not in truth


def test_perfect_answer_blank_answer_and_no_answer():
    truth, fields = cc.truth_from_cord(PARSE)
    assert cc.score_one(truth, fields, truth)["acc"] == pytest.approx(1.0)
    assert cc.score_one(truth, fields, {})["acc"] == 0.0
    assert cc.score_one(truth, fields, None)["acc"] == 0.0


def test_unlabelled_fields_never_cost_anything():
    truth, fields = cc.truth_from_cord(PARSE)
    more = {**truth, "subtotal": 37000, "invoice_number": "A-1", "currency": "IDR"}
    assert cc.score_one(truth, fields, more)["acc"] == pytest.approx(1.0)


def test_wrong_total_is_penalised_and_x100_is_detected():
    truth, fields = cc.truth_from_cord(PARSE)
    big = {**truth, "total": 4070000, "tax_total": 370000,
           "line_items": [{**r, "amount": r["amount"] * 100} for r in truth["line_items"]]}
    assert cc.score_one(truth, fields, big)["values"]["total"] == -3.0
    assert cc.score_one(truth, fields, cc.rescale(big))["acc"] == pytest.approx(1.0)
    assert cc.rescale({"total": 40701}) is None


def test_service_charge_label():
    assert cc.service_charge({"sub_total": {"service_price": "17,850"}}) == 17850
    assert cc.service_charge({"sub_total": None}) is None


# -- receipt.v2 and the declared scale (added 2026-12-22, before the validation split was opened)


@pytest.mark.parametrize("currency,decimals,want", [
    ("IDR", True, 0), ("VND", False, 0), ("USD", False, 2), (None, False, 0), (None, True, 2),
    ("Rp", False, 0), ("Rp", True, 2)])
def test_exponent_follows_the_answers_own_currency(currency, decimals, want):
    parse = {"total": {"total_price": "45,000.00" if decimals else "45,000"}}
    assert cc.exponent({"currency": currency}, parse) == want


def test_declared_scale_turns_hundredths_into_rupiah_and_marks_odd_amounts():
    r = {"total": 4070000, "subtotal": 123, "line_items": [{"amount": 1300000}, "junk"]}
    assert cc.at_scale(r, 2) == {"total": 40700, "subtotal": cc.NOT_WHOLE,
                                 "line_items": [{"amount": 13000}, "junk"]}
    assert cc.at_scale(r, 0) == r


def test_v1_and_v2_answers_are_scored_on_the_same_fields():
    truth, fields = cc.truth_from_cord(PARSE)
    v1 = cc.score_one(truth, fields, truth, "receipt.v1")
    v2 = cc.score_one(truth, fields, {**truth, "service_charge": 1}, "receipt.v2")
    assert v1 == v2


@pytest.mark.parametrize("label,given,want", [
    ("1,000", 1000, "right"), ("1,000", None, "blank"), ("1,000", 5, "wrong"),
    (None, 1000, "unlabelled"), (None, None, ""), ("a", 1000, "")])
def test_service_charge_outcome(label, given, want):
    parse = {"sub_total": {"service_price": label} if label else {}}
    assert cc.service_outcome(parse, {"service_charge": given}) == want


def test_an_answer_is_checked_against_the_schema_that_was_asked():
    import base64
    import json

    def ans(schema_id):
        body = {"request_id": "a" * 32, "schema_id": schema_id, "confidence": {},
                "result": {"service_charge": 1}}
        return {"request_id": "a" * 32, "sig_ok": True, "error": "",
                "body_b64": base64.b64encode(json.dumps(body).encode()).decode()}

    assert cc.parse_answer(ans("receipt.v2"), "0", 1, "receipt.v2") == ({"service_charge": 1}, "")
    assert cc.parse_answer(ans("receipt.v2"), "0", 1, "receipt.v1")[0] is None


@pytest.mark.parametrize("currency,decimals,given,right", [
    ("USD", False, 45455, False), ("USD", False, 4545500, True), ("IDR", False, 45455, True),
    (None, True, 45455, False), (None, True, 4545500, True), (None, False, 45455, True)])
def test_an_amount_at_the_wrong_scale_never_scores_as_right(currency, decimals, given, right):
    parse = {"total": {"total_price": "45,455.00" if decimals else "45,455"}}
    truth, fields = cc.truth_from_cord(parse)
    answer = {"currency": currency, "total": given}
    got = cc.score_one(truth, fields, cc.at_scale(answer, cc.exponent(answer, parse)))
    assert got["values"]["total"] == (1.0 if right else -3.0)


def test_row_count_covers_lines_and_sub_items_even_when_lines_are_not_scored():
    p = {"menu": {"nm": "SET", "price": "24,000", "sub": [{"nm": "a"}, {"nm": "b"}]}}
    assert cc.truth_from_cord(p)[1] == () and cc.row_count(p) == 3
    assert cc.row_count(PARSE) == 2 and cc.row_count({}) == 0
