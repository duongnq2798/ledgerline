# ledgerline/protocol/models.py
"""Wire models for POST /extract (spec §3.1–3.2)."""

from __future__ import annotations

import base64
import binascii
import re
import secrets
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..canon import canonical_json
from ..schemas import SCHEMA_IDS

REQUEST_ID_RE = re.compile(r"[0-9a-f]{32}")
DEADLINE_MS = 20_000
MIMES = ("image/png", "image/jpeg")
# Largest document image the validator sends (review I7). Pages are 1240 px (or 576 px) wide
# and at most ~1300 px tall (<= 15 line items); measured over 200 rendered documents (25 seeds
# x 8, all tiers) the largest image was 230,101 bytes (a camera-tier JPEG) and the largest
# request body 306,941 bytes. 3 MiB is ~13x that: ample headroom, yet small enough that a
# miner never buffers more than ~4 MiB for one request (MAX_REQUEST_BYTES in miner.server).
MAX_IMAGE_BYTES = 3 * 1024 * 1024
MAX_IMAGE_B64 = 4 * -(-MAX_IMAGE_BYTES // 3)  # base64 length of MAX_IMAGE_BYTES: 4 MiB
ENVELOPE_BYTES = 4096  # request_id, schema_id, mime, deadline_ms, keys and quotes: ~150 used
ENVELOPE_KEYS = frozenset({"request_id", "schema_id", "result", "confidence"})


def _check_rid(v: str) -> str:
    if not isinstance(v, str) or not REQUEST_ID_RE.fullmatch(v):
        raise ValueError("request_id must be 32 lowercase hex characters")
    return v


def _check_schema(v: str) -> str:
    if v not in SCHEMA_IDS:
        raise ValueError(f"unknown schema_id {v!r}")
    return v


class ImagePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    mime: Literal["image/png", "image/jpeg"]
    b64: str = Field(max_length=MAX_IMAGE_B64)

    @field_validator("b64")
    @classmethod
    def _b64(cls, v: str) -> str:
        try:
            base64.b64decode(v, validate=True)
        except (binascii.Error, ValueError) as e:
            raise ValueError("image.b64 is not valid base64") from e
        return v

    def decode(self) -> bytes:
        return base64.b64decode(self.b64, validate=True)


class ExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    request_id: str
    schema_id: str
    image: ImagePayload
    deadline_ms: int = Field(default=DEADLINE_MS, ge=1_000, le=60_000)

    @field_validator("request_id")
    @classmethod
    def _rid(cls, v: str) -> str:
        return _check_rid(v)

    @field_validator("schema_id")
    @classmethod
    def _sid(cls, v: str) -> str:
        return _check_schema(v)


class ExtractResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str
    schema_id: str
    result: dict[str, Any]
    confidence: dict[str, float] = Field(default_factory=dict)

    @field_validator("request_id")
    @classmethod
    def _rid(cls, v: str) -> str:
        return _check_rid(v)

    @field_validator("schema_id")
    @classmethod
    def _sid(cls, v: str) -> str:
        return _check_schema(v)


def new_request_id() -> str:
    return secrets.token_hex(16)


def build_request(schema_id: str, image: bytes, mime: str, request_id: str,
                  deadline_ms: int = DEADLINE_MS) -> ExtractRequest:
    return ExtractRequest(request_id=request_id, schema_id=schema_id,
                          image=ImagePayload(mime=mime, b64=base64.b64encode(image).decode()),
                          deadline_ms=deadline_ms)


def to_body(model: BaseModel) -> bytes:
    return canonical_json(model.model_dump())


def envelope_problem(obj: dict[str, Any], request_id: str, schema_id: str) -> str:
    """Envelope checks after caps (obj is a parsed dict). "" means OK."""
    if set(obj) - ENVELOPE_KEYS:
        return "unknown_key"
    if obj.get("request_id") != request_id:
        return "wrong_request_id"
    if obj.get("schema_id") != schema_id:
        return "wrong_schema_id"
    if not isinstance(obj.get("result"), dict):
        return "no_result"
    return ""
