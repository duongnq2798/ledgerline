"""Validator state on disk. Writes are atomic; corrupt state stops the validator (no silent reset)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..canon import canonical_json
from ..score.aggregate import ScoreState, from_dict, to_dict
from .randomness import Anchor

STATE_VERSION = 1


@dataclass
class ValidatorState:
    score: ScoreState = field(default_factory=ScoreState)
    last_round: int = 0
    last_weights_block: int = -1
    last_weights: dict[int, int] = field(default_factory=dict)
    last_log_hash: str = "00" * 32
    missed: list[int] = field(default_factory=list)


def _int(name: str, v: Any, lo: int) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or v < lo:
        raise ValueError(f"state.{name} must be an int >= {lo}, got {v!r}")
    return v


def state_to_dict(vs: ValidatorState) -> dict[str, Any]:
    return {"version": STATE_VERSION, "score": to_dict(vs.score), "last_round": vs.last_round,
            "last_weights_block": vs.last_weights_block,
            "last_weights": {str(u): w for u, w in sorted(vs.last_weights.items())},
            "last_log_hash": vs.last_log_hash, "missed": list(vs.missed)}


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
        weights = {}
        for k, v in lw.items():
            uid = int(k)
            _int("last_weights value", v, 1)
            if not 0 <= uid <= 65535 or v > 65535:
                raise ValueError(f"state.last_weights[{k}] out of range")
            weights[uid] = v
        return ValidatorState(score=from_dict(d["score"]),
                              last_round=_int("last_round", d["last_round"], 0),
                              last_weights_block=_int("last_weights_block",
                                                      d["last_weights_block"], -1),
                              last_weights=weights, last_log_hash=h,
                              missed=[_int("missed[]", m, 1) for m in missed])
    except KeyError as e:
        raise ValueError(f"state: missing key {e}") from e


def atomic_write(path: Path, data: bytes, mode: int = 0o644) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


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
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"{path} exists; refusing to overwrite")
    atomic_write(path, data, mode)


def save_secret(path: Path, x: bytes) -> None:
    if len(x) != 32:
        raise ValueError("secret must be 32 bytes")
    _create_only(path, canonical_json({"x": x.hex()}), 0o600)


def load_secret(path: Path) -> bytes:
    x = bytes.fromhex(json.loads(Path(path).read_bytes())["x"])
    if len(x) != 32:
        raise ValueError("secret must be 32 bytes")
    return x


def save_anchor(path: Path, anchor: Anchor) -> None:
    _create_only(path, canonical_json(anchor.to_dict()), 0o644)


def load_anchor(path: Path) -> Anchor:
    return Anchor.from_dict(json.loads(Path(path).read_bytes()))
