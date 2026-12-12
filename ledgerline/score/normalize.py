"""Normalization applied to both ground truth and prediction before comparing them."""

from __future__ import annotations

import re
import unicodedata

_CONFUSABLES = str.maketrans({"Ð": "Đ", "Ɖ": "Đ",
                              "ð": "đ", "ɖ": "đ"})
_TONES = "\u0323\u0300\u0301\u0303\u0309"  # huyền, sắc, ngã, hỏi, nặng (NFD combining marks)
_END = r"(?![^\W\d_]|[\u0300-\u036f])"  # end of word: no letter and no further combining mark
# "hoà" / "khoẻ" / "thuỷ" (tone on the 2nd vowel) -> "hòa" / "khỏe" / "thủy" (tone on the 1st).
_OA_OE = re.compile(rf"([oO])([aAeE])([{_TONES}]){_END}")
_UY = re.compile(rf"(?<![qQ])([uU])([yY])([{_TONES}]){_END}")


def canon_text(s: str, casefold: bool = False) -> str:
    s = unicodedata.normalize("NFD", s.translate(_CONFUSABLES))
    s = _UY.sub(r"\1\3\2", _OA_OE.sub(r"\1\3\2", s))
    s = " ".join(unicodedata.normalize("NFC", s).split())
    return unicodedata.normalize("NFC", s.casefold()) if casefold else s


def canon_id(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).translate(_CONFUSABLES)
    # A receipt's leading "#" is decoration. Strip all of them so the result is idempotent.
    return "".join(s.split()).upper().lstrip("#")
