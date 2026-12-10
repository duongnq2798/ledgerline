import math

from ledgerline.sim.experiments import (
    TAU_FLOOR,
    identity_false_links,
    markdown,
    null_llr,
    operator_share,
    operator_world,
    rank_swaps,
)


def test_null_is_seeded_and_floored():
    a = null_llr(worlds=2, rounds=5, miners=4)
    assert a == null_llr(worlds=2, rounds=5, miners=4)
    assert a["pairs"] == 2 * 6 and a["tau"] >= round(TAU_FLOOR, 6)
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
    assert cal["worlds"] == 1 and cal["tau"] >= round(TAU_FLOOR, 6)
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
