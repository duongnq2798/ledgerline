"""SHAKE256 counter streams: the only source of randomness for ground truth.

Each (seed, doc_idx, path) names an independent stream, so recomputing one field
never depends on how many draws other fields made. There is no stateful PRNG
across fields, which closes MT19937-style state recovery.
"""

from __future__ import annotations

import hashlib
import struct
from collections.abc import Sequence
from typing import TypeVar

T = TypeVar("T")
_DOMAIN = b"ledgerline-prng/1"
_BLOCK = 64


class Stream:
    __slots__ = ("_block", "_buf", "_doc_idx", "_path", "_prefix", "_seed")

    def __init__(self, seed: bytes, doc_idx: int, path: str) -> None:
        if not isinstance(seed, (bytes, bytearray)) or len(seed) != 32:
            raise ValueError("seed must be exactly 32 bytes")
        if doc_idx < 0:
            raise ValueError("doc_idx must be >= 0")
        raw_path = path.encode("utf-8")
        self._seed = bytes(seed)
        self._doc_idx = doc_idx
        self._path = path
        self._prefix = (
            _DOMAIN
            + self._seed
            + struct.pack(">Q", doc_idx)
            + struct.pack(">I", len(raw_path))
            + raw_path
        )
        self._block = 0
        self._buf = b""

    def bytes(self, n: int) -> bytes:
        while len(self._buf) < n:
            block = struct.pack(">Q", self._block)
            self._buf += hashlib.shake_256(self._prefix + block).digest(_BLOCK)
            self._block += 1
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def uint(self, bound: int) -> int:
        """Uniform integer in [0, bound), unbiased (rejection sampling)."""
        if bound <= 0:
            raise ValueError("bound must be > 0")
        nbytes = (bound.bit_length() + 7) // 8 + 1
        space = 256**nbytes
        limit = space - (space % bound)
        while True:
            x = int.from_bytes(self.bytes(nbytes), "big")
            if x < limit:
                return x % bound

    def randint(self, lo: int, hi: int) -> int:
        """Uniform integer in [lo, hi] (inclusive)."""
        if hi < lo:
            raise ValueError("hi < lo")
        return lo + self.uint(hi - lo + 1)

    def uniform(self, lo: float = 0.0, hi: float = 1.0) -> float:
        x = int.from_bytes(self.bytes(7), "big") >> 3  # 53 random bits
        return lo + (hi - lo) * (x / float(1 << 53))

    def chance(self, p: float) -> bool:
        return self.uniform() < p

    def choice(self, seq: Sequence[T]) -> T:
        if len(seq) == 0:
            raise ValueError("choice from empty sequence")
        return seq[self.uint(len(seq))]

    def shuffle(self, seq: Sequence[T]) -> list[T]:
        out = list(seq)
        for i in range(len(out) - 1, 0, -1):
            j = self.uint(i + 1)
            out[i], out[j] = out[j], out[i]
        return out

    def child(self, name: str) -> Stream:
        return Stream(self._seed, self._doc_idx, f"{self._path}/{name}")
