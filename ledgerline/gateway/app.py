"""The public gateway (spec §10): upload page, POST /v1/extract, links to the public logs.

Order of checks on an extraction, cheapest first, all before any miner call:
another site's page (403) -> API key, if one is sent (401) -> daily budget and key quota
(503/429) -> in-flight limit (503) -> per-IP limit (429) -> body read with a size cap and a read
deadline (413/408) -> in-flight limit again, now taking the slot (503): a slow upload never holds
one -> form (400) ->
schema_id (422) -> upload caps and decoding (413/415/422) -> trusted miners (502/504).

Run it as ONE process with ONE worker (uvicorn --workers 1): the per-IP limiter, the in-flight
count and the daily-cap ledger live in this process, so each extra worker would multiply the
caps.

The upload lives only in memory; the per-request log line carries sizes, the sha256, the
serving miner and timings, never the bytes, the IP address or the API key (G7).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from ..protocol.auth import RequestSigner
from ..schemas import SCHEMA_IDS
from ..validator.judge import Verify
from ..validator.logs import log_name
from .accuracy import Book, BookCache
from .checks import check_result
from .form import FormError, parse_multipart
from .inputs import MAX_UPLOAD_BYTES, UploadRejected, prepare_upload
from .limits import IpLimiter, KeyEntry, KeyStore, KeyStoreError, UsageLedger
from .pages import BANNER, PRIVACY, error_page, result_page, upload_page
from .route import NoAnswer, TrustedMiner, extract_trusted

log = logging.getLogger("ledgerline.gateway")

READ_DEADLINE_S = 30.0  # the whole upload must arrive within this
FORM_OVERHEAD = 64 * 1024  # multipart headers and the schema field around the file
HTML_HEADERS = {"content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                           "form-action 'self'; base-uri 'none'; "
                                           "frame-ancestors 'none'",
                "x-content-type-options": "nosniff", "referrer-policy": "same-origin",
                "cache-control": "no-store"}
NOTICE = BANNER + " " + PRIVACY
DAILY_CAP = "today's extraction budget is used up; it resets at 00:00 UTC"
ANON_SHARE = ("today's budget for uploads without an API key is used up; requests with an API "
              "key still work; it resets at 00:00 UTC")
BUSY = "the gateway is busy; try again in a minute"
VISITOR_RE = re.compile(r"[0-9a-f]{64}")
ROUND_RE = re.compile(r"[0-9]{1,9}")  # ASCII digits only: \d would take other scripts' digits


class GatewayError(Exception):
    def __init__(self, status: int, code: str, detail: str, headers: dict | None = None):
        super().__init__(detail)
        self.status, self.code, self.detail, self.headers = status, code, detail, headers


@dataclass
class Gateway:
    trusted: tuple[TrustedMiner, ...]
    book: BookCache
    keys: KeyStore
    usage: UsageLedger
    ips: IpLimiter
    signer: RequestSigner
    verify: Verify
    public_url: str = ""  # the public log server (port 8100), for the redirects
    timeout_s: float = 20.0  # per miner call: the validator's own deadline
    max_inflight: int = 2  # extractions at once; spec §3.4 allows 2 in flight per miner
    transport: httpx.AsyncBaseTransport | None = None  # tests: in-process miners
    clock: Callable[[], float] = time.monotonic
    inflight: int = 0
    max_reading: int = 8  # uploads arriving at once: at most 8 x 10 MiB of memory
    reading: int = 0


def identity_problem(hotkey: str, trusted: Sequence[str], book: Book) -> str:
    """Why `hotkey` must not sign gateway requests, or "" (G3). The gateway is internet-facing,
    so it runs on its own unregistered hotkey: never the validator's, never a miner's."""
    if hotkey in trusted:
        return "the gateway hotkey is one of the trusted miners"
    if hotkey == book.validator:
        return ("the gateway hotkey is the validator's hotkey; set LEDGERLINE_WALLET_HOTKEY to "
                "the dedicated 'gateway' hotkey")
    if hotkey in book.registered:
        return "the gateway hotkey is registered on the subnet; use an unregistered hotkey"
    return ""


def client_ip(request: Request) -> str:
    # uvicorn runs with proxy_headers=False: X-Forwarded-For cannot pick the address.
    return request.client.host if request.client else "unknown"


def refuse_other_sites(request: Request) -> None:
    """A page elsewhere must not spend its visitors' extractions through their browsers. Browsers
    send Origin with every POST (this page's own form: its own host); programs send none."""
    origin = request.headers.get("origin")
    if origin is not None and origin.partition("://")[2] != request.headers.get("host", ""):
        raise GatewayError(403, "cross_site", "another site's page cannot send files here")


def site_visitor(request: Request) -> str:
    """Who a request sent with the public site's key is for. The site's server makes the call, so
    the address here is the site's; it sends a keyed hash of its visitor's address instead, and
    the hourly limit counts that. Only the site's key may say so (see api_extract)."""
    visitor = request.headers.get("x-ledgerline-visitor", "")
    if not VISITOR_RE.fullmatch(visitor):
        raise GatewayError(400, "bad_visitor", "the site's key needs X-Ledgerline-Visitor: "
                           "64 hex digits")
    return "site:" + visitor


async def read_capped(request: Request, cap: int) -> bytes:
    cl = request.headers.get("content-length", "")
    if cl.isdigit() and int(cl) > cap:
        raise GatewayError(413, "too_large", f"the request is over {cap:,} bytes")
    buf = bytearray()

    async def read() -> None:
        async for chunk in request.stream():
            buf.extend(chunk)
            if len(buf) > cap:
                raise GatewayError(413, "too_large", f"the request is over {cap:,} bytes")

    try:
        await asyncio.wait_for(read(), READ_DEADLINE_S)
    except TimeoutError:
        raise GatewayError(408, "slow_upload", "the upload did not arrive in time") from None
    return bytes(buf)


class NoSniff:
    """ASGI middleware: X-Content-Type-Options: nosniff on every response that lacks it (the
    JSON API, the redirects, and Starlette's own 404 and 405); the HTML pages set it already."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        async def send_nosniff(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                if not any(k.lower() == b"x-content-type-options" for k, _ in headers):
                    headers.append((b"x-content-type-options", b"nosniff"))
                    message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_nosniff if scope["type"] == "http" else send)


def create_gateway_app(gw: Gateway) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(NoSniff)
    by_hotkey = {m.hotkey: m for m in gw.trusted}

    def admit(client: str, key: KeyEntry | None) -> None:
        if gw.usage.remaining() <= 0:
            raise GatewayError(503, "daily_cap", DAILY_CAP)
        if key is None and gw.usage.remaining(keyed=False) <= 0:
            raise GatewayError(503, "daily_cap", ANON_SHARE)
        if key is not None and gw.usage.key_used(key.id) >= key.daily:
            raise GatewayError(429, "key_quota", f"this key's quota of {key.daily} extractions "
                               "per day is used up; it resets at 00:00 UTC")
        if gw.inflight >= gw.max_inflight or gw.reading >= gw.max_reading:
            raise GatewayError(503, "busy", BUSY)
        # Last, so a refusal that is not the client's doing costs none of its hour.
        if not gw.ips.allow(client):
            raise GatewayError(429, "ip_rate", f"at most {gw.ips.per_hour} extractions per "
                               "hour from one address; try again later")

    async def extract(schema_id: str, data: bytes, key: KeyEntry | None,
                      rec: dict[str, Any]) -> dict[str, Any]:
        if schema_id not in SCHEMA_IDS:
            raise GatewayError(422, "schema_id", f"unknown schema_id {schema_id[:64]!r}; use "
                               f"one of {', '.join(SCHEMA_IDS)}")
        rec["schema_id"] = schema_id
        try:
            prep = await asyncio.to_thread(prepare_upload, data)
        except UploadRejected as e:
            raise GatewayError(e.status, e.code, e.detail) from None
        rec.update(kind=prep.kind, sent=[prep.width, prep.height, len(prep.image)])
        book = await asyncio.to_thread(gw.book.get)
        order = [by_hotkey[hk] for hk in book.order(list(by_hotkey))]

        def try_call(first: bool) -> str:
            return gw.usage.try_call(first=first, key_id=key.id if key else None,
                                     key_quota=key.daily if key else None)

        try:
            served = await asyncio.wait_for(
                extract_trusted(order, schema_id, prep.image, prep.mime, signer=gw.signer,
                                verify=gw.verify, try_call=try_call, timeout_s=gw.timeout_s,
                                transport=gw.transport),
                gw.timeout_s * len(order) + 10)
        except NoAnswer as e:
            rec["attempts"] = [[a.hotkey, a.outcome, a.latency_s] for a in e.attempts]
            if e.reason in ("daily_cap", "anon_share"):
                raise GatewayError(503, "daily_cap", DAILY_CAP if e.reason == "daily_cap"
                                   else ANON_SHARE) from None
            if e.reason == "key_quota":
                raise GatewayError(429, "key_quota", "this key's daily quota is used up") \
                    from None
            raise GatewayError(502, "no_answer", "no trusted miner returned a usable answer; "
                               "try again later") from None
        except TimeoutError:
            raise GatewayError(504, "timeout", "the miners did not answer in time") from None
        rec.update(miner=served.hotkey,
                   attempts=[[a.hotkey, a.outcome, a.latency_s] for a in served.attempts])
        ctx = book.context(served.hotkey, schema_id)
        return {"schema_id": schema_id, "result": served.result,
                "confidence": served.confidence,
                "checks": check_result(served.result),
                "served_by": {"hotkey": served.hotkey,
                              "uid": (ctx["miner"] or {}).get("uid"),
                              "latency_s": served.latency_s, "request_id": served.request_id,
                              "attempts": [{"hotkey": a.hotkey, "outcome": a.outcome,
                                            "latency_s": a.latency_s}
                                           for a in served.attempts]},
                "accuracy": ctx,
                "upload": {"bytes": len(data), "sha256": rec["sha256"], "kind": prep.kind,
                           "sent_mime": prep.mime, "sent_width": prep.width,
                           "sent_height": prep.height},
                "notice": NOTICE}

    async def handle(request: Request, route: str, key: KeyEntry | None,
                     get_input: Callable[[bytes], tuple[str, bytes]],
                     cap: int, client: str | None = None) -> dict[str, Any]:
        """Admit, read, extract; logs one line whatever happens."""
        t0 = gw.clock()
        rec: dict[str, Any] = {"route": route, "key_id": key.id if key else None}
        try:
            refuse_other_sites(request)
            client = client or client_ip(request)
            admit(client, key)
            gw.reading += 1
            try:
                body = await read_capped(request, cap)
            finally:
                gw.reading -= 1
            if gw.inflight >= gw.max_inflight:
                gw.ips.forgive(client)
                raise GatewayError(503, "busy", BUSY)
            gw.inflight += 1
            try:
                schema_id, data = get_input(body)
                rec.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
                answer = await extract(schema_id, data, key, rec)
            finally:
                gw.inflight -= 1
            rec["status"] = 200
            return answer
        except GatewayError as e:
            rec.update(status=e.status, code=e.code)
            raise
        finally:
            rec["latency_s"] = round(gw.clock() - t0, 3)
            log.info("gateway %s", json.dumps(rec, sort_keys=True))

    def html(text: str, status: int = 200) -> HTMLResponse:
        return HTMLResponse(text, status, headers=HTML_HEADERS)

    @app.get("/")
    async def index() -> HTMLResponse:
        book = await asyncio.to_thread(gw.book.get)
        miners = [{"hotkey": hk, "skill": book.skill(hk)}
                  for hk in book.order(list(by_hotkey))]
        return html(upload_page(SCHEMA_IDS, miners, gw.ips.per_hour))

    def form_input(request: Request) -> Callable[[bytes], tuple[str, bytes]]:
        def get(body: bytes) -> tuple[str, bytes]:
            try:
                form = parse_multipart(body, request.headers.get("content-type", ""))
            except FormError as e:
                raise GatewayError(400, "bad_form", str(e)) from None
            f, s = form.get("file"), form.get("schema_id")
            if f is None or not f.is_file or s is None:
                raise GatewayError(400, "bad_form", "the form needs a file and a schema_id")
            return s.data.decode("utf-8", "replace").strip(), f.data
        return get

    @app.post("/extract")
    async def page_extract(request: Request) -> HTMLResponse:
        try:
            answer = await handle(request, "page", None, form_input(request),
                                  MAX_UPLOAD_BYTES + FORM_OVERHEAD)
        except GatewayError as e:
            return html(error_page(e.status, e.code, e.detail), e.status)
        return html(result_page(answer["schema_id"], answer))

    @app.post("/v1/extract")
    async def api_extract(request: Request) -> JSONResponse:
        auth = request.headers.get("authorization", "")
        try:
            key = gw.keys.lookup(auth[7:].strip()) if auth[:7].lower() == "bearer " else None
        except KeyStoreError:
            log.error("gateway keys store unreadable")
            return JSONResponse({"error": "keys_unavailable", "detail": "the API key store is "
                                 "unavailable; try again later"}, 503)
        if key is None and auth:
            return JSONResponse({"error": "api_key", "detail": "this API key is not valid; send a "
                                 "valid one as 'Authorization: Bearer <key>', or send no "
                                 "Authorization header"}, 401,
                                headers={"www-authenticate": "Bearer"})
        schema_id = request.query_params.get("schema_id", "")
        try:
            route, client = "api", None
            if key is not None and key.site:  # a visitor of the site has no key of their own
                route, client, key = "site", site_visitor(request), None
            answer = await handle(request, route, key, lambda body: (schema_id, body),
                                  MAX_UPLOAD_BYTES, client)
        except GatewayError as e:
            return JSONResponse({"error": e.code, "detail": e.detail}, e.status)
        return JSONResponse(answer)

    @app.get("/health")
    async def health() -> dict[str, Any]:
        book = await asyncio.to_thread(gw.book.get)
        return {"ok": True, "trusted_miners": len(gw.trusted),
                "published_round": book.latest_round, "budget_left_today": gw.usage.remaining()}

    def to_public(path: str) -> Response:
        if not gw.public_url:
            return JSONResponse({"error": "not_found"}, 404)
        return RedirectResponse(gw.public_url.rstrip("/") + path, 307)

    @app.get("/leaderboard")
    async def leaderboard() -> Response:
        return to_public("/")

    @app.get("/rounds")
    async def rounds() -> Response:
        return to_public("/rounds/index.html")

    @app.get("/rounds/{i}")
    async def round_page(i: str) -> Response:
        # A str segment checked here: Starlette's int convertor takes any number of digits,
        # and a 5000-digit one made int() raise (a 500 and a traceback per request).
        if not ROUND_RE.fullmatch(i):
            return JSONResponse({"error": "not_found"}, 404)
        return to_public("/rounds/" + log_name(int(i)).removesuffix(".json.gz") + ".html")

    return app
