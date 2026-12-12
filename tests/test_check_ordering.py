# tests/test_check_ordering.py
# ruff: noqa: C408  (dict(a=...) keeps skill tables readable and the brief tests verbatim)
import copy
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "check_ordering", Path(__file__).resolve().parents[1] / "scripts" / "check_ordering.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

ROLES = {"a": "vlm", "b": "vlm-b", "c": "baseline", "d": "random", "e": "prior",
         "f": "oversize", "g": "copy", "h": "perturb"}


# Plan 3: the copies (g copy, h perturb) share the vlm miner's (a) cluster and split its weight.
CLUSTERED = {
    "formula": "v3-syn-hard",
    "clusters": {"clusters": [["a", "g", "h"], ["b"], ["c"], ["d"], ["e"], ["f"]], "links": []},
    "payout": {"weights": {"a": 0.2, "g": 0.2, "h": 0.2, "b": 0.4, "c": 0.0, "d": 0.0, "e": 0.0,
                           "f": 0.0}, "top": ["a", "g", "h"], "incumbent": "a", "challenge": None},
}


def log(mech=CLUSTERED, **sk):
    return {"round": 7, "skills": sk, **copy.deepcopy(mech)}


def test_expected_ordering_passes():
    sk = dict(a=0.40, b=0.35, c=0.0, d=0.0, e=0.01, f=0.0, g=0.40, h=0.39)
    assert mod.check(log(**sk), ROLES) == []


def test_violations_are_named():
    sk = dict(a=0.40, b=0.35, c=0.0, d=0.5, e=0.0, f=0.1, g=0.20, h=0.40)
    lg = log(**sk)
    lg["clusters"]["clusters"] = [["a", "h"], ["b"], ["c"], ["d"], ["e"], ["f"], ["g"]]
    v = mod.check(lg, ROLES)
    assert any("E2" in x and "random" in x for x in v)
    assert any("E3" in x for x in v)
    assert any("E4" in x and "copy" in x for x in v)


def test_no_honest_skill_fails_e1():
    assert any("E1" in x for x in mod.check(log(a=0.0, b=0.0), {"a": "vlm", "b": "vlm-b"}))


import gzip
import json

import pytest

GOOD = dict(a=0.40, b=0.35, c=0.0, d=0.0, e=0.01, f=0.0, g=0.40, h=0.39)


def sk_with(**over):
    return {**GOOD, **over}


def test_e4_holds_when_copies_are_clustered_and_split():
    assert mod.check(log(**GOOD), ROLES) == []


def test_e4_unequal_split_is_a_violation():
    lg = log(**GOOD)
    lg["payout"]["weights"]["g"] = 0.25
    assert any("E4" in x and "not paid equally" in x for x in mod.check(lg, ROLES))


def test_e4_not_evaluated_without_clusters():
    plan2 = {"formula": "v1-syn", "clusters": None, "payout": None}
    assert mod.check(log(mech=plan2, **GOOD), ROLES) == [
        "E4: not evaluated: formula v1-syn has no clusters"]
    assert mod.check({"round": 7, "skills": GOOD}, ROLES) == [  # an ll-round/2 log
        "E4: not evaluated: formula ? has no clusters"]


def test_e5_honest_miners_in_one_cluster():
    lg = log(**GOOD)
    lg["clusters"]["clusters"] = [["a", "b", "g", "h"], ["c"], ["d"], ["e"], ["f"]]
    lg["payout"]["weights"].update(a=0.25, b=0.25, g=0.25, h=0.25)
    assert mod.check(lg, ROLES) == ["E5: honest miners a and b share a cluster"]


def test_malformed_clusters_are_input_errors():
    for bad in ({"clusters": "x"}, {"clusters": [["a", 3]]}, "x"):
        lg = log(**GOOD)
        lg["clusters"] = bad
        with pytest.raises(mod.InputError):
            mod.check(lg, ROLES)
    lg = log(**GOOD)
    lg["payout"] = {"weights": {"a": "x"}}
    with pytest.raises(mod.InputError):
        mod.check(lg, ROLES)


@pytest.mark.parametrize("hk", ["c", "e", "f", "d"])
def test_e2_each_floor_role(hk):
    v = mod.check(log(**sk_with(**{hk: 0.9})), ROLES)
    assert any(x.startswith("E2") for x in v)


