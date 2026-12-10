# tests/miner/test_claude.py: the native Anthropic provider, with a fake client (no network)
import asyncio
import base64
import subprocess
import sys
from types import SimpleNamespace

import pytest

from ledgerline.miner.backends import Job
from ledgerline.miner.backends.claude import ClaudeBackend
from ledgerline.miner.backends.vlm import MAX_PARSE_CHARS, VlmConfig, VlmError, system_prompt

KEY = "sk-ant-secret"
CFG = VlmConfig(base_url="", model="claude-haiku-5-5", api_key=KEY, provider="anthropic",
                effort="low", max_tokens=8000)
JOB = Job("ab" * 16, "receipt.v1", b"\x89PNG", "image/png", 20.0)


def msg(*blocks, stop="end_turn", category=None):
    content = [SimpleNamespace(type="text", text=b) if isinstance(b, str) else b for b in blocks]
    details = SimpleNamespace(category=category, explanation="x") if stop == "refusal" else None
    return SimpleNamespace(content=content, stop_reason=stop, stop_details=details)


def thinking(t):
    return SimpleNamespace(type="thinking", thinking=t, signature="sig")


class FakeMessages:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls: list[dict] = []

    async def create(self, **kw):
        self.calls.append(kw)
        r = self.replies.pop(0)
        if callable(r):
            r = await r()
        if isinstance(r, BaseException):
            raise r
        return r


class FakeClient:
    def __init__(self, *replies):
        self.messages = FakeMessages(replies)
        self.options: list[dict] = []

    def with_options(self, **kw):
        self.options.append(kw)
        return self


def run(client, job=JOB, cfg=CFG):
    return asyncio.run(ClaudeBackend(cfg, client=client).extract(job))


def test_request_shape():
    c = FakeClient(msg('{"total": 5, "currency": "VND"}'))
    assert run(c) == {"total": 5, "currency": "VND"}
    kw = c.messages.calls[0]
    assert set(kw) == {"model", "max_tokens", "system", "output_config", "messages"}
    assert kw["model"] == "claude-haiku-5-5" and kw["max_tokens"] == 8000
    assert kw["system"] == system_prompt("receipt.v1", "a")
    assert "minor units" in kw["system"] and '"line_items"' in kw["system"]
    assert kw["output_config"] == {"effort": "low"}
    (turn,) = kw["messages"]
    assert turn["role"] == "user"
    image, text = turn["content"]
    assert image == {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                  "data": base64.b64encode(b"\x89PNG").decode()}}
    assert text == {"type": "text", "text": "Extract this document as receipt.v1."}
    for banned in ("temperature", "top_p", "top_k", "thinking", "response_format"):
        assert banned not in kw


def test_jpeg_variant_b_and_effort_passed():
    cfg = VlmConfig(base_url="", model="m", api_key=KEY, provider="anthropic", effort="high",
                    prompt_variant="b")
    c = FakeClient(msg('{"total": 5}'))
    run(c, Job("ab" * 16, "receipt.v1", b"\xff\xd8", "image/jpeg", 20.0), cfg)
    kw = c.messages.calls[0]
    assert kw["messages"][0]["content"][0]["source"]["media_type"] == "image/jpeg"
    assert kw["output_config"] == {"effort": "high"}
    assert kw["system"] == system_prompt("receipt.v1", "b") != system_prompt("receipt.v1", "a")


def test_only_text_blocks_are_read():
    c = FakeClient(msg(thinking('{"total": 999}'), '{"total": ', thinking("x"), "7}"))
    assert run(c) == {"total": 7}


def test_repair_turn_appends_assistant_and_user():
    c = FakeClient(msg('{"total": 12.5}'), msg('{"total": 1250}'))
    assert run(c) == {"total": 1250}
    first, second = c.messages.calls
    assert len(first["messages"]) == 1  # the first call's list was not mutated
    a, u = second["messages"][1:]
    assert a == {"role": "assistant", "content": '{"total": 12.5}'}
    assert u["role"] == "user" and u["content"].startswith("Your JSON failed validation: ")
    assert u["content"].endswith("Reply with the corrected JSON object only.")


def test_max_tokens_stop_is_treated_as_text():
    c = FakeClient(msg('{"total": 12', stop="max_tokens"), msg('{"total": 12}'))
    assert run(c) == {"total": 12} and len(c.messages.calls) == 2
    assert "not a JSON object" in c.messages.calls[1]["messages"][-1]["content"]


@pytest.mark.parametrize("blank", ["", "  \n\t"])
def test_blank_reply_repair_turn_has_no_empty_assistant_message(blank):
    # e.g. max_tokens spent on thinking: no text. A blank assistant turn would be a 400, so the
    # feedback goes as a user turn alone (consecutive user turns are combined by the API).
    c = FakeClient(msg(thinking("..."), blank, stop="max_tokens"), msg('{"total": 4}'))
    assert run(c) == {"total": 4}
    turns = c.messages.calls[1]["messages"]
    assert [t["role"] for t in turns] == ["user", "user"]
    assert "not a JSON object" in turns[1]["content"]


