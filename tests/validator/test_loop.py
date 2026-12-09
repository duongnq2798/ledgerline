# tests/validator/test_loop.py
import base64
import dataclasses
import hashlib
import json

import httpx
import pytest

from ledgerline.canon import canonical_json
from ledgerline.gen.round import RenderedDoc, build_truth, doc_id, plan_round, truth_sha256
from ledgerline.protocol.signing import SIG_HEADER
from ledgerline.validator import loop as loop_mod
from ledgerline.validator.chain import Neuron
from ledgerline.validator.fakechain import FakeChain
from ledgerline.validator.logs import log_hash
from ledgerline.validator.loop import Validator, ValidatorConfig, init_validator
from ledgerline.validator.randomness import DELTA, verify_chain_value


def fake_docs(seed):
    out = []
    for p in plan_round(seed, 3):
        truth = build_truth(p).truth
        did = doc_id(seed, p.doc_idx)
        img = b"img/" + did.encode()
        out.append(RenderedDoc(did, p, truth, img, "image/png",
                               hashlib.sha256(img).hexdigest(), truth_sha256(truth)))
    return out


async def stream(data: bytes):
    # The query client reads bodies with aiter_raw, so a mock body must be a real stream.
    yield data


class Net:
    """Miners behind a MockTransport, by port: 'oracle' answers the truth, 'empty' answers {}."""

    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.truth = {}
        self.hits = []

    def make_docs(self, seed):
        docs = fake_docs(seed)
        self.truth.update({d.image: d.truth for d in docs})
        return docs

    def handler(self, request):
        self.hits.append(request.url.port)
        req = json.loads(request.content)
        img = base64.b64decode(req["image"]["b64"])
        kind = self.behaviour[request.url.port]
        result = self.truth[img] if kind == "oracle" else {}
        body = canonical_json({"request_id": req["request_id"], "schema_id": req["schema_id"],
                               "result": result, "confidence": {}})
        return httpx.Response(200, content=stream(body), headers={SIG_HEADER: "0xok"})


class Signer:
    hotkey = "vali"

    def headers(self, *, path, body, receiver):
        return {}


NEURONS = [
    Neuron(0, "owner", "ck0", "127.0.0.1:9000", True, 1000.0),
    Neuron(1, "vali", "ck1", None, True, 1000.0),
    Neuron(2, "good", "ck2", "127.0.0.1:9002", False, 0.0),
    Neuron(3, "bad", "ck3", "127.0.0.1:9003", False, 0.0),
]


@pytest.fixture
def world(tmp_path):
    def build(**chain_kw):
        net = Net({9000: "oracle", 9002: "oracle", 9003: "empty"})
        chain = FakeChain(list(NEURONS), **chain_kw)
        cfg = ValidatorConfig(data_dir=tmp_path / "data", public_dir=tmp_path / "public",
                              allow_local=True, timeout_s=5.0)
        init_validator(cfg, chain)
        chain.advance(DELTA)

        def make():
            return Validator(cfg, chain, Signer(), net.make_docs, lambda img, sid: {},
                             verify=lambda hk, rid, body, sig: sig == "0xok",
                             transport=httpx.MockTransport(net.handler))

        return net, chain, cfg, make

    return build


def test_init_commits_anchor_once_and_refuses_late(tmp_path):
    chain = FakeChain(list(NEURONS))
    cfg = ValidatorConfig(data_dir=tmp_path / "d", public_dir=tmp_path / "p")
    first = init_validator(cfg, chain)
    assert len(chain.commits) == 1 and chain.commits[0][1][1][1][20:24] == bytes(4)  # i = 0
    assert init_validator(cfg, chain) == first and len(chain.commits) == 1  # idempotent
    (cfg.data_dir / "anchor_commit.json").unlink()
    chain.advance(DELTA)
    with pytest.raises(ValueError, match="too late"):
        init_validator(cfg, chain)


def test_validator_requires_init(tmp_path):
    cfg = ValidatorConfig(data_dir=tmp_path / "d", public_dir=tmp_path / "p")
    with pytest.raises(ValueError, match="validator init"):
        Validator(cfg, FakeChain(list(NEURONS)), Signer(), fake_docs, lambda i, s: {})


def test_round_happy_path(world):
    _net, chain, cfg, make = world()
    v = make()
    rec = v.run_round()
    assert rec["round"] == 1 and rec["missed"] == []
    assert verify_chain_value(bytes.fromhex(rec["chain_value"]), 1, v.anchor.s0)
    assert [m["hotkey"] for m in rec["miners"]] == ["good", "bad"]
    good = rec["miners"][0]["results"]
    assert all(r["score"] == 1.0 and r["reason"] == "" for r in good)
    body = base64.b64decode(good[0]["body_b64"])  # the exact signed bytes, for recompute
    assert good[0]["sig"] == "0xok" and json.loads(body)["request_id"] == good[0]["request_id"]
    assert rec["pre_state_hash"] != rec["state_hash"]
    assert rec["commit"]["ok"] is True and len(chain.commits) == 2  # anchor + round 1
    assert rec["weights"]["status"] == "set"
    _, uids, weights, version = chain.weights[-1]
    assert uids == [2] and weights == [1.0] and version == 0
    assert (cfg.rounds_dir / "round-000001.json.gz").exists()
    assert v.state.last_round == 1 and v.state.last_log_hash == log_hash(rec)
    assert v.run_round() is None  # nothing new is due


def test_request_ids_are_per_miner_and_per_round(world):
    _net, _chain, _cfg, make = world()
    rec = make().run_round()
    rids = [r["request_id"] for m in rec["miners"] for r in m["results"]]
    assert len(set(rids)) == len(rids)


