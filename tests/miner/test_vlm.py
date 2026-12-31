# tests/miner/test_vlm.py
import asyncio
import base64
import json
import time

import httpx
import pytest

from ledgerline.gen.round import build_truth, families_for, plan_round
from ledgerline.miner.backends import Job
from ledgerline.miner.backends.vlm import (
    VlmBackend,
    VlmConfig,
    adds_up,
    build_messages,
    parse_json_object,
    repair,
)
from ledgerline.schemas import AMOUNT_RULE

CFG = VlmConfig(base_url="https://llm.test/v1", model="m", api_key="sk-secret")
JOB = Job("ab" * 16, "receipt.v1", b"\x89PNG", "image/png", 20.0)


def reply(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_messages_contain_schema_rules_and_image():
    m = build_messages("receipt.v1", b"\x89PNG", "image/png", "a")
    sys_txt = m[0]["content"]
    assert "minor units" in sys_txt and '"line_items"' in sys_txt and "YYYY-MM-DD" in sys_txt
    img = m[1]["content"][1]["image_url"]["url"]
    assert img.startswith("data:image/png;base64,")
    assert build_messages("receipt.v1", b"x", "image/png", "b")[0]["content"] != sys_txt


def test_prompt_states_the_scale_rule_and_keeps_the_service_charge_out_of_the_tax():
    for variant in ("a", "b"):
        txt = " ".join(build_messages("receipt.v2", b"x", "image/png", variant)[0]["content"].split())
        assert " ".join(AMOUNT_RULE.split()) in txt
        assert "subtotal + service_charge + tax_total = total" in txt
        assert "never part of tax_total" in txt
    v1 = build_messages("receipt.v1", b"x", "image/png", "a")[0]["content"]
    assert "service_charge" not in v1  # a key receipt.v1 rejects


@pytest.mark.parametrize("text,expected", [
    ('{"a":1}', {"a": 1}),
    ('```json\n{"a":1}\n```', {"a": 1}),
    ('Sure! {"a": {"b": 2}} hope this helps', {"a": {"b": 2}}),
    ("no json here", None),
    ("[1,2]", None),
])
def test_parse_json_object(text, expected):
    assert parse_json_object(text) == expected


def test_repair():
    r = repair("receipt.v1", {"total": 1250000.0, "tax_total": "125000", "bogus": 1,
                              "seller": {"name": "A", "zip": "x"},
                              "line_items": [{"amount": 5.0, "foo": 1}, "junk"]})
    assert r == {"total": 1250000, "tax_total": 125000, "seller": {"name": "A"},
                 "line_items": [{"amount": 5}]}
    assert repair("receipt.v1", {"line_items": "none"})["line_items"] is None
    assert repair("receipt.v1", {"total": 12.5})["total"] == 12.5  # not integral: left for the validator


GOOD = {"line_items": [{"amount": 300}, {"amount": 700}], "subtotal": 1000, "service_charge": 50,
        "tax_total": 105, "total": 1155}


@pytest.mark.parametrize("change, expected", [
    ({}, True),
    ({"total": 1156}, False),
    ({"line_items": [{"amount": 300}, {"amount": 701}]}, False),
    ({"service_charge": None, "total": 1105}, True),  # an amount that is not printed counts as 0
    ({"service_charge": None, "tax_total": None, "total": 1000}, True),
    ({"service_charge": None}, False),
    ({"tax_total": 1.5}, False),  # not a whole number: left for the validator
    ({"subtotal": None}, False),
    ({"total": None}, False),
    ({"total": "1155"}, False),
    ({"line_items": [{"amount": 300}, {"amount": None}]}, False),
    ({"line_items": [{"amount": 1000}, {"description": "no amount"}]}, False),
    ({"line_items": []}, False),
    ({"line_items": None}, False),
    ({"line_items": [], "subtotal": 0, "service_charge": 0, "tax_total": 0, "total": 0}, False),
    ({"line_items": [{"amount": True}], "subtotal": 1, "service_charge": 0, "tax_total": 0,
      "total": 1}, False)])
def test_adds_up_needs_every_amount_and_an_exact_sum(change, expected):
    assert adds_up({**GOOD, **change}) is expected


@pytest.mark.parametrize("formula", ["v5-hard-docs", "v6-service-charge"])
def test_adds_up_agrees_with_the_truth_of_generated_documents(formula):
    seen = set()
    for i in range(12):
        for plan in plan_round(bytes([i]) * 32, k=8, families=families_for(formula)):
            truth = build_truth(plan).truth
            assert adds_up(truth) is truth["arithmetic_consistent"]
            seen.add(truth["arithmetic_consistent"])
    assert seen == {True, False}


@pytest.mark.parametrize("said, total, expected", [
    (False, 1155, True),  # the model read every amount right and misjudged the sum
    (None, 1155, True),
    (True, 1155, True),
    (True, 1156, True),  # one amount may be misread, so the model's word stands
    (False, 1156, False),
    (None, 1156, None)])
def test_a_sum_that_adds_up_corrects_the_model_and_one_that_does_not_is_left(said, total, expected):
    async def handler(req):
        return reply(json.dumps({**GOOD, "total": total, "arithmetic_consistent": said}))

    job = Job("ab" * 16, "receipt.v2", b"\x89PNG", "image/png", 20.0)
    out = asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(job))
    assert out == {**GOOD, "total": total, "arithmetic_consistent": expected}


