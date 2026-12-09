# tests/test_check_ordering.py
# ruff: noqa: C408  (dict(a=...) keeps skill tables readable and the brief tests verbatim)
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "check_ordering", Path(__file__).resolve().parents[1] / "scripts" / "check_ordering.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

ROLES = {"a": "vlm", "b": "vlm-b", "c": "baseline", "d": "random", "e": "prior",
         "f": "oversize", "g": "copy", "h": "perturb"}


def log(**sk):
    return {"round": 7, "skills": sk}


def test_expected_ordering_passes():
    sk = dict(a=0.40, b=0.35, c=0.0, d=0.0, e=0.01, f=0.0, g=0.40, h=0.39)
    assert mod.check(log(**sk), ROLES) == []


def test_violations_are_named():
    sk = dict(a=0.40, b=0.35, c=0.0, d=0.5, e=0.0, f=0.1, g=0.20, h=0.40)
    v = mod.check(log(**sk), ROLES)
    assert any("E2" in x and "random" in x for x in v)
    assert any("E3" in x for x in v)
    assert any("E4" in x and "copy" in x for x in v)


def test_no_honest_skill_fails_e1():
    assert any("E1" in x for x in mod.check(log(a=0.0, b=0.0), {"a": "vlm", "b": "vlm-b"}))


def test_e4_message_marks_known_gap():
    sk = dict(a=0.40, b=0.35, c=0.0, d=0.0, e=0.01, f=0.0, g=0.10, h=0.39)
    v = [x for x in mod.check(log(**sk), ROLES) if "E4" in x]
    assert v and all("Plan 3" in x for x in v)


def test_unknown_role_and_bad_skill_are_errors():
    import pytest

    with pytest.raises(mod.InputError):
        mod.check(log(a=0.1), {"a": "wizard"})
    with pytest.raises(mod.InputError):
        mod.check(log(a="x"), {"a": "vlm"})
    with pytest.raises(mod.InputError):
        mod.check(log(a=float("nan")), {"a": "vlm"})


def test_missing_hotkeys_are_notes_not_crashes():
    notes = mod.coverage_notes(log(a=0.4, zz=0.2), {"a": "vlm", "b": "vlm-b"})
    assert any("zz" in n and "not in roles" in n for n in notes)
    assert any("b" in n and "absent from the log" in n for n in notes)


def _publish(tmp_path, lg):
    from ledgerline.validator.logs import write_log

    rounds = tmp_path / "rounds"
    write_log(rounds, lg)
    pub = tmp_path / "public" / "rounds"
    pub.mkdir(parents=True)
    for f in rounds.iterdir():
        (pub / f.name).write_bytes(f.read_bytes())
    return tmp_path / "public"


def test_cli_exit_codes(tmp_path, capsys):
    import json

    lg = {"round": 7, "end_block": 100, "skills": dict(a=0.4, b=0.35, c=0.0, d=0.0, e=0.01,
                                                     f=0.0, g=0.4, h=0.39)}
    pub = _publish(tmp_path, lg)
    roles = tmp_path / "roles.json"
    roles.write_text(json.dumps(ROLES))
    assert mod.main(["x", str(pub), str(roles)]) == 0
    roles.write_text("{not json")
    assert mod.main(["x", str(pub), str(roles)]) == 2
    roles.write_text(json.dumps({"a": "nope"}))
    assert mod.main(["x", str(pub), str(roles)]) == 2
    assert mod.main(["x", str(pub)]) == 2
    assert mod.main(["x", str(tmp_path / "empty"), str(roles)]) == 2
    out = capsys.readouterr().out + capsys.readouterr().err
    assert "Traceback" not in out


def test_cli_e4_violation_exits_1(tmp_path, capsys):
    import json

    lg = {"round": 7, "end_block": 100, "skills": dict(a=0.4, b=0.35, c=0.0, d=0.0, e=0.01,
                                                     f=0.0, g=0.1, h=0.39)}
    pub = _publish(tmp_path, lg)
    roles = tmp_path / "roles.json"
    roles.write_text(json.dumps(ROLES))
    assert mod.main(["x", str(pub), str(roles)]) == 1
    assert "known Plan 2 gap" in capsys.readouterr().out
