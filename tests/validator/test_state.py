# tests/validator/test_state.py
import os
import sys
from pathlib import Path

import pytest

from ledgerline.score.aggregate import ScoreState, update_round
from ledgerline.validator.randomness import make_anchor
from ledgerline.validator.state import (
    ValidatorState,
    atomic_write,
    load_anchor,
    load_secret,
    load_state,
    save_anchor,
    save_secret,
    save_state,
    state_from_dict,
    state_to_dict,
)


def sample() -> ValidatorState:
    s = update_round(ScoreState(), {"hkA": {"syn": [0.9, 0.8]}}, {"hkA": [1.0, 2.0]},
                     {"syn": [0.3, 0.4]})
    return ValidatorState(score=s, last_round=7, last_weights_block=1234,
                          last_weights={3: 65535, 4: 100}, last_log_hash="ab" * 32, missed=[5])


def test_roundtrip(tmp_path):
    p = tmp_path / "state.json"
    save_state(p, sample())
    got = load_state(p)
    assert state_to_dict(got) == state_to_dict(sample())
    assert got.last_weights == {3: 65535, 4: 100}


def test_missing_file_is_fresh(tmp_path):
    vs = load_state(tmp_path / "nope.json")
    assert vs.last_round == 0 and vs.last_weights_block == -1 and vs.score.miners == {}


def test_corrupt_state_refuses(tmp_path):
    p = tmp_path / "state.json"
    p.write_text("{not json")
    with pytest.raises(ValueError):
        load_state(p)
    d = state_to_dict(sample())
    for bad in ({**d, "last_round": -1}, {**d, "last_log_hash": "zz"},
                {**d, "last_weights": {"3": 70000}}, {**d, "version": 99}):
        with pytest.raises(ValueError):
            state_from_dict(bad)


def test_atomic_write_keeps_old_file_on_failure(tmp_path, monkeypatch):
    p = tmp_path / "f.bin"
    atomic_write(p, b"old")

    def boom(*a):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        atomic_write(p, b"new")
    assert p.read_bytes() == b"old"


def test_secret_and_anchor(tmp_path):
    x = bytes(range(32))
    save_secret(tmp_path / "secret.json", x)
    assert load_secret(tmp_path / "secret.json") == x
    with pytest.raises(FileExistsError):
        save_secret(tmp_path / "secret.json", x)
    a = make_anchor(x, r_start=1000)
    save_anchor(tmp_path / "anchor.json", a)
    assert load_anchor(tmp_path / "anchor.json") == a
    with pytest.raises(FileExistsError):
        save_anchor(tmp_path / "anchor.json", a)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_secret_is_owner_only(tmp_path):
    save_secret(tmp_path / "secret.json", bytes(32))
    assert (os.stat(tmp_path / "secret.json").st_mode & 0o777) == 0o600


def test_create_only_race_does_not_overwrite(tmp_path, monkeypatch):
    # Another writer creates the target after any pre-check but before the link.
    p = tmp_path / "secret.json"
    real_link = os.link

    def racing_link(src, dst, *a, **k):
        Path(dst).write_bytes(b"original")
        return real_link(src, dst, *a, **k)

    monkeypatch.setattr(os, "link", racing_link)
    with pytest.raises(FileExistsError):
        save_secret(p, bytes(32))
    assert p.read_bytes() == b"original"
    assert [f.name for f in tmp_path.iterdir()] == ["secret.json"]


@pytest.mark.parametrize("key", ["+3", " 3 ", "03", "3.0", "", "x", "\u00b2"])
def test_malformed_uid_keys_refused(key):
    d = state_to_dict(sample())
    d["last_weights"] = {key: 1}
    with pytest.raises(ValueError):
        state_from_dict(d)


def test_malformed_secret_refused(tmp_path):
    p = tmp_path / "secret.json"
    for body in (b"[]", b"{}", b'{"x": 5}', b'{"x": "zz"}', b'{"x": "00"}',
                 b'{"x": "00 11 22 33 44 55 66 77 88 99 aa bb cc dd ee ff 00 11 22 33 44 55 66 77 88 99 aa bb cc dd"}',
                 b"{not json"):
        p.write_bytes(body)
        with pytest.raises(ValueError):
            load_secret(p)


