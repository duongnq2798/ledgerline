"""Signed, capped, concurrent POST /extract to miners (spec §3.4)."""

from __future__ import annotations

import asyncio
import concurrent.futures
import ipaddress
import time
from dataclasses import dataclass

import httpx

from ..protocol.auth import RequestSigner
from ..protocol.caps import MAX_BODY
from ..protocol.signing import SIG_HEADER

PATH = "/extract"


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
    special = (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
               or ip.is_reserved or ip.is_unspecified)
    if special and not allow_local:
        return None, "address_refused"
    return (f"http://[{ip}]:{p}" if ip.version == 6 else f"http://{ip}:{p}"), ""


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
                async for chunk in r.aiter_bytes():
                    size += len(chunk)
                    if size > MAX_BODY:
                        return Reply(None, None, 200, elapsed(), "body_too_large")
                    chunks.append(chunk)
                return Reply(b"".join(chunks), r.headers.get(SIG_HEADER), 200, elapsed())
    except TimeoutError:
        return Reply(None, None, None, timeout, "timeout")
    except httpx.DecodingError:
        return Reply(None, None, None, elapsed(), "encoding")
    except httpx.ConnectError:
        return Reply(None, None, None, elapsed(), "connect")
    except httpx.HTTPError:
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
    def go() -> dict[str, dict[str, Reply]]:
        return asyncio.run(query_all(plan, signer, per_miner=per_miner, timeout=timeout,
                                     transport=transport))

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return go()
    # A loop already runs in this thread (e.g. a leaked sync-Playwright loop): use a fresh one.
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(go).result()
