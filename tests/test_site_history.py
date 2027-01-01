import json

import pytest

from scripts.site_history import OUT, RETIRED, ROLES, build_history, round_row

ROLES_MAP = {"H": "honest VLM", "C": "exact copy", "F": "floor: random"}


def _log(formula="v1", **weights):
    miners = [("H", 11, [1.0, 0.5]), ("C", 8, [1.0, 0.5]), ("F", 4, [0.0, 0.0]),
              ("O", 14, [0.25, 0.75])]
    return {
        "formula": formula, "skills": {"H": 0.91234, "O": 0.5},
        "baseline": [{"score": 0.2}, {"score": 0.4}],
        "clusters": {"clusters": [["C", "H"], ["F"]]},
        "payout": {"weights": weights or {"H": 0.3, "C": 0.3, "O": 0.4}},
        "miners": [{"hotkey": h, "uid": u, "results": [{"score": s, "reason": "" if s else "http_500"} for s in scores]}
                   for h, u, scores in miners],
    }


def test_a_cluster_is_counted_once_under_its_honest_member():
    row = round_row(_log(), ROLES_MAP)
    assert row["miners"] == {"H": (11, 750, 9123, 6000), "O": (14, 500, 5000, 4000)}
    assert (row["base"], row["asked"], row["answers"]) == (300, 8, 6)


def test_history_has_null_where_a_miner_was_not_there():
    second = _log("v2")
    second["miners"] = second["miners"][:3]
    rows = {7: round_row(_log(), ROLES_MAP), 8: round_row(second, ROLES_MAP)}
    got = build_history(rows, ROLES_MAP)
    assert (got["from"], got["to"], got["asked"], got["answers"]) == (7, 8, 14, 10)
    assert got["formulas"] == [[7, "v1"], [8, "v2"]]
    assert [(m["uid"], m["role"], m["score"]) for m in got["miners"]] == [
        (11, "honest VLM", [750, 750]), (14, None, [500, None])]


def test_a_copy_that_is_not_linked_yet_still_counts_under_its_original():
    log = _log()
    log["clusters"] = None  # the first formula had none
    assert round_row(log, ROLES_MAP)["miners"]["H"][3] == 6000


def test_no_lines_while_our_first_miners_ran():
    log = _log()
    log["miners"][3]["hotkey"] = min(RETIRED)
    row = round_row(log, ROLES_MAP)
    assert (row["miners"], row["asked"]) == ({}, 8)


def test_a_round_that_was_never_published_is_a_hole_not_a_guess():
    row = round_row(_log(), ROLES_MAP)
    got = build_history({7: row, 9: row}, ROLES_MAP)
    assert (got["from"], got["to"], got["base"]) == (7, 9, [300, None, 300])
    assert [m["score"] for m in got["miners"]] == [[750, None, 750], [500, None, 500]]
    with pytest.raises(ValueError):
        build_history({}, ROLES_MAP)


def test_the_committed_file_draws_none_of_our_own_miners_as_outside():
    roles = json.loads(ROLES.read_text(encoding="utf-8"))
    history = json.loads(OUT.read_text(encoding="utf-8"))
    outside = {m["hotkey"] for m in history["miners"] if m["role"] is None}
    assert not outside & (set(roles) | RETIRED)
