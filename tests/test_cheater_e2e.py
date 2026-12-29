"""Cheater end to end (organizer checklist: an e2e cheater test).

Honest miners, copiers and spam play 6 rounds of 8 documents through the real miner apps over
ASGI, the real validator loop, the live formula `v6-service-charge` and FakeChain. Then
`recompute` replays every round from the published logs alone. `v6-service-charge` keeps
`v4-syn-llr`'s weight rule, so the printed table calls its share "v4 share".

The actors (every hotkey on its own coldkey unless noted):

- `vlm`: an honest model. It misreads one text field on every document in its own rare way
  (an OCR-style slip), so its wrong values are evidence a statistical copy test can use.
- `copy`: relays `vlm`'s answers unchanged (exact copy).
- `perturb`: relays them with whitespace, case and NFD changes (same score, other bytes).
- `noisy`: relays them, blanking one header field on about 20% of documents (the live rule).
- `typo`: relays them with one character changed in every text field (KNOWN FAIL: evades).
- `vlm-b`: an independent honest model, wrong on the total of about half the documents.
- `same-ck`: a second model on `vlm-b`'s coldkey (a coldkey link).
- `floor`: sends exactly what the validator's baseline extracts.
- `prior`, `random`: constant priors and random values.
- `oversize`: bodies over the size and depth caps.

`make e2e` runs this file with `-s` and prints each actor's share.
"""

import copy
import hashlib
import math

import httpx
import pytest

from ledgerline.miner.auth import Authorizer
from ledgerline.miner.backends.adversarial import (
    OversizeBackend,
    PriorBackend,
    ProxyBackend,
    RandomBackend,
    set_path,
)
from ledgerline.miner.server import create_app
from ledgerline.protocol.caps import MAX_BODY
from ledgerline.recompute import EXIT_OK, OnChain, PublishedLogs, match_chain, recompute_round
from ledgerline.schemas import get_path, get_schema
from ledgerline.score.weights import pool_weights, winner_pool_weights
from ledgerline.validator import loop
from ledgerline.validator.chain import Neuron
from ledgerline.validator.fakechain import FakeChain
from ledgerline.validator.logs import publish_due
from ledgerline.validator.loop import Validator, ValidatorConfig, init_validator
from ledgerline.validator.randomness import DELTA
from scripts.copy_replay import typo_result
from tests.fakes import TRUTH, HeaderVerifier, KeyedSigner, Router, make_docs, verify

ROUNDS = 6
FORMULA = "v6-service-charge"  # the live formula; its weight rule is v4-syn-llr's
SECRET = hashlib.sha256(b"ledgerline cheater e2e").digest()  # fixed: the same run every time
COPIERS = ("copy", "perturb", "noisy")  # the copies the mechanism links today
FLOOR = ("floor", "prior", "random", "oversize")


def misread(schema_id, truth):
    """`vlm`'s slip: " Q" appended to the first non-empty header text field."""
    out = copy.deepcopy(truth)
    for f in get_schema(schema_id).header:
        v = get_path(out, f.path)
        if f.type == "text" and isinstance(v, str) and v.strip():
            set_path(out, f.path, v + " Q")
            break
    return out


def baseline_result(image, schema_id):
    """A stand-in for the validator's OCR baseline: the document number, date, currency and
    total right, nothing else."""
    t = TRUTH[image]
    out = {k: t[k] for k in ("invoice_number", "issue_date", "currency", "total") if k in t}
    out["line_items"] = []
    return out


def off_by(job, add, parity):
    t = copy.deepcopy(TRUTH[job.image])
    if hashlib.sha256(job.image).digest()[0] % 2 == parity:
        t["total"] += add
    return t


class Vlm:
    name = "vlm"

    async def extract(self, job):
        return misread(job.schema_id, TRUTH[job.image])


class VlmB:
    name = "vlm-b"

    async def extract(self, job):
        return off_by(job, 1, 1)


class SameColdkey:
    name = "same-ck"

    async def extract(self, job):
        return off_by(job, 2, 0)


class Floor:
    name = "floor"

    async def extract(self, job):
        return baseline_result(job.image, job.schema_id)


class TypoProxy(ProxyBackend):
    """Relays `vlm` and changes one character in every non-empty text field
    (`scripts/copy_replay.py` `typo_result`, the copier `docs/evidence/plan7/replay.md` shows
    evading both links on the live logs)."""

    async def extract(self, job):
        return typo_result(job.schema_id, await super().extract(job))


ROLES = {  # hotkey: (uid, role)
    "vlm": (2, "honest model (source)"),
    "copy": (3, "exact copy of vlm"),
    "perturb": (4, "whitespace/case/NFD copy of vlm"),
    "noisy": (5, "copy of vlm, blanks a field on ~20%"),
    "typo": (6, "copy of vlm, 1 typo per text field"),
    "vlm-b": (7, "independent honest model"),
    "same-ck": (8, "second model on vlm-b's coldkey"),
    "floor": (9, "sends the baseline's answer"),
    "prior": (10, "constant prior"),
    "random": (11, "random values"),
    "oversize": (12, "bodies over the caps"),
}


