"""Honest miner on Claude, through the official `anthropic` SDK and the Messages API.

Shares the prompt, parse/repair/validate and the attempt loop with `vlm.VlmBackend` (`VlmBase`).
`anthropic` is imported lazily, so the openai path never loads it.

Request: system prompt, one user turn (image block, then text), `output_config.effort`. No
`temperature`/`top_p`/`top_k`, no `thinking` (adaptive by default on Haiku 5.5), no prefill.
"""

from __future__ import annotations

import asyncio
import base64
import re
from typing import Any

from . import Job
from .vlm import MAX_PARSE_CHARS, VlmBase, VlmConfig, VlmError, user_text

_CATEGORY = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
# Passed explicitly when LEDGERLINE_VLM_BASE_URL is unset, so a stray ANTHROPIC_BASE_URL in the
# process environment (shared VPS) can never redirect the key.
DEFAULT_BASE_URL = "https://api.anthropic.com"


def make_client(cfg: VlmConfig) -> Any:
    """One AsyncAnthropic per backend. No SDK retries: the job deadline bounds everything and
    our own loop does the one repair retry.

    The HTTP client is the SDK's own (`DefaultAsyncHttpxClient`, its documented `http_client`
    hook, so its connection limits and keep-alive stay) with `trust_env=False`: like the
    OpenAI path, an HTTP(S)_PROXY or ALL_PROXY in the environment must not route the API key
    through someone else's proxy (review Minor 5). The base URL is explicit for the same reason.
    """
    import anthropic

    kw: dict[str, Any] = {"api_key": cfg.api_key, "max_retries": 0, "timeout": cfg.timeout_s,
                          "base_url": cfg.base_url or DEFAULT_BASE_URL,
                          "http_client": anthropic.DefaultAsyncHttpxClient(
                              trust_env=False, timeout=cfg.timeout_s)}
    if cfg.workspace_id:  # a key not scoped to a workspace needs this header (skill README)
        kw["default_headers"] = {"anthropic-workspace-id": cfg.workspace_id}
    return anthropic.AsyncAnthropic(**kw)


def _status_failure(e: Any) -> str:
    code = getattr(e, "status_code", None)
    return f"{type(e).__name__} (HTTP {code})" if isinstance(code, int) else type(e).__name__


class ClaudeBackend(VlmBase):
    """Native Anthropic provider. `client` is injectable for tests (anything exposing
    `with_options(timeout=...)` and `await messages.create(**kw)`). The client lives for the
    process lifetime: the miner has no shutdown hook."""

    def __init__(self, cfg: VlmConfig, client: Any = None) -> None:
        self.cfg = cfg
        self._client = client if client is not None else make_client(cfg)

    def _user_turn(self, job: Job) -> dict[str, Any]:
        return {"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": job.mime,
                                         "data": base64.b64encode(job.image).decode()}},
            {"type": "text", "text": user_text(job.schema_id)}]}

    def _repair_turns(self, text: str, feedback: str) -> list[dict[str, Any]]:
        # A blank reply (e.g. max_tokens spent thinking) cannot be sent back as an assistant
        # turn; the feedback goes alone (consecutive user turns are combined by the API).
        turns = super()._repair_turns(text, feedback)
        return turns if text[:4000].strip() else turns[1:]

    async def _complete(self, system: str, messages: list[dict[str, Any]],
                        timeout: float) -> str:
        import anthropic

        resp: Any = None
        # Only the class name and status code: SDK errors carry the request, its headers (the
        # key) and the reply body.
        try:
            async with asyncio.timeout(timeout):  # SDK timeouts are per phase; this is total
                resp = await self._client.with_options(timeout=timeout).messages.create(
                    model=self.cfg.model,
                    max_tokens=self.cfg.max_tokens,
                    system=system,
                    output_config={"effort": self.cfg.effort},
                    messages=messages,
                )
        except TimeoutError:
            failure = "TimeoutError"
        except anthropic.RateLimitError as e:
            failure = _status_failure(e)
        except anthropic.AuthenticationError as e:
            failure = _status_failure(e)
        except anthropic.PermissionDeniedError as e:
            failure = _status_failure(e)
        except anthropic.BadRequestError as e:
            failure = _status_failure(e)
        except anthropic.APIStatusError as e:
            failure = _status_failure(e)
        except anthropic.APITimeoutError:
            failure = "APITimeoutError"
        except anthropic.APIConnectionError as e:
            failure = type(e).__name__
        except anthropic.AnthropicError as e:
            failure = type(e).__name__
        else:
            failure = ""
        if failure:  # raised outside the except block so __context__ stays None
            raise VlmError(f"VLM API request failed: {failure}")
        if getattr(resp, "stop_reason", None) == "refusal":
            cat = getattr(getattr(resp, "stop_details", None), "category", None)
            cat = cat if isinstance(cat, str) and _CATEGORY.match(cat) else "none"
            raise VlmError(f"VLM refused ({cat})")
        parts: list[str] = []
        size = 0
        for block in getattr(resp, "content", None) or ():
            if getattr(block, "type", None) != "text":
                continue  # thinking (and anything else) is not the answer
            text = getattr(block, "text", "")
            if isinstance(text, str):
                parts.append(text)
                size += len(text)
                if size > MAX_PARSE_CHARS:
                    break  # parse_json_object rejects anything longer anyway
        return "".join(parts)
