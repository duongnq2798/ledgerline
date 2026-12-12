from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DocPlan:
    seed: bytes
    doc_idx: int
    schema_id: str
    tier: str
    variant: int
    defective: bool


@dataclass(frozen=True)
class TruthDoc:
    plan: DocPlan
    truth: dict[str, Any]
    view: dict[str, Any]
