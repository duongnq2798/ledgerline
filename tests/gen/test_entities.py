import re
import unicodedata

from ledgerline.gen import entities as E
from ledgerline.gen.prng import Stream

SEED = bytes(range(32))


def S(p):
    return Stream(SEED, 0, p)


def test_deterministic():
    assert E.vn_company(S("a")) == E.vn_company(S("a"))
    assert E.en_address(S("b"), "SG") == E.en_address(S("b"), "SG")


def test_vn_text_is_nfc():
    for i in range(50):
        s = Stream(SEED, i, "vn")
        for value in (E.vn_person(s), E.vn_company(s), E.vn_address(s)):
            assert unicodedata.is_normalized("NFC", value)


def test_tax_id_formats():
    for i in range(50):
        assert re.fullmatch(r"\d{10}(-\d{3})?", E.vn_tax_id(Stream(SEED, i, "t")))
        assert re.fullmatch(r"DE\d{9}", E.foreign_tax_id(Stream(SEED, i, "d"), "DE"))
        assert re.fullmatch(r"\d{2}-\d{7}", E.foreign_tax_id(Stream(SEED, i, "u"), "US"))
        assert re.fullmatch(r"T\d{13}", E.foreign_tax_id(Stream(SEED, i, "j"), "JP"))


def test_random_date_range():
    for i in range(200):
        d = E.random_date(Stream(SEED, i, "date"))
        assert 2025 <= d.year <= 2026


def test_invoice_no_kinds():
    for kind in ("ci", "rc_vn", "rc_en", "saas"):
        assert E.invoice_no(S(kind), kind, 2026)


def test_country_helpers():
    assert E.country_name("VN") == "Vietnam"
    assert E.port_of("SG") == "Singapore"
    assert E.tax_label("US") == "EIN"
