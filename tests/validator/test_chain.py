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


def test_parse_weights_row():
    from ledgerline.validator.chain import parse_weights_row

    assert parse_weights_row(None) == {} and parse_weights_row([]) == {}
    assert parse_weights_row([(2, 65535), [3, 12]]) == {2: 65535, 3: 12}
    for bad in ("x", [(1,)], [(1, 70000)], [(-1, 5)], [(True, 5)], [(1.0, 5)]):
        with pytest.raises(ValueError):
            parse_weights_row(bad)


def test_fake_chain_weights_row_and_quicknet_randomness():
    import hashlib

    c = FakeChain([Neuron(2, "m2", "c2", None, False, 0.0), Neuron(3, "m3", "c3", None, False,
                                                                     0.0)])
    assert c.weights_row(1) == {}
    c.set_weights([2, 3], [0.75, 0.25], 0)
    assert c.weights_row(1) == {2: 65535, 3: 21845}
    p = c.drand_pulse(5)
    assert p.randomness == hashlib.sha256(p.signature).digest() == c.drand_randomness(5)


def test_parse_commitment():
    from ledgerline.validator.chain import Commitment, parse_commitment

    s0, sched = bytes(range(32)), b"ll1;" + bytes(20)
    want = Commitment(7, (("Sha256", s0), ("Raw", sched), ("Sha256", bytes(32))))
    as_hex = {"block": 7, "deposit": 0, "info": {"fields": [
        {"Sha256": "0x" + s0.hex()}, {"Raw24": "0x" + sched.hex()}, {"Sha256": "0x" + "00" * 32}]}}
    assert parse_commitment(as_hex) == want
    as_bytes = {"block": 7, "info": {"fields": [[
        {"Sha256": s0}, {"Raw24": list(sched)}, {"Sha256": bytes(32)}]]}}  # wrapped once more
    assert parse_commitment(as_bytes) == want
    assert parse_commitment(None) is None
    for bad in ("x", {"block": 7}, {"block": True, "info": as_hex["info"]},
                {"block": 7, "info": {"fields": []}},
                {"block": 7, "info": {"fields": [{"Sha256": "0x00"}]}},  # not 32 bytes
                {"block": 7, "info": {"fields": [{"Raw5": "0x" + sched.hex()}]}},  # N != len
                {"block": 7, "info": {"fields": [{"Sha256": s0, "Raw1": b"x"}]}},
                {"block": 7, "info": {"fields": [{"Sha256": s0.hex()}]}},  # hex without 0x
                {"block": 7, "info": {"fields": [{"TimelockEncrypted": b"x"}]}}):
        with pytest.raises(ValueError):
            parse_commitment(bad)


def test_fake_chain_commitment_is_the_latest_commit_of_its_committer():
    c = _fc()
    assert c.commitment("vali") is None
    c.commit([("Sha256", bytes(32))])
    c.advance(400)
    c.commit([("Sha256", b"\x01" * 32), ("Raw", b"ll1;")])
    got = c.commitment("vali")
    assert got.block == c.block() and got.fields == (("Sha256", b"\x01" * 32), ("Raw", b"ll1;"))
    c.committer = "vali"
    assert c.commitment("vali") == got and c.commitment("someone-else") is None


# -- Review T7 L76: _wrap's negative paths -----------------------------------------------------


def _raiser(e):
    def f():
        raise e
    return f


def test_wrap_leaves_other_errors_alone():
    """Only classes named exactly ChainError or BittensorError (anywhere in the MRO) map to
    ChainRejected. Everything else, including look-alike names, propagates unchanged."""
    class MyChainError(Exception):
        code = "RATE_LIMITED"

    class ChainErrorLike(Exception):
        pass

    for e in (ValueError("v"), KeyError("k"), LookupError("l"), MyChainError("m"),
              ChainErrorLike("c")):
        with pytest.raises(type(e)) as got:
            _wrap(_raiser(e))
        assert got.value is e
    with pytest.raises(KeyboardInterrupt):
        _wrap(_raiser(KeyboardInterrupt()))
    assert _wrap(lambda: 5) == 5


def test_wrap_matches_names_through_the_mro_and_keeps_the_cause():
    class BittensorError(Exception):
        pass

    class ExtrinsicFailed(BittensorError):  # a subclass the SDK might raise
        pass

    class ChainError(Exception):
        code = None

    e = ExtrinsicFailed("NotRegistered")
    with pytest.raises(ChainRejected, match="NotRegistered") as got:
        _wrap(_raiser(e))
    assert got.value.__cause__ is e
    with pytest.raises(ChainRejected, match="no code"):  # code None: the message instead
        _wrap(_raiser(ChainError("no code")))


def test_wrap_passes_typed_failures_through_and_names_empty_os_errors():
    mine = ChainRejected("mine")
    with pytest.raises(ChainRejected) as got:
        _wrap(_raiser(mine))
    assert got.value is mine
    with pytest.raises(ChainUnavailable, match="ConnectionRefusedError"):
        _wrap(_raiser(ConnectionRefusedError()))


def test_balance_and_burn_are_read_in_rao():
    from ledgerline.validator.chain import BittensorChain

    c = object.__new__(BittensorChain)
    c.netuid = 697
    c._client = NS(balances=NS(get=lambda a: NS(rao=5 if a == "5C" else 0)),
                   subnets=NS(burn=lambda n: NS(rao=500_000 if n == 697 else 0)))
    assert (c.balance_rao("5C"), c.burn_rao()) == (5, 500_000)
    c._client = NS(balances=NS(get=lambda _a: _raiser(ConnectionError("down"))()))
    with pytest.raises(ChainUnavailable):
        c.balance_rao("5C")
