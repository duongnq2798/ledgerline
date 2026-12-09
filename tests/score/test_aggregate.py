import pytest

from ledgerline.score.aggregate import (ScoreState, forget, from_dict, latency_multiplier, skill,
                                        skills, state_hash, to_dict, update_round)


def run(state, rounds, *, photo=None, lat=1.0, base=0.5):
    """rounds: list of miner 'a' syn scores, one per round."""
    for x in rounds:
        ms = {"a": {"syn": [x]}}
        bs = {"syn": [base]}
        if photo is not None:
            ms["a"]["photo"] = [photo]
            bs["photo"] = [base]
        update_round(state, ms, {"a": [lat]}, bs)
    return state


def test_first_round_sets_ema_exactly():
    s = run(ScoreState(), [0.8])
    assert s.miners["a"].ema["syn"] == 0.8 and s.miners["a"].n["syn"] == 1


def test_warmup_is_running_mean():
    s = run(ScoreState(), [1.0, 0.0, 1.0, 0.0])
    assert s.miners["a"].ema["syn"] == pytest.approx(0.5)


def test_alpha_floor_after_ten_rounds():
    s = run(ScoreState(), [0.0] * 10 + [1.0])
    assert s.miners["a"].ema["syn"] == pytest.approx(0.1)


def test_skill_is_baseline_relative():
    assert skill(run(ScoreState(), [0.8], base=0.6), "a") == pytest.approx(0.5)


def test_skill_floor():
    assert skill(run(ScoreState(), [0.505], base=0.5), "a") == 0.0
    assert skill(run(ScoreState(), [0.52], base=0.5), "a") == pytest.approx(0.04)


def test_below_baseline_is_zero():
    assert skill(run(ScoreState(), [0.3], base=0.5), "a") == 0.0


def test_perfect_baseline_gives_zero_not_crash():
    assert skill(run(ScoreState(), [1.0], base=1.0), "a") == 0.0


def test_v2_formula_needs_photo():
    s = run(ScoreState(formula="v2-syn-photo"), [0.9])
    assert skill(s, "a") == 0.0
    s = run(ScoreState(formula="v2-syn-photo"), [0.9], photo=0.7)
    assert skill(s, "a") == pytest.approx(0.8**0.7 * 0.4**0.3)


def test_v1_ignores_photo():
    s = run(ScoreState(), [0.9], photo=0.0)
    assert skill(s, "a") == pytest.approx(0.8)


@pytest.mark.parametrize("lat,mult", [(3, 1.0), (8, 1.0), (14, 0.975), (20, 0.95), (45, 0.95)])
def test_latency_multiplier(lat, mult):
    s = run(ScoreState(), [0.9], lat=lat)
    assert latency_multiplier(s.miners["a"]) == pytest.approx(mult)


def test_latency_window_keeps_last_20_rounds():
    s = run(ScoreState(), [0.9] * 5, lat=60.0)
    s = run(s, [0.9] * 20, lat=1.0)
    assert len(s.miners["a"].latencies) == 20
    assert latency_multiplier(s.miners["a"]) == 1.0


def test_unqueried_hotkey_untouched_and_unknown_is_zero():
    s = run(ScoreState(), [0.9])
    update_round(s, {}, {}, {"syn": [0.5]})
    assert s.miners["a"].n["syn"] == 1
    assert skill(s, "nobody") == 0.0


def test_forget():
    s = run(ScoreState(), [0.9])
    forget(s, "a")
    assert skills(s) == {}


def test_round_trip_and_hash():
    s = run(ScoreState(), [0.9, 0.7])
    d = to_dict(s)
    assert to_dict(from_dict(d)) == d and state_hash(from_dict(d)) == state_hash(s)
    h = state_hash(s)
    run(s, [0.1])
    assert state_hash(s) != h
