"""Fake but plausible entities, drawn only from Stream (deterministic)."""

from __future__ import annotations

from datetime import date, timedelta

from . import vocab as V
from .prng import Stream

_UPPER_NO_IOSVZ = "ABCDEFGHJKLMNPQRTUWXY"
_UPPER = "ABCDEFGHJKLMNPQRSTUVWXY"


def _digits(s: Stream, n: int) -> str:
    return "".join(str(s.uint(10)) for _ in range(n))


def random_date(s: Stream) -> date:
    return date(2025, 1, 1) + timedelta(days=s.uint(730))


def vn_person(s: Stream) -> str:
    return f"{s.choice(V.VN_SURNAMES)} {s.choice(V.VN_MIDDLE)} {s.choice(V.VN_GIVEN)}"


def vn_company(s: Stream) -> str:
    return f"{s.choice(V.VN_COMPANY_FORMS)} {s.choice(V.VN_INDUSTRIES)} {s.choice(V.VN_BRANDS)}"


def vn_address(s: Stream) -> str:
    return (f"Số {s.randint(1, 499)} {s.choice(V.VN_STREETS)}, "
            f"{s.choice(V.VN_WARDS)}, {s.choice(V.VN_PROVINCES)}")


def vn_tax_id(s: Stream) -> str:
    base = _digits(s, 10)
    return f"{base}-{_digits(s, 3)}" if s.chance(0.2) else base


def en_company(s: Stream) -> str:
    return f"{s.choice(V.EN_BRAND_A)} {s.choice(V.EN_BRAND_B)} {s.choice(V.EN_SUFFIX)}"


def en_address(s: Stream, cc: str) -> str:
    c = V.COUNTRIES[cc]
    city, post = s.choice(c["cities"])
    return f"{s.randint(1, 980)} {s.choice(c['streets'])}, {city} {post}, {c['name']}"


def foreign_tax_id(s: Stream, cc: str) -> str:
    if cc == "VN":
        return vn_tax_id(s)
    if cc == "CN":
        return "91" + "".join(s.choice("0123456789" + _UPPER_NO_IOSVZ) for _ in range(16))
    if cc == "SG":
        return f"20{_digits(s, 2)}{_digits(s, 5)}{s.choice(_UPPER)}"
    if cc == "KR":
        return f"{_digits(s, 3)}-{_digits(s, 2)}-{_digits(s, 5)}"
    if cc == "JP":
        return f"T{_digits(s, 13)}"
    if cc == "US":
        return f"{_digits(s, 2)}-{_digits(s, 7)}"
    if cc == "DE":
        return f"DE{_digits(s, 9)}"
    raise KeyError(cc)


def tax_label(cc: str) -> str:
    return V.COUNTRIES[cc]["tax_label"]


def country_name(cc: str) -> str:
    return V.COUNTRIES[cc]["name"]


def port_of(cc: str) -> str:
    return V.COUNTRIES[cc]["port"]


def invoice_no(s: Stream, kind: str, year: int) -> str:
    yy = year % 100
    if kind == "ci":
        fmt = s.uint(3)
        n = s.randint(1, 99999)
        return (f"CI-{year}-{n:05d}", f"INV/{yy:02d}/{n:04d}", f"{year}-EXP-{n:05d}")[fmt]
    if kind == "rc_vn":
        n = s.randint(1, 999999)
        return f"HD{n:06d}" if s.chance(0.6) else f"#{n}"
    if kind == "rc_en":
        n = s.randint(1, 99999)
        return f"#{n}" if s.chance(0.5) else f"R-{yy:02d}-{n:05d}"
    if kind == "saas":
        return f"INV-{s.randint(1, 999999):06d}"
    raise KeyError(kind)
