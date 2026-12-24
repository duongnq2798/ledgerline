"""The load benchmark's made-up miners: valid, wrong as often as asked, the same every time."""

import random

from ledgerline.gen.augment import ALL_TIERS
from ledgerline.gen.round import FAMILIES_V2, build_truth, plan_round
from ledgerline.schemas import validate
from ledgerline.score.document import score_document
from scripts import scale_bench as sb


def _truths():
    for seed in range(12):
        for plan in plan_round(bytes([seed]) * 32, 8, ALL_TIERS, FAMILIES_V2):
            yield plan.schema_id, build_truth(plan).truth


def test_answers_are_valid_and_wrong_as_often_as_asked():
    truths = list(_truths())
    for rate, lo, hi in ((0.0, 1.0, 1.0), (0.1, 0.8, 0.99), (1.0, 0.0, 0.6)):
        scores = []
        for n, (sid, truth) in enumerate(truths):
            got = sb.answer(sid, truth, rate, random.Random(n))
            assert validate(sid, got) == []
            scores.append(score_document(sid, truth, got).doc_acc)
        assert lo <= sum(scores) / len(scores) <= hi, (rate, sum(scores) / len(scores))


def test_the_window_is_as_wrong_as_the_live_one():
    obs = [o for i in range(1, 7) for o in sb.window_round((i, 1, [f"h{n}" for n in range(16)]))[1]]
    assert abs(sb.wrong_per_field(obs) - sb.WRONG_LIVE) < 0.04


def test_window_is_deterministic_and_covers_every_miner():
    hotkeys = [f"h{i}" for i in range(5)]
    i, obs = sb.window_round((3, 1, hotkeys))
    assert (i, obs) == sb.window_round((3, 1, hotkeys))
    assert i == 3 and len(obs) == 8
    for o in obs:
        assert list(o.scores) == list(o.fps) == list(o.values) == list(o.errors) == hotkeys
        assert all(len(v) == len(o.fields) for v in o.values.values())
        assert all((o.scores[h] < 1.0) == any(o.errors[h]) for h in hotkeys)


def test_each_miner_has_its_own_address_and_a_wait_in_range():
    assert len({sb.address(i) for i in range(1000)}) == 1000
    lo, hi = sb.WAIT_S
    assert sb.wait_s("0" * 32) == lo and lo < sb.wait_s("8" + "0" * 31) < sb.wait_s("f" * 32) < hi
