# tests/test_mechanism_e2e.py
"""Plan 3 end to end: real miner apps and proxies over ASGI, the v3 mechanism on FakeChain,
then `recompute` from the published logs alone, and the on-chain row matched to its round."""

import copy
import hashlib
import json
from types import SimpleNamespace

import httpx
import pytest

from ledgerline.cli import main
from ledgerline.gen.round import RenderedDoc, build_truth, doc_id, plan_round, truth_sha256
from ledgerline.miner.auth import Authorizer
from ledgerline.miner.backends.adversarial import ProxyBackend
from ledgerline.miner.server import create_app
from ledgerline.protocol.auth import AuthFailed
from ledgerline.protocol.signing import response_message
from ledgerline.recompute import (
    CHAIN_CHECKS,
    EXIT_INCONCLUSIVE,
    EXIT_OK,
    InputError,
    OnChain,
    PublishedLogs,
    match_chain,
    recompute_round,
)
from ledgerline.validator.chain import Commitment, Neuron
from ledgerline.validator.fakechain import FakeChain
from ledgerline.validator.logs import publish_due, read_log, write_log
from ledgerline.validator.loop import Validator, ValidatorConfig, init_validator
from ledgerline.validator.randomness import CHAIN_N, DELTA

TRUTH: dict[bytes, dict] = {}


def make_docs(seed):
    out = []
    for p in plan_round(seed, 8):
        truth = build_truth(p).truth
        did = doc_id(seed, p.doc_idx)
        img = b"img/" + did.encode()
        TRUTH[img] = truth
        out.append(RenderedDoc(did, p, truth, img, "image/png", hashlib.sha256(img).hexdigest(),
                               truth_sha256(truth)))
    return out


class Oracle:
    name = "oracle"

    async def extract(self, job):
        return TRUTH[job.image]


class Sloppy:
    """An independent honest model: right on most documents, a different total on about half."""

    name = "sloppy"

    async def extract(self, job):
        t = copy.deepcopy(TRUTH[job.image])
        if hashlib.sha256(job.image).digest()[0] % 2:
            t["total"] += 1
        return t


class KeyedSigner:
    def __init__(self, hk):
        self.hotkey = hk

    def sign(self, message):
        return hashlib.sha512(self.hotkey.encode() + message).digest()

    def headers(self, *, path, body, receiver):
        mac = hashlib.sha512(self.hotkey.encode() + receiver.encode() + path.encode()
                             + body).hexdigest()
        return {"x-test-sender": self.hotkey, "x-test-receiver": receiver, "x-test-mac": mac}


class HeaderVerifier:
    def __init__(self, me):
        self.me = me

    def claimed_sender(self, headers):
        if headers.get("x-test-receiver") != self.me or not headers.get("x-test-sender"):
            raise AuthFailed("WrongReceiver")
        return headers["x-test-sender"]

    def verify(self, headers, body, *, path):
        sender = self.claimed_sender(headers)
        mac = hashlib.sha512(sender.encode() + self.me.encode() + path.encode()
                             + body).hexdigest()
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


def fleet(tmp_path, formula="v3-syn-hard"):
    router, up = Router(), "http://127.0.0.1:9002"
    miners = {  # uid: (hotkey, port, backend, allowlist); every miner on its own coldkey
        2: ("vlm", 9002, Oracle(), ["vali", "copy", "perturb"]),
        3: ("copy", 9003, ProxyBackend("copy", up, "vlm", KeyedSigner("copy"),
                                       transport=router), ["vali"]),
        4: ("perturb", 9004, ProxyBackend("perturb", up, "vlm", KeyedSigner("perturb"),
                                          perturb=True, transport=router), ["vali"]),
        5: ("vlm-b", 9005, Sloppy(), ["vali"]),
    }
    neurons = [Neuron(0, "owner", "ck", "127.0.0.1:9000", True, 1e3),
               Neuron(1, "vali", "ck", None, True, 1e3)]
    for uid, (hk, port, backend, allow) in miners.items():
        router.apps[port] = httpx.ASGITransport(app=create_app(
            backend=backend, verifier=HeaderVerifier(hk), authorizer=Authorizer(allow),
            signer=KeyedSigner(hk)))
        neurons.append(Neuron(uid, hk, f"ck-{hk}", f"127.0.0.1:{port}", False, 0.0))
    chain = FakeChain(neurons, tempo=10)
    cfg = ValidatorConfig(data_dir=tmp_path / "data", public_dir=tmp_path / "public",
                          allow_local=True, timeout_s=10.0, formula=formula)
    init_validator(cfg, chain)
    chain.advance(DELTA)
    v = Validator(cfg, chain, KeyedSigner("vali"), make_docs, lambda img, sid: {},
                  verify=verify, transport=router)
    return v, chain, cfg


