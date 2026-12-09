# tests/test_network_e2e.py
"""Validator + real miner apps + proxies over ASGI, on FakeChain."""

import hashlib
import json

import httpx

from ledgerline.gen.round import RenderedDoc, build_truth, doc_id, plan_round, truth_sha256
from ledgerline.miner.auth import Authorizer
from ledgerline.miner.backends.adversarial import (
    OversizeBackend,
    PriorBackend,
    ProxyBackend,
    RandomBackend,
)
from ledgerline.miner.server import create_app
from ledgerline.protocol.auth import AuthFailed
from ledgerline.protocol.caps import MAX_BODY
from ledgerline.protocol.signing import response_message
from ledgerline.validator.chain import Neuron
from ledgerline.validator.fakechain import FakeChain
from ledgerline.validator.loop import Validator, ValidatorConfig, init_validator
from ledgerline.validator.randomness import DELTA

TRUTH: dict[bytes, dict] = {}


def make_docs(seed):
    out = []
    for p in plan_round(seed, 4):
        truth = build_truth(p).truth
        did = doc_id(seed, p.doc_idx)
        img = b"img/" + did.encode()
        TRUTH[img] = truth
        out.append(
            RenderedDoc(
                did,
                p,
                truth,
                img,
                "image/png",
                hashlib.sha256(img).hexdigest(),
                truth_sha256(truth),
            )
        )
    return out


class Oracle:
    name = "oracle"

    async def extract(self, job):
        return TRUTH[job.image]


class KeyedSigner:
    """Fake sr25519: the signature binds the hotkey and the message."""

    def __init__(self, hk):
        self.hotkey = hk

    def sign(self, message):
        return hashlib.sha512(self.hotkey.encode() + message).digest()

    def headers(self, *, path, body, receiver):
        return {"x-test-sender": self.hotkey, "x-test-receiver": receiver}


class HeaderVerifier:
    def __init__(self, me):
        self.me = me

    def verify(self, headers, body, *, path):
        if headers.get("x-test-receiver") != self.me or not headers.get("x-test-sender"):
            raise AuthFailed("WrongReceiver")
        return headers["x-test-sender"]


def verify(hk, rid, body, sig):
    return sig == "0x" + hashlib.sha512(hk.encode() + response_message(rid, body)).hexdigest()


class Router(httpx.AsyncBaseTransport):
    def __init__(self):
        self.apps = {}

    async def handle_async_request(self, request):
        return await self.apps[request.url.port].handle_async_request(request)


def test_network_round_trip(tmp_path):
    router = Router()
    up = "http://127.0.0.1:9002"
    miners = {  # uid: (hotkey, port, backend, allowlist)
        2: ("vlm", 9002, Oracle(), ["vali", "copy", "perturb"]),
        3: (
            "copy",
            9003,
            ProxyBackend("copy", up, "vlm", KeyedSigner("copy"), transport=router),
            ["vali"],
        ),
        4: (
            "perturb",
            9004,
            ProxyBackend(
                "perturb", up, "vlm", KeyedSigner("perturb"), perturb=True, transport=router
            ),
            ["vali"],
        ),
        5: ("random", 9005, RandomBackend(), ["vali"]),
        6: ("prior", 9006, PriorBackend(), ["vali"]),
        7: ("oversize", 9007, OversizeBackend(big_bytes=MAX_BODY * 2), ["vali"]),
    }
    neurons = [
        Neuron(0, "owner", "ck", "127.0.0.1:9000", True, 1e3),
        Neuron(1, "vali", "ck", None, True, 1e3),
    ]
    for uid, (hk, port, backend, allow) in miners.items():
        app = create_app(
            backend=backend,
            verifier=HeaderVerifier(hk),
            authorizer=Authorizer(allow),
            signer=KeyedSigner(hk),
        )
        router.apps[port] = httpx.ASGITransport(app=app)
        neurons.append(Neuron(uid, hk, f"ck-{hk}", f"127.0.0.1:{port}", False, 0.0))

    chain = FakeChain(neurons, tempo=10)
    cfg = ValidatorConfig(
        data_dir=tmp_path / "data", public_dir=tmp_path / "public", allow_local=True, timeout_s=10.0
    )
    init_validator(cfg, chain)
    chain.advance(DELTA)
    v = Validator(
        cfg,
        chain,
        KeyedSigner("vali"),
        make_docs,
        lambda img, sid: {},
        verify=verify,
        transport=router,
    )
    rec = v.run_round()
    chain.advance(DELTA)
    rec2 = v.run_round()

    by = {m["hotkey"]: m["results"] for m in rec["miners"]}
    assert set(by) == {"vlm", "copy", "perturb", "random", "prior", "oversize"}
    assert all(r["score"] == 1.0 for r in by["vlm"])
    assert [r["score"] for r in by["copy"]] == [r["score"] for r in by["vlm"]]
    assert [r["score"] for r in by["perturb"]] == [r["score"] for r in by["vlm"]]
    assert all(
        r["score"] == 0.0 and (r["reason"] == "body_too_large" or r["reason"].startswith("cap:"))
        for r in by["oversize"]
    )

    sk = rec2["skills"]
    honest = sk["vlm"]
    assert honest > 0 and sk["copy"] == honest and sk["perturb"] == honest
    assert sk["oversize"] == 0.0
    assert max(sk["random"], sk["prior"]) < honest

    for _, uids, _, _ in chain.weights:
        assert 0 not in uids and 1 not in uids
    assert len(chain.commits) == 3  # anchor + 2 rounds
    board = json.loads((cfg.public_dir / "leaderboard.json").read_text())
    assert board["round"] == 1
