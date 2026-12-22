# tests/validator/test_loop.py
import base64
import dataclasses
import hashlib
import json

import httpx
import pytest

from ledgerline.canon import canonical_json
from ledgerline.gen.augment import TIERS
from ledgerline.gen.round import (
    FAMILIES,
    RenderedDoc,
    build_truth,
    doc_id,
    plan_round,
    truth_sha256,
)
from ledgerline.protocol.signing import SIG_HEADER
from ledgerline.score.aggregate import state_hash
from ledgerline.validator import loop as loop_mod
from ledgerline.validator.chain import ChainFailure, ChainUnavailable, Neuron
from ledgerline.validator.fakechain import FakeChain
from ledgerline.validator.logs import log_hash, read_log
from ledgerline.validator.loop import Validator, ValidatorConfig, init_validator
from ledgerline.validator.randomness import DELTA, Anchor, verify_chain_value


def fake_docs(seed, tiers=TIERS, families=FAMILIES):
    out = []
    for p in plan_round(seed, 3, tiers, families):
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

    def make_docs(self, seed, tiers=TIERS, families=FAMILIES):
        docs = fake_docs(seed, tiers, families)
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


def test_malformed_anchor_commit_names_the_file(tmp_path):
    chain = FakeChain(list(NEURONS))
    cfg = ValidatorConfig(data_dir=tmp_path / "d", public_dir=tmp_path / "p")
    init_validator(cfg, chain)
    (cfg.data_dir / "anchor_commit.json").write_bytes(b"{not json\xff")
    with pytest.raises(ValueError, match="anchor_commit.json"):
        init_validator(cfg, chain)
    with pytest.raises(ValueError, match="anchor_commit.json"):
        Validator(cfg, chain, Signer(), fake_docs, lambda i, s: {})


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

    monkeypatch.setattr(loop_mod, "run_mechanism", boom)
    chain.advance(DELTA)
    rec = v.run_round()
    assert rec["weights"]["status"] == "fallback"
    assert chain.weights[-1][1] == sorted(prev)
    assert rec["weights"]["u16"] == {str(u): w for u, w in prev.items()}  # re-quantizes exactly
    assert v.state.last_weights == prev and v.state.last_weights_hotkeys == {2: "good"}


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


def test_failed_set_weights_is_not_on_the_leaderboard(world):
    # Review I2: a rejected set_weights must not show its planned vector as a weight.
    _net, chain, cfg, make = world(tempo=10)
    chain.fail_weights = 1
    v = make()
    assert v.run_round()["weights"]["status"] == "error"
    chain.advance(DELTA)
    v.run_round()
    board = json.loads((cfg.public_dir / "leaderboard.json").read_text())
    assert board["round"] == 1 and board["weights_status"] == "error"
    assert {r["weight_u16"] for r in board["rows"]} == {None}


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


# -- review fixes: crash safety, fallback eligibility, edge cases ----------------------------


class Crash(BaseException):
    """Simulates the process dying: not an Exception, so no handler in the loop catches it."""


def round_commits(chain, i):
    return [fields for _, fields in chain.commits if fields[1][1][20:24] == i.to_bytes(4, "big")]


def test_rpc_drop_mid_round_does_not_double_apply(world):
    _net, chain, cfg, make = world()
    v = make()
    prior = state_hash(v.state.score)
    real_block = chain.block
    calls = {"n": 0}

    def flaky_block():
        calls["n"] += 1
        if calls["n"] == 1:
            raise ChainUnavailable("rpc dropped (block)")
        return real_block()

    chain.block = flaky_block
    v.run_forever(stop=lambda: v.state.last_round >= 1, sleep=lambda s: None)
    rec = read_log(cfg.rounds_dir / "round-000001.json.gz")
    assert rec["pre_state_hash"] == prior
    assert v.state.score.miners["good"].n == {"syn": 1}
    assert v.state.score.miners["bad"].n == {"syn": 1}
    assert v.state.score.baseline.n == {"syn": 1}
    assert len(round_commits(chain, 1)) == 1


