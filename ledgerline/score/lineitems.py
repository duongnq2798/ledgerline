"""Order-invariant line-item scoring: Hungarian assignment on row similarity."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.optimize import linear_sum_assignment

from ..schemas import FieldSpec
from .fields import field_value

MIN_SIM = 0.5


@dataclass(frozen=True)
class RowsResult:
    f1: float
    precision: float
    recall: float
    matched: tuple[tuple[int, int, float], ...]


def row_sim(fields: Sequence[FieldSpec], gt_row: dict[str, Any], pred_row: Any) -> float:
    # Predicted rows are untrusted: a non-object row is wrong on every field.
    if not isinstance(pred_row, dict):
        return 0.0
    vals = [max(0.0, field_value(f, gt_row.get(f.path), pred_row.get(f.path))) for f in fields]
    return sum(vals) / len(vals)


def score_rows(fields: Sequence[FieldSpec], gt_rows, pred_rows) -> RowsResult:
    gt_rows = list(gt_rows or [])
    # A non-list predicted value (e.g. a number or object) counts as no rows.
    pred_rows = list(pred_rows) if isinstance(pred_rows, (list, tuple)) else []
    if not gt_rows and not pred_rows:
        return RowsResult(1.0, 1.0, 1.0, ())
    if not gt_rows or not pred_rows:
        return RowsResult(0.0, 0.0, 0.0, ())
    sim = np.array([[row_sim(fields, g, p) for p in pred_rows] for g in gt_rows], dtype=np.float64)
    gated = np.where(sim >= MIN_SIM, sim, 0.0)
    rows, cols = linear_sum_assignment(gated, maximize=True)
    matched = tuple((int(i), int(j), float(gated[i, j]))
                    for i, j in zip(rows, cols) if gated[i, j] > 0.0)
    total = math.fsum(m[2] for m in matched)
    precision, recall = total / len(pred_rows), total / len(gt_rows)
    f1 = 2.0 * total / (len(pred_rows) + len(gt_rows))
    return RowsResult(f1, precision, recall, matched)