def test_malformed_anchor_refused(tmp_path):
    p = tmp_path / "anchor.json"
    for body in (b"[]", b"{}", b"{not json", b'{"s0": "00", "r_start": 1}'):
        p.write_bytes(body)
        with pytest.raises(ValueError):
            load_anchor(p)


def test_last_weights_hotkeys_roundtrip_and_backward_compat(tmp_path):
    vs = sample()
    vs.last_weights_hotkeys = {3: "hk3", 4: "hk4"}
    p = tmp_path / "state.json"
    save_state(p, vs)
    assert load_state(p).last_weights_hotkeys == {3: "hk3", 4: "hk4"}
    d = state_to_dict(vs)
    del d["last_weights_hotkeys"]  # a state file written before the field existed
    assert state_from_dict(d).last_weights_hotkeys == {}


@pytest.mark.parametrize("bad", [[], {"03": "hk"}, {"3": ""}, {"3": 5}, {"70000": "hk"}])
def test_malformed_last_weights_hotkeys_refused(bad):
    d = state_to_dict(sample())
    d["last_weights_hotkeys"] = bad
    with pytest.raises(ValueError):
        state_from_dict(d)


# -- review I-1: state.json is bound to the anchor it was written under ----------------------


def test_anchor_ref_identifies_the_anchor():
    from ledgerline.canon import canonical_json, sha256_hex
    from ledgerline.validator.state import anchor_ref

    a = make_anchor(b"\x01" * 32, r_start=100, delta=600)
    ref = anchor_ref(a)
    assert ref == {"sha256": sha256_hex(canonical_json(a.to_dict())), "r_start": 100,
                   "delta": 600}
    assert anchor_ref(make_anchor(b"\x01" * 32, r_start=100, delta=200)) != ref
    assert anchor_ref(make_anchor(b"\x02" * 32, r_start=100, delta=600)) != ref


def test_anchor_binding_roundtrips_and_v1_files_have_none(tmp_path):
    from ledgerline.validator.state import anchor_ref

    p = tmp_path / "state.json"
    vs = sample()
    assert vs.anchor is None
    save_state(p, vs)
    assert "anchor" not in state_to_dict(vs)  # an unbound state serialises exactly as in v1
    assert load_state(p).anchor is None
    vs.anchor = anchor_ref(make_anchor(b"\x01" * 32, r_start=5, delta=600))
    save_state(p, vs)
    assert load_state(p).anchor == vs.anchor
    d = state_to_dict(vs)
    assert d["version"] == 1  # an optional field: code from before it still reads the file
    del d["anchor"]
    assert state_from_dict(d).anchor is None


@pytest.mark.parametrize("bad", [
    [], "ab" * 32, {"sha256": "zz" * 32, "r_start": 1, "delta": 600},
    {"sha256": "AB" * 32, "r_start": 1, "delta": 600}, {"sha256": "ab" * 32, "delta": 600},
    {"sha256": "ab" * 32, "r_start": -1, "delta": 600},
    {"sha256": "ab" * 32, "r_start": 1, "delta": 0},
    {"sha256": "ab" * 32, "r_start": 1, "delta": True},
])
def test_malformed_anchor_binding_refused(bad):
    d = state_to_dict(sample())
    d["anchor"] = bad
    with pytest.raises(ValueError, match="state.anchor"):
        state_from_dict(d)


def test_last_weights_unconfirmed_is_optional_and_strict():
    """Plan 2 parked M6: the flag is written only when set, so existing state files are
    unchanged, and anything but a boolean is refused."""
    vs = sample()
    assert "last_weights_unconfirmed" not in state_to_dict(vs)
    vs.last_weights_unconfirmed = True
    d = state_to_dict(vs)
    assert d["last_weights_unconfirmed"] is True
    assert state_from_dict(d).last_weights_unconfirmed is True
    d["last_weights_unconfirmed"] = 1
    with pytest.raises(ValueError, match="boolean"):
        state_from_dict(d)