def test_write_failure_resumes_from_journal(world, monkeypatch):
    net, chain, cfg, make = world()
    v = make()
    prior = state_hash(v.state.score)
    real_write = loop_mod.write_log
    calls = {"n": 0}

    def flaky_write(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("disk full")
        return real_write(*a, **k)

    monkeypatch.setattr(loop_mod, "write_log", flaky_write)
    v.run_forever(stop=lambda: v.state.last_round >= 1, sleep=lambda s: None)
    rec = read_log(cfg.rounds_dir / "round-000001.json.gz")
    assert len(net.hits) == 6  # 2 miners x 3 docs, queried once
    assert rec["pre_state_hash"] == prior and v.state.score.miners["good"].n == {"syn": 1}
    assert len({tuple(f) for f in round_commits(chain, 1)}) == 1  # re-sent identically
    assert len(chain.weights) == 1 and rec["weights"]["status"] == "set"
    assert "resumed" not in rec["weights"]  # the outcome was journaled, not guessed
    assert not list(cfg.data_dir.glob("pending-*.json"))


def test_crash_after_commit_resumes_without_requery(world):
    net, chain, cfg, make = world()
    v = make()
    real_commit = chain.commit

    def commit_then_die(fields):
        r = real_commit(fields)
        if fields[1][1][20:24] == (1).to_bytes(4, "big"):
            raise Crash
        return r

    chain.commit = commit_then_die
    with pytest.raises(Crash):
        v.run_round()
    assert v.state.last_round == 0 and (cfg.data_dir / "pending-1.json").exists()
    hits = len(net.hits)
    chain.commit = real_commit
    v2 = make()  # restart
    rec = v2.run_round()
    assert rec["round"] == 1 and len(net.hits) == hits  # miners not re-queried
    commits = round_commits(chain, 1)
    assert len(commits) == 2 and len({tuple(f) for f in commits}) == 1
    assert v2.state.score.miners["good"].n == {"syn": 1}
    assert len(chain.weights) == 1 and v2.state.last_round == 1
    assert not (cfg.data_dir / "pending-1.json").exists()
    assert rec == read_log(cfg.rounds_dir / "round-000001.json.gz")


def test_crash_after_set_weights_never_resends(world):
    _net, chain, _cfg, make = world()
    v = make()
    real_set = chain.set_weights

    def set_then_die(*a, **k):
        real_set(*a, **k)
        raise Crash

    chain.set_weights = set_then_die
    with pytest.raises(Crash):
        v.run_round()
    chain.set_weights = real_set
    v2 = make()
    rec = v2.run_round()
    assert len(chain.weights) == 1  # not sent a second time
    w = rec["weights"]
    assert w["status"] == "set" and w["resumed"] is True and w["u16"] == {"2": 65535}
    assert v2.state.last_weights_block == rec["end_block"] and v2.state.last_weights == {2: 65535}
    assert v2.state.last_weights_hotkeys == {2: "good"}


def test_journal_is_finished_before_a_newer_round(world):
    _net, chain, _cfg, make = world()
    v = make()
    real_commit = chain.commit

    def die(fields):
        real_commit(fields)
        raise Crash

    chain.commit = die
    with pytest.raises(Crash):
        v.run_round()
    chain.commit = real_commit
    chain.advance(2 * DELTA)  # round 3 is due now
    v2 = make()
    first = v2.run_round()
    assert first["round"] == 1 and first["missed"] == []
    second = v2.run_round()
    assert second["round"] == 3 and second["missed"] == [2]
    assert second["prev_log_hash"] == log_hash(first)


def test_stale_journal_is_dropped(world):
    _net, chain, cfg, make = world()
    v = make()
    v.run_round()
    (cfg.data_dir / "pending-1.json").write_text("{}")  # state saved, unlink lost
    chain.advance(DELTA)
    assert v.run_round()["round"] == 2
    assert not (cfg.data_dir / "pending-1.json").exists()


def test_fallback_skips_recycled_uid_and_excluded_hotkey(world, monkeypatch):
    net, chain, _cfg, make = world(tempo=10)
    net.behaviour[9003] = "oracle"
    v = make()
    v.run_round()
    assert v.state.last_weights_hotkeys == {2: "good", 3: "bad"}

    def boom(*a, **k):
        raise ValueError("bad skill")

    monkeypatch.setattr(loop_mod, "run_mechanism", boom)
    # uid 3 is recycled to a new hotkey: it must not inherit "bad"'s weight
    chain.neurons = [n if n.uid != 3 else Neuron(3, "newbie", "ck9", "127.0.0.1:9003", False, 0.0)
                     for n in chain.neurons]
    chain.advance(DELTA)
    rec = v.run_round()
    assert rec["weights"]["status"] == "fallback" and chain.weights[-1][1] == [2]
    # "good" is now excluded and uid 3 still recycled: nothing earned is left to re-submit
    v.cfg = dataclasses.replace(v.cfg, exclude_hotkeys=frozenset({"good"}))
    chain.advance(DELTA)
    n_set = len(chain.weights)
    rec = v.run_round()
    assert rec["weights"]["status"] == "skip:error" and len(chain.weights) == n_set


def test_fallback_skips_newly_excluded_hotkey(world, monkeypatch):
    net, chain, _cfg, make = world(tempo=10)
    net.behaviour[9003] = "oracle"
    v = make()
    v.run_round()
    def boom(*a, **k):
        raise TypeError("bad skill")

    monkeypatch.setattr(loop_mod, "run_mechanism", boom)
    v.cfg = dataclasses.replace(v.cfg, exclude_hotkeys=frozenset({"bad"}))
    chain.advance(DELTA)
    rec = v.run_round()
    assert rec["weights"]["status"] == "fallback" and chain.weights[-1][1] == [2]


def test_not_due_rounds_carry_last_set_vector(world):
    _net, chain, _cfg, make = world()
    v = make()
    v.run_round()
    chain.advance(DELTA)
    w = v.run_round()["weights"]
    assert w["status"] == "not_due" and w["u16"] == {} and w["last_set_u16"] == {"2": 65535}


def test_unreadable_drand_changes_nothing_and_retries(world):
    _net, chain, cfg, make = world()
    v = make()
    prior = state_hash(v.state.score)
    chain.drand_randomness = lambda r: None
    assert v.run_round() is None
    assert v.state.last_round == 0 and state_hash(v.state.score) == prior
    assert not cfg.state_path.exists() and not cfg.rounds_dir.exists()
    assert len(chain.commits) == 1 and not list(cfg.data_dir.glob("pending-*.json"))
    del chain.drand_randomness  # the pulse becomes readable
    assert v.run_round()["round"] == 1


def test_snapshot_failure_changes_nothing(world):
    net, chain, cfg, make = world()
    v = make()
    prior = state_hash(v.state.score)

    def down():
        raise ChainFailure("degenerate metagraph")

    chain.snapshot = down
    with pytest.raises(ChainFailure):
        v.run_round()
    assert v.state.last_round == 0 and state_hash(v.state.score) == prior
    assert net.hits == [] and len(chain.commits) == 1
    assert not cfg.state_path.exists() and not list(cfg.data_dir.glob("pending-*.json"))


def test_excluded_hotkey_never_queried_or_weighted(world):
    net, chain, _cfg, make = world(tempo=10)
    v = make()
    v.cfg = dataclasses.replace(v.cfg, exclude_hotkeys=frozenset({"good"}))
    for _ in range(2):
        rec = v.run_round()
        chain.advance(DELTA)
    assert 9002 not in net.hits
    assert "good" not in {m["hotkey"] for m in rec["miners"]}
    assert all(2 not in uids for _, uids, _, _ in chain.weights)


def test_baseline_crash_is_tagged(world):
    _net, _chain, _cfg, make = world()
    v = make()

    def ocr_down(img, sid):
        raise RuntimeError("onnx")

    v.baseline = ocr_down
    rec = v.run_round()
    assert {b["reason"] for b in rec["baseline"]} == {"baseline_error"}
    assert all(b["score"] == 0.0 for b in rec["baseline"])


def test_validator_refuses_anchor_not_committed(world):
    _net, _chain, cfg, make = world()
    a = Anchor.from_dict(json.loads(cfg.anchor_path.read_text()))
    cfg.anchor_path.write_bytes(canonical_json(dataclasses.replace(a, r_start=a.r_start + 1)
                                              .to_dict()))
    with pytest.raises(ValueError, match="does not match"):
        make()


# -- review I3: recompute inputs in the round log; m13(c) field 3 from published logs -------


def test_round_log_carries_recompute_inputs(world):
    _net, chain, cfg, make = world()
    v = make()
    v.cfg = dataclasses.replace(v.cfg, exclude_hotkeys=frozenset({"zz-excluded"}))
    snap_block = chain.block()
    rec = v.run_round()
    assert rec["version"] == "ll-round/3"
    assert rec["hyper"] == dataclasses.asdict(chain.hyper)
    assert rec["validator"] == {"hotkey": "vali", "uid": 1}
    assert rec["exclude_hotkeys"] == ["zz-excluded"]
    assert rec["query"] == {"timeout_s": 5.0, "per_miner": 2, "allow_local": True}
    assert rec["snapshot_block"] == snap_block
    sig = bytes.fromhex(rec["drand_signature"])
    assert sig == chain.drand_pulse(rec["drand_round"]).signature and len(sig) == 48
    assert all(b["result"] == {} for b in rec["baseline"])  # the baseline's raw output
    assert rec["commit"]["block"] == chain.commits[-1][0]
    assert rec["weights"]["receipt"]["block"] == chain.weights[-1][0]
    # the journaled record round-trips through the published bytes unchanged
    assert read_log(cfg.rounds_dir / "round-000001.json.gz") == rec


def test_baseline_output_that_cannot_be_logged_is_a_baseline_error(world):
    _net, _chain, _cfg, make = world()
    v = make()
    v.baseline = lambda img, sid: {"total": float("nan")}
    rec = v.run_round()
    assert {b["reason"] for b in rec["baseline"]} == {"baseline_error"}
    assert all(b["result"] is None and b["score"] == 0.0 for b in rec["baseline"])


def test_round_log_holds_no_secrets(world):
    from ledgerline.validator.randomness import chain_value
    from ledgerline.validator.state import load_secret

    _net, chain, cfg, make = world()
    v = make()
    v.run_round()
    chain.advance(DELTA)
    rec = v.run_round()
    x = load_secret(cfg.secret_path)
    blob = canonical_json(rec).decode()
    assert x.hex() not in blob
    for j in range(rec["round"] + 1, rec["round"] + 4):  # later chain values stay secret
        assert chain_value(x, j, v.anchor.n).hex() not in blob
    assert rec["chain_value"] == chain_value(x, rec["round"], v.anchor.n).hex()


def test_field3_recomputes_from_published_logs_alone(world):
    """m13(c): sha256(prev_log_hash || state_hash) from the public files equals FakeChain's
    stored commitment for that round, including across a missed round."""
    import gzip

    _net, chain, cfg, make = world(tempo=10)
    v = make()
    for step in (3 * DELTA, DELTA, DELTA, DELTA, DELTA):  # rounds 1, 4 (2-3 missed), 5-7
        v.run_round()
        chain.advance(step)
    pub = cfg.public_dir / "rounds"
    index = json.loads((pub / "index.json").read_text())
    assert sorted(int(i) for i in index) == [1, 4, 5, 6]
    raw = {int(i): gzip.decompress((pub / f"round-{int(i):06d}.json.gz").read_bytes())
           for i in index}
    prev = "00" * 32
    for i in sorted(raw):
        lg = json.loads(raw[i])
        assert hashlib.sha256(raw[i]).hexdigest() == index[str(i)]["sha256"]
        assert lg["prev_log_hash"] == prev  # the last *completed* round, not i-1
        assert lg["state_hash"] == hashlib.sha256(canonical_json(lg["post_state"])).hexdigest()
        field3 = hashlib.sha256(bytes.fromhex(lg["prev_log_hash"])
                                + bytes.fromhex(lg["state_hash"])).digest()
        [committed] = round_commits(chain, i)
        assert committed[2] == ("Sha256", field3)
        assert committed[0] == ("Sha256", bytes.fromhex(lg["anchor"]["s0"]))
        prev = hashlib.sha256(raw[i]).hexdigest()
    assert json.loads(raw[4])["missed"] == [2, 3]


# -- review I5: persistent failures escalate; heartbeat; corrupt journal exits at once -------


def _beat(cfg):
    return json.loads((cfg.data_dir / "heartbeat.json").read_text())


def test_run_forever_exits_after_consecutive_failures(world):
    _net, _chain, cfg, make = world()
    v = make()
    v.cfg = dataclasses.replace(v.cfg, max_failures=3)
    calls = {"n": 0}

    def down():
        calls["n"] += 1
        raise ConnectionError("websocket closed")

    v.run_round = down
    with pytest.raises(loop_mod.ValidatorStuck, match="3 consecutive"):
        v.run_forever(sleep=lambda s: None)
    assert calls["n"] == 3
    beat = _beat(cfg)
    assert beat["consecutive_failures"] == 3 and "ConnectionError" in beat["last_error"]
    assert beat["last_ok_poll"] is None and beat["last_round"] == 0


def test_run_forever_failure_count_resets_on_success(world):
    _net, _chain, cfg, make = world()
    v = make()
    v.cfg = dataclasses.replace(v.cfg, max_failures=3)
    pattern = iter([1, 1, 0, 1, 1, 0, 1, 1, 0])  # never 3 failures in a row
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if next(pattern):
            raise ConnectionError("rpc")

    v.run_round = flaky
    v.run_forever(stop=lambda: calls["n"] >= 9, sleep=lambda s: None)
    beat = _beat(cfg)
    assert beat["consecutive_failures"] == 0 and beat["last_error"] == ""
    assert isinstance(beat["last_ok_poll"], int)


def test_heartbeat_tracks_completed_rounds(world):
    _net, _chain, cfg, make = world()
    v = make()
    v.run_forever(stop=lambda: v.state.last_round >= 1, sleep=lambda s: None)
    beat = _beat(cfg)
    assert beat["last_round"] == 1 and beat["consecutive_failures"] == 0
    assert beat["pid"] > 0 and beat["time"] > 0


@pytest.mark.parametrize("content", [
    b"{not json",
    canonical_json({"journal": 1, "round": 1, "base_last_round": 0}),  # fields missing
])
def test_corrupt_journal_exits_immediately(world, content):
    net, chain, cfg, make = world()
    v = make()
    (cfg.data_dir / "pending-1.json").write_bytes(content)
    calls = {"n": 0}
    real = v.run_round

    def counted():
        calls["n"] += 1
        return real()

    v.run_round = counted
    with pytest.raises(loop_mod.JournalError, match="pending-1.json"):
        v.run_forever(sleep=lambda s: None)
    assert calls["n"] == 1  # no retries: a restart cannot fix it
    assert net.hits == [] and len(chain.commits) == 1  # no side effects
    assert "JournalError" in _beat(cfg)["last_error"]


def test_journal_with_mistyped_field_is_a_journal_error(world):
    _net, chain, cfg, make = world()
    v = make()
    real_commit = chain.commit

    def die(fields):
        real_commit(fields)
        raise Crash

    chain.commit = die
    with pytest.raises(Crash):
        v.run_round()
    chain.commit = real_commit
    p = cfg.data_dir / "pending-1.json"
    j = json.loads(p.read_bytes())
    del j["weights_plan"]["uids"]  # a call plan that _set_weights could not send
    p.write_bytes(canonical_json(j))
    with pytest.raises(loop_mod.JournalError, match="malformed"):
        make().run_round()


def test_init_with_round_delta_600_and_run_uses_it(tmp_path, caplog):
    net = Net({9000: "oracle", 9002: "oracle", 9003: "empty"})
    chain = FakeChain(list(NEURONS))
    cfg = ValidatorConfig(data_dir=tmp_path / "d", public_dir=tmp_path / "p", allow_local=True,
                          timeout_s=5.0)
    out = init_validator(cfg, chain, delta=600)
    assert out["anchor"]["delta"] == 600
    raw24 = chain.commits[0][1][1][1]
    assert int.from_bytes(raw24[12:16], "big") == 600  # committed on chain (ll1; r_start, delta)
    v = Validator(cfg, chain, Signer(), net.make_docs, lambda img, sid: {},
                  verify=lambda hk, rid, body, sig: sig == "0xok",
                  transport=httpx.MockTransport(net.handler))
    assert v.anchor.delta == 600
    with caplog.at_level("WARNING", logger="ledgerline.validator"):
        loop_mod.note_round_delta(v.anchor, {"LEDGERLINE_ROUND_DELTA": "200"})
    assert any("LEDGERLINE_ROUND_DELTA" in r.getMessage() and "600" in r.getMessage()
               for r in caplog.records)
    chain.advance(DELTA)  # 200 drand rounds: due under the default, not under this anchor
    assert v.run_round() is None
    chain.advance(600 - DELTA)
    assert v.run_round()["round"] == 1


def test_note_round_delta_quiet_when_unset_or_equal(caplog):
    a = Anchor(s0=bytes(32), r_start=5, delta=600)
    with caplog.at_level("WARNING", logger="ledgerline.validator"):
        loop_mod.note_round_delta(a, {})
        loop_mod.note_round_delta(a, {"LEDGERLINE_ROUND_DELTA": "600"})
    assert not caplog.records
    with caplog.at_level("WARNING", logger="ledgerline.validator"):
        loop_mod.note_round_delta(a, {"LEDGERLINE_ROUND_DELTA": "garbage"})
    assert len(caplog.records) == 1  # an unusable value is ignored at run time, with a warning


def test_init_default_delta_and_existing_anchor_wins(tmp_path, caplog):
    chain = FakeChain(list(NEURONS))
    cfg = ValidatorConfig(data_dir=tmp_path / "d", public_dir=tmp_path / "p")
    assert init_validator(cfg, chain)["anchor"]["delta"] == DELTA == 200
    with caplog.at_level("WARNING", logger="ledgerline.validator"):
        again = init_validator(cfg, chain, delta=600)  # already initialised: nothing changes
    assert again["anchor"]["delta"] == 200 and len(chain.commits) == 1
    assert any("600" in r.getMessage() for r in caplog.records)


def test_reinit_without_round_delta_set_does_not_warn(tmp_path, caplog):
    chain = FakeChain(list(NEURONS))
    cfg = ValidatorConfig(data_dir=tmp_path / "d", public_dir=tmp_path / "p")
    init_validator(cfg, chain, delta=600)
    with caplog.at_level("WARNING", logger="ledgerline.validator"):
        again = init_validator(cfg, chain)  # LEDGERLINE_ROUND_DELTA unset: nothing to warn about
    assert again["anchor"]["delta"] == 600 and not caplog.records
    with caplog.at_level("WARNING", logger="ledgerline.validator"):
        init_validator(cfg, chain, delta=600)  # set, and equal: still quiet
    assert not caplog.records


# -- review I-1: state, rounds/ and public/rounds are bound to the committed anchor ----------


def test_state_records_the_anchor_it_ran_under(world):
    from ledgerline.validator.state import anchor_ref

    _net, _chain, cfg, make = world()
    v = make()
    v.run_round()
    saved = json.loads(cfg.state_path.read_bytes())
    assert saved["anchor"] == anchor_ref(v.anchor) and v.state.anchor == anchor_ref(v.anchor)


def _strip_anchor(path):
    d = json.loads(path.read_bytes())
    d.pop("anchor", None)
    if "state" in d:  # a journal: its prospective state too
        d["state"].pop("anchor", None)
    path.write_bytes(canonical_json(d))


def test_v1_state_without_anchor_is_adopted_and_left_intact(world):
    """The live state.json on netuid 697 predates the binding: it is adopted (after checking
    the last round's log was written under this anchor) without touching last_round, the EMAs,
    the missed list or the log chain."""
    from ledgerline.validator.state import anchor_ref

    _net, chain, cfg, make = world()
    v = make()
    v.run_round()
    chain.advance(3 * DELTA)
    last = v.run_round()
    _strip_anchor(cfg.state_path)
    before = json.loads(cfg.state_path.read_bytes())
    assert "anchor" not in before  # exactly the v1 shape
    v2 = make()
    after = json.loads(cfg.state_path.read_bytes())
    assert after.pop("anchor") == anchor_ref(v2.anchor)  # persisted at start-up
    assert after == before  # nothing else changed
    assert v2.state.last_round == 4 and v2.state.missed == [2, 3]
    chain.advance(DELTA)
    rec = v2.run_round()
    assert rec["round"] == 5 and rec["missed"] == [] and rec["prev_log_hash"] == log_hash(last)


def test_v1_state_and_journal_resume_after_adoption(world):
    """A crash under the old code leaves a v1 state.json and a journal without the binding:
    the new code adopts the anchor and finishes the journaled round without re-querying."""
    from ledgerline.validator.state import anchor_ref

    net, chain, cfg, make = world()
    v = make()
    v.run_round()
    chain.advance(DELTA)
    real_commit = chain.commit

    def die(fields):
        real_commit(fields)
        raise Crash

    chain.commit = die
    with pytest.raises(Crash):
        v.run_round()
    chain.commit = real_commit
    _strip_anchor(cfg.state_path)
    _strip_anchor(cfg.data_dir / "pending-2.json")
    hits = len(net.hits)
    v2 = make()
    rec = v2.run_round()
    assert rec["round"] == 2 and len(net.hits) == hits
    assert json.loads(cfg.state_path.read_bytes())["anchor"] == anchor_ref(v2.anchor)


def _rounds_under_delta_200(world, n=3):
    net, chain, cfg, make = world(tempo=10)
    v = make()
    for _ in range(n):
        v.run_round()
        chain.advance(DELTA)
    v.run_round()  # publishes the early rounds (tempo 10)
    assert json.loads((cfg.public_dir / "rounds" / "index.json").read_text())
    return net, chain, cfg, v


def _old_reinit(cfg, chain, delta=600):
    """The procedure the code used to document: move only secret.bin, anchor.json and
    anchor_commit.json aside, then `validator init` (here forced past the new init guard)."""
    aside = cfg.data_dir.parent / "aside"
    aside.mkdir()
    for name in ("secret.bin", "anchor.json", "anchor_commit.json"):
        (cfg.data_dir / name).rename(aside / name)
    state = cfg.state_path.rename(aside / "state.json")
    rounds = cfg.rounds_dir.rename(aside / "rounds")
    public = (cfg.public_dir / "rounds").rename(aside / "public-rounds")
    init_validator(cfg, chain, delta=delta)
    state.rename(cfg.state_path)
    rounds.rename(cfg.rounds_dir)
    public.rename(cfg.public_dir / "rounds")


@pytest.mark.parametrize("v1_state", [False, True])
def test_reinit_with_a_stale_state_refuses_instead_of_stalling(world, v1_state):
    """Review I-1 repro: the new anchor's round 1 used to return None (due() compared it with
    the old last_round), then a later index ran with no `missed` record. Now: exit 3."""
    _net, chain, cfg, _v = _rounds_under_delta_200(world)
    if v1_state:
        _strip_anchor(cfg.state_path)  # the binding cannot help: the last log names its anchor
    _old_reinit(cfg, chain)
    chain.advance(600)
    with pytest.raises(loop_mod.DataDirMismatch, match="another anchor") as e:
        Validator(cfg, chain, Signer(), fake_docs, lambda i, s: {})
    msg = str(e.value)
    assert str(cfg.data_dir) in msg and "rounds" in msg and "validator init" in msg
    assert isinstance(e.value, loop_mod.DataError)  # exit 3, supervisord leaves it EXITED


def test_init_refuses_a_data_dir_that_holds_rounds(world):
    _net, chain, cfg, _v = _rounds_under_delta_200(world)
    for name in ("secret.bin", "anchor.json", "anchor_commit.json"):
        (cfg.data_dir / name).unlink()
    n = len(chain.commits)
    with pytest.raises(loop_mod.DataDirMismatch, match="move the whole"):
        init_validator(cfg, chain, delta=600)
    assert len(chain.commits) == n and not cfg.anchor_path.exists()


def test_documented_reinit_procedure_starts_at_round_1(world):
    """deploy/README.md section 10: move the whole data/ and public/rounds/ aside, then init.
    The new anchor's round 1 runs, chains from zeros and is published on its own."""
    import gzip

    net, chain, cfg, v_old = _rounds_under_delta_200(world)
    old_last = v_old.state.last_round
    cfg.data_dir.rename(cfg.data_dir.parent / "data.delta200")
    (cfg.public_dir / "rounds").rename(cfg.public_dir / "rounds.delta200")
    init_validator(cfg, chain, delta=600)
    chain.advance(600)
    v = Validator(cfg, chain, Signer(), net.make_docs, lambda i, s: {},
                  verify=lambda hk, rid, body, sig: sig == "0xok",
                  transport=httpx.MockTransport(net.handler))
    assert v.anchor.delta == 600 and v.state.last_round == 0 < old_last
    rec = v.run_round()
    assert rec["round"] == 1 and rec["missed"] == [] and rec["prev_log_hash"] == "00" * 32
    assert rec["anchor"]["delta"] == 600
    good = rec["miners"][0]["results"]  # a real round: the oracle miner is scored
    assert rec["miners"][0]["hotkey"] == "good" and all(r["score"] == 1.0 for r in good)
    for _ in range(2):
        chain.advance(600)
        v.run_round()
    pub = cfg.public_dir / "rounds"
    index = json.loads((pub / "index.json").read_text())
    assert "1" in index
    first = json.loads(gzip.decompress((pub / "round-000001.json.gz").read_bytes()))
    assert first["anchor"]["delta"] == 600 and first == rec


def test_missing_state_with_listed_rounds_is_refused(world):
    """Earlier review m9: state.json gone but rounds/ kept would restart at round 1 and chain
    from zeros over the old logs."""
    _net, _chain, cfg, make = world()
    v = make()
    v.run_round()
    cfg.state_path.unlink()
    with pytest.raises(loop_mod.DataDirMismatch, match="state.json"):
        make()


def test_crash_before_the_first_state_save_still_resumes(world, monkeypatch):
    """The one legitimate 'rounds listed, no state.json' case: round 1's log was written and
    the process died before save_state. Its journal covers it."""
    _net, _chain, cfg, make = world()
    v = make()
    real_save = loop_mod.save_state

    def die(*a, **k):
        raise Crash

    monkeypatch.setattr(loop_mod, "save_state", die)
    with pytest.raises(Crash):
        v.run_round()
    monkeypatch.setattr(loop_mod, "save_state", real_save)
    assert not cfg.state_path.exists() and (cfg.rounds_dir / "index.json").exists()
    rec = make().run_round()
    assert rec["round"] == 1 and v.state.last_round == 0


def test_foreign_public_rounds_are_refused_at_start(world):
    _net, chain, cfg, _v_old = _rounds_under_delta_200(world)
    cfg.data_dir.rename(cfg.data_dir.parent / "data.delta200")  # public/rounds forgotten
    with pytest.raises(loop_mod.DataDirMismatch, match="public"):
        init_validator(cfg, chain, delta=600)  # caught at init already
    pub = cfg.public_dir / "rounds"
    pub.rename(cfg.public_dir / "held")  # an init done anyway (e.g. by the old code)
    init_validator(cfg, chain, delta=600)
    (cfg.public_dir / "held").rename(pub)
    with pytest.raises(loop_mod.DataDirMismatch, match="public") as e:
        Validator(cfg, chain, Signer(), fake_docs, lambda i, s: {})
    assert "move" in str(e.value) and str(cfg.public_dir / "rounds") in str(e.value)


def test_publish_conflict_mid_run_stops_with_exit_3(world):
    """A foreign round that appears in public/rounds after start-up stops the loop at once
    (no retries), and the restart refuses before any query."""
    _net, chain, cfg, make = world(tempo=10)
    v = make()
    v.run_round()
    chain.advance(DELTA)
    pub = cfg.public_dir / "rounds"
    pub.mkdir(parents=True)
    (pub / "index.json").write_bytes(canonical_json({"1": {"end_block": 1, "sha256": "ab" * 32}}))
    with pytest.raises(loop_mod.DataDirMismatch, match="public"):
        v.run_forever(sleep=lambda s: None)
    assert "DataDirMismatch" in _beat(cfg)["last_error"]
    with pytest.raises(loop_mod.DataDirMismatch):
        make()


def test_journal_from_another_anchor_is_refused(world):
    _net, chain, cfg, make = world()
    v = make()
    real_commit = chain.commit

    def die(fields):
        real_commit(fields)
        raise Crash

    chain.commit = die
    with pytest.raises(Crash):
        v.run_round()
    chain.commit = real_commit
    p = cfg.data_dir / "pending-1.json"
    j = json.loads(p.read_bytes())
    j["record"]["anchor"]["delta"] = 600
    p.write_bytes(canonical_json(j))
    with pytest.raises(loop_mod.JournalError, match="anchor"):
        make().run_round()


def test_permanent_data_errors_are_data_errors(world):
    """Minor 1: the start-up errors a restart cannot fix are DataError (exit 3)."""
    _net, _chain, cfg, make = world()
    cfg.state_path.write_bytes(b"{corrupt")
    with pytest.raises(loop_mod.DataError, match="state"):
        make()
    cfg.state_path.unlink()
    (cfg.data_dir / "secret.bin").unlink()
    with pytest.raises(loop_mod.DataError, match="secret.bin"):
        make()


# -- Minor 2: a resumed round reuses its journaled commitment receipt -------------------------


def test_resume_after_write_log_reuses_the_commit_and_rewrites_identically(world, monkeypatch):
    """The log is rewritten on resume; with the commitment (and publish) outcome journaled it
    is byte-identical, so any copy already taken of it still matches, and the commitment
    extrinsic is not sent a second time."""
    _net, chain, cfg, make = world()
    v = make()
    real_save = loop_mod.save_state

    def die(*a, **k):
        raise Crash

    monkeypatch.setattr(loop_mod, "save_state", die)
    with pytest.raises(Crash):
        v.run_round()
    monkeypatch.setattr(loop_mod, "save_state", real_save)
    first = (cfg.rounds_dir / "round-000001.json.gz").read_bytes()
    index = (cfg.rounds_dir / "index.json").read_bytes()
    j = json.loads((cfg.data_dir / "pending-1.json").read_bytes())
    assert j["commit_result"]["ok"] is True and j["publish_error"] == ""
    chain.advance(7)  # a later block: a re-sent commit would get another receipt
    rec = make().run_round()
    assert rec["round"] == 1 and len(round_commits(chain, 1)) == 1  # not re-sent
    assert rec["commit"] == j["commit_result"]
    assert (cfg.rounds_dir / "round-000001.json.gz").read_bytes() == first
    assert (cfg.rounds_dir / "index.json").read_bytes() == index


def test_failed_commit_outcome_is_journaled_too(world, monkeypatch):
    _net, chain, cfg, make = world()
    chain.fail_commit = 1
    v = make()
    real_set = chain.set_weights

    def die(*a, **k):
        raise Crash

    chain.set_weights = die
    with pytest.raises(Crash):
        v.run_round()
    chain.set_weights = real_set
    j = json.loads((cfg.data_dir / "pending-1.json").read_bytes())
    assert j["commit_result"]["ok"] is False and "rpc dropped" in j["commit_result"]["error"]
    rec = make().run_round()
    assert rec["commit"] == j["commit_result"] and round_commits(chain, 1) == []


# -- Minor 3: one miner's malformed reply never aborts the round ------------------------------


def test_a_reply_that_breaks_the_judge_scores_that_miner_zero(world):
    _net, _chain, _cfg, make = world()
    v = make()

    def verify(hk, rid, body, sig):
        if hk == "bad":
            raise ValueError("unexpected reply shape")
        return sig == "0xok"

    v.verify = verify
    rec = v.run_round()
    good, bad = (m["results"] for m in rec["miners"])
    assert all(r["score"] == 1.0 for r in good)
    assert all(r["score"] == 0.0 and r["reason"] == "judge_error:ValueError" for r in bad)
    assert rec["weights"]["status"] == "set" and v.state.last_round == 1


# -- Minor 7: a poll that blocks forever exits 1 (supervisord restarts) -----------------------


def test_watchdog_fires_once_per_overrun_and_not_after_end():
    import threading
    import time

    fired = []
    done = threading.Event()
    dog = loop_mod.PollWatchdog(0.3, lambda elapsed: (fired.append(elapsed), done.set()))
    try:
        dog.begin()
        dog.end()  # a normal poll: never fires
        time.sleep(0.5)
        assert fired == []
        dog.begin()
        assert done.wait(5) and len(fired) == 1 and fired[0] >= 0.3
        time.sleep(0.5)
        assert len(fired) == 1  # once
    finally:
        dog.close()


def test_a_blocking_chain_call_exits_1_at_the_poll_deadline(tmp_path, monkeypatch):
    """A chain RPC with no timeout would leave the validator RUNNING but silent forever; the
    watchdog leaves with exit 1 so supervisord restarts it, and the heartbeat says why."""
    import threading
    import time

    net = Net({9000: "oracle", 9002: "oracle", 9003: "empty"})
    chain = FakeChain(list(NEURONS))
    cfg = ValidatorConfig(data_dir=tmp_path / "data", public_dir=tmp_path / "public",
                          allow_local=True, timeout_s=5.0)
    init_validator(cfg, chain)
    chain.advance(DELTA)
    cfg = dataclasses.replace(cfg, poll_deadline_s=0.5)
    release, codes, beats = threading.Event(), [], []

    def hard_exit(code):
        codes.append(code)
        beats.append(json.loads(cfg.heartbeat_path.read_bytes()))  # what an operator sees
        release.set()  # production never returns; the test lets the blocked call go on

    real_snapshot = chain.snapshot

    def blocking_snapshot():
        release.wait(30)
        return real_snapshot()

    chain.snapshot = blocking_snapshot
    v = Validator(cfg, chain, Signer(), net.make_docs, lambda img, sid: {},
                  verify=lambda hk, rid, body, sig: sig == "0xok",
                  transport=httpx.MockTransport(net.handler))
    monkeypatch.setattr(v, "_hard_exit", hard_exit)
    t0 = time.monotonic()
    polls = []
    v.run_forever(stop=lambda: bool(polls), sleep=polls.append)
    assert codes == [1] and time.monotonic() - t0 < 10
    assert "poll deadline" in beats[0]["last_error"] and beats[0]["consecutive_failures"] == 1


def test_poll_deadline_default_is_generous(tmp_path):
    cfg = ValidatorConfig(data_dir=tmp_path / "d", public_dir=tmp_path / "p")
    assert cfg.poll_deadline_s == 900.0  # 15 min, five times a worst-case round


# -- Plan 3: clusters, winner pool, formula switch, window from logs ----------------------


def v3(v):
    v.cfg = dataclasses.replace(v.cfg, formula="v3-syn-hard")
    return v


def rounds(v, chain, n):
    out = []
    for _ in range(n):
        out.append(v.run_round())
        chain.advance(DELTA)
    return out


def test_formula_switch_is_logged_and_versioned(world):
    _net, chain, _cfg, make = world(tempo=10)
    v = make()
    r1 = v.run_round()
    assert r1["formula"] == "v1-syn" and r1["formula_change"] is None
    assert r1["mechanism"]["formula"] == "v1-syn" and r1["clusters"] is None
    chain.advance(DELTA)
    r2 = v3(v).run_round()
    assert r2["formula_change"] == {"from": "v1-syn", "to": "v3-syn-hard"}
    assert r2["formula"] == r2["post_state"]["formula"] == r2["mechanism"]["formula"] \
        == "v3-syn-hard"
    assert r2["pre_state_hash"] == r1["state_hash"]  # hashed before the switch
    assert r2["window_rounds"] == [1, 2] and r2["clusters"]["clusters"] == [["bad"], ["good"]]
    assert r2["payout"]["top"] == ["good"] and r2["post_state"]["incumbent"] == "good"
    chain.advance(DELTA)
    assert v.run_round()["formula_change"] is None


def test_unknown_formula_refuses_to_start(world):
    _net, _chain, cfg, make = world()
    make()  # init
    with pytest.raises(ValueError, match="no weight mechanism"):
        Validator(dataclasses.replace(cfg, formula="v2-syn-photo"), FakeChain(list(NEURONS)),
                  Signer(), fake_docs, lambda i, s: {})


def test_identical_miners_are_clustered_and_split(world):
    net, chain, _cfg, make = world(tempo=10)
    net.behaviour[9003] = "oracle"  # "bad" now answers exactly like "good"
    v = v3(make())
    recs = rounds(v, chain, 7)  # 3 docs per round: 21 shared documents by round 7
    assert recs[5]["clusters"]["clusters"] == [["bad"], ["good"]]  # 18 docs: not yet
    last = recs[6]
    assert last["clusters"]["clusters"] == [["bad", "good"]]
    assert [lk["kind"] for lk in last["clusters"]["links"]] == ["identity"]
    assert last["payout"]["weights"] == {"bad": 0.5, "good": 0.5}
    _, uids, weights, _ = chain.weights[-1]
    assert uids == [2, 3] and weights == [0.5, 0.5]


def test_restart_rebuilds_the_same_window_from_logs(world):
    """Review Focus 2: a restarted validator sees exactly the window it had in memory."""
    _net, chain, _cfg, make = world(tempo=10)
    v = v3(make())
    rounds(v, chain, 4)
    v2 = v3(make())
    assert v2.history.window(5) == v.history.window(5)
    assert v2.run_round()["window_rounds"] == [1, 2, 3, 4, 5]


def test_resumed_journal_logs_the_journaled_clusters(world, monkeypatch):
    net, _chain, cfg, make = world(tempo=10)
    v = v3(make())
    real_write = loop_mod.write_log
    calls = {"n": 0}

    def flaky_write(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("disk full")
        return real_write(*a, **k)

    monkeypatch.setattr(loop_mod, "write_log", flaky_write)
    v.run_forever(stop=lambda: v.state.last_round >= 1, sleep=lambda s: None)
    rec = read_log(cfg.rounds_dir / "round-000001.json.gz")
    assert rec["clusters"]["clusters"] == [["bad"], ["good"]] and len(net.hits) == 6
    assert v.history.window(2)[0] == [1]


def test_upgrade_from_v1_state_and_v2_logs(world):
    """Review Focus 3: live data written by Plan 2 code (ll-round/2 logs, a v1-syn state
    without incumbent) feeds the window, and the switch is logged on the next round."""
    from ledgerline.validator.logs import write_log
    from ledgerline.validator.state import load_state, save_state

    _net, chain, cfg, make = world(tempo=10)
    r1 = make().run_round()
    old = {k: v for k, v in r1.items() if k not in (
        "registered", "formula_change", "mechanism", "coldkey_exempt", "window_rounds",
        "mechanism_error", "clusters", "payout")}
    old["version"] = "ll-round/2"
    old["miners"] = [{k: v for k, v in m.items() if k != "axon"} for m in r1["miners"]]
    h = write_log(cfg.rounds_dir, old)
    st = load_state(cfg.state_path)
    assert "incumbent" not in r1["post_state"]
    st.last_log_hash = h
    save_state(cfg.state_path, st)
    chain.advance(DELTA)
    v = v3(make())
    r2 = v.run_round()
    assert r2["window_rounds"] == [1, 2] and r2["prev_log_hash"] == h
    assert r2["formula_change"] == {"from": "v1-syn", "to": "v3-syn-hard"}
    assert r2["pre_state_hash"] == r1["state_hash"]


def test_v3_round_log_carries_mechanism_inputs(world):
    _net, _chain, cfg, make = world(tempo=10)
    v = v3(make())
    v.cfg = dataclasses.replace(v.cfg, coldkey_exempt=frozenset({"ck9"}))
    rec = v.run_round()
    assert rec["registered"] == ["bad", "good", "owner", "vali"]
    assert [m["axon"] for m in rec["miners"]] == ["127.0.0.1:9002", "127.0.0.1:9003"]
    assert rec["coldkey_exempt"] == ["ck9"] and rec["mechanism_error"] == ""
    assert rec["mechanism"]["identity_min_docs"] == 20
    assert read_log(cfg.rounds_dir / "round-000001.json.gz") == rec


# -- Plan 2 parked M6: a resumed set is carried as unconfirmed ---------------------------------


def test_not_due_rounds_after_a_resumed_set_show_no_vector(world):
    """The vector of a call resumed after a restart (outcome unknown) is not shown as set by
    the not-due rounds that carry it, across restarts, until a confirmed set replaces it."""
    from ledgerline.validator.logs import chain_weights, leaderboard_rows

    _net, chain, _cfg, make = world()
    v = make()
    real_set = chain.set_weights

    def set_then_die(*a, **k):
        real_set(*a, **k)
        raise Crash

    chain.set_weights = set_then_die
    with pytest.raises(Crash):
        v.run_round()
    chain.set_weights = real_set
    v2 = make()
    assert v2.run_round()["weights"]["resumed"] is True
    assert v2.state.last_weights_unconfirmed is True
    chain.advance(DELTA)
    rec = make().run_round()  # a restart in between: the flag is in state.json
    w = rec["weights"]
    assert w["status"] == "not_due" and w["last_set_u16"] == {"2": 65535}
    assert w["last_set_unconfirmed"] is True
    assert chain_weights(rec) == (None, "not_due:unconfirmed")
    assert leaderboard_rows(rec)[0]["weight_u16"] is None
    chain.advance(DELTA * 8)  # past the tempo: due again, and this set has a receipt
    v3_ = make()
    rec = v3_.run_round()
    assert rec["weights"]["status"] == "set" and "resumed" not in rec["weights"]
    assert v3_.state.last_weights_unconfirmed is False


# -- Final review M2, M3, M7 -------------------------------------------------------------------


def test_a_failure_after_the_state_is_saved_keeps_the_round_in_the_window(world, monkeypatch):
    """M2: once state.json holds round i, the in-process window holds it too, even when the
    journal's removal then fails: otherwise round i+1 would leave out a round its log names."""
    import pathlib

    _net, chain, _cfg, make = world(tempo=10)
    v = v3(make())
    real_unlink = pathlib.Path.unlink

    def unlink(self, *a, **k):
        if self.name.startswith("pending-"):
            raise OSError("unlink failed")
        return real_unlink(self, *a, **k)

    monkeypatch.setattr(pathlib.Path, "unlink", unlink)
    with pytest.raises(OSError, match="unlink failed"):
        v.run_round()
    monkeypatch.undo()
    assert v.state.last_round == 1 and v.history.window(2)[0] == [1]
    chain.advance(DELTA)
    assert v.run_round()["window_rounds"] == [1, 2]


def test_an_unusable_round_index_at_start_is_a_data_error(world):
    """M3: History.load reads data/rounds/index.json; a non-object index is a permanent data
    problem (DataError, exit 3), not a crash the supervisor would restart forever."""
    _net, _chain, cfg, make = world()
    make().run_round()
    (cfg.rounds_dir / "index.json").write_bytes(b"[]")
    with pytest.raises(loop_mod.DataError, match="index.json"):
        make()


def test_a_stored_formula_without_a_mechanism_refuses_to_start(world):
    """M7: with LEDGERLINE_FORMULA unset the validator pays with the stored formula; one with
    no weight mechanism would fall back every round, so it refuses to start instead."""
    from ledgerline.validator.state import load_state, save_state

    _net, chain, cfg, make = world()
    make().run_round()
    st = load_state(cfg.state_path)
    st.score.formula = "v2-syn-photo"  # an aggregate formula with no weight mechanism
    save_state(cfg.state_path, st)
    with pytest.raises(loop_mod.DataError, match="LEDGERLINE_FORMULA"):
        make()
    chain.advance(DELTA)
    rec = v3(Validator(dataclasses.replace(cfg, formula="v3-syn-hard"), chain, Signer(),
                       fake_docs, lambda i, s: {})).run_round()
    assert rec["formula_change"] == {"from": "v2-syn-photo", "to": "v3-syn-hard"}
