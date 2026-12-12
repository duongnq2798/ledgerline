# tests/protocol/test_signing.py
import hashlib

import pytest

from ledgerline.protocol.signing import SIG_RE, response_message, sign_response, verify_response

RID = "ab" * 16


def test_message_vector():
    # sha256(b"ledgerline-resp/1" + b"abab..ab" + sha256(b"{}")) computed independently.
    assert response_message(RID, b"{}").hex() == (
        "a0ad309a8c1820cb1a693be4fae1894d2e7e3318f9419781fe4cecf94490a6ce")


def test_message_binds_request_and_body():
    assert response_message(RID, b"{}") != response_message("cd" * 16, b"{}")
    assert response_message(RID, b"{}") != response_message(RID, b"{ }")


def test_message_rejects_bad_request_id():
    with pytest.raises(ValueError):
        response_message("XYZ", b"{}")


class EchoSigner:
    def sign(self, message: bytes) -> bytes:
        return hashlib.sha512(message).digest()


def test_sign_format():
    sig = sign_response(EchoSigner(), RID, b"{}")
    assert sig.startswith("0x") and len(sig) == 130


@pytest.mark.parametrize("sig", [None, "", "0xzz", "0x" + "00" * 10, 5])
def test_verify_rejects_malformed_without_bittensor(sig):
    assert verify_response("5Grw", RID, b"{}", sig) is False


GOOD = "0x" + "ab" * 64


@pytest.mark.parametrize("sig", [
    "0x" + "AB" * 64,            # uppercase
    "0X" + "ab" * 64,            # uppercase prefix
    "ab" * 64,                   # no prefix
    " " + GOOD, GOOD + " ", GOOD + "\n",  # surrounding whitespace
    "0x" + "ab" * 32 + " " + "ab" * 32,  # inner whitespace (bytes.fromhex skips it)
    GOOD + "ab",                 # too long
    "0x" + "ab" * 63 + "a",      # odd length
])
def test_verify_accepts_only_canonical_lowercase_hex(sig):
    # Review m1: rejected before bittensor is touched, so this runs on Windows too.
    assert verify_response("5Grw", RID, b"{}", sig) is False


def test_signed_header_is_canonical():
    assert SIG_RE.fullmatch(sign_response(EchoSigner(), RID, b"{}"))


@pytest.mark.chain
def test_sr25519_rejects_noncanonical_spelling_of_a_valid_sig():
    bt = pytest.importorskip("bittensor")
    alice = bt.sp_core.Keypair.create_from_uri("//Alice")
    sig = sign_response(alice, RID, b'{"x":1}')
    assert verify_response(alice.ss58_address, RID, b'{"x":1}', sig)
    for variant in ("0x" + sig[2:].upper(), sig[2:], sig + " "):
        assert not verify_response(alice.ss58_address, RID, b'{"x":1}', variant)


@pytest.mark.chain
def test_sr25519_roundtrip():
    bt = pytest.importorskip("bittensor")
    alice = bt.sp_core.Keypair.create_from_uri("//Alice")
    bob = bt.sp_core.Keypair.create_from_uri("//Bob")
    sig = sign_response(alice, RID, b'{"x":1}')
    assert verify_response(alice.ss58_address, RID, b'{"x":1}', sig)
    assert not verify_response(bob.ss58_address, RID, b'{"x":1}', sig)
    assert not verify_response(alice.ss58_address, RID, b'{"x":2}', sig)
    assert not verify_response("not-an-address", RID, b'{"x":1}', sig)
