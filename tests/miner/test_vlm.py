# tests/miner/test_vlm.py
import asyncio
import json

import httpx
import pytest

from ledgerline.miner.backends import Job
from ledgerline.miner.backends.vlm import (
    VlmBackend,
    VlmConfig,
    build_messages,
    parse_json_object,
    repair,
)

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
