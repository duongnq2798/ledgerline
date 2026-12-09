from __future__ import annotations

from typing import Callable

from ..doc import DocPlan, TruthDoc
from . import commercial_invoice

BUILDERS: dict[str, Callable[[DocPlan], TruthDoc]] = {
    commercial_invoice.SCHEMA_ID: commercial_invoice.build,
}
