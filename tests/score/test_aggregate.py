import pytest

from ledgerline.score.aggregate import (
    ScoreState,
    forget,
    from_dict,
    latency_multiplier,
    skill,
    skills,
    state_hash,
    to_dict,
    update_round,
)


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


NAN, INF = float("nan"), float("inf")


@pytest.mark.parametrize("lat", [NAN, INF, -1.0])
def test_update_round_rejects_bad_latency(lat):
    with pytest.raises(ValueError):
        update_round(ScoreState(), {"a": {"syn": [0.5]}}, {"a": [lat]}, {"syn": [0.5]})


@pytest.mark.parametrize("bad", [NAN, INF, -0.1, 1.1])
def test_update_round_rejects_bad_scores(bad):
    with pytest.raises(ValueError):
        update_round(ScoreState(), {"a": {"syn": [bad]}}, {}, {"syn": [0.5]})
    with pytest.raises(ValueError):
        update_round(ScoreState(), {}, {}, {"syn": [bad]})


def test_update_round_rejection_leaves_state_untouched():
    s = ScoreState()
    with pytest.raises(ValueError):
        update_round(s, {"a": {"syn": [0.5]}}, {"a": [NAN]}, {"syn": [0.5]})
    assert s.miners == {} and s.baseline.n == {}


def _good():
    return to_dict(run(ScoreState(), [0.9, 0.7]))


def _mut(f):
    d = _good()
    f(d)
    return d


@pytest.mark.parametrize("bad", [
    None, [], "x",
    _mut(lambda d: d.pop("formula")),
    _mut(lambda d: d.pop("miners")),
    _mut(lambda d: d["baseline"].pop("ema")),
    _mut(lambda d: d.update(formula="nope")),
    _mut(lambda d: d["miners"]["a"]["ema"].update(syn=INF)),
    _mut(lambda d: d["miners"]["a"]["ema"].update(syn=NAN)),
    _mut(lambda d: d["miners"]["a"]["ema"].update(syn=1e9)),
    _mut(lambda d: d["miners"]["a"]["ema"].update(syn="0.5")),
    _mut(lambda d: d["baseline"]["ema"].update(syn=-0.1)),
    _mut(lambda d: d["miners"]["a"]["n"].update(syn=0)),
    _mut(lambda d: d["miners"]["a"]["n"].update(syn=-3)),
    _mut(lambda d: d["miners"]["a"]["n"].update(syn=True)),
    _mut(lambda d: d["miners"]["a"]["n"].update(syn=1.0)),
    _mut(lambda d: d["miners"]["a"].update(latencies=[[NAN]])),
    _mut(lambda d: d["miners"]["a"].update(latencies=[[-5.0]])),
    _mut(lambda d: d["miners"]["a"].update(latencies=[[INF]])),
    _mut(lambda d: d["miners"]["a"].update(latencies=[1.0])),
    _mut(lambda d: d.update(miners=[])),
])
def test_from_dict_rejects_invalid(bad):
    with pytest.raises(ValueError):
        from_dict(bad)


def test_valid_round_trip_hash_unchanged_and_skill_finite():
    s = run(ScoreState(), [0.9, 0.7])
    s2 = from_dict(to_dict(s))
    assert state_hash(s2) == state_hash(s)
    assert skills(s2) == skills(s)


# -- Plan 3 formulas ------------------------------------------------------------------------


def test_v3_formula_is_known():
    d = to_dict(run(ScoreState(), [0.8]))
    d["formula"] = "v3-syn-hard"
    assert from_dict(d).formula == "v3-syn-hard"


# -- Plan 3: incumbent in the score state ---------------------------------------------------


def test_incumbent_round_trips_and_absent_means_none():
    s = run(ScoreState(), [0.8])
    before = to_dict(s)
    assert "incumbent" not in before  # v1-syn state bytes (and hashes) are unchanged
    assert from_dict(before).incumbent is None
    s.incumbent = "5Hk"
    d = to_dict(s)
    assert d["incumbent"] == "5Hk" and from_dict(d).incumbent == "5Hk"
    assert state_hash(s) != state_hash(from_dict(before))


@pytest.mark.parametrize("bad", ["", 3, ["x"]])
def test_bad_incumbent_is_rejected(bad):
    d = to_dict(run(ScoreState(), [0.8]))
    d["incumbent"] = bad
    with pytest.raises(ValueError, match="incumbent"):
        from_dict(d)


# -- Plan 3: v4 ------------------------------------------------------------------------------


def test_v4_formula_is_known():
    d = to_dict(run(ScoreState(), [0.8]))
    d["formula"] = "v4-syn-llr"
    assert from_dict(d).formula == "v4-syn-llr"
