from ledgerline.miner.auth import Authorizer
from ledgerline.validator.chain import Neuron


def n(hk, permit, stake):
    return Neuron(1, hk, "ck", None, permit, stake)


def test_allowlist_only():
    a = Authorizer(["vali"])
    a.update([n("other", True, 1e9)])
    assert a.allowed("vali") and not a.allowed("other")
    assert a.trusted() == frozenset({"vali"})


def test_permit_and_stake_mode():
    a = Authorizer(["owner"], min_stake=100.0)
    a.update([n("big", True, 500.0), n("small", True, 5.0), n("noperm", False, 9e9)])
    assert a.allowed("owner") and a.allowed("big")
    assert not a.allowed("small") and not a.allowed("noperm")
    assert a.trusted() == frozenset({"owner", "big", "small", "noperm"})
    a.update([n("small", True, 5.0)])  # deregistered "big" loses access
    assert not a.allowed("big")
