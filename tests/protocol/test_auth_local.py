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


VALI = "5" + "V" * 47
ME = "5" + "M" * 47


def _verifier():
    from ledgerline.protocol.auth import BtRequestVerifier

    v = BtRequestVerifier(ME, [])  # an empty trust set never touches the SDK
    v._trusted = frozenset({VALI})  # header logic only; configure_verifier needs bittensor
    return v


def _headers(**over):
    import time

    h = {"X-Bittensor-Version": "1", "X-Bittensor-Hotkey": VALI,
         "X-Bittensor-Nonce": str(time.time_ns()), "X-Bittensor-Signature": "0x" + "ab" * 64,
         "X-Bittensor-Receiver": ME}
    h.update(over)
    return {k: v for k, v in h.items() if v is not None}


def test_header_precheck_without_sdk():
    import time

    import pytest

    v = _verifier()
    assert v.claimed_sender(_headers()) == VALI
    assert v.claimed_sender(_headers(**{"X-Bittensor-Signature": "ab" * 64})) == VALI
    old = str(time.time_ns() - 11 * 10**9)
    future = str(time.time_ns() + 3 * 10**9)
    for bad in ({"X-Bittensor-Version": "2"}, {"X-Bittensor-Version": None},
                {"X-Bittensor-Hotkey": "5" + "X" * 47}, {"X-Bittensor-Hotkey": None},
                {"X-Bittensor-Receiver": VALI}, {"X-Bittensor-Receiver": None},
                {"X-Bittensor-Signature": "0x" + "ab" * 63}, {"X-Bittensor-Signature": None},
                {"X-Bittensor-Nonce": "12a"}, {"X-Bittensor-Nonce": old},
                {"X-Bittensor-Nonce": future}):
        with pytest.raises(AuthFailed):
            v.claimed_sender(_headers(**bad))
    from ledgerline.protocol.auth import BtRequestVerifier

    with pytest.raises(AuthFailed):  # nothing trusted: fail closed
        BtRequestVerifier(ME, []).claimed_sender(_headers())
