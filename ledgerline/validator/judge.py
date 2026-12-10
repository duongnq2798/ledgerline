"""Per-document gate + score (spec §5.1): error -> signature -> caps -> envelope -> score."""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from ..gen.round import RenderedDoc
from ..protocol.caps import check_response
from ..protocol.models import envelope_problem
from ..protocol.signing import VerifierUnavailable, verify_response
from ..score.document import score_document
from .query import Reply

log = logging.getLogger(__name__)

CPU_BUDGET_S = 2.0
Verify = Callable[[str, str, bytes, str | None], bool]


@dataclass(frozen=True)
class Judgement:
    doc_id: str
    hotkey: str
    request_id: str
    score: float
    valid: bool
    reason: str
    latency_s: float
    cpu_s: float = 0.0
    header: float = 0.0
    f1_rows: float = 0.0
    field_values: dict[str, float] = field(default_factory=dict)
    flags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["flags"] = list(self.flags)
        return d


def _zero(doc: RenderedDoc, hk: str, rid: str, reason: str, latency: float) -> Judgement:
    return Judgement(doc.doc_id, hk, rid, 0.0, False, reason, latency)


def judge_result(doc: RenderedDoc, hotkey: str, request_id: str, result: Any,
                 latency_s: float = 0.0) -> Judgement:
    """Trusted-input path (the validator's own baseline). Miner replies must go through judge()."""
    if not isinstance(result, dict):
        return _zero(doc, hotkey, request_id, "no_result", latency_s)
    t0 = time.process_time()
    ds = score_document(doc.plan.schema_id, doc.truth, result)
    cpu = time.process_time() - t0
    # Logged, never zeroed: the score must be reproducible on any machine (Global Constraints).
    flags = ("cpu_budget",) if cpu > CPU_BUDGET_S else ()
    return Judgement(doc.doc_id, hotkey, request_id, ds.doc_acc, ds.valid,
                     "" if ds.valid else ds.reason, latency_s, cpu, ds.header, ds.f1_rows,
                     dict(ds.field_values), flags)


def brief(e: BaseException, limit: int = 200) -> str:
    """An exception's text as one printable line of at most `limit` chars. The text can come
    from what a miner sent, so it must not flood or forge log lines (review minor B)."""
    text = "".join(c if c.isprintable() else "?" for c in " ".join(str(e).split()))
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _latency(reply: Reply, timeout_s: float) -> float:
    try:
        lat = float(reply.latency_s)
    except (TypeError, ValueError):
        return timeout_s
    if reply.error == "timeout" or not math.isfinite(lat) or lat < 0:
        return timeout_s
    return min(lat, timeout_s)


def judge(doc: RenderedDoc, hotkey: str, request_id: str, reply: Reply, *,
          verify: Verify = verify_response, timeout_s: float = 20.0) -> Judgement:
    """Gate and score one miner reply. A reply that breaks a step the gates did not anticipate
    scores this miner 0 for this document, with reason `judge_error:<exception class>`, and the
    round goes on for everyone else (Minor 3). The one exception is VerifierUnavailable: a
    missing or changed bittensor SDK is the validator's fault, not the reply's, so it fails the
    round instead of scoring every miner 0 (review minor A)."""
    try:
        return _judge(doc, hotkey, request_id, reply, verify, timeout_s)
    except VerifierUnavailable:
        raise
    except Exception as e:  # noqa: BLE001 - one hostile reply must not abort the round
        log.warning("judge: %s on %s from %s: %s", type(e).__name__, doc.doc_id, hotkey,
                    brief(e))
        return _zero(doc, hotkey, request_id, f"judge_error:{type(e).__name__}",
                     _latency(reply, timeout_s))


def _judge(doc: RenderedDoc, hotkey: str, request_id: str, reply: Reply, verify: Verify,
           timeout_s: float) -> Judgement:
    latency = _latency(reply, timeout_s)
    if reply.error:
        return _zero(doc, hotkey, request_id, reply.error, latency)
    body = reply.body or b""
    if not verify(hotkey, request_id, body, reply.sig):
        return _zero(doc, hotkey, request_id, "bad_signature", latency)
    cap = check_response(body, len(doc.truth.get("line_items") or []))
    if not cap.ok:
        return _zero(doc, hotkey, request_id, "cap:" + cap.reason, latency)
    problem = envelope_problem(cap.obj, request_id, doc.plan.schema_id)
    if problem:
        return _zero(doc, hotkey, request_id, problem, latency)
    return judge_result(doc, hotkey, request_id, cap.obj["result"], latency)
