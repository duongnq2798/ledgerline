# ledgerline/protocol/signing.py
"""Miner response signatures (spec §3.2). bittensor is imported lazily (verify only)."""

from __future__ import annotations

import hashlib
from typing import Protocol

from .models import REQUEST_ID_RE

SIG_HEADER = "X-Ledgerline-Sig"
RESP_DOMAIN = b"ledgerline-resp/1"


class Signer(Protocol):
    def sign(self, message: bytes) -> bytes: ...


def response_message(request_id: str, body: bytes) -> bytes:
    if not isinstance(request_id, str) or not REQUEST_ID_RE.fullmatch(request_id):
        raise ValueError("request_id must be 32 lowercase hex characters")
    return hashlib.sha256(
        RESP_DOMAIN + request_id.encode("ascii") + hashlib.sha256(body).digest()).digest()


def sign_response(signer: Signer, request_id: str, body: bytes) -> str:
    return "0x" + bytes(signer.sign(response_message(request_id, body))).hex()


def verify_response(hotkey_ss58: str, request_id: str, body: bytes, sig: str | None) -> bool:
    """True only for a valid sr25519 signature by `hotkey_ss58`. Never raises."""
    if not isinstance(sig, str) or not sig:
        return False
    try:
        raw = bytes.fromhex(sig.removeprefix("0x"))
        msg = response_message(request_id, body)
    except ValueError:
        return False
    if len(raw) != 64:
        return False
    import bittensor as bt

    try:
        return bool(bt.sp_core.verify_strict(msg, raw, hotkey_ss58, bt.CRYPTO_SR25519))
    except (ValueError, TypeError):
        return False
