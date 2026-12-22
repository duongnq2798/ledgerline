# tests/test_mechanism_e2e.py
"""Plan 3 end to end: real miner apps and proxies over ASGI, the v3 mechanism on FakeChain,
then `recompute` from the published logs alone, and the on-chain row matched to its round."""

import copy
import hashlib
import json
from functools import partial

import httpx
import pytest

from ledgerline.cli import main
from ledgerline.miner.auth import Authorizer
from ledgerline.miner.backends.adversarial import ProxyBackend
from ledgerline.miner.server import create_app
from ledgerline.recompute import (
    CHAIN_CHECKS,
    COMMITMENT_CHECKS,
    EXIT_INCONCLUSIVE,
    EXIT_OK,
    InputError,
    OnChain,
    PublishedLogs,
    match_chain,
    recompute_round,
)
from ledgerline.score import payout
from ledgerline.score.mechanism import mechanism
from ledgerline.validator.chain import Commitment, Neuron, Pulse
from ledgerline.validator.fakechain import FakeChain
from ledgerline.validator.logs import publish_due, read_log, write_log
from ledgerline.validator.loop import Validator, ValidatorConfig, init_validator
from ledgerline.validator.randomness import CHAIN_N, DELTA
from tests.fakes import TRUTH, HeaderVerifier, KeyedSigner, Router, make_docs, verify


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