def test_copies_cluster_split_and_recompute(tmp_path):
    v, chain, cfg = fleet(tmp_path)
    recs = []
    for _ in range(3):
        recs.append(v.run_round())
        chain.advance(DELTA)
    assert recs[0]["formula_change"] == {"from": "v1-syn", "to": "v3-syn-hard"}
    # 16 shared documents after round 2 (< 20): nobody is linked yet
    assert all(len(c) == 1 for c in recs[1]["clusters"]["clusters"])
    last = recs[2]
    assert last["clusters"]["clusters"] == [["copy", "perturb", "vlm"], ["vlm-b"]]
    assert {lk["kind"] for lk in last["clusters"]["links"]} == {"identity"}
    w = last["payout"]["weights"]
    assert w["copy"] == w["perturb"] == w["vlm"] and w["vlm"] * 3 > w["vlm-b"]
    assert last["payout"]["top"] == ["copy", "perturb", "vlm"]

    # Everything below reads only the published directory.
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    logs = PublishedLogs(cfg.public_dir)
    assert logs.rounds() == [1, 2, 3]
    onchain = OnChain("vali", chain.commitment("vali"), "vali")  # what --chain reads
    for i in (1, 2, 3):
        rep = recompute_round(logs, i, verify=verify, onchain=onchain)
        assert rep.ok, "\n".join(rep.lines())
        # The latest commitment is round 3's: its field 3 speaks about rounds 3 and 2 only.
        skipped = [c.name for c in rep.checks if c.ok is None]
        assert skipped == (["chain_log_hash"] if i == 1 else []) + ["images"]
    code, lines = match_chain(logs, chain.weights_row(1), verify=verify, onchain=onchain)
    assert code == EXIT_OK and lines[0] == "on-chain row = round 3's submitted u16 (set)"
    assert match_chain(logs, {7: 1}, verify=verify)[0] == EXIT_INCONCLUSIVE


def test_what_if_v1_pays_copies_in_full(tmp_path):
    v, chain, cfg = fleet(tmp_path)
    for _ in range(3):
        v.run_round()
        chain.advance(DELTA)
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    rep = recompute_round(PublishedLogs(cfg.public_dir), 3, verify=verify, what_if="v1-syn")
    assert rep.result.clustering is None
    assert rep.u16["2"] == rep.u16["3"] == rep.u16["4"] == 65535


def published_on(tmp_path, n=3, formula="v3-syn-hard"):
    """n rounds, all published: the public dir and the FakeChain its validator committed to."""
    v, chain, cfg = fleet(tmp_path, formula)
    for _ in range(n):
        v.run_round()
        chain.advance(DELTA)
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    return cfg.public_dir, chain


def published(tmp_path, n=3, formula="v3-syn-hard"):
    return published_on(tmp_path, n, formula)[0]


def rewrite(pub, i, edit):
    """A validator that lies consistently: the log is changed AND its published hash with it."""
    lg = read_log(pub / "rounds" / f"round-{i:06d}.json.gz")
    edit(lg)
    write_log(pub / "rounds", lg)


def test_recompute_catches_a_consistent_lie(tmp_path):
    pub = published(tmp_path)

    def pay_the_copy_more(lg):
        lg["payout"]["weights"]["copy"] += 0.01

    rewrite(pub, 3, pay_the_copy_more)
    rep = recompute_round(PublishedLogs(pub), 3, verify=verify)
    assert not rep.ok and [c.name for c in rep.checks if c.ok is False] == ["payout"]


