import asyncio
import json

import httpx
import pytest

from ledgerline.gateway import route
from ledgerline.gateway.route import NoAnswer, confidence_of, extract_trusted
from ledgerline.protocol.signing import SIG_HEADER, sign_response


def run(fleet, order, *, try_call=lambda first: "", timeout_s=10.0, schema_id="receipt.v1"):
    return asyncio.run(extract_trusted(order, schema_id, b"\x89PNG-test", "image/png",
                                       signer=fleet.signer, verify=fleet.verify,
                                       try_call=try_call, timeout_s=timeout_s,
                                       transport=fleet.router))


def test_the_first_usable_answer_is_served(fleet):
    backend = fleet.Fixed(fleet.truth)
    m = fleet.add("vlm", 9101, backend)
    s = run(fleet, [m])
    assert s.hotkey == "vlm" and s.result == fleet.truth and s.confidence == {}
    assert [a.outcome for a in s.attempts] == ["ok"] and len(s.request_id) == 32
    job = backend.jobs[0]
    assert (job.schema_id, job.image, job.mime) == ("receipt.v1", b"\x89PNG-test", "image/png")


def test_every_kind_of_failure_falls_back_to_the_next_trusted_miner(fleet):
    order = [
        fleet.add("down", 9101, fleet.Fails()),  # backend error: 500
        fleet.add("liar", 9102, fleet.Fixed(fleet.truth),
                  signer=fleet.KeyedSigner("someone-else")),  # signature by another key
        fleet.add("junk", 9103, fleet.Fixed({"total": "12"})),  # not schema-valid
        fleet.add("closed", 9104, fleet.Fixed(fleet.truth), allow=("vali",)),  # 403
        fleet.add("big", 9105, fleet.Fixed(fleet.big_body)),  # over the 256 KB response cap
        fleet.add("good", 9106, fleet.Fixed(fleet.truth)),
    ]
    s = run(fleet, order)
    assert s.hotkey == "good"
    assert [(a.hotkey, a.outcome) for a in s.attempts] == [
        ("down", "http_500"), ("liar", "bad_signature"), ("junk", "schema"),
        ("closed", "http_403"), ("big", "body_too_large"), ("good", "ok")]


def test_a_timeout_falls_back(fleet):
    order = [fleet.add("slow", 9101, fleet.Slow()), fleet.add("good", 9102,
                                                              fleet.Fixed(fleet.truth))]
    s = run(fleet, order, timeout_s=1.0)
    assert s.hotkey == "good" and s.attempts[0].outcome in ("http_504", "timeout")


def test_a_refused_call_sends_nothing(fleet):
    backend = fleet.Fixed(fleet.truth)
    m = fleet.add("vlm", 9101, backend)
    with pytest.raises(NoAnswer) as e:
        run(fleet, [m], try_call=lambda first: "daily_cap")
    assert e.value.reason == "daily_cap" and e.value.attempts == ()
    assert fleet.router.calls == [] and backend.jobs == []


def test_the_cap_is_asked_before_every_fallback(fleet):
    seen = []

    def try_call(first):
        seen.append(first)
        return "" if first else "daily_cap"

    order = [fleet.add("down", 9101, fleet.Fails()), fleet.add("good", 9102,
                                                               fleet.Fixed(fleet.truth))]
    with pytest.raises(NoAnswer) as e:
        run(fleet, order, try_call=try_call)
    assert seen == [True, False] and e.value.reason == "daily_cap"
    assert [a.hotkey for a in e.value.attempts] == ["down"] and fleet.router.calls == [9101]


def test_no_usable_answer_is_all_failed(fleet):
    with pytest.raises(NoAnswer) as e:
        run(fleet, [fleet.add("down", 9101, fleet.Fails())])
    assert e.value.reason == "all_failed" and e.value.attempts[0].outcome == "http_500"


def test_confidence_keeps_only_probabilities():
    assert confidence_of({"total": 0.9, "x": 1, "bad": 1.5, "neg": -0.1, "b": True,
                          "s": "0.5", "nan": float("nan")}) == {"total": 0.9, "x": 1.0}
    assert confidence_of(["total"]) == {} and confidence_of(None) == {}


def test_huge_integers_are_not_confidences():
    assert confidence_of({"a": 10**400, "b": -10**400, "ok": 0.5}) == {"ok": 0.5}


class Confident(httpx.AsyncBaseTransport):
    """A miner that signs its own envelope, so the test controls the `confidence` field."""

    def __init__(self, signer, result, confidence):
        self.signer, self.result, self.confidence = signer, result, confidence

    async def handle_async_request(self, request):
        rid = json.loads(request.content)["request_id"]
        body = json.dumps({"request_id": rid, "schema_id": "receipt.v1", "result": self.result,
                           "confidence": self.confidence}).encode()
        return httpx.Response(200, stream=httpx.ByteStream(body),
                              headers={SIG_HEADER: sign_response(self.signer, rid, body)})


def test_a_huge_integer_confidence_is_ignored_and_the_reply_is_served(fleet):
    first = fleet.add("conf", 9101, fleet.Fails())
    fleet.router.apps[9101] = Confident(fleet.KeyedSigner("conf"), fleet.truth,
                                        {"total": 10**400})
    s = run(fleet, [first, fleet.add("good", 9102, fleet.Fixed(fleet.truth))])
    assert s.hotkey == "conf" and s.confidence == {} and s.result == fleet.truth


def test_an_unexpected_confidence_failure_falls_back(fleet, monkeypatch):
    def boom(obj):
        raise OverflowError("surprise")

    monkeypatch.setattr(route, "confidence_of", boom)
    order = [fleet.add("odd", 9101, fleet.Fixed(fleet.truth)),
             fleet.add("good", 9102, fleet.Fixed(fleet.truth))]
    with pytest.raises(NoAnswer) as e:  # every miner hits the backstop here
        run(fleet, order)
    assert [(a.hotkey, a.outcome) for a in e.value.attempts] == [
        ("odd", "bad_confidence"), ("good", "bad_confidence")]
