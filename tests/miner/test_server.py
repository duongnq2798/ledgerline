import asyncio
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from ledgerline.miner.auth import Authorizer
from ledgerline.miner.server import MAX_REQUEST_BYTES, create_app
from ledgerline.protocol.auth import AuthFailed
from ledgerline.protocol.models import build_request, to_body
from ledgerline.protocol.signing import SIG_HEADER, response_message

RID = "ab" * 16


class FakeVerifier:
    def claimed_sender(self, headers):
        hk = headers.get("x-test-sender")
        if not hk:
            raise AuthFailed("MalformedAuth")
        return hk

    def verify(self, headers, body, *, path):
        hk = headers.get("x-test-sender")
        if not hk or path != "/extract":
            raise AuthFailed("BadSignature")
        return hk


class FakeSigner:
    def sign(self, message: bytes) -> bytes:
        return hashlib.sha512(message).digest()


class Stub:
    name = "stub"

    def __init__(self, out=None, sleep=0.0, boom=False):
        self.calls, self.out, self.sleep, self.boom = [], out, sleep, boom

    async def extract(self, job):
        self.calls.append(job)
        if self.sleep:
            await asyncio.sleep(self.sleep)
        if self.boom:
            raise RuntimeError("secret internal detail")
        return self.out if self.out is not None else {"total": 5}


def client(backend, allow=("vali",)):
    app = create_app(backend=backend, verifier=FakeVerifier(), authorizer=Authorizer(allow),
                     signer=FakeSigner())
    return TestClient(app)


def req_body(deadline_ms=20_000):
    return to_body(build_request("receipt.v1", b"\x89PNG", "image/png", RID, deadline_ms))


def test_unauthenticated_request_never_reaches_backend():
    b = Stub()
    r = client(b).post("/extract", content=req_body())
    assert r.status_code == 401 and b.calls == []


def test_unpermitted_sender_is_403():
    b = Stub()
    r = client(b).post("/extract", content=req_body(), headers={"x-test-sender": "stranger"})
    assert r.status_code == 403 and b.calls == []


def test_bad_request_is_422():
    r = client(Stub()).post("/extract", content=b'{"nope":1}', headers={"x-test-sender": "vali"})
    assert r.status_code == 422


def test_too_large_is_413():
    r = client(Stub()).post("/extract", content=b"x" * (MAX_REQUEST_BYTES + 1),
                            headers={"x-test-sender": "vali"})
    assert r.status_code == 413


def test_unauthenticated_garbage_is_401_not_422():
    # auth precedes parsing: an unauthenticated malformed body must not reach the parser
    r = client(Stub()).post("/extract", content=b"{{{")
    assert r.status_code == 401


def test_ok_envelope_and_signature():
    b = Stub(out={"total": 5, "currency": "VND"})
    r = client(b).post("/extract", content=req_body(), headers={"x-test-sender": "vali"})
    assert r.status_code == 200
    assert json.loads(r.content) == {"request_id": RID, "schema_id": "receipt.v1",
                                     "result": {"total": 5, "currency": "VND"}, "confidence": {}}
    expected = "0x" + hashlib.sha512(response_message(RID, r.content)).hexdigest()
    assert r.headers[SIG_HEADER] == expected
    job = b.calls[0]
    assert (job.request_id, job.schema_id, job.image, job.mime) == (RID, "receipt.v1", b"\x89PNG", "image/png")


def test_raw_bytes_pass_through_signed():
    r = client(Stub(out=b"[[[[")).post("/extract", content=req_body(), headers={"x-test-sender": "vali"})
    assert r.status_code == 200 and r.content == b"[[[[" and r.headers[SIG_HEADER].startswith("0x")


def test_deadline_is_504():
    r = client(Stub(sleep=3.0)).post("/extract", content=req_body(deadline_ms=1_000),
                                     headers={"x-test-sender": "vali"})
    assert r.status_code == 504


def test_backend_error_is_500_without_detail():
    r = client(Stub(boom=True)).post("/extract", content=req_body(), headers={"x-test-sender": "vali"})
    assert r.status_code == 500 and b"secret internal detail" not in r.content


def test_health_reveals_nothing():
    r = client(Stub()).get("/health")
    assert r.status_code == 200 and r.json() == {"ok": True}


@pytest.mark.chain
def test_real_btauth_end_to_end():
    bt = pytest.importorskip("bittensor")
    from ledgerline.protocol.auth import BtRequestSigner, BtRequestVerifier

    vali = bt.sp_core.Keypair.create_from_uri("//Alice")
    miner = bt.sp_core.Keypair.create_from_uri("//Bob")
    app = create_app(backend=Stub(), verifier=BtRequestVerifier(miner.ss58_address, [vali.ss58_address]),
                     authorizer=Authorizer([vali.ss58_address]), signer=miner)
    body = req_body()
    h = BtRequestSigner(vali).headers(path="/extract", body=body, receiver=miner.ss58_address)
    c = TestClient(app)
    assert c.post("/extract", content=body, headers=h).status_code == 200
    assert c.post("/extract", content=body, headers=h).status_code == 401  # replay