def test_recompute_replays_ll_round_2_log(tmp_path):
    """Review Focus 3: a Plan 2 log (no registered/window/clusters fields) still recomputes."""
    pub = published(tmp_path, n=2, formula=None)
    plan3 = ("registered", "formula_change", "mechanism", "coldkey_exempt", "window_rounds",
             "mechanism_error", "clusters", "payout")

    def to_v2(lg):
        for k in plan3:
            del lg[k]
        lg["version"] = "ll-round/2"
        for m in lg["miners"]:
            del m["axon"]

    rewrite(pub, 2, to_v2)
    logs = PublishedLogs(pub)
    rep = recompute_round(logs, 2, verify=verify)
    assert rep.ok, rep.lines()
    assert any(c.name == "registered" and c.ok is None for c in rep.checks)
    what_if = recompute_round(logs, 2, verify=verify, what_if="v3-syn-hard")
    assert what_if.result.clustering is not None and what_if.u16


def test_recompute_cli_exit_codes(tmp_path, capsys):
    pub = published(tmp_path)
    base = ["recompute", "--public", str(pub), "--skip-signatures"]
    assert main([*base, "--round", "3"]) == 0
    assert capsys.readouterr().out.rstrip().endswith("MATCH")
    assert main([*base, "--round", "3", "--what-if", "v1-syn"]) == 0
    assert main([*base, "--round", "9"]) == 2
    assert main(["recompute", "--public", str(tmp_path / "none"), "--skip-signatures"]) == 2
    rewrite(pub, 3, lambda lg: lg["skills"].update(copy=0.5))
    assert main([*base, "--round", "3"]) == 1
    assert "FAIL skills" in capsys.readouterr().out


def test_signatures_and_window_rounds_are_checked_not_assumed(tmp_path):
    pub = published(tmp_path)

    def checks(i, v, names):
        rep = recompute_round(PublishedLogs(pub), i, verify=v)
        return {c.name: c.ok for c in rep.checks if c.name in names}

    sig = ("signatures", "rescore")
    assert checks(1, verify, sig) == {"signatures": True, "rescore": True}
    assert checks(1, None, sig) == {"signatures": None, "rescore": True}  # --skip-signatures
    # Signatures that do not verify for the recomputer: the outcome differs from the log.
    assert checks(1, lambda *_: False, sig) == {"signatures": False, "rescore": False}
    # window_rounds must be exactly this round's window: sorted, once each, round i last.
    rewrite(pub, 3, lambda lg: lg.update(window_rounds=[1, 1, 2, 3]))
    assert checks(3, verify, ("window", "clusters", "payout")) == {
        "window": False, "clusters": True, "payout": True}


def test_recompute_cli_chain_read_failure_is_an_input_error(tmp_path, monkeypatch, capsys):
    """No chain read is no verdict: exit 2, never 1 (a mismatch)."""
    import ledgerline.cli as cli_mod
    from ledgerline.validator import chain as chain_mod

    pub = published(tmp_path, n=1)

    class Down:
        def __init__(self, network, netuid, wallet):
            pass

        def snapshot(self):
            raise chain_mod.ChainUnavailable("rpc dropped")

        def close(self):
            pass

    monkeypatch.setattr(chain_mod, "BittensorChain", Down)
    monkeypatch.setattr(cli_mod, "validator_settings",
                        lambda env: SimpleNamespace(network="test", netuid=697))
    assert main(["recompute", "--public", str(pub), "--skip-signatures", "--chain"]) == 2
    assert "the chain read failed: ChainUnavailable: rpc dropped" in capsys.readouterr().err


# -- PF-1: mechanism_error is a logged outcome (D11), so recompute reproduces it -------------