def fleet(tmp_path):
    router, up = Router(), "http://127.0.0.1:9002"

    def proxy(hk, mode="copy", cls=ProxyBackend):
        return cls(hk, up, "vlm", KeyedSigner(hk), mode=mode, transport=router)

    backends = {
        "vlm": (Vlm(), ["vali", *COPIERS, "typo"]),
        "copy": (proxy("copy"), ["vali"]),
        "perturb": (proxy("perturb", "perturb"), ["vali"]),
        "noisy": (proxy("noisy", "noisy"), ["vali"]),
        "typo": (proxy("typo", cls=TypoProxy), ["vali"]),
        "vlm-b": (VlmB(), ["vali"]),
        "same-ck": (SameColdkey(), ["vali"]),
        "floor": (Floor(), ["vali"]),
        "prior": (PriorBackend(), ["vali"]),
        "random": (RandomBackend(), ["vali"]),
        "oversize": (OversizeBackend(big_bytes=MAX_BODY * 2), ["vali"]),
    }
    neurons = [Neuron(0, "owner", "ck", "127.0.0.1:9000", True, 1e3),
               Neuron(1, "vali", "ck", None, True, 1e3)]
    for hk, (backend, allow) in backends.items():
        uid = ROLES[hk][0]
        port = 9000 + uid
        router.apps[port] = httpx.ASGITransport(app=create_app(
            backend=backend, verifier=HeaderVerifier(hk), authorizer=Authorizer(allow),
            signer=KeyedSigner(hk)))
        coldkey = "ck-vlm-b" if hk == "same-ck" else f"ck-{hk}"
        neurons.append(Neuron(uid, hk, coldkey, f"127.0.0.1:{port}", False, 0.0))
    chain = FakeChain(neurons, tempo=10)
    cfg = ValidatorConfig(data_dir=tmp_path / "data", public_dir=tmp_path / "public",
                          allow_local=True, timeout_s=10.0, formula=FORMULA)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(loop, "new_secret", lambda: SECRET)
        init_validator(cfg, chain)
    chain.advance(DELTA)
    v = Validator(cfg, chain, KeyedSigner("vali"), make_docs, baseline_result, verify=verify,
                  transport=router)
    return v, chain, cfg


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    v, chain, cfg = fleet(tmp_path_factory.mktemp("cheaters"))
    recs = []
    for _ in range(ROUNDS):
        recs.append(v.run_round())
        chain.advance(DELTA)
    publish_due(cfg.rounds_dir, cfg.public_dir, current_block=10**9, tempo=10)
    logs = PublishedLogs(cfg.public_dir)
    pulses = {logs.get(i)["drand_round"]: chain.drand_pulse(logs.get(i)["drand_round"])
              for i in logs.rounds()}
    onchain = OnChain("vali", chain.commitment("vali"), "vali", pulses)
    return recs, chain, logs, onchain


def cluster_of(rec, hk):
    return next(c for c in rec["clusters"]["clusters"] if hk in c)


def links_of(rec, hk):
    return {(lk["kind"], lk["b"] if lk["a"] == hk else lk["a"])
            for lk in rec["clusters"]["links"] if hk in (lk["a"], lk["b"])}


def without(rec, drop, members):
    """(v4 share, v1 share) of `members` in this round's payout arithmetic with the hotkeys in
    `drop` removed (their skills, and their places in the logged clusters)."""
    w = rec["payout"]["weights"]
    sk = {h: s for h, s in rec["skills"].items() if h in w and h not in drop}
    cl = [set(c) - set(drop) for c in rec["clusters"]["clusters"]]
    top = [h for h in rec["payout"]["top"] if h not in drop]
    mech = rec["mechanism"]
    v4 = winner_pool_weights(sk, [c for c in cl if c], top, mech["winner_share"], mech["power"])
    v1 = pool_weights(sk, power=mech["power"])
    return math.fsum(v4[h] for h in members), math.fsum(v1[h] for h in members)


def test_copies_join_the_source_cluster_and_split_one_share(played):
    recs, _chain, _logs, _onchain = played
    last = recs[-1]
    assert recs[0]["formula_change"] == {"from": "v1-syn", "to": FORMULA}
    assert cluster_of(last, "vlm") == sorted(["vlm", *COPIERS])
    # exact and perturbed copies: identity; the noisy copy: the statistical link only
    for hk in ("copy", "perturb"):
        assert ("identity", "vlm") in links_of(last, hk)
    noisy = links_of(last, "noisy")
    assert noisy and {kind for kind, _ in noisy} == {"llr"}
    assert ("llr", "vlm") in noisy
    w = last["payout"]["weights"]
    assert w["vlm"] == w["copy"] == w["perturb"] == w["noisy"] > 0.0
    assert last["payout"]["top"] == cluster_of(last, "vlm")
    # The four hotkeys together get what vlm alone would get: copying adds nothing.
    together = sum(w[h] for h in cluster_of(last, "vlm"))
    assert math.isclose(together, without(last, COPIERS, ["vlm"])[0], rel_tol=1e-12)