# -- review I6: the slot wait counts against the job's deadline ------------------------------


def _post_concurrently(app, bodies, headers):
    import httpx

    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://m") as c:
            return await asyncio.gather(*(c.post("/extract", content=b, headers=headers)
                                          for b in bodies))

    return asyncio.run(go())


def test_job_deadline_is_the_time_left_after_the_slot_wait():
    b = Stub(sleep=1.0)
    app = create_app(backend=b, verifier=FakeVerifier(), authorizer=Authorizer(["vali"]),
                     signer=FakeSigner(), max_concurrency=1)
    rs = _post_concurrently(app, [req_body(), req_body()], {"x-test-sender": "vali"})
    assert [r.status_code for r in rs] == [200, 200]
    first, second = sorted(j.deadline_s for j in b.calls)[::-1]
    assert 19.0 < first <= 20.0  # started at once
    assert second <= 20.0 - 0.9  # waited ~1 s for the slot: that time is gone from its budget


def test_request_that_gets_its_slot_too_late_is_504_without_running():
    b = Stub(sleep=3.0)
    app = create_app(backend=b, verifier=FakeVerifier(), authorizer=Authorizer(["vali"]),
                     signer=FakeSigner(), max_concurrency=1)
    rs = _post_concurrently(app, [req_body(), req_body(deadline_ms=1_500)],
                            {"x-test-sender": "vali"})
    assert sorted(r.status_code for r in rs) == [200, 504]
    assert len(b.calls) == 1  # the queued request never reached the backend


def test_default_concurrency_covers_the_vlm_fan_in():
    b = Stub(sleep=0.5)
    app = create_app(backend=b, verifier=FakeVerifier(), authorizer=Authorizer(["vali"]),
                     signer=FakeSigner())
    rs = _post_concurrently(app, [req_body()] * 8, {"x-test-sender": "vali"})
    assert all(r.status_code == 200 for r in rs)
    assert min(j.deadline_s for j in b.calls) > 19.0  # all 8 started without queueing


# -- review I7: no body is buffered for an unauthenticated request ---------------------------


def _asgi_post(app, headers, chunk=b"x" * 65536, declared=4_000_000):
    """Drive the ASGI app directly and count how often it pulls body chunks."""
    pulls = []

    async def receive():
        pulls.append(1)
        return {"type": "http.request", "body": chunk, "more_body": True}

    sent = []

    async def send(msg):
        sent.append(msg)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
             "method": "POST", "scheme": "http", "path": "/extract", "raw_path": b"/extract",
             "root_path": "", "query_string": b"", "server": ("m", 80), "client": ("c", 1),
             "headers": [(b"content-length", str(declared).encode()),
                         *((k.encode(), v.encode()) for k, v in headers.items())]}
    asyncio.run(app(scope, receive, send))
    return sent[0]["status"], len(pulls)


def test_unauthenticated_body_is_never_read():
    app = create_app(backend=Stub(), verifier=FakeVerifier(), authorizer=Authorizer(["vali"]),
                     signer=FakeSigner())
    assert _asgi_post(app, {}) == (401, 0)  # no sender header: 401 before any body chunk
    assert _asgi_post(app, {"x-test-sender": "stranger"}) == (403, 0)  # claims a non-allowed one
    status, pulls = _asgi_post(app, {"x-test-sender": "vali"}, declared=MAX_REQUEST_BYTES)
    assert status == 413 and 0 < pulls <= MAX_REQUEST_BYTES // 65536 + 2  # capped stream


def test_signed_sender_must_match_the_claimed_one():
    class Liar(FakeVerifier):
        def verify(self, headers, body, *, path):
            return "someone-else"

    app = create_app(backend=Stub(), verifier=Liar(), authorizer=Authorizer(["vali", "someone-else"]),
                     signer=FakeSigner())
    r = TestClient(app).post("/extract", content=req_body(), headers={"x-test-sender": "vali"})
    assert r.status_code == 401


def test_request_cap_fits_the_largest_validator_request():
    from ledgerline.protocol.models import MAX_IMAGE_BYTES

    big = to_body(build_request("receipt.v1", bytes(MAX_IMAGE_BYTES), "image/jpeg", RID))
    assert len(big) <= MAX_REQUEST_BYTES <= 4_200_000
    r = client(Stub()).post("/extract", content=big, headers={"x-test-sender": "vali"})
    assert r.status_code == 200
