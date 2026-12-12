import hashlib
import struct
from collections import Counter

import pytest

from ledgerline.gen.prng import Stream

SEED = bytes(range(32))


def test_pinned_construction():
    prefix = b"ledgerline-prng/1" + SEED + struct.pack(">Q", 0) + struct.pack(">I", 1) + b"a"
    expected = hashlib.shake_256(prefix + struct.pack(">Q", 0)).digest(64)[:16]
    assert Stream(SEED, 0, "a").bytes(16) == expected


def test_chunked_reads_equal_one_read():
    s = Stream(SEED, 0, "a")
    assert s.bytes(10) + s.bytes(150) == Stream(SEED, 0, "a").bytes(160)


def test_independent_by_doc_and_path():
    base = Stream(SEED, 0, "x").bytes(32)
    assert Stream(SEED, 1, "x").bytes(32) != base
    assert Stream(SEED, 0, "y").bytes(32) != base
    assert Stream(bytes(32), 0, "x").bytes(32) != base


def test_child_path():
    assert Stream(SEED, 3, "a").child("b").bytes(8) == Stream(SEED, 3, "a/b").bytes(8)


def test_uint_range_and_uniformity():
    s = Stream(SEED, 0, "u")
    counts = Counter(s.uint(6) for _ in range(6000))
    assert set(counts) == set(range(6))
    assert all(850 < c < 1150 for c in counts.values())


def test_randint_inclusive():
    s = Stream(SEED, 0, "r")
    values = {s.randint(3, 5) for _ in range(300)}
    assert values == {3, 4, 5}


def test_uniform_bounds():
    s = Stream(SEED, 0, "f")
    xs = [s.uniform(-2.0, 3.0) for _ in range(2000)]
    assert min(xs) >= -2.0 and max(xs) < 3.0


def test_shuffle_is_permutation_and_deterministic():
    a = Stream(SEED, 0, "s").shuffle(list(range(20)))
    b = Stream(SEED, 0, "s").shuffle(list(range(20)))
    assert a == b and sorted(a) == list(range(20)) and a != list(range(20))


def test_rejects_bad_seed():
    with pytest.raises(ValueError):
        Stream(b"short", 0, "a")


def test_uint_rejects_nonpositive():
    with pytest.raises(ValueError):
        Stream(SEED, 0, "a").uint(0)
