"""Typed field comparators. Value in [-3, +1]; see spec §5."""

from __future__ import annotations

import math
from typing import Any

from rapidfuzz.distance import Levenshtein

from ..schemas import FieldSpec
from .normalize import canon_id, canon_text


def cer(gt: str, pred: str) -> float:
    if not gt:
        return 0.0 if not pred else 1.0
    return Levenshtein.distance(gt, pred) / len(gt)


def _is_num(x: Any) -> bool:
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:  # int too large to convert to float
        return False


def _equal(f: FieldSpec, gt: Any, pred: Any) -> bool:
    if f.type == "amount":
        return type(pred) is int and pred == gt
    if f.type == "quantity":
        if not _is_num(pred):
            return False
        try:
            return round(pred * 1000) == round(gt * 1000)
        except OverflowError:  # finite but too large once scaled (e.g. 1e308 * 1000)
            return False
    if f.type == "id":
        return isinstance(pred, str) and canon_id(pred) == canon_id(gt)
    if f.type in ("date", "enum"):
        return isinstance(pred, str) and pred.strip() == gt
    if f.type == "bool":
        return isinstance(pred, bool) and pred is gt
    raise ValueError(f"no exact comparator for type {f.type!r}")


def field_value(f: FieldSpec, gt: Any, pred: Any) -> float:
    if isinstance(pred, str) and not pred.strip():
        pred = None
    if gt is None:
        return 1.0 if pred is None else -1.0
    if pred is None:
        return 0.0
    if f.type == "text":
        if not isinstance(pred, str):
            return -1.0
        s = max(0.0, 1.0 - 2.0 * cer(canon_text(gt, f.casefold), canon_text(pred, f.casefold)))
        return 2.0 * s - 1.0
    if _equal(f, gt, pred):
        return 1.0
    return -3.0 if f.critical else -1.0
