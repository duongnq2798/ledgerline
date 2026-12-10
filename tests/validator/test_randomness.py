# tests/validator/test_randomness.py
import hashlib

import pytest

from ledgerline.validator.randomness import (
    CHAIN_N,
    ZERO32,
    Anchor,
    ChainExhausted,
    chain_value,
    commitment_fields,
    derive_request_id,
    derive_seed,
    make_anchor,
    schedule_bytes,
    verify_chain_value,
)

X = bytes(range(32))


def test_golden_vectors():
    # Computed independently with hashlib (sha256 applied 10000 / 9999 times to bytes(range(32))).
    assert chain_value(X, 0).hex() == (
        "0941efbe0559aba276cb23d0064518639a79d628d953948c4e29668dca3a475c")
    s1 = chain_value(X, 1)
    assert s1.hex() == "ce3856354dfb5cdfba4299f6ad467abc1fb935b8ee3fdfde2f9b41ee48db4095"
    assert derive_seed(s1, bytes([7]) * 32).hex() == (
        "ee69b7e7861e124ed6dd0b62d35693ac755ee4686a36241c77c96da3a339b4b0")


def test_chain_links_backwards():
    for i in (1, 2, 500, CHAIN_N):
        assert hashlib.sha256(chain_value(X, i)).digest() == chain_value(X, i - 1)
    assert chain_value(X, CHAIN_N) == X


def test_verify_chain_value():
    a = make_anchor(X, r_start=1000)
    assert verify_chain_value(chain_value(X, 7), 7, a.s0)
    assert not verify_chain_value(chain_value(X, 8), 7, a.s0)
    assert verify_chain_value(a.s0, 0, a.s0)


def test_exhausted_and_bad_inputs():
    with pytest.raises(ChainExhausted):
        chain_value(X, CHAIN_N + 1)
    with pytest.raises(ValueError):
        chain_value(X, -1)
    with pytest.raises(ValueError):
        chain_value(b"short", 1)


def test_schedule():
    a = Anchor(s0=ZERO32, r_start=1000, delta=200)
    assert a.drand_round(1) == 1200 and a.drand_round(3) == 1600
    assert [a.round_at(r) for r in (999, 1199, 1200, 1399, 1400, 1601)] == [0, 0, 1, 1, 2, 3]
    with pytest.raises(ValueError):
        a.drand_round(0)


def test_anchor_dict_roundtrip_and_validation():
    a = make_anchor(X, r_start=34_670_960)
    assert Anchor.from_dict(a.to_dict()) == a
    with pytest.raises(ValueError):
        Anchor.from_dict({**a.to_dict(), "s0": "00"})
    with pytest.raises(ValueError):
        Anchor.from_dict({**a.to_dict(), "delta": 0})
    with pytest.raises(ValueError):
        Anchor.from_dict({**a.to_dict(), "r_start": "1"})


def test_seed_depends_on_both_inputs():
    s = chain_value(X, 3)
    assert len(derive_seed(s, b"r1")) == 32
    assert derive_seed(s, b"r1") != derive_seed(s, b"r2")
    assert derive_seed(s, b"r1") != derive_seed(chain_value(X, 4), b"r1")
    with pytest.raises(ValueError):
        derive_seed(s, b"")


def test_schedule_bytes_layout():
    a = Anchor(s0=ZERO32, r_start=0x0102030405060708, delta=200, n=10_000)
    b = schedule_bytes(a, 5)
    assert len(b) == 24 and b[:4] == b"ll1;"
    assert int.from_bytes(b[4:12], "big") == 0x0102030405060708
    assert int.from_bytes(b[12:16], "big") == 200
    assert int.from_bytes(b[16:20], "big") == 10_000
    assert int.from_bytes(b[20:24], "big") == 5
    assert schedule_bytes(a, 0)[20:24] == bytes(4)  # i = 0: the anchor commitment from `validator init`
    with pytest.raises(ValueError):
        schedule_bytes(a, -1)


def test_commitment_fields():
    a = make_anchor(X, r_start=1000)
    prev, st = bytes([1]) * 32, bytes([2]) * 32
    f = commitment_fields(a, 4, prev, st)
    assert f == [("Sha256", a.s0), ("Raw", schedule_bytes(a, 4)),
                 ("Sha256", hashlib.sha256(prev + st).digest())]
    with pytest.raises(ValueError):
        commitment_fields(a, 4, b"\x01", st)


def test_request_ids_are_distinct_and_stable():
    seed = bytes(32)
    r1 = derive_request_id(seed, "doc1", "hkA")
    assert r1 == derive_request_id(seed, "doc1", "hkA") and len(r1) == 32
    assert r1 != derive_request_id(seed, "doc1", "hkB") != derive_request_id(seed, "doc2", "hkA")


def test_verify_chain_value_bounds_the_index():
    """Review T6 L67: recompute takes i from a published log, so the work is bounded by n."""
    a = make_anchor(X, r_start=1000, n=16)
    assert verify_chain_value(chain_value(X, 16, 16), 16, a.s0, 16)
    for bad in (-1, 17, 2**40, True, 1.0):
        with pytest.raises(ValueError):
            verify_chain_value(a.s0, bad, a.s0, 16)
    with pytest.raises(ValueError):
        verify_chain_value(a.s0, CHAIN_N + 1, a.s0)  # default n = CHAIN_N


def test_parse_schedule_inverts_schedule_bytes():
    from ledgerline.validator.randomness import parse_schedule

    a = make_anchor(X, r_start=2**40 + 3, delta=600)
    assert parse_schedule(schedule_bytes(a, 42)) == (2**40 + 3, 600, CHAIN_N, 42)
    assert parse_schedule(commitment_fields(a, 7, ZERO32, ZERO32)[1][1])[3] == 7
    one = schedule_bytes(a, 1)
    for bad in (b"", b"ll2;" + bytes(20), one[:-1], one + b"x", "ll1;"):
        with pytest.raises(ValueError):
            parse_schedule(bad)
