"""Honest miner: a vision-language model with validation + one repair turn.

`VlmBase` holds the provider-neutral part (prompt, parse, repair, validate, the attempt loop and
its deadline arithmetic). `VlmBackend` is the OpenAI-compatible `/chat/completions` provider;
`claude.ClaudeBackend` is the native Anthropic Messages API provider.
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
import time
from dataclasses import dataclass, field, replace
from typing import Any

import httpx

from ...schemas import AMOUNT_RULE, get_schema, json_schema, validate
from .. import upright
from . import Job, MinerOutput

RULES = """Rules:
- Use null for anything not printed on the document. Never guess or invent values.
- {amounts} Examples: 1.250.000 VND -> 1250000, $1,234.50 -> 123450.
- Dates are YYYY-MM-DD. Slash dates on Vietnamese documents are day/month/year.
- country_of_origin is the ISO 3166-1 alpha-2 code (Vietnam -> "VN").
- Copy ids (invoice numbers, tax ids, HS codes, ky_hieu, ma_cqt) exactly as printed.
- One line_items row per printed line number; keep wrapped descriptions in their row.
- arithmetic_consistent is true only if line amounts sum to the subtotal and
  {total} = total{service}.
Reply with the JSON object only."""

PROMPTS = {
    "a": "You extract structured data from one document image. Return ONLY one JSON object "
         "valid against this JSON Schema (draft 2020-12).\n{rules}\nJSON Schema:\n{schema}",
    "b": "You are a meticulous accounts-payable clerk transcribing an invoice or receipt into "
         "a fixed JSON format. Output a single JSON object that validates against the schema "
         "below.\n{rules}\nSchema:\n{schema}",
}


@dataclass(frozen=True)
class VlmConfig:
    base_url: str  # "" = https://api.anthropic.com, passed explicitly (anthropic only)
    model: str
    api_key: str = field(repr=False)
    prompt_variant: str = "a"
    json_mode: bool = True  # openai only
    timeout_s: float = 18.0
    max_tokens: int = 4096
    max_attempts: int = 2
    provider: str = "openai"  # "openai" | "anthropic"
    effort: str = "low"  # anthropic only: output_config.effort
    reasoning_effort: str | None = None  # openai only: sent as reasoning_effort when set
    # anthropic only: anthropic-workspace-id header, for a key not scoped to one workspace.
    # Not a secret, but kept out of repr/logs like the key.
    workspace_id: str | None = field(default=None, repr=False)
    upright: bool = False  # turn sideways pages upright before the call (needs the ocr extra)

    def __repr__(self) -> str:  # never print the key
        return (f"VlmConfig(provider={self.provider!r}, base_url={self.base_url!r}, "
                f"model={self.model!r}, api_key=***)")

    __str__ = __repr__


MAX_REPLY_BYTES = 1 << 20  # provider replies are untrusted: never buffer more than 1 MiB
MAX_PARSE_CHARS = 64_000  # ... nor parse more than this much text


class VlmError(Exception):
    """Provider failure. Messages carry only a status code or an error class, never headers."""


def rules(schema_id: str) -> str:
    charge = any(f.path == "service_charge" for f in get_schema(schema_id).header)
    return RULES.format(
        amounts=AMOUNT_RULE,
        total="subtotal + service_charge + tax_total" if charge else "subtotal + tax_total",
        service=(", an amount not printed counting as 0.\n- A service charge goes in "
                 "service_charge, never part of tax_total") if charge else "")


def system_prompt(schema_id: str, variant: str) -> str:
    schema = json.dumps(json_schema(schema_id), ensure_ascii=False)
    return PROMPTS[variant].format(rules=rules(schema_id), schema=schema)


def user_text(schema_id: str) -> str:
    return f"Extract this document as {schema_id}."


def _openai_user_turn(schema_id: str, image: bytes, mime: str) -> dict[str, Any]:
    url = f"data:{mime};base64,{base64.b64encode(image).decode()}"
    return {"role": "user", "content": [
        {"type": "text", "text": user_text(schema_id)},
        {"type": "image_url", "image_url": {"url": url}}]}


def build_messages(schema_id: str, image: bytes, mime: str, variant: str) -> list[dict[str, Any]]:
    return [{"role": "system", "content": system_prompt(schema_id, variant)},
            _openai_user_turn(schema_id, image, mime)]


MAX_JSON_DEPTH = 64


def _too_deep(t: str) -> bool:
    """Linear scan: True if bracket nesting (outside strings) exceeds MAX_JSON_DEPTH."""
    depth = 0
    in_str = esc = False
    for ch in t:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch in "{[":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                return True
        elif ch in "}]":
            depth -= 1
    return False


def parse_json_object(text: str) -> dict[str, Any] | None:
    """Pull one JSON object out of an untrusted reply (fences / prose tolerated). Linear time."""
    if len(text) > MAX_PARSE_CHARS:
        return None
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    t = text[start:end + 1]
    if _too_deep(t):
        return None
    try:
        obj = json.loads(t)
    except (ValueError, RecursionError):
        return None
    return obj if isinstance(obj, dict) else None


_MAX_INT = 10**18


def _to_int(v: Any) -> Any:
    if isinstance(v, float) and v.is_integer() and abs(v) <= _MAX_INT:
        return int(v)
    if isinstance(v, str) and re.fullmatch(r"-?\d{1,19}", v.strip()):
        n = int(v.strip())
        return n if abs(n) <= _MAX_INT else v
    return v


def repair(schema_id: str, obj: dict[str, Any]) -> dict[str, Any]:
    spec = get_schema(schema_id)
    allowed = json_schema(schema_id)["properties"]
    out: dict[str, Any] = {}
    for k, v in obj.items():
        if k not in allowed:
            continue
        sub = allowed[k].get("properties")
        if sub is not None and isinstance(v, dict):
            v = {kk: vv for kk, vv in v.items() if kk in sub}
        out[k] = v
    amount_paths = [f.path for f in spec.header if f.type == "amount"]
    for p in amount_paths:
        if p in out:
            out[p] = _to_int(out[p])
    if "line_items" in out:
        rows = out["line_items"]
        if not isinstance(rows, list):
            out["line_items"] = None
        else:
            line_keys = {f.path: f.type for f in spec.line}
            out["line_items"] = [
                {k: (_to_int(v) if line_keys[k] == "amount" else v)
                 for k, v in row.items() if k in line_keys}
                for row in rows if isinstance(row, dict)]
    return out


def adds_up(obj: dict[str, Any]) -> bool:
    """Every amount was read, the lines sum to the subtotal, and the parts sum to the total."""
    rows = obj.get("line_items") or []
    lines = [row.get("amount") for row in rows]
    parts = [obj.get("subtotal"), *(obj.get(k) or 0 for k in ("service_charge", "tax_total"))]
    if not lines or any(type(v) is not int for v in (*lines, *parts, obj.get("total"))):
        return False
    return sum(lines) == parts[0] and sum(parts) == obj["total"]


class VlmBase:
    """Provider-neutral extraction loop. A provider implements `_user_turn` and `_complete`."""

    name = "vlm"
    cfg: VlmConfig

    def _user_turn(self, job: Job) -> dict[str, Any]:
        raise NotImplementedError

    async def _complete(self, system: str, messages: list[dict[str, Any]],
                        timeout: float) -> str:
        """One provider call. Returns the reply text; raises VlmError (never a provider error)."""
        raise NotImplementedError

    def _repair_turns(self, text: str, feedback: str) -> list[dict[str, Any]]:
        """The model's reply, then the validation feedback."""
        return [{"role": "assistant", "content": text[:4000]},
                {"role": "user", "content": feedback}]

    async def extract(self, job: Job) -> MinerOutput:
        deadline = time.monotonic() + job.deadline_s - 1.0
        if self.cfg.upright:
            job = replace(job, image=await asyncio.to_thread(
                upright.upright, job.image, job.mime))
        system = system_prompt(job.schema_id, self.cfg.prompt_variant)
        messages = [self._user_turn(job)]
        best: dict[str, Any] | None = None
        last_err: VlmError | None = None
        for _ in range(self.cfg.max_attempts):
            remaining = deadline - time.monotonic()
            if remaining < 1.0:
                break
            try:
                text = await self._complete(system, messages, min(self.cfg.timeout_s, remaining))
            except VlmError as e:
                last_err = e
                if best is not None:
                    break  # keep the earlier answer rather than failing the job
                continue
            last_err = None
            obj = parse_json_object(text)  # blank / whitespace-only text -> None
            if obj is None:
                errors = ["the reply was not a JSON object"]
            else:
                best = repair(job.schema_id, obj)
                if adds_up(best):
                    # Models misjudge sums that they read right. An exact match settles it. A mismatch
                    # does not: one amount may be misread, so then the model's own word stands.
                    best["arithmetic_consistent"] = True
                errors = validate(job.schema_id, best)
                if not errors:
                    return best
            messages = messages + self._repair_turns(
                text, "Your JSON failed validation: " + "; ".join(errors[:5])
                + ". Reply with the corrected JSON object only.")
        if best is None and last_err is not None:
            raise last_err
        return best if best is not None else {}


