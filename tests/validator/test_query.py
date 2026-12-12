import asyncio
import gzip

import httpx
import pytest

from ledgerline.protocol.caps import MAX_BODY
from ledgerline.validator.query import Target, axon_url, run_queries


class FakeSigner:
    hotkey = "vali"

    def __init__(self):
        self.calls = []
        self.bodies = []

    def headers(self, *, path, body, receiver):
        self.calls.append((path, receiver))
        self.bodies.append(body)
        return {"x-test-receiver": receiver}


async def stream(data: bytes):
    yield data


T = Target(uid=1, hotkey="m1", coldkey="c1", url="http://m1.test:9000")


def plan(n=1, target=T):
    return {target.hotkey: (target, [(f"d{i}", b'{"q":%d}' % i) for i in range(n)])}


@pytest.mark.parametrize("axon,allow,expected", [
    ("77.216.230.5:8091", False, ("http://77.216.230.5:8091", "")),
    ("127.0.0.1:8091", False, (None, "address_refused")),
    ("127.0.0.1:8091", True, ("http://127.0.0.1:8091", "")),
    ("10.1.2.3:80", False, (None, "address_refused")),
    ("100.64.0.1:80", False, (None, "address_refused")),
    ("169.254.0.9:80", False, (None, "address_refused")),
    ("0.0.0.0:80", False, (None, "address_refused")),
    ("[::1]:80", False, (None, "address_refused")),
    ("[2001:4860::1]:80", False, ("http://[2001:4860::1]:80", "")),
    (None, False, (None, "no_axon")),
    ("garbage", False, (None, "bad_axon")),
    ("1.2.3.4:0", False, (None, "bad_axon")),
    ("example.com:80", False, (None, "bad_axon")),
])
def test_axon_url(axon, allow, expected):
    assert axon_url(axon, allow) == expected


def test_ok_reply_has_body_sig_latency():
    async def handler(req):
        assert req.headers["x-test-receiver"] == "m1"
        assert req.url.path == "/extract"
        assert req.content == s.bodies[-1] == b'{"q":0}'
        return httpx.Response(200, content=stream(b'{"ok":1}'), headers={"X-Ledgerline-Sig": "0xab"})

    s = FakeSigner()
    out = run_queries(plan(), s, transport=httpx.MockTransport(handler))
    r = out["m1"]["d0"]
    assert (r.body, r.sig, r.status, r.error) == (b'{"ok":1}', "0xab", 200, "")
    assert r.latency_s >= 0 and s.calls == [("/extract", "m1")]


def test_redirect_is_not_followed():
    calls = []

    async def handler(req):
        calls.append(req.url)
        return httpx.Response(302, headers={"location": "http://169.254.169.254/"})

    r = run_queries(plan(), FakeSigner(), transport=httpx.MockTransport(handler))["m1"]["d0"]
    assert r.error == "redirect" and len(calls) == 1


def test_http_error_status():
    async def handler(req):
        return httpx.Response(503)

    assert run_queries(plan(), FakeSigner(), transport=httpx.MockTransport(handler))["m1"]["d0"].error == "http_503"


def test_oversize_stream_is_cut():
    produced = []

    async def big():
        for _ in range(10_000):  # 640 MB if fully read
            produced.append(1)
            yield b"x" * 65536

    async def handler(req):
        return httpx.Response(200, content=big())

    r = run_queries(plan(), FakeSigner(), transport=httpx.MockTransport(handler))["m1"]["d0"]
    assert r.error == "body_too_large" and r.body is None
    assert len(produced) <= MAX_BODY // 65536 + 3


def test_slow_drip_times_out():
    async def drip():
        for _ in range(100):
            await asyncio.sleep(0.05)
            yield b" "

    async def handler(req):
        return httpx.Response(200, content=drip())

    r = run_queries(plan(), FakeSigner(), timeout=0.5,
                    transport=httpx.MockTransport(handler))["m1"]["d0"]
    assert r.error == "timeout" and r.latency_s == pytest.approx(0.5)


@pytest.mark.parametrize("enc", ["gzip", "gzip, identity", "br"])
def test_compressed_body_refused(enc):
    async def handler(req):
        return httpx.Response(200, content=stream(gzip.compress(b'{"ok":1}')),
                              headers={"content-encoding": enc})

    r = run_queries(plan(), FakeSigner(), transport=httpx.MockTransport(handler))["m1"]["d0"]
    assert r.status == 200 and r.error == "encoding" and r.body is None


def test_connect_error():
    async def handler(req):
        raise httpx.ConnectError("refused", request=req)

    assert run_queries(plan(), FakeSigner(), transport=httpx.MockTransport(handler))["m1"]["d0"].error == "connect"


def test_at_most_two_in_flight_per_miner_and_one_signature_per_request():
    inflight, peak = {"m1": 0, "m2": 0}, {"m1": 0, "m2": 0}

    async def handler(req):
        hk = req.headers["x-test-receiver"]
        inflight[hk] += 1
        peak[hk] = max(peak[hk], inflight[hk])
        await asyncio.sleep(0.02)
        inflight[hk] -= 1
        return httpx.Response(200, content=stream(b"{}"))

    t2 = Target(uid=2, hotkey="m2", coldkey="c2", url="http://m2.test:9000")
    s = FakeSigner()
    out = run_queries({**plan(8), **plan(8, t2)}, s, transport=httpx.MockTransport(handler))
    assert peak == {"m1": 2, "m2": 2}
    assert len(out["m1"]) == len(out["m2"]) == 8 and len(s.calls) == 16


def test_signer_failure_for_one_miner_does_not_lose_others():
    class Flaky(FakeSigner):
        def headers(self, *, path, body, receiver):
            if receiver == "m1":
                raise RuntimeError("boom")
            return super().headers(path=path, body=body, receiver=receiver)

    async def handler(req):
        return httpx.Response(200, content=stream(b"{}"))

    t2 = Target(uid=2, hotkey="m2", coldkey="c2", url="http://m2.test:9000")
    out = run_queries({**plan(), **plan(1, t2)}, Flaky(), transport=httpx.MockTransport(handler))
    assert out["m1"]["d0"].error == "http_error" and out["m1"]["d0"].body is None
    assert out["m2"]["d0"].error == "" and out["m2"]["d0"].body == b"{}"


def test_httpx_timeout_exception_maps_to_timeout():
    async def handler(req):
        raise httpx.ReadTimeout("slow", request=req)

    r = run_queries(plan(), FakeSigner(), transport=httpx.MockTransport(handler))["m1"]["d0"]
    assert r.error == "timeout"


def test_axon_ip():
    """Plan 3: the IP evidence of spec §6.5 is the host part of the logged axon."""
    from ledgerline.validator.query import axon_ip

    assert axon_ip("77.216.230.5:8091") == "77.216.230.5"
    assert axon_ip("[2001:db8::1]:8091") == "2001:db8::1"
    assert axon_ip(None) is None and axon_ip("") is None and axon_ip("no-port") is None
