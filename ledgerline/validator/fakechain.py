# ledgerline/validator/fakechain.py
"""In-memory Chain for tests and offline demos. Mirrors BittensorChain's contract."""

from __future__ import annotations

import hashlib

from .chain import Hyper, Neuron, Receipt, Snapshot, commitment_info


class FakeChain:
    def __init__(self, neurons: list[Neuron], *, block: int = 1_000, tempo: int = 360,
                 drand_round: int = 1_000_000, min_allowed_weights: int = 1,
                 max_weights_limit: int = 65535, weights_version: int = 0) -> None:
        self.neurons = list(neurons)
        self._block = block
        self._last = drand_round
        self.hyper = Hyper(tempo=tempo, max_weights_limit=max_weights_limit,
                           min_allowed_weights=min_allowed_weights,
                           weights_version=weights_version, commit_reveal_period=2,
                           commit_reveal_enabled=True)
        self.commits: list[tuple[int, list[tuple[str, bytes]]]] = []
        self.weights: list[tuple[int, list[int], list[float], int]] = []
        self.fail_commit = 0
        self.fail_weights = 0
        self._n = 0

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

    def drand_randomness(self, round_: int) -> bytes | None:
        if round_ > self._last:
            return None
        return hashlib.sha256(b"fake-drand/" + round_.to_bytes(8, "big")).digest()

    def _receipt(self) -> Receipt:
        self._n += 1
        return Receipt(block_hash="0x" + hashlib.sha256(str(self._n).encode()).hexdigest(),
                       extrinsic_id=f"{self._block}-{self._n:04d}")

    def commit(self, fields: list[tuple[str, bytes]]) -> Receipt:
        commitment_info(fields)  # same validation as the real chain adapter
        if self.fail_commit:
            self.fail_commit -= 1
            raise ConnectionError("fake rpc dropped (commit)")
        self.commits.append((self._block, list(fields)))
        return self._receipt()

    def set_weights(self, uids: list[int], weights: list[float], version_key: int) -> Receipt:
        if self.fail_weights:
            self.fail_weights -= 1
            raise ConnectionError("fake rpc dropped (set_weights)")
        self.weights.append((self._block, list(uids), list(weights), version_key))
        return self._receipt()
