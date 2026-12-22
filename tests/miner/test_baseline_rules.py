import string

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ledgerline.miner.backends.baseline import (
    extract_from_rows,
    fold,
    group_rows,
    parse_amount,
)
from ledgerline.schemas import SCHEMA_IDS, validate


def test_fold():
    assert fold("Tổng cộng ĐƠN") == "tong cong don"


@pytest.mark.parametrize("tok,exp,expected", [
    ("1.250.000", 0, 1250000), ("1,250,000", 0, 1250000), ("480,722.47", 2, 48072247),
    ("480.722,47", 2, 48072247), ("1234.50", 2, 123450), ("1,234", 2, 123400),
    ("-12.00", 2, -1200), ("12.5", 2, 1250), ("12,5", 2, 1250), ("1.2345", 2, None),
    ("1,234.5", 2, 123450), ("abc", 0, None),
])
def test_parse_amount(tok, exp, expected):
    assert parse_amount(tok, exp) == expected


def test_group_rows_orders_by_y_then_x():
    boxes = np.array([
        [[300, 10], [400, 10], [400, 30], [300, 30]],   # same row, right
        [[10, 12], [100, 12], [100, 32], [10, 32]],     # same row, left
        [[10, 60], [100, 60], [100, 80], [10, 80]],     # next row
    ], dtype=np.float32)
    assert group_rows(boxes, ("Total", "Invoice No.", "VND")) == ["Invoice No. Total", "VND"]
    assert group_rows(None, None) == []


VN_EINVOICE = [
    "ông ty TNH Xut nhp khu Thu Tin",
    "Mã s thu: 0871359745 HÓA ĐON GIÁ TR! GIA TĂNG",
    "Đa chi: S 446 Trn Hưng Đo Ngày 06 tháng 08 năm 2026",
    "Ký hiu: 1C26TAB S: 7609161",
    "Đơn v tin t: VND",
    "1 Bàn phím 2 450.000 900.000",
    "Cng tin hàng 900.000",
    "Tin thu GTGT 90.000",
    "Tng tin thanh toán 990.000",
]

CI = [
    "Alpha Trading Co. Ltd",
    "USCC: 91350200MA2Y8XKX3T COMMERCIAL INVOICE",
    "Invoice No. CI-2025-00012 Date October 1, 2025",
    "Currency USD Incoterms FOB",
    "1 Steel bolts 7318.15 1,000 pcs 1.25 1,250.00",
    "Subtotal 1,250.00",
    "VAT (10%) 125.00",
    "TOTAL (USD) 1,375.00",
]

RC_EN = ["CORNER MART", "EIN: 12-3456789", "RECEIPT", "Receipt No.: #48213",
         "Date: 03/04/2026", "Subtotal 10.00", "Sales tax (8%) 0.80", "TOTAL (USD) 10.80"]


def test_vn_einvoice_rules():
    r = extract_from_rows(VN_EINVOICE, "vn_einvoice.v1")
    assert r["invoice_number"] == "7609161" and r["issue_date"] == "2026-08-06"
    assert r["currency"] == "VND" and r["seller"] == {"tax_id": "0871359745"}
    assert (r["subtotal"], r["tax_total"], r["total"]) == (900000, 90000, 990000)
    assert r["arithmetic_consistent"] is True and validate("vn_einvoice.v1", r) == []


def test_commercial_invoice_rules():
    r = extract_from_rows(CI, "commercial_invoice.v1")
    assert r["invoice_number"] == "CI-2025-00012" and r["issue_date"] == "2025-10-01"
    assert r["currency"] == "USD" and r["seller"]["tax_id"] == "91350200MA2Y8XKX3T"
    assert (r["subtotal"], r["tax_total"], r["total"]) == (125000, 12500, 137500)
    assert validate("commercial_invoice.v1", r) == []


def test_receipt_us_dates_are_month_first():
    r = extract_from_rows(RC_EN, "receipt.v1")
    assert r["issue_date"] == "2026-03-04" and r["invoice_number"] == "#48213"
    assert r["total"] == 1080 and r["tax_total"] == 80


def test_nothing_found_is_valid_and_mostly_null():
    r = extract_from_rows(["blurry", "nothing"], "receipt.v1")
    assert validate("receipt.v1", r) == [] and r.get("total") is None


CHARGE_VN = ["HÓA ĐƠN BÁN LẺ", "Số HĐ: 123", "Tạm tính 100.000", "Phí phục vụ (5%) 5.000",
             "Thuế GTGT (10%) 10.500", "Tổng cộng (VND) 115.500"]
