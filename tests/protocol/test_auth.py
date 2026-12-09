import time

import pytest

from ledgerline.protocol.auth import AuthFailed, BtRequestSigner, BtRequestVerifier

pytestmark = pytest.mark.chain
bt = pytest.importorskip("bittensor")


@pytest.fixture(scope="module")
def keys():
    k = bt.sp_core.Keypair.create_from_uri
    return {n: k(f"//{n}") for n in ("Alice", "Bob", "Charlie", "Dave")}


def test_roundtrip(keys):
    vali, miner = keys["Alice"], keys["Bob"]
    signer = BtRequestSigner(vali)
    assert signer.hotkey == vali.ss58_address
    v = BtRequestVerifier(miner.ss58_address, [vali.ss58_address])
    h = signer.headers(path="/extract", body=b'{"a":1}', receiver=miner.ss58_address)
    assert v.verify(h, b'{"a":1}', path="/extract") == vali.ss58_address


def test_replay_wrong_receiver_stale_rejected(keys):
    vali, miner, other = keys["Alice"], keys["Bob"], keys["Charlie"]
    v = BtRequestVerifier(miner.ss58_address, [vali.ss58_address])
    signer = BtRequestSigner(vali)
    h = signer.headers(path="/extract", body=b"{}", receiver=miner.ss58_address)
    v.verify(h, b"{}", path="/extract")
    with pytest.raises(AuthFailed):  # replay
        v.verify(h, b"{}", path="/extract")
    h2 = signer.headers(path="/extract", body=b"{}", receiver=other.ss58_address)
    with pytest.raises(AuthFailed):  # meant for another miner
        v.verify(h2, b"{}", path="/extract")
    old = bt.http_auth.sign(vali, method="POST", path="/extract", body=b"{}",
                            receiver_ss58=miner.ss58_address, nonce_ns=time.time_ns() - 30 * 10**9)
    with pytest.raises(AuthFailed):  # stale
        v.verify(old, b"{}", path="/extract")


def test_untrusted_tampered_and_wrong_path(keys):
    vali, miner, stranger = keys["Alice"], keys["Bob"], keys["Dave"]
    v = BtRequestVerifier(miner.ss58_address, [vali.ss58_address])
    h = BtRequestSigner(stranger).headers(path="/extract", body=b"{}", receiver=miner.ss58_address)
    with pytest.raises(AuthFailed):
        v.verify(h, b"{}", path="/extract")
    h = BtRequestSigner(vali).headers(path="/extract", body=b"{}", receiver=miner.ss58_address)
    with pytest.raises(AuthFailed):
        v.verify(h, b"{ }", path="/extract")
    h = BtRequestSigner(vali).headers(path="/extract", body=b"{}", receiver=miner.ss58_address)
    with pytest.raises(AuthFailed):
        v.verify(h, b"{}", path="/other")


def test_empty_trust_is_fail_closed(keys):
    v = BtRequestVerifier(keys["Bob"].ss58_address, [])
    h = BtRequestSigner(keys["Alice"]).headers(path="/extract", body=b"{}",
                                               receiver=keys["Bob"].ss58_address)
    with pytest.raises(AuthFailed):
        v.verify(h, b"{}", path="/extract")


def test_set_trusted_updates(keys):
    v = BtRequestVerifier(keys["Bob"].ss58_address, [])
    v.set_trusted([keys["Alice"].ss58_address])
    assert v.trusted == frozenset({keys["Alice"].ss58_address})
    h = BtRequestSigner(keys["Alice"]).headers(path="/extract", body=b"{}",
                                               receiver=keys["Bob"].ss58_address)
    assert v.verify(h, b"{}", path="/extract") == keys["Alice"].ss58_address


def test_revocation(keys):
    alice, bob, dave = keys["Alice"], keys["Bob"], keys["Dave"]
    signer = BtRequestSigner(alice)
    v = BtRequestVerifier(bob.ss58_address, [alice.ss58_address])

    def fresh():
        return signer.headers(path="/extract", body=b"{}", receiver=bob.ss58_address)

    assert v.verify(fresh(), b"{}", path="/extract") == alice.ss58_address
    v.set_trusted([])
    with pytest.raises(AuthFailed):
        v.verify(fresh(), b"{}", path="/extract")
    v.set_trusted([alice.ss58_address])
    assert v.verify(fresh(), b"{}", path="/extract") == alice.ss58_address
    v.set_trusted([dave.ss58_address])
    with pytest.raises(AuthFailed):
        v.verify(fresh(), b"{}", path="/extract")


def test_header_precheck_accepts_real_sdk_headers(keys):
    """Review I7: the pre-body check must never refuse what the SDK would accept."""
    vali, miner, stranger = keys["Alice"], keys["Bob"], keys["Dave"]
    v = BtRequestVerifier(miner.ss58_address, [vali.ss58_address])
    h = BtRequestSigner(vali).headers(path="/extract", body=b"{}", receiver=miner.ss58_address)
    assert v.claimed_sender(h) == vali.ss58_address
    assert v.claimed_sender({k.lower(): x for k, x in h.items()}) == vali.ss58_address
    h2 = BtRequestSigner(stranger).headers(path="/extract", body=b"{}",
                                           receiver=miner.ss58_address)
    with pytest.raises(AuthFailed):
        v.claimed_sender(h2)