def test_a_logged_mechanism_error_recomputes_and_a_forged_one_does_not(tmp_path, monkeypatch):
    """A round whose weight mechanism failed is logged with `mechanism_error` and no
    clusters/payout. Recompute must fail the same way to MATCH; a mechanism_error the
    recomputed mechanism does not reproduce (another message, or only one side failed) is a
    mismatch named `mechanism_error`."""
    from ledgerline.score import payout

    real = payout.find_clusters

    def overlapping(window, hotkeys, *a, **kw):
        """Clusters that share a member: winner_pool_weights refuses them (ValueError)."""
        c = real(window, hotkeys, *a, **kw)
        return type(c)((*c.clusters, c.clusters[0]), c.links)

    v, chain, cfg = fleet(tmp_path)
    recs = [v.run_round()]
    chain.advance(DELTA)
    with monkeypatch.context() as m:
        m.setattr(payout, "find_clusters", overlapping)
        recs.append(v.run_round())  # round 2: the mechanism fails, logged as mechanism_error
    chain.advance(DELTA)
    recs.append(v.run_round())
    assert recs[1]["mechanism_error"].startswith("ValueError: overlapping clusters")
    assert recs[1]["clusters"] is None and recs[1]["payout"] is None
    assert recs[1]["weights"]["status"] == "fallback"  # round 1's vector, re-submitted
    assert recs[0]["mechanism_error"] == recs[2]["mechanism_error"] == ""
    pub = cfg.public_dir
    publish_due(cfg.rounds_dir, pub, current_block=10**9, tempo=10)

    def failed(i, broken):
        with monkeypatch.context() as m:
            if broken:  # the same code path that failed for the validator
                m.setattr(payout, "find_clusters", overlapping)
            rep = recompute_round(PublishedLogs(pub), i, verify=verify)
        return rep, [c.name for c in rep.checks if c.ok is False]

    rep, bad = failed(2, broken=True)
    assert rep.ok and bad == [], "\n".join(rep.lines())
    assert [(c.ok, c.detail) for c in rep.checks if c.name == "mechanism_error"] == [
        (True, recs[1]["mechanism_error"])]
    assert rep.lines()[-1] == "MATCH"
    for i in (1, 3):  # the rounds around it recompute too (round 3 from round 2's post_state)
        rep, bad = failed(i, broken=False)
        assert rep.ok and bad == [], "\n".join(rep.lines())
    # On round 2's real inputs the mechanism runs: the logged failure is not reproduced, and
    # the clusters and payout recompute computes are not the logged nulls.
    assert failed(2, broken=False)[1][:3] == ["mechanism_error", "clusters", "payout"]
    # A failure the validator never had, logged next to its clusters and payout (round 3 is
    # forged first: forging round 2 would also break round 3's prev_log_hash).
    rewrite(pub, 3, lambda lg: lg.update(mechanism_error=recs[1]["mechanism_error"]))
    assert failed(3, broken=False)[1] == ["mechanism_error"]
    # Another message for the same failure.
    rewrite(pub, 2, lambda lg: lg.update(mechanism_error="ValueError: something else"))
    assert failed(2, broken=True)[1] == ["mechanism_error"]
    # A hidden failure: the log claims none, and recompute's mechanism fails.
    rewrite(pub, 2, lambda lg: lg.update(mechanism_error=""))
    assert failed(2, broken=True)[1] == ["mechanism_error"]


# -- Spec §7 step 1 against the chain (review T20 L152, T6 L67) ------------------------------


def test_a_self_consistent_forged_directory_fails_only_against_the_chain(tmp_path):
    """A directory published by another validator process (its own secret, committed on
    another chain) passes every self-consistency check. Only the chain checks catch it, and
    without a chain read they are skipped, never passed."""
    _real, chain = published_on(tmp_path / "real")
    logs = PublishedLogs(published(tmp_path / "forged"))
    alone = recompute_round(logs, 3, verify=verify)
    assert alone.ok and [c.name for c in alone.checks if c.ok is None] == [*CHAIN_CHECKS,
                                                                            "images"]
    rep = recompute_round(logs, 3, verify=verify,
                          onchain=OnChain("vali", chain.commitment("vali"), "vali"))
    assert not rep.ok
    assert [c.name for c in rep.checks if c.ok is False] == [
        "chain_anchor", "chain_link", "chain_log_hash"]
    assert rep.lines()[-1] == "MISMATCH"


