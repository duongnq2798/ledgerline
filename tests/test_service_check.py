import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import service_check as sc

DOCS = sc.plan(24)


def test_every_receipt_prints_a_charge_and_all_tiers_and_currencies_appear():
    truths = [td.truth for td in DOCS]
    assert len(truths) == 24 and all(t["service_charge"] for t in truths)
    assert {t["currency"] for t in truths} == {"VND", "USD"}
    assert sorted({td.plan.tier for td in DOCS}) == ["camera", "clean", "hard", "scan"]
    assert [td.truth for td in sc.plan(24)] == truths


def folded(t):
    return {**t, "service_charge": None, "tax_total": (t["tax_total"] or 0) + t["service_charge"]}


def test_perfect_miners_pass():
    r = sc.judge(DOCS, {n: [td.truth for td in DOCS] for n in ("a", "b")})
    assert r["miners"]["a"] == {"answered": 24, "service_charge": 24, "tax_total": 24}
    assert r["same_wrong_tax"] == {"a+b": 0} and r["pass"] is True


@pytest.mark.parametrize("n_bad,shared,passes", [(1, 1, True), (2, 2, False), (3, 3, False)])
def test_folding_the_charge_into_the_tax_is_counted(n_bad, shared, passes):
    bad = [folded(td.truth) if i < n_bad else td.truth for i, td in enumerate(DOCS)]
    r = sc.judge(DOCS, {"a": bad, "b": bad})
    assert r["miners"]["a"]["tax_total"] == 24 - n_bad
    assert r["same_wrong_tax"] == {"a+b": shared} and r["pass"] is passes


def test_a_missing_answer_is_neither_right_nor_a_shared_mistake():
    none = [None] * 3 + [td.truth for td in DOCS[3:]]
    r = sc.judge(DOCS, {"a": none, "b": none})
    assert r["miners"]["a"] == {"answered": 21, "service_charge": 21, "tax_total": 21}
    assert r["same_wrong_tax"] == {"a+b": 0} and r["pass"] is False


def test_the_check_needs_two_miners_to_pass():
    perfect = [td.truth for td in DOCS]
    assert sc.judge(DOCS, {})["pass"] is False
    assert sc.judge(DOCS, {"a": perfect})["pass"] is False


def test_a_second_attempt_draws_new_receipts_and_the_first_stays_as_measured():
    first, second = sc.plan(sc.N), sc.plan(sc.N, 2)
    assert [t.truth for t in sc.plan(sc.N, 1)] == [t.truth for t in first]
    assert first[3].truth["service_charge"] == 3616  # docs/evidence/service-charge, receipt 3
    seen = {t.plan.seed for t in first}
    assert len(second) == sc.N and not any(t.plan.seed in seen for t in second)
    assert [t.plan.tier for t in second] == [t.plan.tier for t in first]
