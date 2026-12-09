"""Miner backend contract. A backend returns a `result` dict, or raw body bytes (adversarial)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

MinerOutput = dict[str, Any] | bytes


@dataclass(frozen=True)
class Job:
    request_id: str
    schema_id: str
    image: bytes
    mime: str
    deadline_s: float


class Backend(Protocol):
    name: str

    async def extract(self, job: Job) -> MinerOutput: ...
