import unicodedata

import pytest

from ledgerline.schemas import VN_TAX_RATES, FieldSpec
from ledgerline.score.fields import cer, field_value

TOTAL = FieldSpec("total", "amount", critical=True)
SUB = FieldSpec("subtotal", "amount")
NAME = FieldSpec("seller.name", "text", casefold=True)
ADDR = FieldSpec("seller.address", "text")
INV = FieldSpec("invoice_number", "id", critical=True)
QTY = FieldSpec("quantity", "quantity")
DATE = FieldSpec("issue_date", "date", critical=True)
FLAG = FieldSpec("arithmetic_consistent", "bool")
RATE = FieldSpec("tax_rate", "enum", enum=VN_TAX_RATES)


@pytest.mark.parametrize("gt,pred,v", [(None, None, 1.0), (None, 5, -1.0), (5, None, 0.0)])
def test_null_table(gt, pred, v):
    assert field_value(SUB, gt, pred) == v


def test_invoice_number_hash_prefix_ignored():
    assert field_value(INV, "#123456", "123456") == 1.0
    assert field_value(INV, "123456", "#123456") == 1.0


def test_empty_string_is_null():
    assert field_value(ADDR, None, "") == 1.0
    assert field_value(ADDR, "Số 1 Lê Lợi", "   ") == 0.0
    assert field_value(INV, None, " ") == 1.0


@pytest.mark.parametrize(
    "f,gt,pred,v",
    [
        (TOTAL, 1250000, 1250000, 1.0),
        (TOTAL, 1250000, 1250001, -3.0),
        (SUB, 100, 101, -1.0),
        (TOTAL, 100, 100.0, -3.0),
        (TOTAL, 1, True, -3.0),
        (TOTAL, 100, "100", -3.0),
    ],
)
def test_amount_exact(f, gt, pred, v):
    assert field_value(f, gt, pred) == v


@pytest.mark.parametrize("gt,pred,v", [(2.5, 2.5, 1.0), (3, 3.0, 1.0), (2.5, 2.501, -1.0),
                                       (2.5, 2.5000001, 1.0), (3, float("nan"), -1.0)])
def test_quantity(gt, pred, v):
    assert field_value(QTY, gt, pred) == v


@pytest.mark.parametrize("pred", [1e308, -1e308, 10**400])
def test_quantity_overflow_is_wrong_not_crash(pred):
    assert field_value(QTY, 3, pred) == -1.0


def test_id_normalized():
    assert field_value(INV, "CI-2026-00012", " ci-2026-00012 ") == 1.0
    assert field_value(INV, "CI-2026-00012", "CI-2026-00013") == -3.0


def test_text_cer():
    assert cer("abcdefghij", "abcdefghiX") == pytest.approx(0.1)
    assert field_value(ADDR, "abcdefghij", "abcdefghij") == 1.0
    assert field_value(ADDR, "abcdefghij", "abcdefghiX") == pytest.approx(0.6)
    assert field_value(ADDR, "abcdefghij", "xxxxxxxxxx") == -1.0
    assert field_value(ADDR, "abc", 123) == -1.0


def test_casefold_only_for_names():
    assert field_value(NAME, "Công ty TNHH Đại Phát", "CÔNG TY TNHH ĐẠI PHÁT") == 1.0
    assert field_value(ADDR, "Số 1 Lê Lợi", "SỐ 1 LÊ LỢI") < 1.0


def test_vietnamese_variants_score_as_identical():
    gt = "Phường Hòa Khánh, TP. Đà Nẵng"
    assert field_value(ADDR, gt, unicodedata.normalize("NFD", gt)) == 1.0
    assert field_value(ADDR, gt, "Phường Hoà Khánh, TP. Ðà Nẵng") == 1.0


def test_date_bool_enum():
    assert field_value(DATE, "2026-03-05", "2026-03-05") == 1.0
    assert field_value(DATE, "2026-03-05", "2026-05-03") == -3.0
    assert field_value(FLAG, True, True) == 1.0
    assert field_value(FLAG, False, True) == -1.0
    assert field_value(FLAG, True, 1) == -1.0
    assert field_value(RATE, "KCT", "KCT") == 1.0
    assert field_value(RATE, "10", "8") == -1.0


def test_cer_edge():
    assert cer("", "") == 0.0
    assert cer("", "x") == 1.0