def test_success_first_try_and_request_shape():
    seen = []

    async def handler(req):
        seen.append(req)
        return reply('{"total": 5, "currency": "VND"}')

    out = asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(JOB))
    assert out == {"total": 5, "currency": "VND"}
    body = json.loads(seen[0].content)
    assert seen[0].url == "https://llm.test/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer sk-secret"
    assert body["model"] == "m" and body["temperature"] == 0
    assert body["response_format"] == {"type": "json_object"}


def test_retry_with_validation_feedback():
    calls = []

    async def handler(req):
        calls.append(json.loads(req.content))
        if len(calls) == 1:
            return reply('{"total": 12.5}')
        return reply('{"total": 1250}')

    out = asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(JOB))
    assert out == {"total": 1250} and len(calls) == 2
    assert "failed validation" in calls[1]["messages"][-1]["content"]


def test_api_error_does_not_leak_key():
    async def handler(req):
        return httpx.Response(401, json={"error": "bad key"})

    with pytest.raises(Exception) as ei:
        asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(JOB))
    assert "sk-secret" not in str(ei.value) and "sk-secret" not in repr(ei.value)


def test_repr_and_transport_error_do_not_leak_key():
    assert "sk-secret" not in repr(CFG) and "sk-secret" not in str(CFG)

    async def boom(req):
        raise httpx.ConnectError("connect failed", request=req)

    with pytest.raises(Exception) as ei:
        asyncio.run(VlmBackend(CFG, httpx.MockTransport(boom)).extract(JOB))
    assert "sk-secret" not in str(ei.value) and "sk-secret" not in repr(ei.value)
    assert ei.value.__cause__ is None and "ConnectError" in str(ei.value)


def test_deadline_bounds_retries():
    calls = []

    async def handler(req):
        calls.append(1)
        return reply("not json")

    job = Job("ab" * 16, "receipt.v1", b"x", "image/png", 1.5)  # no budget left after margin
    out = asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(job))
    assert out == {} and not calls


def test_oversized_content_not_parsed():
    assert parse_json_object('{"a": "' + "x" * 300_000 + '"}') is None


def test_parse_whitespace_redos_fast():
    t0 = time.monotonic()
    assert parse_json_object('{"a":"x' + " " * 200_000) is None
    assert parse_json_object('{"a":"x' + " " * 60_000) is None
    assert time.monotonic() - t0 < 1.0


def test_parse_deep_nesting_rejected():
    assert parse_json_object('{"a":' * 30_000) is None
    assert parse_json_object('{"a":' * 30_000 + "1" + "}" * 30_000) is None


def test_deep_nesting_in_api_body_is_vlm_error():
    async def handler(req):
        return httpx.Response(200, content=b'{"choices":' * 30_000)

    with pytest.raises(Exception) as ei:
        asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(JOB))
    assert type(ei.value).__name__ == "VlmError"


def _assert_clean(err):
    s = str(err) + repr(err)
    assert "sk-secret" not in s
    assert err.__cause__ is None and err.__context__ is None


def test_transport_error_chain_clean():
    async def boom(req):
        raise httpx.ConnectError("connect failed", request=req)

    with pytest.raises(Exception) as ei:
        asyncio.run(VlmBackend(CFG, httpx.MockTransport(boom)).extract(JOB))
    _assert_clean(ei.value)