def test_e2_equality_boundary_is_violation():
    # lowest positive honest skill is b = 0.35; equal must fail, just below must pass
    assert any("E2" in x for x in mod.check(log(**sk_with(d=0.35)), ROLES))
    assert not any("E2" in x for x in mod.check(log(**sk_with(d=0.34)), ROLES))


def test_perturb_outside_the_vlm_cluster_fails_e4():
    lg = log(**GOOD)
    lg["clusters"]["clusters"] = [["a", "g"], ["h"], ["b"], ["c"], ["d"], ["e"], ["f"]]
    assert any("E4" in x and "perturb" in x for x in mod.check(lg, ROLES))


def test_vlm_zero_with_vlm_b_positive():
    # clusters come from answers, not skill: E4 is still evaluated and holds
    assert mod.check(log(**sk_with(a=0.0)), ROLES) == []


def test_vacuous_ok_is_not_ok():
    v = mod.check(log(a=0.4, c=0.0), {"a": "vlm-b", "c": "copy"})
    assert v
    assert any("E4" in x and "not evaluated" in x for x in v)
    assert any("no vlm miners" in x for x in v)
    assert any("no random miners" in x for x in v)
    assert any("no oversize miners" in x for x in v)


def test_unknown_role_and_bad_skill_are_errors():
    for roles, sk in [
        ({"a": "wizard"}, {"a": 0.1}),
        ({"a": ["x"]}, {"a": 0.1}),
        ({"a": "vlm"}, {"a": "x"}),
        ({"a": "vlm"}, {"a": float("nan")}),
        ({"a": "vlm"}, {"a": 10**400}),
        ({"a": "vlm"}, {"a": True}),
    ]:
        with pytest.raises(mod.InputError):
            mod.check({"round": 1, "skills": sk}, roles)
    with pytest.raises(mod.InputError):
        mod.check({"round": 1}, {"a": "vlm"})


def test_missing_hotkeys_are_notes_not_crashes():
    notes = mod.coverage_notes(log(a=0.4, zz=0.2), {"a": "vlm", "b": "vlm-b"})
    assert any("zz" in n and "not in roles" in n for n in notes)
    assert any("b" in n and "absent from the log" in n for n in notes)


def _publish(tmp_path, lg, raw=None):
    from ledgerline.validator.logs import write_log

    rounds = tmp_path / "rounds"
    write_log(rounds, lg)
    pub = tmp_path / "public" / "rounds"
    pub.mkdir(parents=True)
    for f in rounds.iterdir():
        (pub / f.name).write_bytes(f.read_bytes())
    if raw is not None:
        (pub / "round-000007.json.gz").write_bytes(raw)
    return tmp_path / "public"


def _lg(**sk):
    return {"round": 7, "end_block": 100, "skills": sk or GOOD, **copy.deepcopy(CLUSTERED)}


def _roles(tmp_path, data=ROLES):
    p = tmp_path / "roles.json"
    p.write_text(json.dumps(data) if not isinstance(data, str) else data)
    return p


def test_cli_ok_and_violation(tmp_path, capsys):
    pub = _publish(tmp_path, _lg())
    assert mod.main(["x", str(pub), str(_roles(tmp_path))]) == 0
    out = capsys.readouterr().out
    assert out.rstrip().endswith("OK") and "formula v3-syn-hard" in out
    assert "copy      g  skill=0.4000  cluster=#1 weight=0.200000" in out


def test_cli_e4_violation_exits_1(tmp_path, capsys):
    lg = _lg()
    lg["clusters"]["clusters"] = [["a", "h"], ["g"], ["b"], ["c"], ["d"], ["e"], ["f"]]
    pub = _publish(tmp_path, lg)
    assert mod.main(["x", str(pub), str(_roles(tmp_path))]) == 1
    assert "VIOLATION E4: copy g is not in the vlm cluster" in capsys.readouterr().out


def test_cli_vacuous_roles_exit_1(tmp_path):
    pub = _publish(tmp_path, _lg(a=0.4, c=0.0))
    assert mod.main(["x", str(pub), str(_roles(tmp_path, {"a": "vlm-b", "c": "copy"}))]) == 1


