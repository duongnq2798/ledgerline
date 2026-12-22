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
