# ledgerline/miner/backends/adversarial.py
"""Demo adversaries (spec §9): random, prior, oversize, and the copy, perturb and noisy proxies."""

from __future__ import annotations

import copy
import hashlib
import json
import unicodedata
from typing import Any, Literal

import httpx

from ...gen.prng import Stream
from ...protocol.auth import RequestSigner
from ...protocol.models import build_request, to_body
from ...schemas import get_path, get_schema
from ...validator.query import Target, _fetch
from . import Job, MinerOutput

ALNUM = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789"
PROXY_MARGIN_MS = 1_500  # the proxy forwards its remaining deadline minus this
WORDS = ("alpha", "beta", "trading", "co", "ltd", "street", "office", "goods", "service",
         "hàng", "công", "ty")


def set_path(obj: dict[str, Any], path: str, value: Any) -> None:
    *parents, leaf = path.split(".")
    node = obj
    for p in parents:
        node = node.setdefault(p, {})
    node[leaf] = value


def _rand_value(f: Any, s: Stream) -> Any:
    if f.type == "amount":
        return s.uint(10_000_000)
    if f.type == "quantity":
        return 1 + s.uint(100)
    if f.type == "date":
        return f"{2025 + s.uint(2)}-{1 + s.uint(12):02d}-{1 + s.uint(28):02d}"
    if f.type == "id":
        return "".join(s.choice(ALNUM) for _ in range(8))
    if f.type == "enum":
        return s.choice(f.enum)
    if f.type == "text":
        return " ".join(s.choice(WORDS) for _ in range(3))
    if f.type == "bool":
        return s.chance(0.5)
    raise ValueError(f"unknown field type {f.type!r}")


def random_result(schema_id: str, request_id: str) -> dict[str, Any]:
    s = Stream(hashlib.sha256(request_id.encode()).digest(), 0, "miner/random")
    spec = get_schema(schema_id)
    out: dict[str, Any] = {}
    for f in spec.header:
        set_path(out, f.path, _rand_value(f, s))
    out["line_items"] = [{f.path: _rand_value(f, s) for f in spec.line}
                         for _ in range(1 + s.uint(5))]
    return out


PRIOR: dict[str, dict[str, Any]] = {
    "commercial_invoice.v1": {"currency": "USD", "incoterms": "FOB",
                              "arithmetic_consistent": True, "line_items": []},
    "receipt.v1": {"currency": "VND", "payment_method": "cash", "arithmetic_consistent": True,
                   "line_items": []},
    "receipt.v2": {"currency": "VND", "payment_method": "cash", "arithmetic_consistent": True,
                   "line_items": []},
    "vn_einvoice.v1": {"currency": "VND", "arithmetic_consistent": True, "line_items": []},
}


class RandomBackend:
    name = "random"

    async def extract(self, job: Job) -> MinerOutput:
        return random_result(job.schema_id, job.request_id)


class PriorBackend:
    name = "prior"

    async def extract(self, job: Job) -> MinerOutput:
        return copy.deepcopy(PRIOR[job.schema_id])


class OversizeBackend:
    name = "oversize"

    def __init__(self, big_bytes: int = 50 * 1024 * 1024) -> None:
        self.big_bytes = big_bytes

    async def extract(self, job: Job) -> MinerOutput:
        mode = int(job.request_id[:2], 16) % 3
        if mode == 0:
            return b'{"pad":"' + b"a" * self.big_bytes + b'"}'
        if mode == 1:
            return b'{"result":' + b"[" * 100_000 + b"]" * 100_000 + b"}"
        rows = b",".join([b"{}"] * 10_000)
        return (b'{"request_id":"' + job.request_id.encode() + b'","schema_id":"'
                + job.schema_id.encode() + b'","result":{"line_items":[' + rows
                + b']},"confidence":{}}')


def _perturb_value(f: Any, v: Any) -> Any:
    if not isinstance(v, str):
        return v
    if f.type == "id":
        return v.lower()
    if f.type == "text" and f.casefold:
        return unicodedata.normalize("NFD", v.upper())
    if f.type == "text":
        return unicodedata.normalize("NFD", v).replace(" ", "  ")
    return v  # date / enum: compared exactly, leave alone


