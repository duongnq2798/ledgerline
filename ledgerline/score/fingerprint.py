"""Canonical response fingerprints for copy detection (spec §6.5).

The canonical form is at least as coarse as the scorer's normalization: every text field is
casefolded (the scorer casefolds only names), ids go through canon_id, quantities are compared
on the scorer's 1/1000 grid, blank strings are null, and line items are an unordered multiset.
So a response that a perturbation (whitespace, case, NFD, row order) leaves score-equal also
leaves fingerprint-equal. Confidence is never part of the fingerprint.
"""

from __future__ import annotations

import math
from typing import Any

from ..canon import canonical_json, sha256_hex
from ..schemas import FieldSpec, get_path, get_schema
from .normalize import canon_id, canon_text

LINE_FIELD = "line_items"  # the composite pseudo-field for all rows
DIGEST_HEX = 16  # 64-bit value digests: collisions are negligible at window scale


def canonical_value(f: FieldSpec, v: Any) -> Any:
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if f.type == "text" and isinstance(v, str):
        return canon_text(v, casefold=True)
    if f.type == "id" and isinstance(v, str):
        return canon_id(v)
    if f.type in ("date", "enum") and isinstance(v, str):
        return v.strip()
    if f.type == "quantity" and isinstance(v, (int, float)) and not isinstance(v, bool):
        try:
            return round(v * 1000) if math.isfinite(v) else repr(v)
        except OverflowError:
            return repr(v)
    return v  # amount (int), bool, or a mistyped value (only gate-passing responses get here)


def canonical_rows(schema_id: str, result: dict[str, Any]) -> list[dict[str, Any]]:
    spec = get_schema(schema_id)
    rows = result.get(LINE_FIELD)
    out = [{f.path: canonical_value(f, r.get(f.path)) for f in spec.line}
           for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict)]
    out.sort(key=canonical_json)
    return out


def canonical_result(schema_id: str, result: dict[str, Any]) -> dict[str, Any]:
    spec = get_schema(schema_id)
    return {"header": {f.path: canonical_value(f, get_path(result, f.path)) for f in spec.header},
            "rows": canonical_rows(schema_id, result)}


def digest(obj: Any) -> str:
    return sha256_hex(canonical_json(obj))[:DIGEST_HEX]


def fingerprint(schema_id: str, result: dict[str, Any]) -> str:
    return digest(canonical_result(schema_id, result))


# Abstentions (final review I4): the field digests of "no value given". A header field that is
# absent, null or blank canonicalizes to None; a response with no (dict) rows to []. These are
# the only abstentions: [] in a header field is a (mistyped) value.
NULL_DIGEST = digest(None)
NO_ROWS_DIGEST = digest([])


def is_abstention(field: str, value_digest: str) -> bool:
    """True when `value_digest` (a field_digests entry for `field`) gives no value at all. The
    statistical link never treats an abstention as a wrong value (spec §6.5, final review I4):
    honest models that both leave a hard field empty share no mistake."""
    return value_digest == NULL_DIGEST or (field == LINE_FIELD and value_digest == NO_ROWS_DIGEST)


def field_names(schema_id: str) -> tuple[str, ...]:
    return tuple(f.path for f in get_schema(schema_id).header) + (LINE_FIELD,)


def field_digests(schema_id: str, result: dict[str, Any]) -> tuple[str, ...]:
    """One digest per field_names(schema_id) entry, in that order."""
    canon = canonical_result(schema_id, result)
    return tuple(digest(canon["header"][p]) for p in field_names(schema_id)[:-1]) + (
        digest(canon["rows"]),)
