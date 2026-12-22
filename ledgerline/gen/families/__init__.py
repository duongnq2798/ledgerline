from __future__ import annotations

from collections.abc import Callable

from ..doc import DocPlan, TruthDoc
from . import commercial_invoice, receipt, vn_einvoice

BUILDERS: dict[str, Callable[[DocPlan], TruthDoc]] = {
    commercial_invoice.SCHEMA_ID: commercial_invoice.build,
    receipt.SCHEMA_ID: receipt.build,
    receipt.SCHEMA_ID_V2: receipt.build,
    vn_einvoice.SCHEMA_ID: vn_einvoice.build,
}