def test_chain_checks_name_what_the_chain_cannot_vouch_for(tmp_path):
    pub, chain = published_on(tmp_path)
    logs = PublishedLogs(pub)
    latest = chain.commitment("vali")

    def outcome(i, onchain):
        rep = recompute_round(logs, i, verify=verify, onchain=onchain)
        return {c.name: c.ok for c in rep.checks if c.name in CHAIN_CHECKS}

    ok = dict.fromkeys(CHAIN_CHECKS, True)
    assert outcome(3, OnChain("vali", latest, "vali")) == ok
    # The read was for another hotkey: nothing else is compared.
    assert outcome(3, OnChain("owner", latest, "vali")) == {
        "chain_validator": False, **dict.fromkeys(CHAIN_CHECKS[1:])}
    # The logged uid is held by another hotkey now.
    assert outcome(3, OnChain("vali", latest, "owner")) == {**ok, "chain_validator": False}
    # No commitment at all.
    assert outcome(3, OnChain("vali", None, "vali")) == {
        "chain_validator": True, "chain_anchor": False, **dict.fromkeys(CHAIN_CHECKS[2:])}
    # The latest commitment is older than the round (round 2's commit, read for round 3).
    block, fields = chain.commits[-2]
    assert outcome(3, OnChain("vali", Commitment(block, tuple(fields)), "vali")) == {
        **ok, "chain_round": False, "chain_log_hash": None}
    # Round 3 is the latest commitment, but it is not published: round 2 cannot be bound.
    del logs.index["3"]
    assert outcome(2, OnChain("vali", latest, "vali")) == {**ok, "chain_log_hash": None}


def test_recompute_refuses_a_swapped_file_and_an_unbounded_round(tmp_path):
    """Review T6 L67: a file must hold the round it is published as, and the round index is
    bounded by the logged anchor's chain length before any hashing."""
    pub = published(tmp_path)
    rewrite(pub, 2, lambda lg: lg["anchor"].update(n=1))
    with pytest.raises(InputError, match="outside the logged anchor's chain"):
        recompute_round(PublishedLogs(pub), 2, verify=verify)
    rewrite(pub, 2, lambda lg: lg["anchor"].update(n=CHAIN_N + 1))
    with pytest.raises(InputError, match="at most 10000"):
        recompute_round(PublishedLogs(pub), 2, verify=verify)
    rounds = pub / "rounds"
    index = json.loads((rounds / "index.json").read_text(encoding="utf-8"))
    (rounds / "round-000003.json.gz").write_bytes((rounds / "round-000002.json.gz").read_bytes())
    index["3"] = index["2"]
    (rounds / "index.json").write_text(json.dumps(index), encoding="utf-8")
    with pytest.raises(InputError, match="holds round 2"):
        PublishedLogs(pub).get(3)


def test_recompute_cli_chain_reads_the_commitment(tmp_path, monkeypatch, capsys):
    import ledgerline.cli as cli_mod
    from ledgerline.validator import chain as chain_mod

    pub, chain = published_on(tmp_path)
    chain.close = lambda: None
    monkeypatch.setattr(chain_mod, "BittensorChain", lambda network, netuid, wallet: chain)
    monkeypatch.setattr(cli_mod, "validator_settings",
                        lambda env: SimpleNamespace(network="test", netuid=697))
    base = ["recompute", "--public", str(pub), "--skip-signatures", "--chain"]
    assert main(base) == 0
    out = capsys.readouterr().out
    assert "on-chain row = round 3's submitted u16 (set)" in out and "ok   chain_link" in out
    assert main([*base, "--round", "2"]) == 0  # --round: that round, no row matching
    out = capsys.readouterr().out
    assert "on-chain row" not in out and "ok   chain_log_hash: round 3" in out
    chain.committer = "someone-else"  # the validator's hotkey has no commitment
    assert main([*base, "--round", "2"]) == 1
    assert "FAIL chain_anchor: vali: no commitment on chain" in capsys.readouterr().out
