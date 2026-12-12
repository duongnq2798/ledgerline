import json
import time

import pytest

from ledgerline.protocol.caps import MAX_BODY, check_response, max_rows


def env(result, **extra):
    return json.dumps({"request_id": "ab" * 16, "schema_id": "receipt.v1", "result": result,
                       **extra}).encode()


def test_ok():
    r = check_response(env({"total": 5, "line_items": [{"amount": 5}]}), 1)
    assert r.ok and r.obj["result"]["total"] == 5


def test_max_rows():
    assert max_rows(0) == 10 and max_rows(5) == 20 and max_rows(150) == 200


def test_body_too_large():
    r = check_response(b" " * (MAX_BODY + 1), 1)
    assert not r.ok and r.reason == "body_too_large"


@pytest.mark.parametrize("body", [b"[" * 100_000, b'{"a":' * 50_000, b"[" * 9 + b"]" * 9])
def test_too_deep(body):
    r = check_response(body, 1)
    assert not r.ok and r.reason == "too_deep"


def test_brackets_inside_strings_do_not_count():
    assert check_response(env({"seller": {"name": "[[[[[[[[[[[[[[[[{{{{{{{{"}}), 1).ok


@pytest.mark.parametrize("token", [b"NaN", b"Infinity", b"-Infinity", b"1e999"])
def test_non_finite_rejected(token):
    r = check_response(b'{"result": {"total": ' + token + b"}}", 1)
    assert not r.ok and r.reason.startswith("bad_json")


def test_huge_integer_rejected():
    r = check_response(b'{"result": {"total": ' + b"9" * 5000 + b"}}", 1)
    assert not r.ok and r.reason.startswith("bad_json")


def test_invalid_utf8_rejected():
    assert check_response(b'{"result": "\xff\xfe"}', 1).reason == "bad_utf8"


def test_not_an_object():
    assert check_response(b"[1, 2, 3]", 1).reason == "not_object"


def test_long_string_and_long_key():
    assert check_response(env({"seller": {"name": "x" * 1025}}), 1).reason == "string_too_long"
    assert check_response(env({"k" * 1025: 1}), 1).reason == "string_too_long"


def test_too_many_rows():
    rows = [{"amount": 1}] * 21
    assert check_response(env({"line_items": rows}), 5).reason == "too_many_rows"
    assert check_response(env({"line_items": rows[:20]}), 5).ok


def test_worst_case_is_fast():
    body = b'{"a":"' + b"[" * (MAX_BODY - 16) + b'"}'
    t0 = time.perf_counter()
    check_response(body, 1)
    assert time.perf_counter() - t0 < 1.0


@pytest.mark.parametrize("body", [
    b'"' + b"\\\"" * ((MAX_BODY - 1) // 2),
    b'"' * MAX_BODY,
    b'"\\' * (MAX_BODY // 2),
])
def test_hostile_unterminated_strings_are_fast(body):
    assert len(body) <= MAX_BODY
    t0 = time.perf_counter()
    r = check_response(body, 0)
    assert time.perf_counter() - t0 < 1.0
    assert not r.ok


@pytest.mark.parametrize("body", [
    b'{"result":{"seller":{"name":"\\ud800abc"}}}',
    b'{"result":{"seller":{"\\udfff":"x"}}}',
    b'{"result":{"line_items":[{"description":"ok \\ud83d"}]}}',
])
def test_lone_surrogates_rejected(body):
    r = check_response(body, 1)
    assert not r.ok and r.reason == "bad_unicode"


def test_paired_surrogates_and_astral_ok():
    assert check_response(b'{"result":{"seller":{"name":"\\ud83d\\ude00\xf0\x9f\x98\x80"}}}', 1).ok