def test_timeout_path_clean():
    async def slow(req):
        await asyncio.sleep(5)
        return reply("{}")

    cfg = VlmConfig(base_url="https://llm.test/v1", model="m", api_key="sk-secret",
                    timeout_s=0.05, max_attempts=1)
    with pytest.raises(Exception) as ei:
        asyncio.run(VlmBackend(cfg, httpx.MockTransport(slow)).extract(JOB))
    assert type(ei.value).__name__ == "VlmError"
    _assert_clean(ei.value)


def test_stream_cap_fires():
    async def gen():
        for _ in range(3):
            yield b"x" * (1 << 19)

    async def handler(req):
        return httpx.Response(200, content=gen())

    cfg = VlmConfig(base_url="https://llm.test/v1", model="m", api_key="sk-secret",
                    max_attempts=1)
    with pytest.raises(Exception) as ei:
        asyncio.run(VlmBackend(cfg, httpx.MockTransport(handler)).extract(JOB))
    assert "too large" in str(ei.value)
    _assert_clean(ei.value)


def test_retry_after_500_succeeds():
    calls = []

    async def handler(req):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(500)
        return reply('{"total": 7}')

    out = asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(JOB))
    assert out == {"total": 7} and len(calls) == 2


def test_second_attempt_blocked_by_deadline():
    calls = []

    async def handler(req):
        calls.append(1)
        await asyncio.sleep(1.2)
        return reply('{"total": 12.5}')  # invalid -> would retry

    job = Job("ab" * 16, "receipt.v1", b"x", "image/png", 3.0)  # budget ~2s; 1.2s used -> <1s left
    out = asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(job))
    assert len(calls) == 1 and out == {"total": 12.5}


def test_last_failure_vlm_error_raises_not_empty():
    async def handler(req):
        return httpx.Response(503)

    with pytest.raises(Exception) as ei:
        asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(JOB))
    assert "503" in str(ei.value)


def test_unparseable_answer_returns_empty():
    async def handler(req):
        return reply("sorry, cannot")

    assert asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(JOB)) == {}


def test_to_int_magnitude_guard():
    big = 10**19
    assert repair("receipt.v1", {"total": float(big)})["total"] == float(big)
    assert repair("receipt.v1", {"total": str(big)})["total"] == str(big)
    assert repair("receipt.v1", {"total": "1000000000000000000"})["total"] == 10**18


def test_reasoning_effort_sent_only_when_set():
    bodies = []

    async def handler(req):
        bodies.append(json.loads(req.content))
        return reply('{"total": 5}')

    asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(JOB))
    assert set(bodies[0]) == {"model", "messages", "temperature", "max_tokens",
                              "response_format"}
    cfg = VlmConfig(base_url="https://api.deepseek.test", model="deepseek-flash",
                    api_key="sk-secret", reasoning_effort="low")
    asyncio.run(VlmBackend(cfg, httpx.MockTransport(handler)).extract(JOB))
    assert bodies[1]["reasoning_effort"] == "low"
    assert set(bodies[1]) - set(bodies[0]) == {"reasoning_effort"}


@pytest.mark.parametrize("blank", ["", "   ", "\n\t \n"])
def test_whitespace_content_triggers_repair_turn(blank):
    calls = []

    async def handler(req):
        calls.append(json.loads(req.content))
        return reply(blank) if len(calls) == 1 else reply('{"total": 3}')

    out = asyncio.run(VlmBackend(CFG, httpx.MockTransport(handler)).extract(JOB))
    assert out == {"total": 3} and len(calls) == 2
    assert "not a JSON object" in calls[1]["messages"][-1]["content"]


@pytest.mark.parametrize("on", [True, False])
def test_the_page_is_turned_upright_only_when_asked(monkeypatch, on):
    from ledgerline.miner import upright

    monkeypatch.setattr(upright, "upright", lambda image, mime: b"TURNED")
    sent = []

    def handler(req):
        sent.append(json.loads(req.content)["messages"][1]["content"][1]["image_url"]["url"])
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    b = VlmBackend(VlmConfig("https://x.test", "m", "k", upright=on), httpx.MockTransport(handler))
    asyncio.run(b.extract(Job("r", "receipt.v1", b"RAW", "image/png", 20.0)))
    assert sent == ["data:image/png;base64," + base64.b64encode(b"TURNED" if on else b"RAW").decode()]
