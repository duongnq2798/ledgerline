# tests/validator/test_real_wiring.py
"""The production validator wiring with the real Playwright renderer (review C1, m13a).

Every other loop test injects fake documents, which hid that sync Playwright leaves its event
loop marked running in the thread that drives it, so `asyncio.run` in `run_queries` failed on
every round. This module must not use the `renderer` fixture: it builds the renderer exactly as
`ledgerline validator run` does, through `cli.validator_session`.
"""

import json

import httpx
import pytest

from ledgerline.canon import canonical_json
from ledgerline.cli import validator_session
from ledgerline.miner.backends.adversarial import PRIOR
from ledgerline.protocol.signing import SIG_HEADER
from ledgerline.validator.chain import Neuron
from ledgerline.validator.fakechain import FakeChain
from ledgerline.validator.loop import ValidatorConfig, init_validator
from ledgerline.validator.randomness import DELTA

pytestmark = [pytest.mark.render, pytest.mark.timeout(300)]


async def _stream(data: bytes):
    yield data  # the query client reads with aiter_raw: the body must be a real stream


def _miner(request: httpx.Request) -> httpx.Response:
    req = json.loads(request.content)
    body = canonical_json({"request_id": req["request_id"], "schema_id": req["schema_id"],
                           "result": PRIOR[req["schema_id"]], "confidence": {}})
    return httpx.Response(200, content=_stream(body), headers={SIG_HEADER: "0xok"})


class _Signer:
    hotkey = "vali"

    def headers(self, *, path, body, receiver):
        return {}


def test_real_renderer_round_queries_miners(tmp_path):
    neurons = [Neuron(0, "owner", "ck0", None, True, 1e3),
               Neuron(1, "vali", "ck1", None, True, 1e3),
               Neuron(2, "prior", "ck2", "127.0.0.1:9002", False, 0.0)]
    chain = FakeChain(neurons)
    cfg = ValidatorConfig(data_dir=tmp_path / "data", public_dir=tmp_path / "public",
                          allow_local=True, timeout_s=10.0)
    init_validator(cfg, chain)
    chain.advance(DELTA)
    with validator_session(cfg, chain, _Signer(), baseline=lambda img, sid: {},
                           verify=lambda hk, rid, body, sig: sig == "0xok",
                           transport=httpx.MockTransport(_miner)) as v:
        rec = v.run_round()
        assert rec is not None and rec["round"] == 1
        # chain reads after the round's asyncio.run still work, and nothing else is due
        assert v.run_round() is None
        chain.advance(DELTA)
        assert v.run_round()["round"] == 2  # a second round in the same process
    [m] = rec["miners"]
    assert m["hotkey"] == "prior" and len(m["results"]) == 8
    assert all(r["reason"] == "" for r in m["results"]), [r["reason"] for r in m["results"]]
    assert len({d["image_sha256"] for d in rec["docs"]}) == 8  # real, distinct renders
    gen = rec["generator"]  # review I3: renderer + code identity in every log
    assert gen["chromium"] and gen["playwright"] and gen["code_sha"] == "unknown"
    assert len(gen["font_pack"]) == 64
