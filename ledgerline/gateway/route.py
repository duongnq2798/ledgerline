"""Trusted-lane extraction (spec §10, G2, G3): sign, send, check, fall back.

The gateway sends an upload only to the miners in its trusted list (LEDGERLINE_GATEWAY_TRUSTED:
our own honest miners), best published skill first, and moves to the next one on any failure.
A reply is used only if it passes the validator's own gates (spec §5.1) minus scoring: the
miner's signature over the body, the §3.4 response caps, the envelope, and the schema. Requests
are signed with the gateway's own unregistered hotkey (btauth/1), never the validator's.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from ..protocol.auth import RequestSigner
from ..protocol.caps import check_response
from ..protocol.models import build_request, envelope_problem, new_request_id, to_body
from ..schemas import validate
from ..schemas.registry import MAX_ROWS
from ..validator.judge import Verify
from ..validator.query import Reply, Target, _fetch


@dataclass(frozen=True)
class TrustedMiner:
    hotkey: str
    url: str  # base URL, e.g. http://127.0.0.1:8091


@dataclass(frozen=True)
class Attempt:
    hotkey: str
    outcome: str  # "ok", or why this miner's reply was not used
    latency_s: float


@dataclass(frozen=True)
class Served:
    hotkey: str
    request_id: str
    result: dict[str, Any]
    confidence: dict[str, float]
    latency_s: float
    attempts: tuple[Attempt, ...]  # every miner asked, in order, the serving one last


class NoAnswer(Exception):
    """No trusted miner's answer can be returned. `reason`: "daily_cap", "anon_share" or
    "key_quota" (a limit stopped the call; nothing was sent), or "all_failed" (every trusted
    miner was tried)."""

    def __init__(self, reason: str, attempts: Sequence[Attempt] = ()) -> None:
        super().__init__(reason)
        self.reason, self.attempts = reason, tuple(attempts)


def confidence_of(obj: Any) -> dict[str, float]:
    """The envelope's per-field confidence, if the miner gave one: only str -> number in
    [0, 1] entries are kept (spec §3.2 makes it optional; our miners send {})."""
    if not isinstance(obj, dict):
        return {}
    return {k: float(v) for k, v in sorted(obj.items())
            if isinstance(k, str) and isinstance(v, int | float) and not isinstance(v, bool)
            and 0 <= v <= 1 and math.isfinite(v)}  # range first: no float() of a huge int


def check_reply(hotkey: str, request_id: str, schema_id: str, reply: Reply,
                verify: Verify) -> tuple[dict[str, Any], dict[str, float]] | str:
    """(result, confidence) when the reply is usable, else the reason it is not."""
    if reply.error:
        return reply.error
    body = reply.body or b""
    if not verify(hotkey, request_id, body, reply.sig):
        return "bad_signature"
    cap = check_response(body, MAX_ROWS)  # no ground truth: the absolute row cap (200)
    if not cap.ok:
        return "cap:" + cap.reason
    problem = envelope_problem(cap.obj, request_id, schema_id)
    if problem:
        return problem
    result = cap.obj["result"]
    if validate(schema_id, result):
        return "schema"
    try:
        confidence = confidence_of(cap.obj.get("confidence"))
    except Exception:  # noqa: BLE001  backstop: whatever a signed reply holds, it falls back, never raises
        return "bad_confidence"
    return result, confidence


async def extract_trusted(order: Sequence[TrustedMiner], schema_id: str, image: bytes,
                          mime: str, *, signer: RequestSigner, verify: Verify,
                          try_call: Callable[[bool], str], timeout_s: float = 20.0,
                          transport: httpx.AsyncBaseTransport | None = None) -> Served:
    """Ask the miners in `order` one at a time until one answers usably. `try_call(first)` is
    asked before every call and may refuse it (a cap or a quota), which ends the request."""
    attempts: list[Attempt] = []
    async with httpx.AsyncClient(transport=transport, follow_redirects=False, trust_env=False,
                                 timeout=httpx.Timeout(timeout_s),
                                 headers={"accept-encoding": "identity"}) as client:
        for k, miner in enumerate(order):
            why = try_call(k == 0)
            if why:
                raise NoAnswer(why, attempts)
            rid = new_request_id()
            body = to_body(build_request(schema_id, image, mime, rid, int(timeout_s * 1000)))
            reply = await _fetch(client, Target(-1, miner.hotkey, "", miner.url.rstrip("/")),
                                 body, signer, timeout_s)
            got = check_reply(miner.hotkey, rid, schema_id, reply, verify)
            if isinstance(got, str):
                attempts.append(Attempt(miner.hotkey, got, round(reply.latency_s, 3)))
                continue
            attempts.append(Attempt(miner.hotkey, "ok", round(reply.latency_s, 3)))
            return Served(miner.hotkey, rid, got[0], got[1], round(reply.latency_s, 3),
                          tuple(attempts))
    raise NoAnswer("all_failed", attempts)
