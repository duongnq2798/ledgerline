"""Miner HTTP app: POST /extract (btauth/1 verified, fail-closed), GET /health.

Order: declared size (413) -> header pre-check (401) -> claimed sender allowed (403) -> body
read, capped (413) -> signature over the body (401) -> authorization (403) -> parse (422) ->
backend. The pre-check means an unauthenticated client never gets its body buffered (review
I7): only a request whose headers name an allowlisted sender, this miner as receiver and a
fresh nonce is read, and then at most MAX_REQUEST_BYTES of it.
Concurrency: at most `max_concurrency` backends run at once; excess requests wait for a slot,
and the wait counts against the job deadline: the backend's `Job.deadline_s` is the time left
when it gets the slot, measured from the request's arrival (a request that never gets a slot,
or gets one too late, is a 504).
"""

from __future__ import annotations

import asyncio
import logging
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError

from ..protocol.auth import AuthFailed, RequestVerifier
from ..protocol.models import (
    ENVELOPE_BYTES,
    MAX_IMAGE_B64,
    ExtractRequest,
    ExtractResponse,
    to_body,
)
from ..protocol.signing import SIG_HEADER, Signer, sign_response
from .auth import Authorizer
from .backends import Backend, Job

# The largest request the validator sends: a MAX_IMAGE_BYTES document image, base64-encoded,
# plus the JSON envelope. 4,198,400 bytes (~4 MiB); see protocol.models for the derivation.
MAX_REQUEST_BYTES = MAX_IMAGE_B64 + ENVELOPE_BYTES
PATH = "/extract"
MIN_JOB_S = 0.25  # a backend gets at least this much time, or the request is a 504
log = logging.getLogger("ledgerline.miner")


def _err(status: int, code: str) -> JSONResponse:
    return JSONResponse({"error": code}, status_code=status)


def create_app(*, backend: Backend, verifier: RequestVerifier, authorizer: Authorizer,
               signer: Signer, max_concurrency: int = 8) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    gate = asyncio.Semaphore(max_concurrency)

    @app.get("/health")
    async def health() -> dict[str, bool]:
        return {"ok": True}

    async def _run(req: ExtractRequest, image: bytes, arrived: float):
        async with gate:
            remaining = req.deadline_ms / 1000 - (time.monotonic() - arrived)
            if remaining < MIN_JOB_S:  # not worth starting: the reply would be late anyway
                raise TimeoutError
            return await backend.extract(Job(req.request_id, req.schema_id, image,
                                             req.image.mime, remaining))

    @app.post(PATH)
    async def extract(request: Request) -> Response:
        arrived = time.monotonic()
        declared = request.headers.get("content-length", "0")
        if not declared.isdigit() or int(declared) > MAX_REQUEST_BYTES:
            return _err(413, "too_large")
        try:  # headers only: nothing of the body has been read yet
            claimed = verifier.claimed_sender(request.headers)
        except AuthFailed as e:
            log.info("401 %s (pre-check)", e)
            return _err(401, "unauthorized")
        if not authorizer.allowed(claimed):
            log.info("403 %s (pre-check)", claimed)
            return _err(403, "forbidden")
        raw = bytearray()
        async for chunk in request.stream():
            raw += chunk
            if len(raw) > MAX_REQUEST_BYTES:
                return _err(413, "too_large")
        body = bytes(raw)
        try:
            sender = verifier.verify(request.headers, body, path=PATH)
        except AuthFailed as e:
            log.info("401 %s", e)
            return _err(401, "unauthorized")
        if sender != claimed:  # verify authenticates the very header the pre-check read
            log.info("401 sender mismatch")
            return _err(401, "unauthorized")
        if not authorizer.allowed(sender):
            log.info("403 %s", sender)
            return _err(403, "forbidden")
        try:
            req = ExtractRequest.model_validate_json(body)
        except ValidationError:
            return _err(422, "bad_request")
        budget = req.deadline_ms / 1000 - (time.monotonic() - arrived) - 0.5
        try:
            out = await asyncio.wait_for(_run(req, req.image.decode(), arrived),
                                         timeout=max(0.5, budget))
            if isinstance(out, bytes | bytearray):
                resp = bytes(out)
            else:
                resp = to_body(ExtractResponse(request_id=req.request_id,
                                               schema_id=req.schema_id, result=out))
        except TimeoutError:
            return _err(504, "deadline")
        except Exception:
            log.exception("backend %s failed", getattr(backend, "name", "?"))
            return _err(500, "backend_error")
        return Response(resp, media_type="application/json",
                        headers={SIG_HEADER: sign_response(signer, req.request_id, resp)})

    return app
