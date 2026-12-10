# tests/test_network_e2e.py
"""Validator + real miner apps + proxies over ASGI, on FakeChain."""

import base64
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
    perturb_result,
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


class AlwaysBig:
    """Deterministic size-cap path: a body over MAX_BODY on every doc, whatever the seed."""

    name = "always-big"

    async def extract(self, job):
        return b'{"pad":"' + b"a" * (MAX_BODY * 2) + b'"}'


class KeyedSigner:
    """Fake sr25519. Response signatures bind hotkey + message (sha512).

    Request headers carry a keyed sha512 over sender, receiver, path and body.
    """

    def __init__(self, hk):
        self.hotkey = hk

    def sign(self, message):
        return hashlib.sha512(self.hotkey.encode() + message).digest()

    def headers(self, *, path, body, receiver):
        mac = hashlib.sha512(
            self.hotkey.encode() + receiver.encode() + path.encode() + body
        ).hexdigest()
        return {"x-test-sender": self.hotkey, "x-test-receiver": receiver, "x-test-mac": mac}


class HeaderVerifier:
    def __init__(self, me):
        self.me = me

    def claimed_sender(self, headers):
        if headers.get("x-test-receiver") != self.me or not headers.get("x-test-sender"):
            raise AuthFailed("WrongReceiver")
        return headers["x-test-sender"]

    def verify(self, headers, body, *, path):
        if headers.get("x-test-receiver") != self.me or not headers.get("x-test-sender"):
            raise AuthFailed("WrongReceiver")
        sender = headers["x-test-sender"]
        mac = hashlib.sha512(sender.encode() + self.me.encode() + path.encode() + body).hexdigest()
        if headers.get("x-test-mac") != mac:
            raise AuthFailed("BadSignature")
        return sender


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
        9: ("big", 9009, AlwaysBig(), ["vali"]),
        # honest backend, but the validator is not allowlisted: server answers 403
        8: ("closed", 9008, Oracle(), ["someone-else"]),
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

    uid_of = {hk: uid for uid, (hk, *_rest) in miners.items()}
    by = {m["hotkey"]: m["results"] for m in rec["miners"]}
    assert set(by) == {"vlm", "copy", "perturb", "random", "prior", "oversize", "big", "closed"}
    assert all(r["score"] == 1.0 for r in by["vlm"])
    assert [r["score"] for r in by["copy"]] == [r["score"] for r in by["vlm"]]
    assert [r["score"] for r in by["perturb"]] == [r["score"] for r in by["vlm"]]
    assert all(
        r["score"] == 0.0 and (r["reason"] == "body_too_large" or r["reason"].startswith("cap:"))
        for r in by["oversize"]
    )
    # OversizeBackend's mode depends on the seeded request_id, so only the loose check above
    # holds for every seed; AlwaysBig pins the stream-cap path.
    assert all(r["score"] == 0.0 and r["reason"] == "body_too_large" for r in by["big"])
    # Server order is 413 -> 401 -> 403: a valid MAC from a non-allowlisted sender is 403.
    assert all(r["score"] == 0.0 and r["reason"] == "http_403" for r in by["closed"])

    # perturb really altered the upstream body (a no-op perturb would be byte-identical).
    # request_id (and so the raw body) differs per hotkey, so compare the decoded result.
    def bodies(hk):
        return [json.loads(base64.b64decode(r["body_b64"])) for r in by[hk]]

    assert [b["result"] for b in bodies("copy")] == [b["result"] for b in bodies("vlm")]  # relay
    # Per doc, perturb changes the result exactly when perturb_result changes the oracle's
    # truth (a doc may have nothing to perturb, so no luck-free "some doc" claim is made).
    for got, base in zip(bodies("perturb"), bodies("vlm"), strict=True):
        want = perturb_result(base["schema_id"], base["result"])
        assert got["result"] == want
        assert (want != base["result"]) == (got["result"] != base["result"])

    sk = rec2["skills"]
    honest = sk["vlm"]
    assert honest > 0 and sk["copy"] == honest and sk["perturb"] == honest
    assert sk["oversize"] == 0.0 and sk["big"] == 0.0 and sk["closed"] == 0.0
    for hk in ("random", "prior"):  # they answered and were judged, just badly
        assert all(r["reason"] == "" for r in rec2["miners"][_idx(rec2, hk)]["results"])
        assert sk[hk] < honest
    assert any(r["score"] < 1 for r in by["random"])

    assert rec["weights"]["status"] == "set" and rec2["weights"]["status"] == "set"
    assert len(chain.weights) == 2
    never = {uid_of[h] for h in ("oversize", "big", "closed")}
    for _, uids, _, _ in chain.weights:
        assert 0 not in uids and 1 not in uids
        assert not never & set(uids)
    # round 2: only honest-skill miners carry weight; random is gone, prior may remain
    w2 = set(chain.weights[1][1])
    assert {uid_of[h] for h in ("vlm", "copy", "perturb")} <= w2
    assert uid_of["random"] not in w2
    assert w2 <= {uid_of[h] for h in ("vlm", "copy", "perturb", "prior")}
    assert len(chain.commits) == 3  # anchor + 2 rounds
    board = json.loads((cfg.public_dir / "leaderboard.json").read_text())
    assert board["round"] == 1
    assert "vlm" in {r["hotkey"] for r in board["rows"]}


