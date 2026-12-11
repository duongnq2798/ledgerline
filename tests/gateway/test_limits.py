import json
import os

import pytest

from ledgerline.gateway.limits import KEY_RE, IpLimiter, KeyStore, UsageLedger, key_id, new_key


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_ip_limit_is_a_sliding_hour_per_address():
    c = Clock()
    lim = IpLimiter(3, clock=c)
    assert [lim.allow("1.2.3.4") for _ in range(4)] == [True, True, True, False]
    assert lim.allow("5.6.7.8")  # another address has its own window
    c.t += 3599
    assert not lim.allow("1.2.3.4")
    c.t += 2  # the first three are now more than an hour old
    assert lim.allow("1.2.3.4")


def test_ip_limiter_memory_is_bounded():
    lim = IpLimiter(1, max_ips=2, clock=Clock())
    for ip in ("a", "b", "c"):
        assert lim.allow(ip)
    assert len(lim._hits) == 2 and "a" not in lim._hits


def test_daily_cap_counts_every_miner_call_and_persists(tmp_path):
    p = tmp_path / "usage.json"
    day = ["2026-12-12"]
    led = UsageLedger(p, 3, today=lambda: day[0])
    assert led.try_call(first=True) == "" and led.try_call(first=False) == ""  # a fallback
    assert led.remaining() == 1
    again = UsageLedger(p, 3, today=lambda: day[0])  # a restart keeps the day's count
    assert again.try_call(first=True) == "" and again.try_call(first=True) == "daily_cap"
    assert json.loads(p.read_text()) == {"calls": 3, "day": "2026-12-12", "keys": {}}
    day[0] = "2026-12-13"  # a new UTC day starts at zero
    assert again.remaining() == 3 and again.try_call(first=True) == ""
    if os.name != "nt":
        assert p.stat().st_mode & 0o777 == 0o600


def test_key_quota_counts_requests_not_fallbacks(tmp_path):
    led = UsageLedger(tmp_path / "usage.json", 100, today=lambda: "2026-12-12")
    assert led.try_call(first=True, key_id="k1", key_quota=2) == ""
    assert led.try_call(first=False, key_id="k1", key_quota=2) == ""  # same request
    assert led.try_call(first=True, key_id="k1", key_quota=2) == ""
    assert led.try_call(first=True, key_id="k1", key_quota=2) == "key_quota"
    assert led.key_used("k1") == 2 and led.remaining() == 97
    assert led.try_call(first=True, key_id="k2", key_quota=2) == ""


def test_keys_are_stored_hashed_and_shown_once(tmp_path):
    store = KeyStore(tmp_path / "gw" / "keys.json")
    key, kid = store.add("judge 1", 20)
    assert KEY_RE.fullmatch(key) and kid == key_id(key)
    text = (tmp_path / "gw" / "keys.json").read_text()
    assert key not in text and key[4:] not in text  # only the sha256
    e = store.lookup(key)
    assert (e.id, e.label, e.daily) == (kid, "judge 1", 20)
    assert store.lookup(new_key()) is None and store.lookup("llk_short") is None
    assert store.lookup(key[:-1] + ("A" if key[-1] != "A" else "B")) is None
    if os.name != "nt":
        assert (tmp_path / "gw" / "keys.json").stat().st_mode & 0o777 == 0o600


def test_a_revoked_key_stops_working_without_a_restart(tmp_path):
    path = tmp_path / "keys.json"
    running = KeyStore(path)  # the gateway's store
    key, kid = KeyStore(path).add("x", 5)  # `ledgerline gateway-key new`, another process
    assert running.lookup(key) is not None
    assert KeyStore(path).revoke(kid) and not KeyStore(path).revoke(kid)
    assert running.lookup(key) is None
    assert [e.id for e in running.entries()] == []


@pytest.mark.parametrize("label,daily", [("", 5), ("a" * 65, 5), ("bad\nlabel", 5), ("ok", 0)])
def test_key_labels_and_quotas_are_validated(tmp_path, label, daily):
    with pytest.raises(ValueError):
        KeyStore(tmp_path / "keys.json").add(label, daily)
