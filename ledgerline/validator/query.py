"""Signed, capped, concurrent POST /extract to miners (spec §3.4)."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import time
from collections.abc import Collection
from dataclasses import dataclass

import httpx

from ..protocol.auth import RequestSigner
from ..protocol.caps import MAX_BODY
from ..protocol.signing import SIG_HEADER

log = logging.getLogger(__name__)

PATH = "/extract"
OWNER_UID = 0  # the subnet owner's uid: never queried, never paid


def is_miner(uid: int, hotkey: str, validator: str, exclude: Collection[str]) -> bool:
    """The one rule for whom a validator queries and pays (spec §4.2): every registered neuron
    except the owner's uid, the validator itself and the excluded hotkeys. `loop.Validator`
    picks the miners it queries and the uids it weights with it, and `ledgerline recompute`
    checks a log's queried set and replays its weights with it."""
    return uid != OWNER_UID and hotkey != validator and hotkey not in exclude


@dataclass(frozen=True)
class Target:
    uid: int
    hotkey: str
    coldkey: str
    url: str


@dataclass(frozen=True)
class Reply:
    body: bytes | None
    sig: str | None
    status: int | None
    latency_s: float
    error: str = ""


def axon_url(axon: str | None, allow_local: bool) -> tuple[str | None, str]:
    if not axon:
        return None, "no_axon"
    host, sep, port = axon.rpartition(":")
    if not sep:
        return None, "bad_axon"
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
        p = int(port)
    except ValueError:
        return None, "bad_axon"
    if not 1 <= p <= 65535:
        return None, "bad_axon"
    special = (not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
               or ip.is_reserved or ip.is_unspecified)
    if special and not allow_local:
        return None, "address_refused"
    return (f"http://[{ip}]:{p}" if ip.version == 6 else f"http://{ip}:{p}"), ""


def axon_ip(axon: str | None) -> str | None:
    """The IP part of an "ip:port" / "[v6]:port" axon string (IP evidence, spec §6.5)."""
    if not axon:
        return None
    host, sep, _port = axon.rpartition(":")
    host = host.strip("[]")
    return host if sep and host else None


async def _fetch(client: httpx.AsyncClient, target: Target, body: bytes, signer: RequestSigner,
                 timeout: float) -> Reply:
    t0 = time.perf_counter()

    def elapsed() -> float:
        return time.perf_counter() - t0

    try:
        async with asyncio.timeout(timeout):
            # Sign as late as possible: btauth freshness is 10 s.
            headers = signer.headers(path=PATH, body=body, receiver=target.hotkey)
            headers["content-type"] = "application/json"
            async with client.stream("POST", target.url + PATH, content=body,
                                     headers=headers) as r:
                if 300 <= r.status_code < 400:
                    return Reply(None, None, r.status_code, elapsed(), "redirect")
                if r.status_code != 200:
                    return Reply(None, None, r.status_code, elapsed(), f"http_{r.status_code}")
                if r.headers.get("content-encoding", "identity") != "identity":
                    return Reply(None, None, 200, elapsed(), "encoding")
                chunks, size = [], 0
                async for chunk in r.aiter_raw():
                    size += len(chunk)
                    if size > MAX_BODY:
                        return Reply(None, None, 200, elapsed(), "body_too_large")
                    chunks.append(chunk)
                return Reply(b"".join(chunks), r.headers.get(SIG_HEADER), 200, elapsed())
    except TimeoutError:
        return Reply(None, None, None, timeout, "timeout")
    except httpx.ConnectError:
        return Reply(None, None, None, elapsed(), "connect")
    except httpx.TimeoutException:
        return Reply(None, None, None, elapsed(), "timeout")
    except httpx.HTTPError:
        return Reply(None, None, None, elapsed(), "http_error")
    except Exception as e:  # noqa: BLE001 - one miner's failure must not lose every reply
        log.warning("query to %s failed: %s", target.hotkey, type(e).__name__)
        return Reply(None, None, None, elapsed(), "http_error")


async def _query_miner(client: httpx.AsyncClient, target: Target, jobs: list[tuple[str, bytes]],
                       signer: RequestSigner, per_miner: int, timeout: float) -> dict[str, Reply]:
    sem = asyncio.Semaphore(per_miner)

    async def one(key: str, body: bytes) -> tuple[str, Reply]:
        async with sem:
            return key, await _fetch(client, target, body, signer, timeout)

    return dict(await asyncio.gather(*(one(k, b) for k, b in jobs)))


async def query_all(plan: dict[str, tuple[Target, list[tuple[str, bytes]]]],
                    signer: RequestSigner, *, per_miner: int = 2, timeout: float = 20.0,
                    transport: httpx.AsyncBaseTransport | None = None
                    ) -> dict[str, dict[str, Reply]]:
    async with httpx.AsyncClient(follow_redirects=False, trust_env=False, transport=transport,
                                 timeout=httpx.Timeout(timeout),
                                 headers={"accept-encoding": "identity"},
                                 limits=httpx.Limits(max_connections=None,
                                                     max_keepalive_connections=64)) as client:
        hks = list(plan)
        results = await asyncio.gather(*(_query_miner(client, plan[hk][0], plan[hk][1], signer,
                                                      per_miner, timeout) for hk in hks))
    return dict(zip(hks, results))


def run_queries(plan: dict[str, tuple[Target, list[tuple[str, bytes]]]], signer: RequestSigner,
                *, per_miner: int = 2, timeout: float = 20.0,
                transport: httpx.AsyncBaseTransport | None = None) -> dict[str, dict[str, Reply]]:
    # Needs a thread with no running loop: the validator keeps Playwright on its own thread
    # (gen.render.RenderThread) for this reason. `loop_factory` makes asyncio.run leave this
    # thread's *current* event loop alone (without it, asyncio.run sets and then clears it), so
    # a chain client that keeps its own loop as the thread's current loop is not disturbed.
    return asyncio.run(query_all(plan, signer, per_miner=per_miner, timeout=timeout,
                                 transport=transport), loop_factory=asyncio.new_event_loop)
