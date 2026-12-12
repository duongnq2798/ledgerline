# ledgerline/protocol/signing.py
"""Miner response signatures (spec §3.2). bittensor is imported lazily (verify only)."""

from __future__ import annotations

import hashlib
import re
from typing import Protocol

from .models import REQUEST_ID_RE

SIG_HEADER = "X-Ledgerline-Sig"
RESP_DOMAIN = b"ledgerline-resp/1"
# The only accepted spelling: "0x" + 128 lowercase hex digits, exactly what sign_response emits.
# Logged signatures are permanent evidence, so a lenient parse (uppercase, whitespace, no
# prefix) would let a strict third-party recompute disagree with the validator (review m1).
SIG_RE = re.compile(r"0x[0-9a-f]{128}")


class VerifierUnavailable(RuntimeError):
    """The bittensor SDK is missing, or lacks the sr25519 verifier called here. Raised, never
    scored: as a failed check it would score every miner 0 without a word (review minor A)."""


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
    """True only for a valid sr25519 signature by `hotkey_ss58`. Never raises for a malformed
    signature, body or hotkey: any failure of the check is a failed verification (Minor 3),
    including the Rust binding's PanicException (a BaseException). A missing bittensor
    install, or one without `sp_core.verify_strict` / `CRYPTO_SR25519`, raises
    VerifierUnavailable, since it would otherwise zero every miner silently."""
    if not isinstance(sig, str) or not SIG_RE.fullmatch(sig):
        return False
    try:
        msg = response_message(request_id, body)
    except ValueError:
        return False
    raw = bytes.fromhex(sig[2:])
    try:
        import bittensor as bt

        verify_strict, scheme = bt.sp_core.verify_strict, bt.CRYPTO_SR25519
    except (ImportError, AttributeError) as e:
        raise VerifierUnavailable(f"bittensor sr25519 verifier unavailable: "
                                  f"{type(e).__name__}: {e}") from e
    try:
        return bool(verify_strict(msg, raw, hotkey_ss58, scheme))
    except Exception:  # noqa: BLE001 - whatever the binding raises on hostile input
        return False
    except BaseException as e:
        if type(e).__name__ == "PanicException":  # pyo3: a panic in the Rust verifier
            return False
        raise
