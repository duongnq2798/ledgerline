import math

import pytest

import ledgerline
from ledgerline.canon import canonical_json, sha256_hex


def test_version():
    assert ledgerline.__version__ == "0.1.0"


def test_canonical_json_is_sorted_compact_utf8():
    assert canonical_json({"b": 1, "a": "Đ"}) == '{"a":"Đ","b":1}'.encode("utf-8")


def test_canonical_json_rejects_nan():
    with pytest.raises(ValueError):
        canonical_json({"x": math.nan})


def test_sha256_hex():
    assert sha256_hex(b"") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