def fleet(tmp_path, formula="v3-syn-hard"):
    router, up = Router(), "http://127.0.0.1:9002"
    miners = {  # uid: (hotkey, port, backend, allowlist); every miner on its own coldkey
        2: ("vlm", 9002, Oracle(), ["vali", "copy", "perturb"]),
        3: ("copy", 9003, ProxyBackend("copy", up, "vlm", KeyedSigner("copy"),
                                       transport=router), ["vali"]),
        4: ("perturb", 9004, ProxyBackend("perturb", up, "vlm", KeyedSigner("perturb"),
                                          mode="perturb", transport=router), ["vali"]),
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
    v = Validator(cfg, chain, KeyedSigner("vali"), partial(make_docs, n=8), lambda img, sid: {},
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
    onchain = OnChain("vali", chain.commitment("vali"), "vali",
                      drand_pulses(chain, logs))  # what --chain reads
    for i in (1, 2, 3):
        rep = recompute_round(logs, i, verify=verify, onchain=onchain)
        assert rep.ok, "\n".join(rep.lines())
        # The latest commitment is round 3's: its field 3 speaks about rounds 3 and 2 only.
        # The owner (uid 0, not the validator) is registered and never queried, and the log
        # does not record its uid: the queried set is not decided (I1).
        skipped = [c.name for c in rep.checks if c.ok is None]
        assert skipped == (["chain_log_hash"] if i == 1 else []) + ["images", "completeness"]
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
    monkeypatch.setenv("LEDGERLINE_NETUID", "697")  # no wallet: a read-only check (I3)
    assert main(["recompute", "--public", str(pub), "--skip-signatures", "--chain"]) == 2
    assert "the chain read failed: ChainUnavailable: rpc dropped" in capsys.readouterr().err


# -- PF-1: mechanism_error is a logged outcome (D11), so recompute reproduces it -------------


_FIND_CLUSTERS = payout.find_clusters


def overlapping(window, hotkeys, *a, **kw):
    """Clusters that share a member: winner_pool_weights refuses them (ValueError). No real
    input makes the mechanism fail today, so tests patch it in, identically for the validator
    and for recompute."""
    c = _FIND_CLUSTERS(window, hotkeys, *a, **kw)
    return type(c)((*c.clusters, c.clusters[0]), c.links)


def overlapping_in(rnd):
    """`overlapping` for round `rnd` only (the newest round in the window), as when only that
    round's mechanism failed for the validator."""
    def find(window, hotkeys, *a, **kw):
        if max(o.round for o in window) == rnd:
            return overlapping(window, hotkeys, *a, **kw)
        return _FIND_CLUSTERS(window, hotkeys, *a, **kw)

    return find


def test_a_logged_mechanism_error_recomputes_and_a_forged_one_does_not(tmp_path, monkeypatch):
    """A round whose weight mechanism failed is logged with `mechanism_error` and no
    clusters/payout. Recompute must fail the same way to MATCH; a mechanism_error the
    recomputed mechanism does not reproduce (another message, or only one side failed) is a
    mismatch named `mechanism_error`, and the round's fallback then has no cause either."""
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
    detail = {c.name: (c.ok, c.detail) for c in rep.checks}
    assert detail["mechanism_error"] == (True, recs[1]["mechanism_error"])
    # The fallback has a cause recompute reproduced; its vector is not recomputed (D10).
    assert detail["fallback_cause"] == (True, "mechanism_error: " + recs[1]["mechanism_error"])
    assert detail["u16"][0] is None
    assert rep.lines()[-1] == "MATCH"
    for i in (1, 3):  # the rounds around it recompute too (round 3 from round 2's post_state)
        rep, bad = failed(i, broken=False)
        assert rep.ok and bad == [], "\n".join(rep.lines())
    # On round 2's real inputs the mechanism runs: the logged failure is not reproduced, the
    # clusters and payout recompute computes are not the logged nulls, and nothing forced the
    # logged fallback.
    assert failed(2, broken=False)[1] == ["mechanism_error", "clusters", "payout",
                                          "fallback_cause"]
    # A failure the validator never had, logged next to its clusters and payout (round 3 is
    # forged first: forging round 2 would also break round 3's prev_log_hash).
    rewrite(pub, 3, lambda lg: lg.update(mechanism_error=recs[1]["mechanism_error"]))
    assert failed(3, broken=False)[1] == ["mechanism_error"]
    # Another message for the same failure: not reproduced, so not a cause for the fallback.
    rewrite(pub, 2, lambda lg: lg.update(mechanism_error="ValueError: something else"))
    assert failed(2, broken=True)[1] == ["mechanism_error", "fallback_cause"]
    # A hidden failure: the log claims none, and recompute's mechanism fails.
    rewrite(pub, 2, lambda lg: lg.update(mechanism_error=""))
    assert failed(2, broken=True)[1] == ["mechanism_error", "fallback_cause"]


# -- Fix round 1: fallback rounds (I-1) and the window (I-2) ---------------------------------


def _chain_cli(monkeypatch, chain):
    from ledgerline.validator import chain as chain_mod

    chain.close = lambda: None
    monkeypatch.setattr(chain_mod, "BittensorChain", lambda network, netuid, wallet: chain)
    monkeypatch.setenv("LEDGERLINE_NETUID", "697")  # no wallet: a read-only check (I3)


def _fallback_fleet(tmp_path, monkeypatch, exclude=frozenset()):
    """Round 1 sets weights; round 2's mechanism fails, so it re-submits round 1's vector
    (`exclude`: hotkeys excluded before round 2, which that re-submission leaves out)."""
    import dataclasses

    v, chain, cfg = fleet(tmp_path)
    v.run_round()
    chain.advance(DELTA)
    v.cfg = dataclasses.replace(v.cfg, exclude_hotkeys=frozenset(exclude))
    with monkeypatch.context() as m:
        m.setattr(payout, "find_clusters", overlapping)
        assert v.run_round()["weights"]["status"] == "fallback"
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    _chain_cli(monkeypatch, chain)
    return cfg.public_dir, ["recompute", "--public", str(cfg.public_dir), "--skip-signatures",
                            "--chain"]


def test_a_fallback_round_needs_a_cause_and_the_set_round_it_resubmits(
        tmp_path, monkeypatch, capsys):
    """I-1: a fallback re-submits a vector from validator state that is not logged, so its u16
    is not recomputed; the round itself must still show why it fell back (a reproduced error),
    or `fallback_cause` fails. M4: the search then goes on to an older `set` round with the
    same vector, whose u16 recompute does verify."""
    pub, base = _fallback_fleet(tmp_path, monkeypatch)
    with monkeypatch.context() as m:  # recompute reproduces round 2's failure
        m.setattr(payout, "find_clusters", overlapping_in(2))
        assert main(base) == EXIT_OK
    out = capsys.readouterr().out.rstrip().splitlines()
    assert out[0] == "on-chain row = round 2's submitted u16 (fallback)"
    assert "  ok   fallback_cause: mechanism_error: ValueError: overlapping clusters: ['copy']" \
        in out and out.count("MATCH") == 1
    then = out.index("on-chain row = round 1's submitted u16 (set)")
    assert out[then - 1].startswith("round 2 recomputes; its fallback vector is not")
    assert "  ok   u16: status set" in out[then:] and out[-1] == "MATCH"
    # The same row when recompute does not reproduce the logged failure: a mismatch.
    assert main(base) == 1
    assert capsys.readouterr().out.rstrip().endswith("MISMATCH")
    # A validator that logs a fallback without a cause (round 1 had none: it set weights).
    rewrite(pub, 1, lambda lg: lg["weights"].update(status="fallback"))
    rep = recompute_round(PublishedLogs(pub), 1, verify=verify)
    assert [c.name for c in rep.checks if c.ok is False] == ["fallback_cause"]


def test_a_fallback_vector_no_set_round_submitted_is_inconclusive(
        tmp_path, monkeypatch, capsys):
    """vlm-b is excluded before round 2, so its fallback re-submits round 1's vector without
    vlm-b's uid: no published `set` round has that vector, so the chain's row is never
    verified: exit 3, never 0, and no MATCH line."""
    _pub, base = _fallback_fleet(tmp_path, monkeypatch, exclude={"vlm-b"})
    with monkeypatch.context() as m:
        m.setattr(payout, "find_clusters", overlapping_in(2))
        assert main(base) == EXIT_INCONCLUSIVE
    out = capsys.readouterr().out.rstrip().splitlines()
    assert out[0] == "on-chain row = round 2's submitted u16 (fallback)" and "MATCH" not in out
    assert "on-chain row = round 1's submitted u16 (set)" not in out
    assert out[-1].startswith("INCONCLUSIVE: the on-chain row is round 2's fallback vector")


# -- Final review M1: --what-if has its own verdict -------------------------------------------


def test_what_if_prints_its_own_verdict_and_fails_on_the_logs_own_checks(tmp_path, capsys):
    pub = published(tmp_path)
    base = ["recompute", "--public", str(pub), "--skip-signatures", "--round", "3"]
    assert main([*base, "--what-if", "v1-syn"]) == 0
    out = capsys.readouterr().out.rstrip().splitlines()
    assert out[-1].startswith("WHAT-IF v1-syn") and "MATCH" not in out
    # A FAIL among the checks of the log itself (here a rescored response) is exit 1.
    rewrite(pub, 3, lambda lg: lg["miners"][0]["results"][0].update(score=0.123))
    assert main([*base, "--what-if", "v1-syn"]) == 1
    out = capsys.readouterr().out.rstrip().splitlines()
    assert "  FAIL rescore" in "\n".join(out) and out[-1].startswith("WHAT-IF v1-syn")
    assert "MISMATCH" not in out


def test_what_if_with_a_bare_chain_is_a_usage_error(tmp_path, monkeypatch, capsys):
    pub, chain = published_on(tmp_path)
    _chain_cli(monkeypatch, chain)
    base = ["recompute", "--public", str(pub), "--skip-signatures", "--chain"]
    assert main([*base, "--what-if", "v1-syn"]) == 2
    assert "--what-if with --chain needs --round" in capsys.readouterr().err
    assert main([*base, "--what-if", "v1-syn", "--round", "3"]) == 0


def test_a_what_if_whose_mechanism_fails_is_no_mismatch(tmp_path, monkeypatch):
    """The hypothetical's own failure is a note: the log's checks still decide the exit."""
    pub = published(tmp_path)
    monkeypatch.setattr(payout, "find_clusters", overlapping)
    rep = recompute_round(PublishedLogs(pub), 3, verify=verify, what_if="v4-syn-llr")
    assert rep.ok and rep.u16 is None
    assert any("the mechanism fails under v4-syn-llr" in ln for ln in rep.lines())
    assert rep.lines()[-1].startswith("WHAT-IF v4-syn-llr")


# -- Final review M5: the logged weights decision against the recomputed facts ----------------


def test_the_logged_weights_status_must_follow_from_the_recomputed_vector(tmp_path):
    pub = published(tmp_path)

    def failing(i, status, **w):
        rewrite(pub, i, lambda lg: lg["weights"].update(status=status, **w))
        rep = recompute_round(PublishedLogs(pub), i, verify=verify)
        return [c.name for c in rep.checks if c.ok is False], check_of(rep, "weights_status")

    pristine = recompute_round(PublishedLogs(pub), 3, verify=verify)
    assert check_of(pristine, "weights_status")[0] is True
    bad, (_, detail) = failing(3, "skip:below_min_allowed_weights")
    assert bad == ["weights_status"] and "min_allowed_weights 1" in detail
    bad, _ = failing(3, "skip:no_positive_skill", u16={})
    assert bad == ["u16", "weights_status"]
    bad, (_, detail) = failing(3, "skip:error", u16={})
    assert bad == ["weights_status"] and "nothing forced" in detail


def test_an_honest_below_min_skip_recomputes(tmp_path):
    import dataclasses

    v, chain, cfg = fleet(tmp_path)
    chain.hyper = dataclasses.replace(chain.hyper, min_allowed_weights=10)
    assert v.run_round()["weights"]["status"] == "skip:below_min_allowed_weights"
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    rep = recompute_round(PublishedLogs(cfg.public_dir), 1, verify=verify)
    assert rep.ok and check_of(rep, "weights_status")[0] is True
    rewrite(cfg.public_dir, 1, lambda lg: lg["weights"].update(status="set"))
    rep = recompute_round(PublishedLogs(cfg.public_dir), 1, verify=verify)
    assert [c.name for c in rep.checks if c.ok is False] == ["weights_status"]


def test_malformed_mechanism_inputs_are_input_errors(tmp_path, capsys):
    """I-1 (c): an error must not be manufactured from a logged input the validator never
    writes in that shape (`coldkey_exempt: 5` would be a reproducible TypeError inside the
    mechanism, hence a "caused" fallback)."""
    pub = published(tmp_path)
    rounds = pub / "rounds"
    pristine = {p: p.read_bytes() for p in (rounds / "round-000003.json.gz",
                                            rounds / "index.json")}

    def results(lg):
        return lg["miners"][0]["results"][0]

    cases = [
        ("coldkey_exempt", lambda lg: lg.update(coldkey_exempt=5)),
        ("coldkey_exempt", lambda lg: lg.update(coldkey_exempt=[5])),
        ("registered", lambda lg: lg.update(registered="vali")),
        ("exclude_hotkeys", lambda lg: lg.update(exclude_hotkeys=None)),
        ("window_rounds", lambda lg: lg.update(window_rounds=["1", 3])),
        ("validator", lambda lg: lg["validator"].update(uid="1")),
        ("hyper", lambda lg: lg["hyper"].update(max_weights_limit="65535")),
        ("docs", lambda lg: lg["docs"][0].update(stratum=["syn"])),
        ("query.timeout_s", lambda lg: lg["query"].update(timeout_s=-1)),
        ("query.timeout_s", lambda lg: lg["query"].update(timeout_s=0)),
        ("query.timeout_s", lambda lg: lg["query"].update(timeout_s="20")),
        ("miners", lambda lg: lg["miners"][0].update(axon=5)),
        ("miners", lambda lg: lg["miners"][0].update(coldkey=["ck"])),
        ("miners", lambda lg: lg["miners"][0].update(uid=70_000)),
        ("miners", lambda lg: lg["miners"].append(lg["miners"][0])),  # a hotkey twice
        ("miners", lambda lg: results(lg).update(body_b64="*" + results(lg)["body_b64"])),
    ]
    for name, edit in cases:
        for p, data in pristine.items():
            p.write_bytes(data)
        rewrite(pub, 3, edit)
        with pytest.raises(InputError, match=f"malformed log: {name}"):
            recompute_round(PublishedLogs(pub), 3, verify=verify)
    assert main(["recompute", "--public", str(pub), "--skip-signatures", "--round", "3"]) == 2
    assert "malformed log: miners" in capsys.readouterr().err


def test_window_rounds_must_not_omit_a_loadable_published_round(tmp_path):
    """I-2: a validator logging `window_rounds = [i]` would never link copies. A published round
    of the window that loads cleanly under the same anchor must be in it; one that does not
    load may be left out (D3)."""
    pub = published(tmp_path)

    def window(i):
        rep = recompute_round(PublishedLogs(pub), i, verify=verify)
        return next((c.ok, c.detail) for c in rep.checks if c.name == "window")

    assert window(3)[0] is True
    rewrite(pub, 3, lambda lg: lg.update(window_rounds=[2, 3]))
    ok, detail = window(3)
    assert ok is False and "omits published round(s) [1]" in detail
    rewrite(pub, 3, lambda lg: lg.update(window_rounds=[3]))
    ok, detail = window(3)
    assert ok is False and "[1, 2]" in detail
    # Round 1's published copy is unreadable: leaving it out is what the validator does too.
    rewrite(pub, 3, lambda lg: lg.update(window_rounds=[2, 3]))
    (pub / "rounds" / "round-000001.json.gz").write_bytes(b"not gzip")
    ok, detail = window(3)
    assert ok is True and "not loadable here: [1]" in detail


# -- Spec §7 step 1 against the chain (review T20 L152, T6 L67) ------------------------------


def test_a_self_consistent_forged_directory_fails_only_against_the_chain(tmp_path):
    """A directory published by another validator process (its own secret, committed on
    another chain) passes every self-consistency check. Only the chain checks catch it, and
    without a chain read they are skipped, never passed."""
    _real, chain = published_on(tmp_path / "real")
    logs = PublishedLogs(published(tmp_path / "forged"))
    alone = recompute_round(logs, 3, verify=verify)
    assert alone.ok and [c.name for c in alone.checks if c.ok is None] == [
        *CHAIN_CHECKS, "images", "completeness"]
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

    pulses = drand_pulses(chain, logs)

    def outcome(i, hotkey, commitment, holder):
        rep = recompute_round(logs, i, verify=verify,
                              onchain=OnChain(hotkey, commitment, holder, pulses))
        return {c.name: c.ok for c in rep.checks if c.name in CHAIN_CHECKS}

    # The drand pulse is the chain's whatever the commitment says: chain_drand ok throughout.
    ok = dict.fromkeys(CHAIN_CHECKS, True)
    assert outcome(3, "vali", latest, "vali") == ok
    # The read was for another hotkey: no commitment check is compared.
    assert outcome(3, "owner", latest, "vali") == {
        **dict.fromkeys(COMMITMENT_CHECKS), "chain_validator": False, "chain_drand": True}
    # The logged uid is held by another hotkey now.
    assert outcome(3, "vali", latest, "owner") == {**ok, "chain_validator": False}
    # No commitment at all.
    assert outcome(3, "vali", None, "vali") == {
        **ok, "chain_anchor": False, **dict.fromkeys(COMMITMENT_CHECKS[2:])}
    # The latest commitment is older than the round (round 2's commit, read for round 3).
    block, fields = chain.commits[-2]
    assert outcome(3, "vali", Commitment(block, tuple(fields)), "vali") == {
        **ok, "chain_round": False, "chain_log_hash": None}
    # Round 3 is the latest commitment, but it is not published: round 2 cannot be bound.
    del logs.index["3"]
    assert outcome(2, "vali", latest, "vali") == {**ok, "chain_log_hash": None}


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
    from ledgerline.validator import chain as chain_mod

    pub, chain = published_on(tmp_path)
    chain.close = lambda: None
    monkeypatch.setattr(chain_mod, "BittensorChain", lambda network, netuid, wallet: chain)
    monkeypatch.setenv("LEDGERLINE_NETUID", "697")  # no wallet: a read-only check (I3)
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


# -- Task 10 rulings: environment failures are exit 2, never a traceback -----------------------


def test_recompute_cli_verifier_unavailable_is_an_input_error(tmp_path, monkeypatch, capsys):
    """PF-7: a missing or changed SDK (D22) is no verdict: exit 2 naming the way out."""
    import ledgerline.recompute as rc
    from ledgerline.protocol.signing import VerifierUnavailable

    pub = published(tmp_path, n=1)

    def unavailable(*a, **k):
        raise VerifierUnavailable("bittensor sr25519 verifier unavailable: ImportError: x")

    monkeypatch.setattr(rc, "recompute_round", unavailable)
    assert main(["recompute", "--public", str(pub), "--skip-signatures"]) == 2
    err = capsys.readouterr().err
    assert "--skip-signatures" in err and "uv sync --extra chain" in err


def test_recompute_cli_chain_without_the_sdk_is_an_input_error(tmp_path, monkeypatch, capsys):
    from ledgerline.validator import chain as chain_mod

    pub = published(tmp_path, n=1)

    def no_sdk(*a, **k):
        raise ModuleNotFoundError("No module named 'bittensor'")

    monkeypatch.setattr(chain_mod, "BittensorChain", no_sdk)
    monkeypatch.setenv("LEDGERLINE_NETUID", "697")  # no wallet: a read-only check (I3)
    assert main(["recompute", "--public", str(pub), "--skip-signatures", "--chain"]) == 2
    err = capsys.readouterr().err
    assert "uv sync --extra chain" in err and "Traceback" not in err


# -- Plan 3: v4-syn-llr ----------------------------------------------------------------------


def test_v4_switch_keeps_the_clusters_and_recomputes(tmp_path):
    """v4 on the live fleet's shape: the same clusters as v3 (the honest vlm-b shares no rare
    mistake with vlm), the switch is logged, and every round recomputes."""
    pub = published(tmp_path, formula="v4-syn-llr")
    logs = PublishedLogs(pub)
    last = logs.get(3)
    assert logs.get(1)["formula_change"] == {"from": "v1-syn", "to": "v4-syn-llr"}
    assert last["mechanism"]["llr_tau"] == 6.907756
    assert last["clusters"]["clusters"] == [["copy", "perturb", "vlm"], ["vlm-b"]]
    assert {lk["kind"] for lk in last["clusters"]["links"]} == {"identity"}
    for i in (1, 2, 3):
        rep = recompute_round(logs, i, verify=verify)
        assert rep.ok, "\n".join(rep.lines())


# -- Final review I1: a silently dropped miner or result is a FAIL, not a MATCH --------------


def _drop(monkeypatch, *, doc=False, miner=False):
    """The reviewer's probe: the validator silently drops vlm-b's first document, or never
    queries (nor logs) the registered, non-excluded `perturb`."""
    real = Validator._query_and_judge

    def dropping(self, seed, docs, snap):
        out, ev = real(self, seed, docs, snap)
        if doc:
            out["vlm-b"], ev["vlm-b"] = out["vlm-b"][1:], ev["vlm-b"][1:]
        if miner:
            del out["perturb"], ev["perturb"]
        return out, ev

    monkeypatch.setattr(Validator, "_query_and_judge", dropping)


@pytest.mark.parametrize("what", ["doc", "miner", "both"])
def test_a_dropped_document_or_miner_fails_completeness(tmp_path, monkeypatch, what):
    _drop(monkeypatch, doc=what in ("doc", "both"), miner=what in ("miner", "both"))
    pub = published(tmp_path)
    monkeypatch.undo()
    rep = recompute_round(PublishedLogs(pub), 3, verify=verify)
    assert [c.name for c in rep.checks if c.ok is False] == ["completeness"]
    detail = next(c.detail for c in rep.checks if c.name == "completeness")
    if what != "miner":
        assert "vlm-b: missing" in detail
    if what != "doc":  # owner (uid 0) and perturb: only one of them can hold uid 0
        assert "['owner', 'perturb']" in detail
    assert rep.lines()[-1] == "MISMATCH"


def test_completeness_of_an_honest_round(tmp_path):
    """The fleet's owner holds uid 0 and is not the validator: the log does not record the
    uid of a hotkey that was not queried, so one such hotkey is a skip naming it, never ok."""
    pub = published(tmp_path)
    rep = recompute_round(PublishedLogs(pub), 3, verify=verify)
    ok, detail = next((c.ok, c.detail) for c in rep.checks if c.name == "completeness")
    assert rep.ok and ok is None and "owner" in detail and "uid" in detail
    assert "4 miners x 8 documents" in detail
    # Without that hotkey the queried set is fully determined by the logged inputs.
    rewrite(pub, 3, lambda lg: lg["registered"].remove("owner"))
    rep = recompute_round(PublishedLogs(pub), 3, verify=verify)
    assert rep.ok and next(c.ok for c in rep.checks if c.name == "completeness") is True


@pytest.mark.parametrize("key", ["registered", "window_rounds", "clusters", "payout",
                                 "mechanism", "mechanism_error", "coldkey_exempt",
                                 "formula_change"])
def test_an_ll_round_3_log_without_a_plan_3_input_is_an_input_error(tmp_path, key):
    """Final review I1: the ll-round/3 expectations are keyed on `version`, so a missing input
    is exit 2, never a check that silently vanishes (D13)."""
    pub = published(tmp_path)
    rewrite(pub, 3, lambda lg: lg.pop(key))
    with pytest.raises(InputError, match=f"ll-round/3 log without {key}"):
        recompute_round(PublishedLogs(pub), 3, verify=verify)


def test_an_ll_round_3_log_with_a_null_mechanism_for_a_clustered_formula(tmp_path):
    pub = published(tmp_path)
    rewrite(pub, 3, lambda lg: lg.update(mechanism=None))
    with pytest.raises(InputError, match="malformed log: mechanism"):
        recompute_round(PublishedLogs(pub), 3, verify=verify)
    rewrite(pub, 3, lambda lg: [m.pop("axon") for m in lg["miners"]])
    with pytest.raises(InputError, match="ll-round/3 log without miners' axon"):
        recompute_round(PublishedLogs(pub), 3, verify=verify)


# -- Final review I2: the logged drand pulse against the chain's ------------------------------


def drand_pulses(chain, logs):
    """What `recompute --chain` reads besides the commitment: each round's drand pulse."""
    return {logs.get(i)["drand_round"]: chain.drand_pulse(logs.get(i)["drand_round"])
            for i in logs.rounds()}


def check_of(rep, name):
    return next((c.ok, c.detail) for c in rep.checks if c.name == name)


def test_chain_drand_compares_the_logged_pulse_with_the_chains(tmp_path):
    pub, chain = published_on(tmp_path)
    logs = PublishedLogs(pub)
    latest = chain.commitment("vali")
    onchain = OnChain("vali", latest, "vali", drand_pulses(chain, logs))
    for i in (1, 2, 3):
        rep = recompute_round(logs, i, verify=verify, onchain=onchain)
        ok, detail = check_of(rep, "chain_drand")
        assert rep.ok and ok is True and "signature and randomness" in detail
    # No chain read, a pulse not read, a pulse the chain no longer holds: skipped, never ok.
    assert check_of(recompute_round(logs, 3, verify=verify), "chain_drand")[0] is None
    unread = OnChain("vali", latest, "vali")
    assert check_of(recompute_round(logs, 3, verify=verify, onchain=unread),
                    "chain_drand")[0] is None
    pruned = OnChain("vali", latest, "vali", dict.fromkeys(onchain.pulses))
    ok, detail = check_of(recompute_round(logs, 3, verify=verify, onchain=pruned), "chain_drand")
    assert ok is None and "pruned" in detail
    # The self-consistency check is labelled as such.
    assert "self-consistency" in check_of(recompute_round(logs, 3, verify=verify),
                                          "drand_randomness")[1]


def test_a_ground_drand_signature_fails_only_against_the_chain(tmp_path):
    """Final review I2: sha256(signature) = randomness holds for any signature a validator
    picks, so `drand_randomness` checks only self-consistency. A validator that grinds its
    pulse publishes a fully self-consistent log; only `chain_drand` (--chain) catches it."""
    v, chain, cfg = fleet(tmp_path)
    for i in (1, 2, 3):  # the validator reads these instead of the chain's pulses
        sig = hashlib.sha384(b"ground/" + bytes([i])).digest()
        chain.pulses[v.anchor.drand_round(i)] = Pulse(hashlib.sha256(sig).digest(), sig)
    for _ in range(3):
        v.run_round()
        chain.advance(DELTA)
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    chain.pulses.clear()  # what the chain really stores
    logs = PublishedLogs(cfg.public_dir)
    onchain = OnChain("vali", chain.commitment("vali"), "vali", drand_pulses(chain, logs))
    rep = recompute_round(logs, 3, verify=verify, onchain=onchain)
    assert [c.name for c in rep.checks if c.ok is False] == ["chain_drand"]
    assert check_of(rep, "drand_randomness")[0] is True
    assert recompute_round(logs, 3, verify=verify).ok  # without the chain: no verdict on it


# -- Final review I3: a read-only chain check needs no wallet ---------------------------------


def test_recompute_chain_runs_in_a_clean_environment(tmp_path, monkeypatch, capsys):
    """A judge has no wallet and no LEDGERLINE_* settings: --chain reads the network (default
    test) and the netuid (--netuid, else LEDGERLINE_NETUID) and nothing else."""
    import os

    from ledgerline.validator import chain as chain_mod

    pub, chain = published_on(tmp_path)
    chain.close = lambda: None
    for k in [k for k in os.environ if k.startswith("LEDGERLINE_")]:
        monkeypatch.delenv(k)
    opened = []

    def connect(network, netuid, wallet):
        opened.append((network, netuid, wallet))
        return chain

    monkeypatch.setattr(chain_mod, "BittensorChain", connect)
    base = ["recompute", "--public", str(pub), "--skip-signatures", "--chain"]
    assert main([*base, "--netuid", "697"]) == 0
    assert opened == [("test", 697, None)]
    out = capsys.readouterr().out
    assert "ok   chain_link" in out and "ok   chain_drand" in out
    monkeypatch.setenv("LEDGERLINE_NETUID", "698")
    monkeypatch.setenv("LEDGERLINE_NETWORK", "finney")
    assert main(base) == 0 and opened[-1] == ("finney", 698, None)
    assert main([*base, "--network", "test", "--netuid", "697"]) == 0
    assert opened[-1] == ("test", 697, None)
    capsys.readouterr()
    monkeypatch.delenv("LEDGERLINE_NETUID")
    assert main(base) == 2
    err = capsys.readouterr().err
    assert "--netuid" in err and "chain read failed" not in err
    monkeypatch.setenv("LEDGERLINE_NETUID", "x")
    assert main(base) == 2
    err = capsys.readouterr().err
    assert "LEDGERLINE_NETUID" in err and "chain read failed" not in err
    assert len(opened) == 3  # a config error never contacts the chain


# -- v5-hard-docs: v4's weight rule over rounds with a fourth, hard tier ----------------------


def test_v5_switch_sends_hard_documents_and_recomputes(tmp_path):
    """After the switch a round draws from four tiers, hard included; the weight rule is v4's;
    recompute plans every round from its logged formula, so each one still recomputes."""
    pub = published(tmp_path, formula="v5-hard-docs")
    logs = PublishedLogs(pub)
    assert logs.get(1)["formula_change"] == {"from": "v1-syn", "to": "v5-hard-docs"}
    v4 = mechanism("v4-syn-llr").to_dict()
    assert {**logs.get(3)["mechanism"], "formula": "v4-syn-llr"} == v4
    tiers = {d["tier"] for i in (1, 2, 3) for d in logs.get(i)["docs"]}
    assert "hard" in tiers and tiers <= {"clean", "scan", "camera", "hard"}
    for i in (1, 2, 3):
        rep = recompute_round(logs, i, verify=verify)
        assert rep.ok, "\n".join(rep.lines())


def test_v4_rounds_never_draw_hard_documents(tmp_path):
    logs = PublishedLogs(published(tmp_path, formula="v4-syn-llr"))
    assert all(d["tier"] != "hard" for i in (1, 2, 3) for d in logs.get(i)["docs"])


# -- v6-service-charge: v5's rule and tiers, with receipt.v2 in place of receipt.v1 ------------


def test_v6_switch_draws_receipt_v2_and_recomputes(tmp_path):
    logs = PublishedLogs(published(tmp_path, formula="v6-service-charge"))
    assert logs.get(1)["formula_change"] == {"from": "v1-syn", "to": "v6-service-charge"}
    v5 = mechanism("v5-hard-docs").to_dict()
    assert {**logs.get(3)["mechanism"], "formula": "v5-hard-docs"} == v5
    docs = [d for i in (1, 2, 3) for d in logs.get(i)["docs"]]
    assert {d["schema_id"] for d in docs} == {"commercial_invoice.v1", "receipt.v2",
                                              "vn_einvoice.v1"}
    assert "hard" in {d["tier"] for d in docs}
    for i in (1, 2, 3):
        rep = recompute_round(logs, i, verify=verify)
        assert rep.ok, "\n".join(rep.lines())


def test_v5_rounds_never_draw_receipt_v2(tmp_path):
    logs = PublishedLogs(published(tmp_path, formula="v5-hard-docs"))
    assert all(d["schema_id"] != "receipt.v2" for i in (1, 2, 3) for d in logs.get(i)["docs"])
