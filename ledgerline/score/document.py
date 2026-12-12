"""doc_acc = 0.65 * header + 0.35 * F1_rows (spec §5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..schemas import get_path, get_schema, validate
from .fields import field_value
from .lineitems import score_rows

W_HEADER = 0.65
W_ROWS = 0.35


@dataclass(frozen=True)
class DocScore:
    valid: bool
    reason: str
    doc_acc: float
    header: float
    f1_rows: float
    field_values: dict[str, float] = field(default_factory=dict)


def score_document(schema_id: str, truth: dict[str, Any], pred: Any) -> DocScore:
    errors = validate(schema_id, pred)
    if errors:
        return DocScore(False, "schema: " + errors[0][:200], 0.0, 0.0, 0.0)
    spec = get_schema(schema_id)
    values: dict[str, float] = {}
    num = den = 0.0
    for f in spec.header:
        v = field_value(f, get_path(truth, f.path), get_path(pred, f.path))
        w = 2.0 if f.critical else 1.0
        values[f.path] = v
        num += w * v
        den += w
    header = max(0.0, num / den)
    rows = score_rows(spec.line, truth.get("line_items"), pred.get("line_items"))
    return DocScore(True, "", W_HEADER * header + W_ROWS * rows.f1, header, rows.f1, values)