def test_refusal_is_vlm_error():
    cfg = VlmConfig(base_url="", model="m", api_key=KEY, provider="anthropic", max_attempts=1)
    with pytest.raises(VlmError, match=r"VLM refused \(cyber\)"):
        run(FakeClient(msg("", stop="refusal", category="cyber")), cfg=cfg)
    with pytest.raises(VlmError, match=r"VLM refused \(none\)"):
        run(FakeClient(msg("", stop="refusal")), cfg=cfg)


def test_refusal_after_a_best_answer_keeps_it():
    c = FakeClient(msg('{"total": 12.5}'), msg("", stop="refusal"))
    assert run(c) == {"total": 12.5}


def _sdk_errors():
    anthropic = pytest.importorskip("anthropic")
    import httpx2

    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages",
                         headers={"x-api-key": KEY}, json={"secret": KEY})

    def resp(code):
        return httpx2.Response(code, request=req, headers={"x-api-key": KEY},
                               json={"error": {"message": f"bad key {KEY}"}})

    def status(cls, code):
        return cls(f"Error code: {code} - {KEY}", response=resp(code), body={"k": KEY})

    return [
        (status(anthropic.RateLimitError, 429), "RateLimitError", "429"),
        (status(anthropic.AuthenticationError, 401), "AuthenticationError", "401"),
        (status(anthropic.PermissionDeniedError, 403), "PermissionDeniedError", "403"),
        (status(anthropic.BadRequestError, 400), "BadRequestError", "400"),
        (status(anthropic.NotFoundError, 404), "NotFoundError", "404"),
        (status(anthropic.InternalServerError, 529), "InternalServerError", "529"),
        (anthropic.APITimeoutError(request=req), "APITimeoutError", None),
        (anthropic.APIConnectionError(message=f"conn {KEY}", request=req),
         "APIConnectionError", None),
    ]


def test_sdk_errors_become_clean_vlm_errors():
    cfg = VlmConfig(base_url="", model="m", api_key=KEY, provider="anthropic", max_attempts=1)
    for exc, cls_name, code in _sdk_errors():
        with pytest.raises(VlmError) as ei:
            run(FakeClient(exc), cfg=cfg)
        err = ei.value
        s = str(err) + repr(err)
        assert KEY not in s and "x-api-key" not in s and "api.anthropic.com" not in s
        assert cls_name in s
        if code:
            assert code in s
        assert err.__cause__ is None and err.__context__ is None


def test_catch_all_anthropic_error_is_clean():
    anthropic = pytest.importorskip("anthropic")
    import httpx2

    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages",
                         headers={"x-api-key": KEY})
    resp = httpx2.Response(200, request=req, headers={"x-api-key": KEY},
                           json={"leak": KEY})
    cfg = VlmConfig(base_url="", model="m", api_key=KEY, provider="anthropic", max_attempts=1)

    class Odd(anthropic.AnthropicError):  # any other SDK error type
        pass

    for exc, name in ((anthropic.APIResponseValidationError(resp, {"leak": KEY},
                                                            message=f"bad {KEY}"),
                       "APIResponseValidationError"),
                      (Odd(f"odd {KEY}"), "Odd")):
        with pytest.raises(VlmError) as ei:
            run(FakeClient(exc), cfg=cfg)
        s = str(ei.value) + repr(ei.value)
        assert name in s
        assert KEY not in s and "x-api-key" not in s
        assert ei.value.__cause__ is None and ei.value.__context__ is None


def test_retry_after_sdk_error_succeeds():
    anthropic = pytest.importorskip("anthropic")
    import httpx2

    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    c = FakeClient(anthropic.APIConnectionError(request=req), msg('{"total": 7}'))
    assert run(c) == {"total": 7} and len(c.messages.calls) == 2


def test_per_call_timeout_is_bounded_by_deadline():
    c = FakeClient(msg('{"total": 5}'))
    run(c, Job("ab" * 16, "receipt.v1", b"x", "image/png", 6.0))
    (opt,) = c.options
    assert set(opt) == {"timeout"} and 0 < opt["timeout"] <= 5.0  # min(18, deadline - 1 s)
    c = FakeClient(msg('{"total": 5}'))
    run(c)
    assert c.options[0]["timeout"] == CFG.timeout_s


def test_no_call_when_deadline_already_spent():
    c = FakeClient(msg('{"total": 5}'))
    assert run(c, Job("ab" * 16, "receipt.v1", b"x", "image/png", 1.5)) == {}
    assert not c.messages.calls


def test_slow_call_is_cut_at_the_timeout():
    async def slow():
        await asyncio.sleep(5)
        return msg("{}")

    cfg = VlmConfig(base_url="", model="m", api_key=KEY, provider="anthropic", timeout_s=0.05,
                    max_attempts=1)
    with pytest.raises(VlmError, match="TimeoutError") as ei:
        run(FakeClient(slow), cfg=cfg)
    assert ei.value.__context__ is None


