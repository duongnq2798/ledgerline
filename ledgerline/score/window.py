"""Per-document observations derived from one round log record (spec §6.5 inputs).

The validator and `ledgerline recompute` both build the 50-round window with this one function
over the same log records, so their clusters agree by construction.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .fingerprint import field_digests, field_names, fingerprint


@dataclass(frozen=True)
class DocObs:
    round: int
    doc_id: str
    fields: tuple[str, ...]
    scores: dict[str, float]  # every judged miner (a failed response scored 0)
    fps: dict[str, str]  # gate-passing responses only
    values: dict[str, tuple[str, ...]]  # per-field value digests, gate-passing only
    errors: dict[str, tuple[bool, ...]]  # per-field "not fully correct", gate-passing only


def _doc_obs(i: int, did: str, sid: str, miners: list[Any]) -> DocObs:
    scores: dict[str, float] = {}
    fps: dict[str, str] = {}
    values: dict[str, tuple[str, ...]] = {}
    errors: dict[str, tuple[bool, ...]] = {}
    names = field_names(sid)
    for m in miners:
        hk = m["hotkey"]
        for r in m["results"]:
            if r["doc_id"] != did:
                continue
            scores[hk] = float(r["score"])
            if r.get("valid") is not True or not r.get("body_b64"):
                continue
            result = json.loads(base64.b64decode(r["body_b64"], validate=True))["result"]
            if not isinstance(result, dict):  # one ValueError contract for malformed logs
                msg = f"round {i}: valid result for {hk} on {did} is not an object"
                raise ValueError(msg)  # noqa: TRY004
            fv = r.get("field_values") or {}
            fps[hk] = fingerprint(sid, result)
            values[hk] = field_digests(sid, result)
            errors[hk] = tuple(float(fv.get(p, 0.0)) < 1.0 for p in names[:-1]) + (
                float(r.get("f1_rows", 0.0)) < 1.0,)
    return DocObs(i, did, names, scores, fps, values, errors)


def obs_from_record(record: Mapping[str, Any]) -> list[DocObs]:
    """One DocObs per logged document, in log order. Raises ValueError on a malformed record."""
    try:
        i = int(record["round"])
        docs = [(d["doc_id"], d["schema_id"]) for d in record["docs"]]
        known = {did for did, _ in docs}
        for m in record["miners"]:
            for r in m["results"]:
                if r["doc_id"] not in known:
                    raise ValueError(f"round {i}: result for unknown doc {r['doc_id']!r}")
        return [_doc_obs(i, did, sid, record["miners"]) for did, sid in docs]
    except (KeyError, TypeError, AttributeError, binascii.Error, json.JSONDecodeError) as e:
        raise ValueError(f"malformed round record: {type(e).__name__}: {e}") from e
