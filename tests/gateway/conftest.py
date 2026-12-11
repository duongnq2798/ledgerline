"""Gateway test fleet: real miner apps (ledgerline.miner.server) over ASGI, fake sr25519.

Shared through the `fleet` fixture: importlib mode gives conftest modules no importable name.
"""

import asyncio

import httpx
import pytest

from ledgerline.gateway import inputs
from ledgerline.gateway.route import TrustedMiner
from ledgerline.gen.round import build_truth, plan_round
from ledgerline.miner.auth import Authorizer
from ledgerline.miner.server import create_app
from ledgerline.protocol.caps import MAX_BODY
from ledgerline.validator.chain import Neuron
from ledgerline.validator.fakechain import FakeChain
from ledgerline.validator.logs import publish_due
from ledgerline.validator.loop import Validator, ValidatorConfig, init_validator
from ledgerline.validator.randomness import DELTA
from tests.fakes import TRUTH, HeaderVerifier, KeyedSigner, Router, make_docs, verify

GATEWAY = "gw"


class Fixed:
    """Returns one fixed result (or raw body bytes) and records every job it got."""

    name = "fixed"

    def __init__(self, result):
        self.result, self.jobs = result, []

    async def extract(self, job):
        self.jobs.append(job)
        return self.result


class Fails:
    name = "fails"

    async def extract(self, job):
        raise RuntimeError("model down")


class Slow:
    name = "slow"

    async def extract(self, job):
        await asyncio.sleep(job.deadline_s + 5)
        return {}


class Oracle:
    """The truth for validator documents (every `fail_every`-th one fails); a fixed answer for
    anything else, i.e. a gateway upload."""

    name = "oracle"

    def __init__(self, upload_answer, fail_every=0):
        self.upload_answer, self.fail_every = upload_answer, fail_every
        self.seen = self.uploads = 0

    async def extract(self, job):
        if job.image not in TRUTH:
            self.uploads += 1
            return self.upload_answer
        self.seen += 1
        if self.fail_every and self.seen % self.fail_every == 0:
            raise RuntimeError("weak miner")
        return TRUTH[job.image]


def receipt_truth():
    p = next(p for p in plan_round(b"\x05" * 32, 8) if p.schema_id == "receipt.v1")
    return build_truth(p).truth


class Fleet:
    Fixed, Fails, Slow, KeyedSigner, Oracle = Fixed, Fails, Slow, KeyedSigner, Oracle
    big_body = b'{"pad":"' + b"a" * (MAX_BODY * 2) + b'"}'

    def __init__(self):
        self.router = Router()
        self.signer = KeyedSigner(GATEWAY)
        self.verify = verify
        self.truth = receipt_truth()

    def add(self, hotkey, port, backend, *, allow=(GATEWAY,), signer=None):
        """Serve the real miner app for `hotkey` on `port`; its allowlist is `allow`."""
        app = create_app(backend=backend, verifier=HeaderVerifier(hotkey),
                         authorizer=Authorizer(allow), signer=signer or KeyedSigner(hotkey))
        self.router.apps[port] = httpx.ASGITransport(app=app)
        return TrustedMiner(hotkey, f"http://127.0.0.1:{port}")

    def run_rounds(self, tmp_path, miners, n=3):
        """Validator "vali" runs `n` rounds on FakeChain against `miners` (hotkey -> (uid,
        port, backend, allowlist)), then every round is published. Returns the config."""
        neurons = [Neuron(0, "owner", "ck", "127.0.0.1:9000", True, 1e3),
                   Neuron(1, "vali", "ck", None, True, 1e3)]
        for hk, (uid, port, backend, allow) in miners.items():
            self.add(hk, port, backend, allow=allow)
            neurons.append(Neuron(uid, hk, f"ck-{hk}", f"127.0.0.1:{port}", False, 0.0))
        chain = FakeChain(neurons, tempo=10)
        cfg = ValidatorConfig(data_dir=tmp_path / "data", public_dir=tmp_path / "public",
                              allow_local=True, timeout_s=10.0)
        init_validator(cfg, chain)
        v = Validator(cfg, chain, KeyedSigner("vali"), make_docs, lambda img, sid: {},
                      verify=verify, transport=self.router)
        for _ in range(n):
            chain.advance(DELTA)
            v.run_round()
        publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
        self.router.calls.clear()
        return cfg


@pytest.fixture
def fleet():
    return Fleet()


@pytest.fixture(autouse=True)
def roomy_decode_timeout(monkeypatch):
    """Suite load must not fail real decodes and PDF renders in the decode child; the timeout
    behaviour itself is covered by the dedicated hang tests."""
    monkeypatch.setattr(inputs, "DECODE_TIMEOUT", 60.0)
