import json
import logging
import os
import threading

import pytest

from ledgerline.gateway import limits
from ledgerline.gateway.limits import (
    KEY_RE,
    IpLimiter,
    KeyStore,
    KeyStoreError,
    UsageLedger,
    key_id,
    new_key,
)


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


def test_anonymous_calls_stop_at_the_share_and_keyed_ones_use_the_reserve(tmp_path):
    led = UsageLedger(tmp_path / "usage.json", 200, keyed_reserve=50,
                      today=lambda: "2026-12-12")
    assert [led.try_call(first=True) for _ in range(151)] == [""] * 150 + ["anon_share"]
    assert led.remaining() == 50 and led.remaining(keyed=False) == 0
    assert led.try_call(first=False) == "anon_share"  # an anonymous fallback too
    assert led.try_call(first=True, key_id="judge", key_quota=100) == ""  # keys still work
    out = [led.try_call(first=True, key_id=f"k{n}", key_quota=100) for n in range(60)]
    assert out == [""] * 49 + ["daily_cap"] * 11
    assert led.calls == 200 and led.remaining() == 0  # spend never passes daily_calls
    assert led.try_call(first=True) == "daily_cap"


@pytest.mark.parametrize("reserve", [-1, 201])
def test_the_keyed_reserve_is_within_the_daily_cap(tmp_path, reserve):
    with pytest.raises(ValueError, match="keyed_reserve"):
        UsageLedger(tmp_path / "usage.json", 200, keyed_reserve=reserve)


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


@pytest.mark.parametrize("text", ["{{", "[]", '{"keys": []}', '{"keys": {"a": 1}}',
                                  '{"keys": {"a": {"sha256": "x"}}}',
                                  json.dumps({"keys": {"a": {"sha256": "é" * 64, "label": "l",
                                                             "created": "c", "daily": 1}}})])
def test_a_malformed_keys_file_raises_one_typed_error(tmp_path, text):
    p = tmp_path / "keys.json"
    p.write_text(text)
    store = KeyStore(p)
    for call in (lambda: store.lookup(new_key()), store.entries, lambda: store.add("x", 1),
                 lambda: store.revoke("abc")):
        with pytest.raises(KeyStoreError) as ei:
            call()
        assert "keys.json" in str(ei.value)
    p.unlink()  # a missing file still means no keys
    assert store.entries() == [] and store.lookup(new_key()) is None


@pytest.mark.parametrize("text", ["{{", "[]", '{"day": "2026-12-12", "calls": "x", "keys": {}}',
                                  '{"day": "2026-12-12", "calls": 1, "keys": []}'])
def test_a_malformed_usage_file_fails_closed_until_the_next_day(tmp_path, caplog, text):
    p = tmp_path / "usage.json"
    p.write_text(text)
    day = ["2026-12-12"]
    with caplog.at_level(logging.ERROR):
        led = UsageLedger(p, 3, today=lambda: day[0])
    assert "usage.json" in caplog.text
    assert led.remaining() == 0 and led.try_call(first=True) == "daily_cap"
    day[0] = "2026-12-13"
    assert led.remaining() == 3 and led.try_call(first=True) == ""


def test_a_failed_save_is_logged_and_the_call_still_counts(tmp_path, monkeypatch, caplog):
    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(limits, "atomic_write", boom)
    led = UsageLedger(tmp_path / "usage.json", 1, today=lambda: "2026-12-12")
    with caplog.at_level(logging.ERROR):
        assert led.try_call(first=True) == ""
    assert "usage.json" in caplog.text
    assert led.try_call(first=True) == "daily_cap"  # the in-process cap still binds


def test_ip_limiter_is_exact_under_threads():
    lim = IpLimiter(10, clock=Clock())
    allowed = []

    def hammer():
        allowed.extend(lim.allow("same-ip") for _ in range(20))

    threads = [threading.Thread(target=hammer) for _ in range(16)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert len(allowed) == 320 and sum(allowed) == 10
