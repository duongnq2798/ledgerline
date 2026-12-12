"""btauth/1 request headers (validator, proxy miners) and fail-closed verification (miners)."""

from __future__ import annotations

import re
import time
from collections.abc import Iterable, Mapping
from typing import Any, Protocol


class AuthFailed(Exception):
    """The request is not authentic (401). The message is the SDK error class name."""


class RequestSigner(Protocol):
    hotkey: str

    def headers(self, *, path: str, body: bytes, receiver: str) -> dict[str, str]: ...


class RequestVerifier(Protocol):
    def claimed_sender(self, headers: Mapping[str, str]) -> str:
        """Cheap header-only pre-check, before the body is read: the hotkey the request claims
        to come from, or AuthFailed. Not authentication: `verify` (which needs the body) is."""
        ...

    def verify(self, headers: Mapping[str, str], body: bytes, *, path: str) -> str: ...


# btauth/1 header formats (research/SDK_11_3_8_API.md §1, http_auth.py:69-74, 436-440).
_SIG = re.compile(r"(0x)?[0-9a-fA-F]{128}")
_NONCE = re.compile(r"[0-9]{1,20}")
MAX_AGE_NS = 10 * 10**9  # the SDK's DEFAULT_MAX_AGE
MAX_SKEW_NS = 2 * 10**9  # the SDK's DEFAULT_ALLOWED_SKEW


class BtRequestSigner:
    def __init__(self, wallet_or_keypair: Any) -> None:
        self._signer = wallet_or_keypair
        self.hotkey: str = getattr(wallet_or_keypair, "hotkey", wallet_or_keypair).ss58_address

    def headers(self, *, path: str, body: bytes, receiver: str) -> dict[str, str]:
        import bittensor as bt

        return dict(bt.http_auth.sign(self._signer, method="POST", path=path, body=body,
                                      receiver_ss58=receiver))


class BtRequestVerifier:
    def __init__(self, self_hotkey: str, trusted: Iterable[str]) -> None:
        self.self_hotkey = self_hotkey
        self._trusted: frozenset[str] = frozenset()
        self._configure(frozenset(trusted))

    @property
    def trusted(self) -> frozenset[str]:
        return self._trusted

    def set_trusted(self, trusted: Iterable[str]) -> None:
        self._configure(frozenset(trusted))

    def _configure(self, trusted: frozenset[str]) -> None:
        # An empty set never touches the SDK: verify() fails closed before it. A non-empty set
        # is installed after clearing, so revocation holds whether the SDK merges or replaces.
        if trusted or self._trusted:
            import bittensor as bt

            bt.http_auth.clear_verifier(self.self_hotkey)
            if trusted:
                bt.http_auth.configure_verifier(
                    self.self_hotkey,
                    trusted_sender_schemes={hk: bt.CRYPTO_SR25519 for hk in sorted(trusted)})
        self._trusted = trusted

    def claimed_sender(self, headers: Mapping[str, str]) -> str:
        """Reject, before reading the body, what `bt.http_auth.verify` would reject anyway from
        the headers alone: wrong version, a sender with no trusted scheme, wrong receiver,
        malformed signature, or a stale/future nonce. Every rule here is one the SDK applies,
        so nothing it would accept is refused."""
        h = {k.lower(): v for k, v in headers.items()}
        hotkey = h.get("x-bittensor-hotkey", "")
        if h.get("x-bittensor-version") != "1":
            raise AuthFailed("MalformedAuth")
        if hotkey not in self._trusted:  # also covers an empty trust set (fail closed)
            raise AuthFailed("BadSignature")
        if h.get("x-bittensor-receiver") != self.self_hotkey:
            raise AuthFailed("WrongReceiver")
        if not _SIG.fullmatch(h.get("x-bittensor-signature", "")):
            raise AuthFailed("MalformedAuth")
        nonce = h.get("x-bittensor-nonce", "")
        if not _NONCE.fullmatch(nonce):
            raise AuthFailed("MalformedAuth")
        age = time.time_ns() - int(nonce)
        if age > MAX_AGE_NS or -age > MAX_SKEW_NS:
            raise AuthFailed("StaleRequest")
        return hotkey

    def verify(self, headers: Mapping[str, str], body: bytes, *, path: str) -> str:
        if not self._trusted:
            raise AuthFailed("untrusted")
        import bittensor as bt

        try:
            caller = bt.http_auth.verify(headers, body, method="POST", path=path,
                                         self_hotkey_ss58=self.self_hotkey)
        except bt.http_auth.AuthError as e:
            raise AuthFailed(type(e).__name__) from e
        except Exception as e:  # fail closed: malformed input must be a 401, never a 500
            raise AuthFailed(type(e).__name__) from e
        return caller.hotkey_ss58
