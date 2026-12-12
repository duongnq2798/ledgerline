import unicodedata

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ledgerline.score.normalize import canon_id, canon_text

TONES = "\u0323\u0300\u0301\u0303\u0309"


@pytest.mark.parametrize(
    "old,new",
    [("hoà", "hòa"), ("khoẻ", "khỏe"), ("thuỷ", "thủy"), ("tuỳ", "tùy"), ("hoạ", "họa"),
     ("Hoà Bình", "Hòa Bình"), ("HOÀ", "HÒA"), ("Phường Hoà Khánh", "Phường Hòa Khánh")],
)
def test_tone_placement_equivalent(old, new):
    assert canon_text(old) == canon_text(new) == unicodedata.normalize("NFC", new)


def test_tone_placement_only_word_final():
    assert canon_text("hoàng") == "hoàng"
    assert canon_text("Huỳnh") == "Huỳnh"
    assert canon_text("toán") == "toán"


def test_tone_placement_not_after_q():
    assert canon_text("quý") == "quý"


def test_nfd_input_equals_nfc():
    s = "Nguyễn Văn Đức, Thành phố Hồ Chí Minh"
    assert canon_text(unicodedata.normalize("NFD", s)) == s


def test_confusable_d():
    assert canon_text("Ðức") == "Đức"
    assert canon_text("Ɖð") == "Đđ"


def test_whitespace_collapse():
    assert canon_text("  Công  ty\tTNHH\n An ") == "Công ty TNHH An"


def test_casefold_flag():
    assert canon_text("CÔNG TY ĐẠI PHÁT", casefold=True) == canon_text("Công ty Đại Phát", casefold=True)
    assert canon_text("CÔNG TY") != canon_text("Công ty")


def test_canon_id_drops_one_leading_hash():
    assert canon_id("#123456") == canon_id("123456") == "123456"
    assert canon_id(" # 00012 ") == "00012"
    assert canon_id("##5") == canon_id(canon_id("##5")) == "5"
    assert canon_id("＃77") == "77"
    assert canon_id("A#1") == "A#1"


def test_canon_id():
    assert canon_id(" ci - 2026 - 00012 ") == "CI-2026-00012"
    assert canon_id("ＣＩ２０２６") == "CI2026"
    assert canon_id("0101234567 - 001") == "0101234567-001"
    assert canon_id("1c26tAA") == "1C26TAA"


@given(st.text(alphabet="aoeuyqhnAOEUYQ ĐđÐ" + TONES, max_size=16), st.booleans())
def test_idempotent_and_nfc(s, fold):
    once = canon_text(s, fold)
    assert canon_text(once, fold) == once
    assert unicodedata.is_normalized("NFC", once)