CHARGE_EN = ["RECEIPT", "Date: 03/04/2026", "Subtotal 10.00", "Service charge (18%) 1.80",
             "Sales tax (10%) 1.18", "TOTAL (USD) 12.98"]


@pytest.mark.parametrize("rows,expected", [(CHARGE_VN, (100000, 5000, 10500, 115500)),
                                           (CHARGE_EN, (1000, 180, 118, 1298))])
def test_receipt_v2_reads_the_service_charge(rows, expected):
    r = extract_from_rows(rows, "receipt.v2")
    assert (r["subtotal"], r["service_charge"], r["tax_total"], r["total"]) == expected
    assert r["arithmetic_consistent"] is True and validate("receipt.v2", r) == []


def test_receipt_v2_dates_are_month_first_in_dollars():
    assert extract_from_rows(CHARGE_EN, "receipt.v2")["issue_date"] == "2026-03-04"


def test_a_charge_without_a_tax_line_is_still_read():
    r = extract_from_rows(["Subtotal 10.00", "Service charge (10%) 1.00", "TOTAL (USD) 11.00"],
                          "receipt.v2")
    assert (r["service_charge"], r["total"]) == (100, 1100) and "tax_total" not in r


def test_amounts_that_disagree_blank_the_charge_too():
    rows = ["Subtotal 10.00", "Service charge (10%) 1.00", "Sales tax (10%) 1.10",
            "TOTAL (USD) 99.00"]
    r = extract_from_rows(rows, "receipt.v2")
    assert not {"subtotal", "service_charge", "tax_total", "total"} & r.keys()


def test_receipt_v1_never_gets_a_service_charge():
    r = extract_from_rows(CHARGE_EN, "receipt.v1")
    assert "service_charge" not in r and validate("receipt.v1", r) == []


SCHEMAS = tuple(SCHEMA_IDS)
_ALPHA = string.ascii_letters + string.digits + " .,:#%()/-\n\t" + "ĐđơưấệỵÓ"


@settings(max_examples=150, deadline=None)
@given(st.lists(st.text(alphabet=_ALPHA, max_size=400), max_size=60), st.sampled_from(SCHEMAS))
def test_fuzz_always_schema_valid(rows, schema_id):
    assert validate(schema_id, extract_from_rows(rows, schema_id)) == []


@pytest.mark.parametrize("schema_id", SCHEMAS)
def test_adversarial_rows_valid_and_fast(schema_id):
    import time

    huge = "9" * 6000
    rows = [
        "total " + huge, "subtotal " + "1," * 3000 + "00", "vat (10%) " + "-" * 5000,
        "invoice no. " + "a" * 100_000, "ngay " + "1 " * 20_000, "tax code: " + "z" * 50_000,
        "1" * 100_000, "t" + "a" * 100_000 + "ng cong 1.000.000.000.000.000.000.000.000",
        "USD " * 50_000, "." * 100_000, "total 99999999999999999999999999999999.99",
    ] * 50
    t0 = time.perf_counter()
    r = extract_from_rows(rows, schema_id)
    assert time.perf_counter() - t0 < 5.0
    assert validate(schema_id, r) == []


def test_tax_authority_code_is_not_the_seller_tax_id():
    rows = ["Mã cơ quan thu: A72P6LD4H05S6SU599GZ1H1", "Mă sthu: 6314803959"]
    assert extract_from_rows(rows, "vn_einvoice.v1")["seller"] == {"tax_id": "6314803959"}
    only = extract_from_rows(rows[:1], "vn_einvoice.v1")
    assert "seller" not in only
    r = extract_from_rows(["Ma so thue: 0871359745"], "vn_einvoice.v1")
    assert r["seller"] == {"tax_id": "0871359745"}


def _rows(sub, tax, tot):
    return ["Cong tien hang " + sub, "Tien thue GTGT " + tax, "Tong tien thanh toan " + tot]


def test_inconsistent_amounts_are_all_nulled():
    r = extract_from_rows(_rows("900.000", "900.000", "990.000"), "vn_einvoice.v1")
    assert not {"subtotal", "tax_total", "total", "arithmetic_consistent"} & r.keys()


def test_zero_total_and_tax_above_total_are_nulled():
    r = extract_from_rows(["Tong tien thanh toan 0"], "vn_einvoice.v1")
    assert "total" not in r
    r = extract_from_rows(["Tien thue GTGT 5.000", "Tong tien thanh toan 1.000"], "vn_einvoice.v1")
    assert "tax_total" not in r and r["total"] == 1000


def test_no_currency_non_vn_defaults_to_two_decimals():
    r = extract_from_rows(["Total 10.80"], "receipt.v1")
    assert r["total"] == 1080