def test_cli_aggregate_error_is_prominent(tmp_path, capsys):
    lg = _lg(a=0.0, b=0.0)
    lg["aggregate_error"] = "boom"
    pub = _publish(tmp_path, lg)
    mod.main(["x", str(pub), str(_roles(tmp_path))])
    assert "aggregate_error" in capsys.readouterr().out


def test_cli_missing_skills_is_input_error(tmp_path, capsys):
    pub = _publish(tmp_path, {"round": 7, "end_block": 1})
    assert mod.main(["x", str(pub), str(_roles(tmp_path))]) == 2
    assert "skills" in capsys.readouterr().err


def test_cli_non_int_round_is_input_error(tmp_path, capsys):
    pub = _publish(tmp_path, {"round": "7", "end_block": 1, "skills": GOOD})
    assert mod.main(["x", str(pub), str(_roles(tmp_path))]) == 2
    assert "round" in capsys.readouterr().err


def _bad_cases(tmp_path):
    good = _publish(tmp_path / "g", _lg())
    yield "no args", ["x"], "usage"
    yield "no log", [str(tmp_path / "empty"), str(_roles(tmp_path))], "no published round"
    yield "bad json roles", [str(good), str(_roles(tmp_path, "{not json"))], "roles file"
    yield "unknown role", [str(good), str(_roles(tmp_path, {"a": "nope"}))], "unknown role"
    yield "list role", [str(good), str(_roles(tmp_path, {"a": ["x"]}))], "unknown role"
    yield "roles list", [str(good), str(_roles(tmp_path, "[1]"))], "JSON object"
    big = _publish(tmp_path / "i", _lg())
    (big / "rounds" / "index.json").write_text("5")
    yield "index int", [str(big), str(_roles(tmp_path))], "index.json"
    bad = _publish(tmp_path / "h", _lg(), raw=b"not gzip")
    yield "not gzip", [str(bad), str(_roles(tmp_path))], "cannot read"
    inf = _publish(tmp_path / "j", _lg(a=10**400))
    yield "huge skill", [str(inf), str(_roles(tmp_path))], "finite"
    bomb = _publish(tmp_path / "k", _lg(), raw=gzip.compress(b"0" * 2_000_000, mtime=0))
    yield "gzip bomb", [str(bomb), str(_roles(tmp_path))], "decompressed size cap"
    arr = _publish(tmp_path / "l", _lg(), raw=gzip.compress(b"[1]", mtime=0))
    yield "log not object", [str(arr), str(_roles(tmp_path))], "round log"


def test_cli_malformed_inputs_exit_2_without_traceback(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(mod, "MAX_DECOMPRESSED", 1_000_000)
    n = 0
    for name, args, expect in _bad_cases(tmp_path):
        capsys.readouterr()
        assert mod.main(["x", *args]) == 2, name
        cap = capsys.readouterr()
        assert "Traceback" not in cap.err + cap.out, name
        assert "error:" in cap.err or "usage" in cap.err, name
        assert expect in cap.err, (name, cap.err)
        n += 1
    assert n == 11


def test_cli_size_caps(tmp_path, capsys, monkeypatch):
    pub = _publish(tmp_path, _lg())
    monkeypatch.setattr(mod, "MAX_COMPRESSED", 10)
    assert mod.main(["x", str(pub), str(_roles(tmp_path))]) == 2
    assert "size cap" in capsys.readouterr().err
    monkeypatch.setattr(mod, "MAX_COMPRESSED", 10**6)
    monkeypatch.setattr(mod, "MAX_ROLES", 5)
    assert mod.main(["x", str(pub), str(_roles(tmp_path))]) == 2
    assert "size cap" in capsys.readouterr().err


def test_cli_catch_all(tmp_path, capsys, monkeypatch):
    pub = _publish(tmp_path, _lg())

    def boom(*_a, **_k):
        raise RuntimeError("kaput")

    monkeypatch.setattr(mod, "check", boom)
    assert mod.main(["x", str(pub), str(_roles(tmp_path))]) == 2
    assert "error: RuntimeError: kaput" in capsys.readouterr().err


def test_cli_non_ascii_hotkey_prints(tmp_path, capsys):
    lg = _lg(**{"h\u00e9": 0.5, **GOOD})
    pub = _publish(tmp_path, lg)
    mod.main(["x", str(pub), str(_roles(tmp_path))])
    assert "\\xe9" in capsys.readouterr().out
