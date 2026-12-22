"""`ledgerline miner-check`: a real miner app over ASGI, judged as the validator judges it."""

import copy

import httpx
import pytest

from ledgerline.cli import build_parser
from ledgerline.config import ConfigError
from ledgerline.miner.auth import Authorizer
from ledgerline.miner.server import create_app
from ledgerline.minercheck import check_miner, mean_score, parse_seed, report
from tests.fakes import TRUTH, HeaderVerifier, KeyedSigner, Router, make_docs, verify

SEED = bytes(range(32))
URL = "http://127.0.0.1:9002"


class Oracle:
    name = "oracle"

    async def extract(self, job):
        return TRUTH[job.image]


class Sloppy:
    """Right layout, every total off by one minor unit."""

    name = "sloppy"

    async def extract(self, job):
        t = copy.deepcopy(TRUTH[job.image])
        t["total"] += 1
        return t


def miner(backend, allow=("tester",), hk="m1"):
    router = Router()
    app = create_app(backend=backend, verifier=HeaderVerifier(hk), authorizer=Authorizer(allow),
                     signer=KeyedSigner(hk))
    router.apps[9002] = httpx.ASGITransport(app=app)
    return router


def run(backend, *, allow=("tester",), miner_hk="m1", asked_hk="m1", n=4):
    docs = make_docs(SEED, n=n)
    js = check_miner(URL, asked_hk, docs, SEED, KeyedSigner("tester"), verify=verify,
                     transport=miner(backend, allow, miner_hk))
    return docs, js


def test_perfect_miner_scores_one_on_every_document():
    docs, js = run(Oracle())
    assert [j.score for j in js] == [pytest.approx(1.0)] * len(docs)
    assert all(j.valid and j.reason == "" for j in js)
    out = report(docs, js, SEED)
    assert f"seed {SEED.hex()}" in out and "mean doc_acc 1.000 over 4 documents (4 valid" in out
    assert "what the failures usually mean" not in out


def test_partly_wrong_miner_scores_between_zero_and_one():
    _, js = run(Sloppy())
    assert 0.0 < mean_score(js) < 1.0 and all(j.valid for j in js)


def test_sender_not_allowlisted_is_reported_with_a_hint():
    docs, js = run(Oracle(), allow=("someone-else",))
    assert {j.reason for j in js} == {"http_403"} and mean_score(js) == 0.0
    assert "LEDGERLINE_ALLOWLIST" in report(docs, js, SEED)


def test_wrong_miner_hotkey_never_scores():
    _, js = run(Oracle(), asked_hk="not-the-miner")
    assert mean_score(js) == 0.0 and all(j.reason.startswith("http_4") for j in js)


def test_nothing_listening_is_a_connect_failure():
    docs = make_docs(SEED, n=2)
    js = check_miner("http://127.0.0.1:9", "m1", docs, SEED, KeyedSigner("tester"),
                     verify=verify, timeout_s=5.0)
    assert {j.reason for j in js} == {"connect"}
    assert "is the miner running" in report(docs, js, SEED)


def test_url_must_be_http():
    with pytest.raises(ValueError):
        check_miner("127.0.0.1:8091", "m1", make_docs(SEED, n=1), SEED, KeyedSigner("tester"))


def test_seed_parsing():
    assert parse_seed(SEED.hex().upper()) == SEED
    for bad in ("", "00" * 31, "zz" * 32):
        with pytest.raises(ValueError):
            parse_seed(bad)


def test_cli_arguments():
    a = build_parser().parse_args(["miner-check", "--url", URL, "--miner-hotkey", "5" + "a" * 47])
    assert (a.docs, a.seed, a.url) == (8, None, URL)


def test_the_check_can_send_the_documents_of_the_live_formula():
    from ledgerline.cli import check_draw
    from ledgerline.gen.augment import ALL_TIERS, TIERS
    from ledgerline.gen.round import FAMILIES, FAMILIES_V2

    base = ["miner-check", "--url", URL, "--miner-hotkey", "5" + "a" * 47]
    draw = lambda *more: check_draw(build_parser().parse_args(base + list(more)))
    assert draw() == (ALL_TIERS, FAMILIES_V2)
    assert draw("--formula", "v5-hard-docs") == (ALL_TIERS, FAMILIES)
    assert draw("--formula", "v4-syn-llr") == (TIERS, FAMILIES)
    assert draw("--formula", "v5-hard-docs", "--tier", "hard") == (("hard",), FAMILIES)
    with pytest.raises(ConfigError):
        draw("--formula", "v9-nope")


def test_a_miner_that_does_not_know_the_schema_gets_a_hint():
    docs = make_docs(SEED, n=2)

    def old_miner(request):
        return httpx.Response(422, json={"error": "bad_request"})

    js = check_miner(URL, "m1", docs, SEED, KeyedSigner("tester"), verify=verify,
                     transport=httpx.MockTransport(old_miner))
    assert {j.reason for j in js} == {"http_422"}
    assert "schema" in report(docs, js, SEED).split("usually mean:")[1]
