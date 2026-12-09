from __future__ import annotations

from typing import Callable

from ..doc import DocPlan, TruthDoc
from . import commercial_invoice, receipt

BUILDERS: dict[str, Callable[[DocPlan], TruthDoc]] = {
    commercial_invoice.SCHEMA_ID: commercial_invoice.build,
    receipt.SCHEMA_ID: receipt.build,
}
