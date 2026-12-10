"""Validator state on disk. Writes are atomic; corrupt state stops the validator (no silent reset)."""

from __future__ import annotations

import json
import os
import secrets
import string
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..canon import canonical_json, sha256_hex
from ..score.aggregate import ScoreState, from_dict, to_dict
from .randomness import Anchor

STATE_VERSION = 1
_HEX64 = frozenset("0123456789abcdef")


def anchor_ref(anchor: Anchor) -> dict[str, Any]:
    """How state.json names the anchor its rounds ran under (review I-1): the sha256 of the
    canonical anchor.json bytes (s0, r_start, Δ, n, version), plus r_start and Δ for people."""
    return {"sha256": sha256_hex(canonical_json(anchor.to_dict())), "r_start": anchor.r_start,
            "delta": anchor.delta}


@dataclass
class ValidatorState:
    score: ScoreState = field(default_factory=ScoreState)
    last_round: int = 0
    last_weights_block: int = -1
    last_weights: dict[int, int] = field(default_factory=dict)
    # The hotkey each weighted uid had when last_weights was set, so a fallback re-submission
    # never pays a recycled uid (spec §4.2: never fall back to unearned weights).
    last_weights_hotkeys: dict[int, str] = field(default_factory=dict)
    # True when last_weights came from a set_weights call resumed after a restart, whose outcome
    # is unknown. Not-due rounds then do not show that vector as set (Plan 2 parked M6).
    last_weights_unconfirmed: bool = False
    last_log_hash: str = "00" * 32
    missed: list[int] = field(default_factory=list)
    # anchor_ref() of the anchor these rounds ran under. Round indices, last_round and the log
    # chain only mean something under one anchor, so `Validator` refuses a state bound to
    # another one. None in files written before the field existed (optional key, same
    # version): `Validator` adopts the committed anchor for those after checking the last log.
    anchor: dict[str, Any] | None = None


def _int(name: str, v: Any, lo: int) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or v < lo:
        raise ValueError(f"state.{name} must be an int >= {lo}, got {v!r}")
    return v


def state_to_dict(vs: ValidatorState) -> dict[str, Any]:
    d = {"version": STATE_VERSION, "score": to_dict(vs.score), "last_round": vs.last_round,
         "last_weights_block": vs.last_weights_block,
         "last_weights": {str(u): w for u, w in sorted(vs.last_weights.items())},
         "last_weights_hotkeys": {str(u): hk for u, hk in
                                  sorted(vs.last_weights_hotkeys.items())},
         "last_log_hash": vs.last_log_hash, "missed": list(vs.missed)}
    if vs.anchor is not None:  # unbound states serialise exactly as before the field existed
        d["anchor"] = dict(vs.anchor)
    if vs.last_weights_unconfirmed:  # optional key, written only when set (same version)
        d["last_weights_unconfirmed"] = True
    return d


def _anchor_binding(a: Any) -> dict[str, Any] | None:
    if a is None:
        return None
    if not isinstance(a, dict) or set(a) != {"sha256", "r_start", "delta"}:
        raise ValueError("state.anchor must be an object with sha256, r_start and delta")
    h = a["sha256"]
    if not isinstance(h, str) or len(h) != 64 or not set(h) <= _HEX64:
        raise ValueError("state.anchor.sha256 must be 64 lowercase hex chars")
    _int("anchor.r_start", a["r_start"], 0)
    _int("anchor.delta", a["delta"], 1)
    return {"sha256": h, "r_start": a["r_start"], "delta": a["delta"]}


def _uid_key(k: Any, where: str = "last_weights") -> int:
    # Canonical decimal only: "+3", " 3 " and "03" would otherwise collapse onto uid 3.
    if not isinstance(k, str) or not k.isascii() or not k.isdigit() or str(int(k)) != k:
        raise ValueError(f"state.{where} key {k!r} is not a canonical uid")
    uid = int(k)
    if uid > 65535:
        raise ValueError(f"state.{where}[{k}] out of range")
    return uid


def _uid_hotkeys(d: Any) -> dict[int, str]:
    # Absent in state files written before this field existed: no hotkeys known, so a
    # fallback re-submits nothing rather than trusting bare uids.
    if not isinstance(d, dict):
        raise ValueError("state.last_weights_hotkeys must be an object")  # noqa: TRY004
    out = {}
    for k, hk in d.items():
        uid = _uid_key(k, "last_weights_hotkeys")
        if not isinstance(hk, str) or not hk:
            raise ValueError(f"state.last_weights_hotkeys[{k}] must be a non-empty string")
        out[uid] = hk
    return out


