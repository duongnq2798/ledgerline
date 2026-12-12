"""Hard resource caps on a miner response, applied before anything else touches it."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any

from ..schemas.registry import MAX_ROWS, MAX_STR

MAX_BODY = 262_144
MAX_DEPTH = 8
# The closing quote is optional on purpose: an unterminated string is consumed to the end of
# input in one linear pass. The brief's form, with a required closing quote, is quadratic on
# input such as '"' followed by many escaped quotes, because finditer restarts a failed string
# match at every escaped quote (a DoS). json.loads rejects unterminated strings afterwards.
_TOKENS = re.compile(rb'"(?:[^"\\]|\\.)*"?|[\[\]{}]')


@dataclass(frozen=True)
class CapResult:
    ok: bool
    reason: str
    obj: Any = None


def max_rows(n_gt: int) -> int:
    return min(MAX_ROWS, 2 * n_gt + 10)


def _too_deep(body: bytes) -> bool:
    depth = 0
    for m in _TOKENS.finditer(body):
        tok = m.group()
        if tok in (b"[", b"{"):
            depth += 1
            if depth > MAX_DEPTH:
                return True
        elif tok in (b"]", b"}"):
            depth -= 1
    return False


def _no_constants(name: str) -> Any:
    raise ValueError(f"non-finite number {name}")


def _finite_float(s: str) -> float:
    v = float(s)
    if not math.isfinite(v):
        raise ValueError("non-finite number")
    return v


def _string_problem(obj: Any) -> str:
    """Reason for the first bad string value or key in the parsed tree, else ''."""
    stack = [obj]
    while stack:
        node = stack.pop()
        if isinstance(node, str):
            strs = (node,)
        elif isinstance(node, dict):
            strs = tuple(node)
            stack.extend(node.values())
        else:
            if isinstance(node, list):
                stack.extend(node)
            continue
        for s in strs:
            if len(s) > MAX_STR:
                return "string_too_long"
            try:
                s.encode("utf-8")
            except UnicodeEncodeError:  # lone surrogate from a JSON unicode escape
                return "bad_unicode"
    return ""


def check_response(body: bytes, n_gt_rows: int) -> CapResult:
    if not isinstance(body, (bytes, bytearray)):
        return CapResult(False, "not_bytes")
    if len(body) > MAX_BODY:
        return CapResult(False, "body_too_large")
    if _too_deep(body):
        return CapResult(False, "too_deep")
    try:
        text = bytes(body).decode("utf-8")
    except UnicodeDecodeError:
        return CapResult(False, "bad_utf8")
    try:
        obj = json.loads(text, parse_constant=_no_constants, parse_float=_finite_float)
    except (ValueError, RecursionError) as e:
        return CapResult(False, f"bad_json: {str(e)[:120]}")
    if not isinstance(obj, dict):
        return CapResult(False, "not_object")
    problem = _string_problem(obj)
    if problem:
        return CapResult(False, problem)
    result = obj.get("result")
    rows = result.get("line_items") if isinstance(result, dict) else None
    if isinstance(rows, list) and len(rows) > max_rows(n_gt_rows):
        return CapResult(False, "too_many_rows")
    return CapResult(True, "", obj)