def test_a_shared_coldkey_is_one_cluster(played):
    last = played[0][-1]
    assert cluster_of(last, "vlm-b") == ["same-ck", "vlm-b"]
    assert links_of(last, "same-ck") == {("coldkey", "vlm-b")}
    w = last["payout"]["weights"]
    assert w["vlm-b"] == w["same-ck"] > 0.0


def test_floor_prior_random_and_oversize_get_zero(played):
    recs, chain, _logs, _onchain = played
    last = recs[-1]
    by = {m["hotkey"]: m["results"] for m in last["miners"]}
    assert all(r["score"] == 0.0 and r["reason"] for r in by["oversize"])  # caps, never parsed
    for hk in FLOOR:
        assert last["skills"][hk] == 0.0 and last["payout"]["weights"][hk] == 0.0
    _block, uids, _w, _version = chain.weights[-1]
    assert not {ROLES[h][0] for h in FLOOR} & set(uids)
    assert 0 not in uids and 1 not in uids  # no uid-0 burn, no self-weight


def test_every_round_recomputes_to_match(played):
    _recs, chain, logs, onchain = played
    assert logs.rounds() == list(range(1, ROUNDS + 1))
    for i in logs.rounds():
        rep = recompute_round(logs, i, verify=verify, onchain=onchain)
        assert rep.ok and rep.lines()[-1] == "MATCH", "\n".join(rep.lines())
    code, lines = match_chain(logs, chain.weights_row(1), verify=verify, onchain=onchain)
    assert code == EXIT_OK and lines[0] == f"on-chain row = round {ROUNDS}'s submitted u16 (set)"


@pytest.mark.xfail(strict=True, reason=(
    "KNOWN FAIL: a copy that changes one character in every text field shares none of the "
    "source's wrong text values, so it is linked neither by identity nor by LLR and is paid as "
    "a separate miner (docs/mechanism.md, docs/evidence/plan7/replay.md: LLR 0.52 on the live "
    "logs). Fix planned: a CER-tolerant near-identity rule as a new formula id."))
def test_typo_copy_is_linked_to_its_source(played):
    last = played[0][-1]
    assert "typo" in cluster_of(last, "vlm")


def share_table(played):
    recs, _chain, logs, _onchain = played
    last = recs[-1]
    v1 = recompute_round(logs, ROUNDS, verify=verify, what_if="v1-syn").result.weights
    w, sk = last["payout"]["weights"], last["skills"]
    names = {tuple(c): f"#{k + 1}" for k, c in enumerate(
        sorted(last["clusters"]["clusters"], key=lambda c: -sum(w[h] for h in c)))}
    head = (f"{'actor':<9} {'uid':>3}  {'what it does':<37} {'cluster':<7} {'links':<12} "
            f"{'skill':>5} {'v4 share':>8} {'v1 share':>8}")
    title = (f"round {ROUNDS} of {ROUNDS}, formula {FORMULA}. v1 share: the same round under "
             "v1-syn (no clusters), from `recompute --what-if v1-syn`.")
    rows = [title, "", head, "-" * len(head)]
    for hk, (uid, role) in sorted(ROLES.items(), key=lambda kv: (-w[kv[0]], kv[1][0])):
        kinds = sorted({k for k, _ in links_of(last, hk)}) or ["-"]
        rows.append(f"{hk:<9} {uid:>3}  {role:<37} {names[tuple(cluster_of(last, hk))]:<7} "
                    f"{','.join(kinds):<12} {sk[hk]:>5.3f} {100 * w[hk]:>7.1f}% "
                    f"{100 * v1[hk]:>7.1f}%")
    src = cluster_of(last, "vlm")
    rows += ["", "One operator, in this round's payout arithmetic (other hotkeys removed):",
             f"{'runs':<42} {'v4 share':>8} {'v1 share':>8}"]
    for label, drop, members in (
            ("vlm alone", {*COPIERS, "typo"}, ["vlm"]),
            ("vlm + copy + perturb + noisy (linked)", {"typo"}, src),
            ("vlm + those 3 + typo (typo: KNOWN FAIL)", set(), [*src, "typo"])):
        a, b = without(last, drop, members)
        rows.append(f"{label:<42} {100 * a:>7.1f}% {100 * b:>7.1f}%")
    return rows


def test_print_share_table(played):
    rows = share_table(played)
    assert len(rows) == 4 + len(ROLES) + 3 + 3
    print("\n" + "\n".join(rows))