def state_from_dict(d: Any) -> ValidatorState:
    if not isinstance(d, dict) or d.get("version") != STATE_VERSION:
        raise ValueError("state: unsupported or missing version")
    try:
        lw = d["last_weights"]
        h = d["last_log_hash"]
        missed = d["missed"]
        if not isinstance(lw, dict) or not isinstance(missed, list) or not isinstance(h, str):
            raise ValueError("state: wrong container types")  # noqa: TRY004 - strict ValueError contract
        if len(h) != 64 or any(c not in "0123456789abcdef" for c in h):
            raise ValueError("state.last_log_hash must be 64 lowercase hex chars")
        unconfirmed = d.get("last_weights_unconfirmed", False)
        if not isinstance(unconfirmed, bool):
            raise ValueError("state.last_weights_unconfirmed must be a boolean")  # noqa: TRY004
        weights = {}
        for k, v in lw.items():
            uid = _uid_key(k)
            _int("last_weights value", v, 1)
            if not 0 <= uid <= 65535 or v > 65535:
                raise ValueError(f"state.last_weights[{k}] out of range")
            weights[uid] = v
        return ValidatorState(score=from_dict(d["score"]),
                              last_round=_int("last_round", d["last_round"], 0),
                              last_weights_block=_int("last_weights_block",
                                                      d["last_weights_block"], -1),
                              last_weights=weights,
                              last_weights_hotkeys=_uid_hotkeys(d.get("last_weights_hotkeys", {})),
                              last_weights_unconfirmed=unconfirmed,
                              last_log_hash=h,
                              missed=[_int("missed[]", m, 1) for m in missed],
                              anchor=_anchor_binding(d.get("anchor")))
    except KeyError as e:
        raise ValueError(f"state: missing key {e}") from e


def _fsync_dir(directory: Path) -> None:
    """Make a rename or link durable. Directories cannot be opened this way on Windows."""
    if os.name == "nt":
        return
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _unlink(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def _stage(path: Path, data: bytes, mode: int) -> Path:
    """Write data to a fresh, uniquely named temp file beside path and fsync it.

    O_EXCL means the file is new, so the requested mode applies at creation and a
    pre-planted symlink or stale temp file is never followed or reused.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    flags |= getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_BINARY", 0)
    fd = os.open(tmp, flags, mode)
    try:
        f = os.fdopen(fd, "wb")
    except BaseException:
        os.close(fd)
        _unlink(tmp)
        raise
    try:
        with f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        _unlink(tmp)
        raise
    return tmp


def atomic_write(path: Path, data: bytes, mode: int = 0o644) -> None:
    path = Path(path)
    tmp = _stage(path, data, mode)
    try:
        os.replace(tmp, path)
    except BaseException:
        _unlink(tmp)
        raise
    _fsync_dir(path.parent)


def save_state(path: Path, vs: ValidatorState) -> None:
    atomic_write(path, canonical_json(state_to_dict(vs)))


def load_state(path: Path) -> ValidatorState:
    path = Path(path)
    if not path.exists():
        return ValidatorState()
    try:
        d = json.loads(path.read_bytes())
    except (ValueError, UnicodeDecodeError) as e:
        raise ValueError(f"state file {path} is corrupt: {e}") from e
    return state_from_dict(d)


def _create_only(path: Path, data: bytes, mode: int) -> None:
    """Create path with data, failing if it exists. The link is the atomic check-and-create."""
    path = Path(path)
    tmp = _stage(path, data, mode)
    try:
        os.link(tmp, path)
    except FileExistsError as e:
        raise FileExistsError(f"{path} exists; refusing to overwrite") from e
    finally:
        _unlink(tmp)
    _fsync_dir(path.parent)


def save_secret(path: Path, x: bytes) -> None:
    if len(x) != 32:
        raise ValueError("secret must be 32 bytes")
    _create_only(path, canonical_json({"x": x.hex()}), 0o600)


def load_secret(path: Path) -> bytes:
    try:
        x = json.loads(Path(path).read_bytes())["x"]
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"bad secret file {path}: {e}") from e
    if not isinstance(x, str) or len(x) != 64 or any(c not in string.hexdigits for c in x):
        raise ValueError("secret must be 64 hex characters")
    return bytes.fromhex(x)


def save_anchor(path: Path, anchor: Anchor) -> None:
    _create_only(path, canonical_json(anchor.to_dict()), 0o644)


def load_anchor(path: Path) -> Anchor:
    try:
        d = json.loads(Path(path).read_bytes())
        return Anchor.from_dict(d)
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"bad anchor file {path}: {e}") from e