def _idx(rec, hk):
    return next(i for i, m in enumerate(rec["miners"]) if m["hotkey"] == hk)


class CountingOracle(Oracle):
    def __init__(self):
        self.calls = []

    async def extract(self, job):
        self.calls.append(job.image)
        return TRUTH[job.image]


def test_result_cache_in_front_of_the_relayed_upstream(tmp_path):
    """Review Minor 9: the production layout with LEDGERLINE_RESULT_CACHE='1' on miner-vlm. The
    validator, copy and perturb all ask miner-vlm about the same documents; the cache makes
    that one upstream call per document per round, and the relays still score exactly as if
    each had called it."""
    from ledgerline.miner.backends.cache import CachingBackend

    router = Router()
    up = "http://127.0.0.1:9002"
    inner = CountingOracle()
    cached = CachingBackend(inner)
    miners = {  # uid: (hotkey, port, backend, allowlist)
        2: ("vlm", 9002, cached, ["vali", "copy", "perturb"]),
        3: ("copy", 9003,
            ProxyBackend("copy", up, "vlm", KeyedSigner("copy"), transport=router), ["vali"]),
        4: ("perturb", 9004,
            ProxyBackend("perturb", up, "vlm", KeyedSigner("perturb"), perturb=True,
                         transport=router), ["vali"]),
    }
    neurons = [Neuron(0, "owner", "ck", "127.0.0.1:9000", True, 1e3),
               Neuron(1, "vali", "ck", None, True, 1e3)]
    for uid, (hk, port, backend, allow) in miners.items():
        app = create_app(backend=backend, verifier=HeaderVerifier(hk),
                         authorizer=Authorizer(allow), signer=KeyedSigner(hk))
        router.apps[port] = httpx.ASGITransport(app=app)
        neurons.append(Neuron(uid, hk, f"ck-{hk}", f"127.0.0.1:{port}", False, 0.0))
    chain = FakeChain(neurons, tempo=10)
    cfg = ValidatorConfig(data_dir=tmp_path / "data", public_dir=tmp_path / "public",
                          allow_local=True, timeout_s=10.0)
    init_validator(cfg, chain)
    v = Validator(cfg, chain, KeyedSigner("vali"), make_docs, lambda img, sid: {},
                  verify=verify, transport=router)
    seen = []
    for n in (1, 2):
        chain.advance(DELTA)
        rec = v.run_round()
        assert rec["round"] == n
        assert len({r["doc_id"] for m in rec["miners"] for r in m["results"]}) == 4
        # One upstream call per document this round, though miner-vlm was asked 3 times each.
        assert len(inner.calls) == 4 * n and len(set(inner.calls)) == 4 * n
        assert cached.stats["requests"] == 12 * n
        assert cached.stats["hits"] + cached.stats["joins"] == 8 * n
        by = {m["hotkey"]: m["results"] for m in rec["miners"]}
        assert all(r["score"] == 1.0 for r in by["vlm"])
        assert [r["score"] for r in by["copy"]] == [r["score"] for r in by["vlm"]]
        assert [r["score"] for r in by["perturb"]] == [r["score"] for r in by["vlm"]]
        relayed = [json.loads(base64.b64decode(r["body_b64"]))["result"] for r in by["copy"]]
        assert relayed == [json.loads(base64.b64decode(r["body_b64"]))["result"]
                           for r in by["vlm"]]
        seen.append(rec)
    sk = seen[1]["skills"]
    assert sk["vlm"] > 0 and sk["copy"] == sk["vlm"] and sk["perturb"] == sk["vlm"]