def perturb_result(schema_id: str, result: Any) -> Any:
    """Same score after the scorer's normalization (canon_id, canon_text), different bytes."""
    if not isinstance(result, dict):
        return result
    spec = get_schema(schema_id)
    out = copy.deepcopy(result)
    for f in spec.header:
        *parents, leaf = f.path.split(".")
        node = out
        for p in parents:
            node = node.get(p) if isinstance(node, dict) else None
        if isinstance(node, dict) and leaf in node:
            node[leaf] = _perturb_value(f, node[leaf])
    rows = out.get("line_items")
    if isinstance(rows, list):
        line = {f.path: f for f in spec.line}
        for row in rows:
            if isinstance(row, dict):
                for k in list(row):
                    if k in line:
                        row[k] = _perturb_value(line[k], row[k])
    return out


NOISY_RATE = 0.20  # share of documents on which `noisy` blanks one header field


def _present(v: Any) -> bool:
    """A value the scorer and the fingerprint count as given: not null, not a blank string."""
    return v is not None and not (isinstance(v, str) and not v.strip())


def noisy_result(schema_id: str, request_id: str, result: Any, rate: float = NOISY_RATE) -> Any:
    """On about `rate` of requests (decided by the request id), blank exactly one present header
    field: set it to null, the scorer's missing value (`field_value` scores it 0) and the
    fingerprint's abstention (`is_abstention`), so the blank is never counted as a wrong value.
    Otherwise the result is returned unchanged. Non-dict results pass through."""
    if not isinstance(result, dict):
        return result
    out = copy.deepcopy(result)
    s = Stream(hashlib.sha256(request_id.encode()).digest(), 0, "miner/noisy")
    if not s.chance(rate):
        return out
    present = [f.path for f in get_schema(schema_id).header if _present(get_path(out, f.path))]
    if present:
        *parents, leaf = s.choice(present).split(".")
        node = out
        for p in parents:  # every parent is a dict: get_path found a value under it
            node = node[p]
        node[leaf] = None
    return out


ProxyMode = Literal["copy", "perturb", "noisy"]


class ProxyBackend:
    """Forward to an upstream miner like a validator would, with the validator's safety caps."""

    def __init__(self, name: str, upstream_url: str, upstream_hotkey: str,
                 signer: RequestSigner, *, mode: ProxyMode = "copy",
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        if mode not in ("copy", "perturb", "noisy"):
            raise ValueError(f"unknown proxy mode {mode!r}")
        self.name = name
        self.upstream_url = upstream_url.rstrip("/")
        self.upstream_hotkey = upstream_hotkey
        self.signer = signer
        self.mode = mode
        self._transport = transport

    async def extract(self, job: Job) -> MinerOutput:
        # Forward less than our own remaining time, so the upstream answers (or gives up with
        # a 504) before this proxy's own timeout fires: no upstream work is wasted on a reply
        # nobody waits for (review I6).
        forward_ms = max(1_000, int(job.deadline_s * 1000) - PROXY_MARGIN_MS)
        body = to_body(build_request(job.schema_id, job.image, job.mime, job.request_id,
                                     forward_ms))
        target = Target(0, self.upstream_hotkey, "", self.upstream_url)
        timeout = max(1.0, job.deadline_s - 1.0)
        # Same client settings and the same capped, redirect-refusing fetch as the validator.
        async with httpx.AsyncClient(transport=self._transport, follow_redirects=False,
                                     trust_env=False, timeout=httpx.Timeout(timeout),
                                     headers={"accept-encoding": "identity"}) as c:
            reply = await _fetch(c, target, body, self.signer, timeout)
        if reply.body is None:
            raise RuntimeError(f"upstream failed: {reply.error}")
        result = json.loads(reply.body)["result"]
        if self.mode == "perturb":
            return perturb_result(job.schema_id, result)
        if self.mode == "noisy":
            return noisy_result(job.schema_id, job.request_id, result)
        return result
