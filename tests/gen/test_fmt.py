from datetime import date

import pytest

from ledgerline.gen.fmt import format_amount, format_date, format_qty, qty_value


@pytest.mark.parametrize(
    "minor,cur,style,out",
    [
        (1250000, "VND", "vn_dot", "1.250.000"),
        (1250000, "VND", "vn_comma", "1,250,000"),
        (999, "VND", "vn_dot", "999"),
        (123456, "USD", "en", "1,234.56"),
        (123456, "USD", "eu", "1.234,56"),
        (123456, "USD", "plain", "1234.56"),
        (5, "USD", "en", "0.05"),
        (0, "EUR", "en", "0.00"),
        (100000000, "SGD", "en", "1,000,000.00"),
    ],
)
def test_format_amount(minor, cur, style, out):
    assert format_amount(minor, cur, style) == out


@pytest.mark.parametrize(
    "q,style,out",
    [(2500, "en", "2.5"), (3000, "en", "3"), (1250, "vn", "1,25"), (12345678, "en", "12345.678")],
)
def test_format_qty(q, style, out):
    assert format_qty(q, style) == out


def test_qty_value():
    assert qty_value(3000) == 3 and isinstance(qty_value(3000), int)
    assert qty_value(2500) == 2.5


@pytest.mark.parametrize(
    "style,out",
    [
        ("iso", "2026-03-05"),
        ("dmy_slash", "05/03/2026"),
        ("mdy_slash", "03/05/2026"),
        ("vn_long", "Ngày 05 tháng 03 năm 2026"),
        ("en_long", "March 5, 2026"),
        ("dmy_mon", "05-Mar-2026"),
    ],
)
def test_format_date(style, out):
    assert format_date(date(2026, 3, 5), style) == out


def test_unknown_styles_raise():
    with pytest.raises(ValueError):
        format_amount(1, "USD", "weird")
    with pytest.raises(ValueError):
        format_date(date(2026, 1, 1), "weird")
