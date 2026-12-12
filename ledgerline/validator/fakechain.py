# ledgerline/validator/fakechain.py
"""In-memory Chain for tests and offline demos. Mirrors BittensorChain's contract."""

from __future__ import annotations

import hashlib
import math

from ledgerline.score.weights import chain_u16

from .chain import (
    ChainRejected,
    ChainUnavailable,
    Commitment,
    Hyper,
    Neuron,
    Pulse,
    Receipt,
    Snapshot,
    commitment_info,
)


class FakeChain:
    def __init__(self, neurons: list[Neuron], *, block: int = 1_000, tempo: int = 360,
                 drand_round: int = 1_000_000, min_allowed_weights: int = 1,
                 max_weights_limit: int = 65535, weights_version: int = 0,
                 weights_rate_limit: int = 0) -> None:
        self.neurons = list(neurons)
        self._block = block
        self._last = drand_round
        self.hyper = Hyper(tempo=tempo, max_weights_limit=max_weights_limit,
                           min_allowed_weights=min_allowed_weights,
                           weights_version=weights_version, commit_reveal_period=2,
                           commit_reveal_enabled=True)
        self.commits: list[tuple[int, list[tuple[str, bytes]]]] = []
        # The hotkey that signs `commit` (None: any hotkey reads these commits, as in the
        # single-validator tests).
        self.committer: str | None = None
        self.weights: list[tuple[int, list[int], list[float], int]] = []
        self.weights_rate_limit = weights_rate_limit
        self.fail_commit = 0
        self.fail_weights = 0
        self._n = 0
        # Pulses a test serves instead of the derived ones, by drand round (a ground pulse, or
        # None for a pulse the chain no longer holds). Read by drand_randomness and drand_pulse.
        self.pulses: dict[int, Pulse | None] = {}

    def advance(self, drand_rounds: int) -> None:
        self._last += drand_rounds
        self._block += drand_rounds // 4

    def block(self) -> int:
        return self._block

    def snapshot(self) -> Snapshot:
        return Snapshot(block=self._block, tempo=self.hyper.tempo, neurons=tuple(self.neurons))

    def hyperparameters(self) -> Hyper:
        return self.hyper

    def drand_last_round(self) -> int:
        return self._last

    @staticmethod
    def _signature(round_: int) -> bytes:
        return hashlib.sha384(b"fake-drand-sig/" + round_.to_bytes(8, "big")).digest()

    def drand_randomness(self, round_: int) -> bytes | None:
        if round_ in self.pulses:
            served = self.pulses[round_]
            return None if served is None else served.randomness
        if round_ <= 0 or round_ > self._last:
            return None
        # As on drand quicknet: randomness = sha256(signature), so recompute can check it.
        return hashlib.sha256(self._signature(round_)).digest()

    def drand_pulse(self, round_: int) -> Pulse | None:
        # Goes through drand_randomness so tests that patch it affect both.
        r = self.drand_randomness(round_)
        if r is None:
            return None
        if round_ in self.pulses:
            return self.pulses[round_]
        return Pulse(r, self._signature(round_))

    def _receipt(self) -> Receipt:
        self._n += 1
        return Receipt(block_hash="0x" + hashlib.sha256(str(self._n).encode()).hexdigest(),
                       extrinsic_id=f"{self._block}-{self._n:04d}")

    def commit(self, fields: list[tuple[str, bytes]]) -> Receipt:
        commitment_info(fields)  # same validation as the real chain adapter
        if self.fail_commit:
            self.fail_commit -= 1
            raise ChainUnavailable("fake rpc dropped (commit)")
        self.commits.append((self._block, list(fields)))
        return self._receipt()

    def commitment(self, hotkey: str) -> Commitment | None:
        """As `Commitments.CommitmentOf`: the latest commit only, at its block."""
        if not self.commits or (self.committer is not None and hotkey != self.committer):
            return None
        block, fields = self.commits[-1]
        return Commitment(block, tuple(fields))

    def _check_weights(self, uids: list[int], weights: list[float]) -> None:
        if len(uids) != len(weights):
            raise ChainRejected("length mismatch")
        if any(not math.isfinite(w) or w < 0 for w in weights):
            raise ChainRejected("negative or non-finite weight")
        if len(set(uids)) != len(uids):
            raise ChainRejected("duplicate uids")
        if self.weights_rate_limit > 0 and self.weights and \
                self._block - self.weights[-1][0] < self.weights_rate_limit:
            raise ChainRejected("RATE_LIMITED")
        out_uids, _ = chain_u16(list(uids), list(weights), self.hyper.max_weights_limit)
        if not out_uids:
            raise ChainRejected("all weights zero")
        if len(out_uids) < self.hyper.min_allowed_weights:
            raise ChainRejected("INVALID_ARGUMENT: fewer than min_allowed_weights")

    def weights_row(self, uid: int) -> dict[int, int]:
        """Commit-reveal is instant here: the last accepted vector, as the chain stores it."""
        if not self.weights:
            return {}
        _, uids, weights, _ = self.weights[-1]
        q_uids, q_w = chain_u16(uids, weights, self.hyper.max_weights_limit)
        return dict(zip(q_uids, q_w))

    def set_weights(self, uids: list[int], weights: list[float], version_key: int) -> Receipt:
        if self.fail_weights:
            self.fail_weights -= 1
            raise ChainUnavailable("fake rpc dropped (set_weights)")
        self._check_weights(uids, weights)
        self.weights.append((self._block, list(uids), list(weights), version_key))
        return self._receipt()
