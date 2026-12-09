"""Honest miner: an OpenAI-compatible vision-language model with validation + one repair turn."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from ...schemas import get_schema, json_schema, validate
from . import Job, MinerOutput

RULES = """Rules:
- Use null for anything not printed on the document. Never guess or invent values.
- Amounts are JSON integers in the currency's minor units: VND has no decimals
  (1.250.000 -> 1250000); USD/EUR/SGD are cents ($1,234.50 -> 123450).
- Dates are YYYY-MM-DD. Slash dates on Vietnamese documents are day/month/year.
- country_of_origin is the ISO 3166-1 alpha-2 code (Vietnam -> "VN").
- Copy ids (invoice numbers, tax ids, HS codes, ky_hieu, ma_cqt) exactly as printed.
- One line_items row per printed line number; keep wrapped descriptions in their row.
- arithmetic_consistent is true only if line amounts sum to the subtotal and
  subtotal + tax_total = total.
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
    base_url: str
    model: str
    api_key: str = field(repr=False)
    prompt_variant: str = "a"
    json_mode: bool = True
    timeout_s: float = 18.0
    max_tokens: int = 4096
    max_attempts: int = 2

    def __repr__(self) -> str:  # never print the key
        return f"VlmConfig(base_url={self.base_url!r}, model={self.model!r}, api_key=***)"

    __str__ = __repr__


MAX_REPLY_BYTES = 1 << 20  # provider replies are untrusted: never buffer more than 1 MiB
MAX_PARSE_CHARS = 64_000  # ... nor parse more than this much text


class VlmError(Exception):
    """Provider failure. Messages carry only a status code or an error class, never headers."""


def build_messages(schema_id: str, image: bytes, mime: str, variant: str) -> list[dict[str, Any]]:
    schema = json.dumps(json_schema(schema_id), ensure_ascii=False)
    system = PROMPTS[variant].format(rules=RULES, schema=schema)
    url = f"data:{mime};base64,{base64.b64encode(image).decode()}"
    return [{"role": "system", "content": system},
            {"role": "user", "content": [
                {"type": "text", "text": f"Extract this document as {schema_id}."},
                {"type": "image_url", "image_url": {"url": url}}]}]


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


class VlmBackend:
    name = "vlm"

    def __init__(self, cfg: VlmConfig, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.cfg = cfg
        self._transport = transport

    async def _complete(self, messages: list[dict[str, Any]], timeout: float) -> str:
        payload: dict[str, Any] = {"model": self.cfg.model, "messages": messages,
                                   "temperature": 0, "max_tokens": self.cfg.max_tokens}
        if self.cfg.json_mode:
            payload["response_format"] = {"type": "json_object"}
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

    async def extract(self, job: Job) -> MinerOutput:
        deadline = time.monotonic() + job.deadline_s - 1.0
        messages = build_messages(job.schema_id, job.image, job.mime, self.cfg.prompt_variant)
        best: dict[str, Any] | None = None
        last_err: VlmError | None = None
        for _ in range(self.cfg.max_attempts):
            remaining = deadline - time.monotonic()
            if remaining < 1.0:
                break
            try:
                text = await self._complete(messages, min(self.cfg.timeout_s, remaining))
            except VlmError as e:
                last_err = e
                if best is not None:
                    break  # keep the earlier answer rather than failing the job
                continue
            last_err = None
            obj = parse_json_object(text)
            if obj is None:
                errors = ["the reply was not a JSON object"]
            else:
                best = repair(job.schema_id, obj)
                errors = validate(job.schema_id, best)
                if not errors:
                    return best
            messages = messages + [
                {"role": "assistant", "content": text[:4000]},
                {"role": "user", "content": "Your JSON failed validation: "
                 + "; ".join(errors[:5]) + ". Reply with the corrected JSON object only."}]
        if best is None and last_err is not None:
            raise last_err
        return best if best is not None else {}