class VlmBackend(VlmBase):
    """OpenAI-compatible `/chat/completions` provider."""

    def __init__(self, cfg: VlmConfig, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.cfg = cfg
        self._transport = transport

    def _user_turn(self, job: Job) -> dict[str, Any]:
        return _openai_user_turn(job.schema_id, job.image, job.mime)

    async def _complete(self, system: str, messages: list[dict[str, Any]],
                        timeout: float) -> str:
        payload: dict[str, Any] = {"model": self.cfg.model,
                                   "messages": [{"role": "system", "content": system}, *messages],
                                   "temperature": 0, "max_tokens": self.cfg.max_tokens}
        if self.cfg.json_mode:
            payload["response_format"] = {"type": "json_object"}
        if self.cfg.reasoning_effort is not None:
            payload["reasoning_effort"] = self.cfg.reasoning_effort
        url = self.cfg.base_url.rstrip("/") + "/chat/completions"
        headers = {"authorization": f"Bearer {self.cfg.api_key}"}
        try:
            async with (
                asyncio.timeout(timeout),
                httpx.AsyncClient(transport=self._transport, timeout=timeout,
                                  trust_env=False) as c,
                c.stream("POST", url, json=payload, headers=headers) as r,
            ):
                status = r.status_code
                buf = bytearray()
                if status == 200:
                    async for chunk in r.aiter_bytes():
                        buf += chunk
                        if len(buf) > MAX_REPLY_BYTES:
                            raise VlmError("VLM API reply too large")
        except VlmError:
            raise
        except (httpx.HTTPError, TimeoutError) as e:
            # Only the class name: httpx errors can carry the request (and its Authorization header).
            failure = type(e).__name__
        else:
            failure = ""
        if failure:  # raised outside the except block so __context__ stays None
            raise VlmError(f"VLM API request failed: {failure}")
        if status != 200:
            raise VlmError(f"VLM API returned HTTP {status}")
        try:
            content = json.loads(bytes(buf))["choices"][0]["message"]["content"]
        except (ValueError, RecursionError, KeyError, IndexError, TypeError):
            content = None
            bad = True
        else:
            bad = False
        if bad:
            raise VlmError("VLM API returned an unexpected body")
        return content if isinstance(content, str) else ""