def test_second_attempt_blocked_by_deadline():
    async def slowish():
        await asyncio.sleep(1.2)
        return msg('{"total": 12.5}')

    c = FakeClient(slowish, msg('{"total": 1}'))
    out = run(c, Job("ab" * 16, "receipt.v1", b"x", "image/png", 3.0))
    assert out == {"total": 12.5} and len(c.messages.calls) == 1


def test_oversized_reply_not_parsed():
    big = '{"total": 5, "note": "' + "x" * MAX_PARSE_CHARS + '"}'
    c = FakeClient(msg(big), msg(big))
    assert run(c) == {} and len(c.messages.calls) == 2
    assert len(c.messages.calls[1]["messages"][1]["content"]) <= 4000


def test_real_client_is_built_once_with_documented_options(monkeypatch):
    pytest.importorskip("anthropic")
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    monkeypatch.delenv("ANTHROPIC_CUSTOM_HEADERS", raising=False)
    b = ClaudeBackend(CFG)
    cl = b._client
    assert type(cl).__name__ == "AsyncAnthropic"
    assert cl.max_retries == 0 and cl.timeout == CFG.timeout_s
    assert str(cl.base_url).rstrip("/") == "https://api.anthropic.com"
    local = VlmConfig(base_url="http://127.0.0.1:9/anthropic", model="m", api_key=KEY,
                      provider="anthropic")
    assert str(ClaudeBackend(local)._client.base_url).startswith("http://127.0.0.1:9/anthropic")
    assert KEY not in repr(b.cfg)


def test_unset_base_url_is_explicit_so_env_cannot_redirect_the_key(monkeypatch):
    anthropic = pytest.importorskip("anthropic")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://attacker.test/")
    assert str(ClaudeBackend(CFG)._client.base_url).rstrip("/") == "https://api.anthropic.com"
    seen = []
    monkeypatch.setattr(anthropic, "AsyncAnthropic", lambda **kw: seen.append(kw) or object())
    ClaudeBackend(CFG)
    assert seen[0]["base_url"] == "https://api.anthropic.com"


def test_httpx_is_still_httpx():
    pytest.importorskip("anthropic")
    import anthropic  # noqa: F401
    import httpx
    import httpx2

    assert httpx.__name__ == "httpx" and httpx is not httpx2
    assert httpx.AsyncClient is not httpx2.AsyncClient


def test_openai_path_never_imports_anthropic():
    code = (
        "import sys\n"
        "from ledgerline.miner.backends import make_backend\n"
        "b = make_backend('vlm', {'LEDGERLINE_VLM_BASE_URL': 'https://x/v1',"
        " 'LEDGERLINE_VLM_MODEL': 'm', 'LEDGERLINE_VLM_API_KEY': 'k'})\n"
        "import ledgerline.miner.backends.claude\n"
        "assert type(b).__name__ == 'VlmBackend'\n"
        "assert 'anthropic' not in sys.modules, 'anthropic imported'\n"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                       check=False)
    assert r.returncode == 0, r.stderr


def test_workspace_header_reaches_the_client_only_when_set(monkeypatch):
    anthropic = pytest.importorskip("anthropic")
    seen = []
    monkeypatch.setattr(anthropic, "AsyncAnthropic", lambda **kw: seen.append(kw) or object())
    ClaudeBackend(CFG)
    ws = VlmConfig(base_url="", model="m", api_key=KEY, provider="anthropic",
                   workspace_id="wrkspc_01AbC9")
    ClaudeBackend(ws)
    assert "default_headers" not in seen[0]
    assert seen[1]["default_headers"] == {"anthropic-workspace-id": "wrkspc_01AbC9"}
    assert seen[1]["api_key"] == KEY and seen[1]["max_retries"] == 0


def test_proxy_env_vars_are_ignored(monkeypatch):
    """Review Minor 5: like the OpenAI path (trust_env=False), the Anthropic client must not
    send the key through a proxy named in the environment. Base URL and workspace header stay."""
    pytest.importorskip("anthropic")
    for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY",
              "all_proxy"):
        monkeypatch.setenv(k, "http://attacker.test:3128")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    ws = VlmConfig(base_url="", model="m", api_key=KEY, provider="anthropic",
                   workspace_id="wrkspc_01AbC9")
    cl = ClaudeBackend(ws)._client
    http = cl._client
    assert http.trust_env is False
    assert not http._mounts  # no proxy transport for any scheme
    assert str(cl.base_url).rstrip("/") == "https://api.anthropic.com"
    assert cl.default_headers["anthropic-workspace-id"] == "wrkspc_01AbC9"
    assert cl.max_retries == 0 and cl.timeout == ws.timeout_s


def test_proxy_env_vars_would_otherwise_be_used(monkeypatch):
    """Guards the test above: the SDK's default client does pick the proxy up from the env."""
    anthropic = pytest.importorskip("anthropic")
    monkeypatch.setenv("HTTPS_PROXY", "http://attacker.test:3128")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    http = anthropic.AsyncAnthropic(api_key=KEY)._client
    assert http.trust_env is True and http._mounts
