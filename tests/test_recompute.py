"""recompute's log checks on hand-built logs (the e2e replays are in test_mechanism_e2e.py)."""

import copy

import pytest

from ledgerline.recompute import completeness
from ledgerline.validator.query import is_miner


def res(*docs):
    return [{"doc_id": d} for d in docs]


BASE = {
    "version": "ll-round/3",
    "validator": {"hotkey": "vali", "uid": 0},
    "exclude_hotkeys": ["old"],
    "registered": ["a", "b", "old", "vali"],
    "docs": [{"doc_id": "d1"}, {"doc_id": "d2"}],
    "baseline": res("d1", "d2"),
    "miners": [{"hotkey": "a", "uid": 2, "results": res("d1", "d2")},
               {"hotkey": "b", "uid": 3, "results": res("d2", "d1")}],
}


def check(edit=None):
    lg = copy.deepcopy(BASE)
    if edit:
        edit(lg)
    return completeness(lg)


def miner(lg, hk):
    return next(m for m in lg["miners"] if m["hotkey"] == hk)


def test_a_complete_round_is_ok():
    ok, detail = check()
    assert ok is True and "2 miners x 2 documents" in detail


@pytest.mark.parametrize(("edit", "text"), [
    (lambda lg: miner(lg, "b").update(results=res("d1")), "b: missing ['d2']"),
    (lambda lg: miner(lg, "b").update(results=res("d1", "d2", "d1")), "b: twice ['d1']"),
    (lambda lg: miner(lg, "b").update(results=res("d1", "d2", "d9")), "b: unknown ['d9']"),
    (lambda lg: lg.update(baseline=res("d2")), "the baseline: missing ['d1']"),
    # the validator holds uid 0, so a registered miner it did not query was dropped
    (lambda lg: lg["registered"].append("c"), "registered but not queried: ['c']"),
    # two unqueried hotkeys: at most one of them can hold uid 0
    (lambda lg: (lg["validator"].update(uid=1), lg["registered"].extend(["c", "owner"])),
     "registered but not queried: ['c', 'owner']"),
    (lambda lg: lg["miners"].append({"hotkey": "x", "uid": 5, "results": res("d1", "d2")}),
     "queried but not registered: ['x']"),
    (lambda lg: miner(lg, "b").update(hotkey="old"), "queried but never a miner: ['old']"),
    (lambda lg: (miner(lg, "b").update(hotkey="vali"), lg["validator"].update(uid=3)),
     "queried but never a miner: ['vali']"),
    (lambda lg: (miner(lg, "b").update(uid=0), lg["validator"].update(uid=1)),
     "queried but never a miner: ['b']"),
])
def test_a_violation_fails(edit, text):
    ok, detail = check(edit)
    assert ok is False and text in detail


def test_one_unqueried_hotkey_that_may_hold_uid_0_is_a_skip():
    """The log lists registered hotkeys, not their uids: one unqueried hotkey is the owner
    (uid 0, never queried) or a dropped miner, and the log cannot tell which."""
    ok, detail = check(lambda lg: (lg["validator"].update(uid=1),
                                   lg["registered"].append("owner")))
    assert ok is None and "'owner'" in detail and "uid" in detail


def test_ll_round_2_logs_check_the_documents_and_skip_the_queried_set():
    ok, detail = check(lambda lg: (lg.update(version="ll-round/2"), lg.pop("registered")))
    assert ok is None and "ll-round/2" in detail and "2 miners x 2 documents" in detail
    ok, detail = check(lambda lg: (lg.update(version="ll-round/2"), lg.pop("registered"),
                                   miner(lg, "a").update(results=res("d1"))))
    assert ok is False and "a: missing ['d2']" in detail


def test_the_miner_predicate_is_the_validators():
    assert is_miner(2, "a", "vali", frozenset())
    assert not is_miner(0, "a", "vali", frozenset())
    assert not is_miner(2, "vali", "vali", frozenset())
    assert not is_miner(2, "a", "vali", frozenset({"a"}))
