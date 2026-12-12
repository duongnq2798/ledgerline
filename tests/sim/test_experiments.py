import math

from ledgerline.sim.experiments import (
    OPERATOR_ERROR,
    STRATEGY_NOISE,
    TAU_FLOOR,
    identity_false_links,
    markdown,
    near_perfect,
    null_llr,
    operator_links,
    operator_share,
    operator_world,
    rank_swaps,
)


def test_null_is_seeded_and_floored():
    a = null_llr(worlds=2, rounds=5, miners=4)
    assert a == null_llr(worlds=2, rounds=5, miners=4)
    assert a["pairs"] == 2 * 6 and a["tau"] >= TAU_FLOOR
    assert a["formula"] == "v4-syn-llr" and a["ip_bonus_included"] is True


def test_exact_copies_gain_nothing_once_clustered():
    """Exact copies draw no randomness, so k = 1 and k = 4 see the same world: a cluster is
    paid exactly what its best member alone would be."""
    one = operator_share("exact", 1, "v3-syn-hard", seeds=1, rounds=30, last=3)
    four = operator_share("exact", 4, "v3-syn-hard", seeds=1, rounds=30, last=3)
    assert math.isclose(one, four, rel_tol=0, abs_tol=1e-12)
    assert operator_share("exact", 4, "v1-syn", seeds=1, rounds=30, last=3) > one


def test_partition_pays_less_than_running_one_miner():
    one = operator_share("exact", 1, "v3-syn-hard", seeds=1, rounds=30, last=3)
    assert operator_share("partition", 2, "v3-syn-hard", seeds=1, rounds=30, last=3) < one


def test_operator_world_layout():
    ms = operator_world("partition", 3)
    assert [m.hotkey for m in ms if m.hotkey.startswith("op")] == ["op-src", "op0", "op1", "op2"]
    assert not ms[6].registered and {m.ip for m in ms[7:]} == {"10.9.9.9"}


def test_rank_swaps_and_identity_rows_are_bounded():
    r = rank_swaps(0.01, 2.0, seeds=1, rounds=56)
    assert 0.0 <= r["swaps_per_100"] <= 100.0 and 1 <= r["rounds_to_b"] <= 56
    assert rank_swaps(0.0, 0.0, seeds=1, rounds=20, gap=0.06)["rounds_to_b"] < 20
    fl = identity_false_links(errors=(0.0, 0.3), seeds=2, rounds=3)
    assert fl == {"0": 1.0, "0.3": 0.0}  # perfect miners are indistinguishable from copies


def test_markdown_has_every_row():
    res = {"ks": [1, 2], "formulas": ["v1-syn"], "seeds": 1,
           "operator_share": {f"{s}/{k}/v1-syn": 0.5 for s in ("exact", "perturb", "partition")
                              for k in (1, 2)},
           "rank_swaps_equal": {"x": {"swaps_per_100": 1.0, "rounds_to_b": 2.0}},
           "rank_swaps_gap_0.02": {"x": {"swaps_per_100": 1.0, "rounds_to_b": 2.0}},
           "identity_false_links": {"0.01": 0.25}}
    md = markdown(res)
    assert md.count("| exact |") == 2 and "| partition | 2 | 0.500 |" in md
    assert "| 0.01 | 0.25 |" in md and "do not edit by hand" in md


def test_sim_cli_writes_calibration_and_tables(tmp_path, monkeypatch, capsys):
    import json

    import ledgerline.sim.experiments as ex
    from ledgerline.cli import main

    out = tmp_path / "cal.json"
    assert main(["sim", "calibrate", "--worlds", "1", "--out", str(out)]) == 0
    cal = json.loads(out.read_text())
    assert cal["worlds"] == 1 and cal["tau"] >= TAU_FLOOR
    assert "honest pairs" in capsys.readouterr().out
    fake = {"ks": [1], "formulas": ["v1-syn"], "seeds": 1,
            "operator_share": {f"{s}/1/v1-syn": 0.5 for s in ("exact", "perturb", "partition")},
            "rank_swaps_equal": {}, "rank_swaps_gap_0.02": {}, "identity_false_links": {}}
    monkeypatch.setattr(ex, "experiments", lambda quick: fake)
    assert main(["sim", "experiments", "--quick", "--out", str(tmp_path / "sim")]) == 0
    assert json.loads((tmp_path / "sim" / "results.json").read_text()) == fake
    assert (tmp_path / "sim" / "results.md").read_text().startswith("# Ledgerline mechanism")


# -- Plan 3: v4-syn-llr ----------------------------------------------------------------------


def test_v4_perturbing_copies_gain_nothing():
    """The §13 claim behind v4: with common random numbers, an operator adding perturbing
    copies is paid exactly what its single best hotkey earns (they are linked and split)."""
    one = operator_share("exact", 1, "v4-syn-llr", seeds=1, rounds=30, last=3)
    assert operator_share("perturb", 4, "v4-syn-llr", seeds=1, rounds=30, last=3) == one
    assert operator_share("perturb", 4, "v3-syn-hard", seeds=1, rounds=30, last=3) > one


# -- Plan 7: near-perfect operator rows ------------------------------------------------------


