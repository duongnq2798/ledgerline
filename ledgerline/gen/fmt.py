"""How values are *printed* on documents. Ground truth never depends on these strings."""

from __future__ import annotations

from datetime import date

from ..schemas import CURRENCY_EXP

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")
_SEPS = {
    "vn_dot": (".", ","),
    "vn_comma": (",", "."),
    "en": (",", "."),
    "eu": (".", ","),
    "plain": ("", "."),
}


def _group(digits: str, sep: str) -> str:
    if not sep:
        return digits
    parts = []
    while len(digits) > 3:
        parts.insert(0, digits[-3:])
        digits = digits[:-3]
    parts.insert(0, digits)
    return sep.join(parts)


def format_amount(minor: int, currency: str, style: str) -> str:
    if style not in _SEPS:
        raise ValueError(f"unknown amount style {style!r}")
    thousands, decimal = _SEPS[style]
    exp = CURRENCY_EXP[currency]
    sign = "-" if minor < 0 else ""
    minor = abs(minor)
    if exp == 0:
        return sign + _group(str(minor), thousands)
    whole, frac = divmod(minor, 10**exp)
    return sign + _group(str(whole), thousands) + decimal + str(frac).zfill(exp)


def format_qty(q_milli: int, style: str) -> str:
    if style not in ("en", "vn"):
        raise ValueError(f"unknown quantity style {style!r}")
    whole, frac = divmod(q_milli, 1000)
    frac_s = str(frac).zfill(3).rstrip("0")
    return str(whole) + (("," if style == "vn" else ".") + frac_s if frac_s else "")


def qty_value(q_milli: int) -> int | float:
    return q_milli // 1000 if q_milli % 1000 == 0 else q_milli / 1000


def format_date(d: date, style: str) -> str:
    if style == "iso":
        return d.isoformat()
    if style == "dmy_slash":
        return f"{d.day:02d}/{d.month:02d}/{d.year}"
    if style == "mdy_slash":
        return f"{d.month:02d}/{d.day:02d}/{d.year}"
    if style == "vn_long":
        return f"Ngày {d.day:02d} tháng {d.month:02d} năm {d.year}"
    if style == "en_long":
        return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"
    if style == "dmy_mon":
        return f"{d.day:02d}-{MONTHS[d.month - 1][:3]}-{d.year}"
    raise ValueError(f"unknown date style {style!r}")