def test_uid0_and_self_never_weighted(world):
    net, chain, _cfg, make = world()
    v = make()
    for _ in range(3):
        v.run_round()
        chain.advance(DELTA)
    assert 9000 not in net.hits
    for _, uids, _, _ in chain.weights:
        assert 0 not in uids and 1 not in uids


def test_missed_rounds_are_recorded_not_replayed(world):
    _net, chain, _cfg, make = world()
    v = make()
    first = v.run_round()
    chain.advance(3 * DELTA)
    rec = v.run_round()
    assert rec["round"] == 4 and rec["missed"] == [2, 3]
    assert rec["drand_round"] == v.anchor.drand_round(4) != first["drand_round"]
    assert v.state.missed == [2, 3] and v.state.last_round == 4


def test_restart_resumes_from_state(world):
    _net, chain, _cfg, make = world()
    v1 = make()
    rec1 = v1.run_round()
    v2 = make()
    assert v2.state.last_round == 1
    assert loop_mod.state_hash(v2.state.score) == rec1["state_hash"]
    assert v2.run_round() is None
    chain.advance(DELTA)
    rec2 = v2.run_round()
    assert rec2["round"] == 2 and rec2["prev_log_hash"] == log_hash(rec1)


def test_chain_errors_do_not_abort_round(world):
    _net, chain, _cfg, make = world()
    chain.fail_commit, chain.fail_weights = 1, 1
    v = make()
    rec = v.run_round()
    assert rec["commit"]["ok"] is False and "rpc dropped" in rec["commit"]["error"]
    assert rec["weights"]["status"] == "error"
    assert v.state.last_round == 1 and v.state.last_weights_block == -1
    chain.advance(DELTA)
    rec2 = v.run_round()
    assert rec2["commit"]["ok"] is True and rec2["weights"]["status"] == "set"


def test_skip_below_min_allowed_weights(world):
    _net, chain, _cfg, make = world(min_allowed_weights=3)
    rec = make().run_round()
    assert rec["weights"]["status"] == "skip:below_min_allowed_weights"
    assert chain.weights == []


def test_no_positive_skill_is_skipped(world):
    net, chain, _cfg, make = world()
    net.behaviour[9002] = "empty"
    rec = make().run_round()
    assert rec["weights"]["status"] == "skip:no_positive_skill" and chain.weights == []


def test_weights_cadence_is_one_tempo(world):
    _net, chain, _cfg, make = world()
    v = make()
    assert v.run_round()["weights"]["status"] == "set"
    chain.advance(DELTA)  # 50 blocks < tempo 360
    assert v.run_round()["weights"]["status"] == "not_due"
    assert len(chain.weights) == 1


def test_fallback_resubmits_previous_vector(world, monkeypatch):
    _net, chain, _cfg, make = world(tempo=10)
    v = make()
    v.run_round()
    prev = dict(v.state.last_weights)

    def boom(*a, **k):
        raise ValueError("bad skill")

    monkeypatch.setattr(loop_mod, "pool_weights", boom)
    chain.advance(DELTA)
    rec = v.run_round()
    assert rec["weights"]["status"] == "fallback"
    assert chain.weights[-1][1] == sorted(prev)


def test_deregistered_miner_is_forgotten(world):
    _net, chain, _cfg, make = world()
    v = make()
    v.run_round()
    assert "bad" in v.state.score.miners
    chain.neurons = [n for n in chain.neurons if n.hotkey != "bad"]
    chain.advance(DELTA)
    v.run_round()
    assert "bad" not in v.state.score.miners


def test_unreachable_miner_scores_zero(world):
    _net, chain, _cfg, make = world()
    chain.neurons.append(Neuron(4, "ghost", "ck4", None, False, 0.0))
    chain.neurons.append(Neuron(5, "lan", "ck5", "10.0.0.5:8091", False, 0.0))
    v = make()
    v.cfg = dataclasses.replace(v.cfg, allow_local=False)
    rec = v.run_round()
    reasons = {m["hotkey"]: {r["reason"] for r in m["results"]} for m in rec["miners"]}
    assert reasons["ghost"] == {"no_axon"}
    assert reasons["lan"] == {"address_refused"}


def test_publishes_after_two_tempos(world):
    _net, chain, cfg, make = world(tempo=10)
    v = make()
    v.run_round()
    assert not (cfg.public_dir / "leaderboard.json").exists()
    chain.advance(DELTA)  # +50 blocks >= 2 * tempo
    rec = v.run_round()
    board = json.loads((cfg.public_dir / "leaderboard.json").read_text())
    assert board["round"] == 1
    assert rec["publish_error"] == ""


def test_publish_failure_does_not_abort_round(world):
    _net, chain, cfg, make = world(tempo=10)
    v = make()
    v.run_round()
    index = cfg.rounds_dir / "index.json"
    idx = json.loads(index.read_text())
    idx["1"]["sha256"] = "00" * 32  # the private log no longer matches its indexed hash
    index.write_bytes(canonical_json(idx))
    chain.advance(DELTA)
    rec = v.run_round()
    assert rec["round"] == 2 and "round 1" in rec["publish_error"]
    assert v.state.last_round == 2 and (cfg.rounds_dir / "round-000002.json.gz").exists()
    assert not (cfg.public_dir / "rounds" / "round-000001.json.gz").exists()


def test_run_forever_survives_errors(world):
    _net, _chain, _cfg, make = world()
    v = make()
    calls = {"n": 0}
    real = v.run_round

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("rpc")
        return real()

    v.run_round = flaky
    v.run_forever(stop=lambda: calls["n"] >= 2, sleep=lambda s: None)
    assert calls["n"] == 2 and v.state.last_round == 1
