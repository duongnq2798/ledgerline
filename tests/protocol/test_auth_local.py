"""Windows-safe checks for the parts of auth.py that do not need bittensor."""

from types import SimpleNamespace

from ledgerline.protocol.auth import AuthFailed, BtRequestSigner


def test_auth_failed_is_exception():
    assert issubclass(AuthFailed, Exception)


def test_signer_hotkey_from_keypair_or_wallet():
    kp = SimpleNamespace(ss58_address="5Kp")
    assert BtRequestSigner(kp).hotkey == "5Kp"
    assert BtRequestSigner(SimpleNamespace(hotkey=kp)).hotkey == "5Kp"


def test_empty_trust_fails_closed_without_sdk():
    import pytest

    from ledgerline.protocol.auth import BtRequestVerifier

    v = BtRequestVerifier("5Self", [])
    assert v.trusted == frozenset()
    with pytest.raises(AuthFailed):
        v.verify({"X-Bittensor-Hotkey": "5Any"}, b"{}", path="/extract")