def test_near_perfect_rows_are_shaped_and_seeded():
    """Quick mode: k in {1, 4}, one seed. Every (error, strategy, k) has a share under each
    formula and, under v4-syn-llr, the operator's clustering; a row recomputes exactly."""
    res = near_perfect(quick=True)
    assert res["ks"] == [1, 4] and res["errors"] == ["0.005", "0.002"]
    assert res["noise"] == {"perturb": 0.03, "blank": 0.2}
    keys = {f"{e}/{st}/{k}" for e in res["errors"] for st in ("perturb", "blank")
            for k in res["ks"]}
    fs = ("v1-syn", "v3-syn-hard", "v4-syn-llr")
    assert set(res["operator_share"]) == {f"{x}/{f}" for x in keys for f in fs}
    assert set(res["operator_links_v4"]) == keys
    for x in keys:
        ln = res["operator_links_v4"][x]
        k = int(x.split("/")[2])
        assert 1.0 <= ln["clusters"] <= k and ln["kinds"] in ("none", "llr", "identity",
                                                               "identity+llr")
        if k == 1:
            assert ln == {"clusters": 1.0, "kinds": "none"}
    # alone, the operator is paid the same whatever its copies would have done
    for e in res["errors"]:
        for f in fs:
            assert res["operator_share"][f"{e}/perturb/1/{f}"] == \
                res["operator_share"][f"{e}/blank/1/{f}"]
    again = operator_share("blank", 4, "v4-syn-llr", seeds=1, op_error=0.002)
    assert round(again, 4) == res["operator_share"]["0.002/blank/4/v4-syn-llr"]


def test_near_perfect_copies_are_not_linked_and_gain():
    """The stated limit: at operator error 0.002 the LLR sees too few wrong values of the
    source, so four blanking copies stay four clusters and take more than the operator alone."""
    links = operator_links("blank", 4, "v4-syn-llr", seeds=1, rounds=30, last=3,
                           op_error=0.002)
    assert links == {"clusters": 4.0, "kinds": "none"}
    alone = operator_share("blank", 1, "v4-syn-llr", seeds=1, rounds=30, last=3,
                           op_error=0.002)
    assert operator_share("blank", 4, "v4-syn-llr", seeds=1, rounds=30, last=3,
                          op_error=0.002) > alone


def test_default_operator_is_the_published_table_operator():
    """The 0.03 rows are unchanged: the default operator error and perturb rate are the ones
    the operator-share table was generated with."""
    assert OPERATOR_ERROR == 0.03 and STRATEGY_NOISE["perturb"] == 0.03
    ms = operator_world("perturb", 2)
    assert ms[6].error == 0.03 and ms[7].noise == 0.03
    assert operator_share("perturb", 2, "v4-syn-llr", seeds=1, rounds=30, last=3) == \
        operator_share("perturb", 2, "v4-syn-llr", seeds=1, rounds=30, last=3, op_error=0.03)


def test_blank_rate_is_the_live_noisy_rate():
    from ledgerline.miner.backends.adversarial import NOISY_RATE

    assert STRATEGY_NOISE["blank"] == NOISY_RATE


def test_markdown_states_the_near_perfect_limit():
    np_ = {"ks": [1, 4], "errors": ["0.005"], "noise": {"perturb": 0.03, "blank": 0.2},
           "operator_share": {f"0.005/{st}/{k}/v4-syn-llr": 0.5 for st in ("perturb", "blank")
                              for k in (1, 4)},
           "operator_links_v4": {f"0.005/{st}/{k}": {"clusters": float(k), "kinds": "none"}
                                 for st in ("perturb", "blank") for k in (1, 4)}}
    res = {"ks": [1], "formulas": ["v4-syn-llr"], "seeds": 1,
           "operator_share": {f"{s}/1/v4-syn-llr": 0.5 for s in ("exact", "perturb", "partition")},
           "rank_swaps_equal": {}, "rank_swaps_gap_0.02": {}, "identity_false_links": {}}
    without = markdown(res)
    assert "near-perfect" not in without
    md = markdown({**res, "near_perfect": np_})
    assert md.startswith(without.rstrip("\n"))  # the section is only appended
    assert "## Limit: copies of a near-perfect miner" in md
    assert "| 0.005 | blank | 4 | 0.500 | 4.0 | none |" in md
    assert "on 20% of documents" in md and "docs/evidence/plan7/replay.md" in md


def test_replay_numbers_in_the_limit_section_are_in_the_replay_evidence():
    """The replay lines of the near-perfect section are fixed text: every number in them must
    appear in docs/evidence/plan7/replay.md, so a re-run of the replay cannot leave them stale."""
    import re
    from pathlib import Path

    import ledgerline.sim.experiments as ex

    np_ = {"ks": [1], "errors": ["0.005"], "noise": {"perturb": 0.03, "blank": 0.2},
           "operator_share": {f"0.005/{st}/1/v4-syn-llr": 0.5 for st in ("perturb", "blank")},
           "operator_links_v4": {}}
    lines = ex._near_perfect_markdown(np_, ["v4-syn-llr"])
    start = next(n for n, line in enumerate(lines) if ex.REPLAY in line)
    replay_text = "\n".join(lines[start:])
    evidence = (Path(__file__).resolve().parents[2] / ex.REPLAY).read_text(encoding="utf-8")
    numbers = set(re.findall(r"\d+(?:\.\d+)?", replay_text.replace(ex.REPLAY, "")))
    assert {"321", "400", "0.802", "78.36", "95", "6.908", "0.52", "46"} <= numbers
    missing = [x for x in sorted(numbers)
               if not re.search(rf"(?<![\d.]){re.escape(x)}(?![\d]|\.\d)", evidence)]
    assert missing == []
