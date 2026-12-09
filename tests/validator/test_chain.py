# tests/validator/test_chain.py
from types import SimpleNamespace as NS

import pytest

from ledgerline.validator.chain import (
    ChainFailure,
    ChainRejected,
    ChainUnavailable,
    Neuron,
    Pulse,
    Receipt,
    _wrap,
    commitment_info,
    hyper_from,
    neuron_from,
    parse_pulse,
    parse_pulse_full,
    receipt_from,
)
from ledgerline.validator.fakechain import FakeChain

HP = {"tempo": 360, "max_weights_limit": 65535, "min_allowed_weights": 1, "weights_version": 0,
      "commit_reveal_period": 2, "commit_reveal_weights_enabled": True, "kappa": 32767}


def test_neuron_from_metagraph_object():
    n = neuron_from(NS(uid=3, hotkey="hk", coldkey="ck", axon="1.2.3.4:8091",
                       validator_permit=False, total_stake=NS(rao=2_500_000_000)))
    assert n == Neuron(3, "hk", "ck", "1.2.3.4:8091", False, 2.5)


def test_parse_pulse():
    r = "0x" + "ab" * 32
    assert parse_pulse({"round": 5, "randomness": r, "signature": "0x" + "00" * 48}) == bytes.fromhex("ab" * 32)
    assert parse_pulse({"round": 5, "randomness": bytes(32)}) == bytes(32)
    assert parse_pulse(None) is None
    with pytest.raises(ValueError):
        parse_pulse({"round": 5, "randomness": "0x1234"})
    with pytest.raises(ValueError):
        parse_pulse({"round": 5})


def test_commitment_info():
    info = commitment_info([("Sha256", bytes(32)), ("Raw", b"ll1;" + bytes(20)), ("Sha256", b"\x01" * 32)])
    assert info == {"fields": [{"Sha256": bytes(32)}, {"Raw24": b"ll1;" + bytes(20)},
                               {"Sha256": b"\x01" * 32}]}
    with pytest.raises(ValueError):
        commitment_info([("Sha256", b"\x00")])
    with pytest.raises(ValueError):
        commitment_info([("Raw", bytes(129))])
    with pytest.raises(ValueError):
        commitment_info([("Sha256", bytes(32))] * 4)
    with pytest.raises(ValueError):
        commitment_info([("Blake", bytes(32))])


def test_hyper_from_and_receipt():
    h = hyper_from(HP)
    assert (h.tempo, h.min_allowed_weights, h.commit_reveal_period, h.commit_reveal_enabled) == (360, 1, 2, True)
    with pytest.raises(ValueError):
        hyper_from({"tempo": 360})
    assert receipt_from(NS(block_hash="0xab", extrinsic_id="10-0002")) == Receipt("0xab", "10-0002")
    assert Receipt("0xab", "10-0002").to_dict() == {"block_hash": "0xab", "extrinsic_id": "10-0002",
                                                    "block": 10}
    assert Receipt(None, None).block is None and Receipt("0x", "x-1").block is None


def test_parse_pulse_full_keeps_signature():
    sig = "0x" + "cd" * 48
    p = parse_pulse_full({"round": 5, "randomness": "0x" + "ab" * 32, "signature": sig})
    assert p == Pulse(bytes.fromhex("ab" * 32), bytes.fromhex("cd" * 48))
    # the signature is evidence only: a missing or malformed one never fails the round
    assert parse_pulse_full({"round": 5, "randomness": bytes(32)}).signature is None
    bad = {"round": 5, "randomness": bytes(32), "signature": "0xzz"}
    assert parse_pulse_full(bad).signature is None
    assert parse_pulse_full(None) is None


def test_fake_chain_behaviour():
    c = FakeChain([Neuron(1, "m1", "c1", "1.2.3.4:1", False, 0.0)], drand_round=100, block=50)
    assert c.drand_randomness(100) is not None and c.drand_randomness(101) is None
    c.advance(400)
    assert c.drand_last_round() == 500 and c.block() == 150
    assert c.snapshot().by_hotkey()["m1"].uid == 1
    r = c.commit([("Sha256", bytes(32))])
    assert c.commits[-1][1] == [("Sha256", bytes(32))] and r.extrinsic_id
    c.fail_weights = 1
    with pytest.raises(ConnectionError):
        c.set_weights([1], [1.0], 0)
    c.set_weights([1], [1.0], 0)
    assert c.weights[-1][1:] == ([1], [1.0], 0)


def _fc(**kw):
    return FakeChain([Neuron(1, "m1", "c1", None, False, 0.0)], **kw)


@pytest.mark.parametrize("uids,ws", [([1, 2], [1.0]), ([1], [-1.0]), ([1], [float("nan")]),
                                     ([1], [float("inf")]), ([1, 1], [1.0, 1.0]), ([1], [0.0])])
def test_fake_set_weights_rejects(uids, ws):
    c = _fc()
    with pytest.raises(ChainRejected):
        c.set_weights(uids, ws, 0)
    assert c.weights == []


def test_fake_set_weights_min_allowed_and_rate_limit():
    c = _fc(min_allowed_weights=2, weights_rate_limit=10)
    with pytest.raises(ChainRejected):
        c.set_weights([1], [1.0], 0)
    c2 = _fc(weights_rate_limit=10)
    c2.set_weights([1], [1.0], 0)
    with pytest.raises(ChainRejected, match="RATE_LIMITED"):
        c2.set_weights([1], [1.0], 0)
    c2.advance(40)
    c2.set_weights([1], [1.0], 0)
    assert len(c2.weights) == 2


def test_typed_failures_and_drand_floor():
    c = _fc()
    c.fail_commit = 1
    with pytest.raises(ChainUnavailable):
        c.commit([("Sha256", bytes(32))])
    assert issubclass(ChainUnavailable, ConnectionError) and issubclass(ChainRejected, ChainFailure)
    assert c.drand_randomness(0) is None


def test_wrap_maps_sdk_errors():
    class ChainError(Exception):
        code = "RATE_LIMITED"

    def raise_(e):
        def f():
            raise e
        return f

    with pytest.raises(ChainRejected, match="RATE_LIMITED"):
        _wrap(raise_(ChainError("x")))
    for e in (TimeoutError("t"), ConnectionResetError("r"), OSError("o")):
        with pytest.raises(ChainUnavailable):
            _wrap(raise_(e))


def test_neuron_from_requires_stake():
    with pytest.raises(ValueError):
        neuron_from(NS(uid=1, hotkey="h", coldkey="c", axon=None, validator_permit=False))
    with pytest.raises(ValueError):
        neuron_from(NS(uid=1, hotkey="h", coldkey="c", axon=None, validator_permit=False,
                       total_stake=NS()))


def test_snapshot_refuses_degenerate():
    from ledgerline.validator.chain import BittensorChain

    def chain_with(mg):
        c = object.__new__(BittensorChain)
        c.netuid = 1
        c._client = NS(subnets=NS(metagraph=lambda _n: mg))
        return c

    with pytest.raises(ChainFailure):
        chain_with(NS(block=1, tempo=360, neurons=[])).snapshot()
    with pytest.raises(ChainFailure):
        chain_with(NS(block=1, tempo=0, neurons=[NS()])).snapshot()
