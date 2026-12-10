"""Hash chain + drand round seeds (spec §4.1) and on-chain commitment fields (spec §4.3)."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from typing import Any

SEED_DOMAIN = b"ledgerline-seed/1"
REQ_DOMAIN = b"ledgerline-req/1"
SCHEDULE_TAG = b"ll1;"
CHAIN_N = 10_000
DELTA = 200
ZERO32 = bytes(32)


class ChainExhausted(Exception):
    """Round index beyond the hash chain: re-anchor (logged, visible on chain)."""


def _h(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def _uint(name: str, v: Any, lo: int, hi: int) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        raise ValueError(f"{name} must be an int in [{lo}, {hi}], got {v!r}")
    return v


@dataclass(frozen=True)
class Anchor:
    s0: bytes
    r_start: int
    delta: int = DELTA
    n: int = CHAIN_N
    version: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.s0, bytes) or len(self.s0) != 32:
            raise ValueError("s0 must be 32 bytes")
        _uint("r_start", self.r_start, 0, 2**64 - 1)
        _uint("delta", self.delta, 1, 2**32 - 1)
        _uint("n", self.n, 1, 2**32 - 1)
        _uint("version", self.version, 1, 1)

    def to_dict(self) -> dict[str, Any]:
        return {"s0": self.s0.hex(), "r_start": self.r_start, "delta": self.delta, "n": self.n,
                "version": self.version}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Anchor:
        try:
            s0 = bytes.fromhex(d["s0"])
            return cls(s0=s0, r_start=d["r_start"], delta=d["delta"], n=d["n"],
                       version=d["version"])
        except (KeyError, TypeError) as e:
            raise ValueError(f"bad anchor: {e}") from e

    def drand_round(self, i: int) -> int:
        _uint("round index", i, 1, 2**32 - 1)
        return self.r_start + i * self.delta

    def round_at(self, drand_round: int) -> int:
        """Largest i >= 1 whose drand round is <= drand_round; 0 before round 1."""
        if drand_round < self.r_start + self.delta:
            return 0
        return (drand_round - self.r_start) // self.delta


def new_secret() -> bytes:
    return secrets.token_bytes(32)


def chain_value(x: bytes, j: int, n: int = CHAIN_N) -> bytes:
    """s_j = H^(n-j)(x)."""
    if not isinstance(x, bytes) or len(x) != 32:
        raise ValueError("secret must be 32 bytes")
    if isinstance(j, bool) or not isinstance(j, int) or j < 0:
        raise ValueError(f"bad chain index {j!r}")
    if j > n:
        raise ChainExhausted(f"round {j} > chain length {n}")
    v = x
    for _ in range(n - j):
        v = _h(v)
    return v


def make_anchor(x: bytes, r_start: int, delta: int = DELTA, n: int = CHAIN_N) -> Anchor:
    return Anchor(s0=chain_value(x, 0, n), r_start=r_start, delta=delta, n=n)


def verify_chain_value(s_i: bytes, i: int, s0: bytes, n: int = CHAIN_N) -> bool:
    """H^i(s_i) == s0. The work is i hashes, so i must lie in [0, n] (review T6 L67:
    `recompute` takes i from a published log); anything else is a ValueError."""
    _uint("chain length", n, 1, 2**32 - 1)
    _uint("round index", i, 0, n)
    v = s_i
    for _ in range(i):
        v = _h(v)
    return v == s0


def derive_seed(s_i: bytes, randomness: bytes) -> bytes:
    if len(s_i) != 32 or not randomness:
        raise ValueError("need a 32-byte chain value and non-empty drand randomness")
    return hashlib.shake_256(SEED_DOMAIN + s_i + randomness).digest(32)


def schedule_bytes(anchor: Anchor, i: int) -> bytes:
    _uint("round index", i, 0, 2**32 - 1)
    return (SCHEDULE_TAG + anchor.r_start.to_bytes(8, "big") + anchor.delta.to_bytes(4, "big")
            + anchor.n.to_bytes(4, "big") + i.to_bytes(4, "big"))


def parse_schedule(b: bytes) -> tuple[int, int, int, int]:
    """Inverse of schedule_bytes: (r_start, delta, n, i). ValueError for anything else."""
    t = len(SCHEDULE_TAG)
    if not isinstance(b, bytes) or len(b) != t + 20 or not b.startswith(SCHEDULE_TAG):
        raise ValueError("not a ledgerline schedule field")
    return (int.from_bytes(b[t:t + 8], "big"), int.from_bytes(b[t + 8:t + 12], "big"),
            int.from_bytes(b[t + 12:t + 16], "big"), int.from_bytes(b[t + 16:t + 20], "big"))


def commitment_fields(anchor: Anchor, i: int, prev_log_hash: bytes,
                      state_hash: bytes) -> list[tuple[str, bytes]]:
    if len(prev_log_hash) != 32 or len(state_hash) != 32:
        raise ValueError("log and state hashes must be 32-byte digests")
    return [("Sha256", anchor.s0), ("Raw", schedule_bytes(anchor, i)),
            ("Sha256", _h(prev_log_hash + state_hash))]


def derive_request_id(seed: bytes, doc_id: str, hotkey: str) -> str:
    """Per (round, document, miner) id. Recomputable from the log, unique per miner."""
    return hashlib.sha256(REQ_DOMAIN + seed + doc_id.encode() + b"/" + hotkey.encode()
                          ).hexdigest()[:32]
