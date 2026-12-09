"""Who may query this miner (spec §3.3, fail-closed)."""

from __future__ import annotations

from collections.abc import Iterable

from ..validator.chain import Neuron


class Authorizer:
    def __init__(self, allowlist: Iterable[str], min_stake: float | None = None) -> None:
        self.allowlist = frozenset(allowlist)
        self.min_stake = min_stake
        self._registered: frozenset[str] = frozenset()
        self._permitted: frozenset[str] = frozenset()

    def update(self, neurons: Iterable[Neuron]) -> None:
        ns = list(neurons)
        self._registered = frozenset(n.hotkey for n in ns)
        if self.min_stake is not None:
            self._permitted = frozenset(
                n.hotkey for n in ns if n.validator_permit and n.stake >= self.min_stake)

    def trusted(self) -> frozenset[str]:
        extra = self._registered if self.min_stake is not None else frozenset()
        return self.allowlist | extra

    def allowed(self, hotkey: str) -> bool:
        return hotkey in self.allowlist or hotkey in self._permitted
