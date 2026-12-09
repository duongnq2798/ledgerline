import math

import pytest

from ledgerline.score.weights import U16_MAX, pool_weights, quantize_u16


def test_cubic_proportionality():
    w = pool_weights({"a": 1.0, "b": 0.5})
    assert w["a"] / w["b"] == pytest.approx(8.0)
    assert math.fsum(w.values()) == pytest.approx(1.0)


def test_zero_skill_gets_zero():
    w = pool_weights({"a": 0.6, "b": 0.0})
    assert w == {"a": 1.0, "b": 0.0}


def test_all_zero():
    assert pool_weights({"a": 0.0, "b": 0.0}) == {"a": 0.0, "b": 0.0}
    assert pool_weights({}) == {}


def test_cluster_uses_max_and_splits_equally():
    w = pool_weights({"a": 0.9, "b": 0.3, "c": 0.9}, clusters=[{"a", "b"}])
    assert w["a"] == pytest.approx(0.25) and w["b"] == pytest.approx(0.25)
    assert w["c"] == pytest.approx(0.5)


def test_sybil_copies_gain_nothing():
    solo = pool_weights({"x": 0.8, "h": 0.8})["x"]
    split = pool_weights({"x1": 0.8, "x2": 0.8, "x3": 0.8, "h": 0.8}, clusters=[{"x1", "x2", "x3"}])
    assert split["x1"] + split["x2"] + split["x3"] == pytest.approx(solo)


def test_quantize_max_is_u16_max_and_order_kept():
    uids, q = quantize_u16([5, 2, 9], [0.2, 0.5, 0.3])
    assert uids == [5, 2, 9]
    assert q == [round(0.2 / 0.5 * U16_MAX), U16_MAX, round(0.3 / 0.5 * U16_MAX)]


def test_quantize_drops_zeros():
    assert quantize_u16([1, 2, 3], [1.0, 0.0, 1e-6]) == ([1], [U16_MAX])


def test_quantize_all_zero():
    assert quantize_u16([1, 2], [0.0, 0.0]) == ([], [])
    assert quantize_u16([], []) == ([], [])


@pytest.mark.parametrize("bad", [-0.1, float("nan"), float("inf")])
def test_quantize_rejects_bad_weights(bad):
    with pytest.raises(ValueError):
        quantize_u16([1, 2], [0.5, bad])


def test_quantize_length_mismatch():
    with pytest.raises(ValueError):
        quantize_u16([1, 2], [1.0])


@pytest.mark.parametrize("bad", [-0.1, float("nan"), float("inf")])
def test_pool_rejects_bad_skills(bad):
    with pytest.raises(ValueError):
        pool_weights({"a": 0.5, "b": bad})


def test_integer_power_is_exact_repeated_multiplication():
    from ledgerline.score.weights import pool_weights
    w = pool_weights({"a": 0.1, "b": 0.3})
    raw = [0.1 * 0.1 * 0.1, 0.3 * 0.3 * 0.3]
    assert w["a"] == raw[0] / (raw[0] + raw[1]) or abs(w["a"] - raw[0] / sum(raw)) < 1e-15
