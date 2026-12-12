import logging
import types

import pytest
from uvicorn.protocols.http.h11_impl import H11Protocol

from ledgerline import cli
from ledgerline.config import ConfigError, gateway_dir, gateway_settings
from ledgerline.gateway.accuracy import Book
from ledgerline.gateway.app import identity_problem
from ledgerline.gateway.conn import GuardedH11Protocol
from ledgerline.gateway.limits import KEY_RE, KeyStore
from ledgerline.validator.logs import publish_due, write_log

VLM = "5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau"
VLMB = "5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C"
VALI = "5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV"


def env(tmp_path, **kw):
    e = {"LEDGERLINE_WALLET_HOTKEY": "gateway",
         "LEDGERLINE_GATEWAY_TRUSTED": f"{VLM}@http://127.0.0.1:8091,{VLMB}@http://127.0.0.1:8092/",
         "LEDGERLINE_PUBLIC_DIR": str(tmp_path / "public"),
         "LEDGERLINE_GATEWAY_DIR": str(tmp_path / "gateway")}
    e.update(kw)
    return e


def test_settings_and_defaults(tmp_path):
    s = gateway_settings(env(tmp_path))
    assert s.trusted == ((VLM, "http://127.0.0.1:8091"), (VLMB, "http://127.0.0.1:8092"))
    assert (s.ip_per_hour, s.daily_calls, s.timeout_s, s.max_inflight) == (10, 200, 20.0, 2)
    assert s.keyed_reserve == 50 and s.public_url == ""
    assert gateway_settings(env(tmp_path, LEDGERLINE_GATEWAY_KEYED_RESERVE="200")).keyed_reserve \
        == 200
    assert gateway_settings(env(tmp_path, LEDGERLINE_GATEWAY_KEYED_RESERVE="0")).keyed_reserve == 0


@pytest.mark.parametrize("extra", [
    {"LEDGERLINE_GATEWAY_KEYED_RESERVE": "98765"},  # over the daily calls (200)
    {"LEDGERLINE_GATEWAY_KEYED_RESERVE": "-98765"},
    {"LEDGERLINE_GATEWAY_KEYED_RESERVE": "98.765"},
    {"LEDGERLINE_GATEWAY_DAILY_CALLS": "40"},  # the default reserve, 50, is then too big
])
def test_a_bad_keyed_reserve_names_the_variable_not_the_value(tmp_path, extra):
    with pytest.raises(ConfigError) as e:
        gateway_settings(env(tmp_path, **extra))
    assert "LEDGERLINE_GATEWAY_KEYED_RESERVE" in str(e.value) and "98765" not in str(e.value)


@pytest.mark.parametrize("trusted", [
    "", f"{VLM}", f"{VLM}@ftp://127.0.0.1:8091", "5abc@http://127.0.0.1:8091",
    f"{VLM}@http://203.0.113.9:8091",  # clear text across the internet
    f"{VLM}@http://127.0.0.1:8091/extract", f"{VLM}@http://127.0.0.1:99999",
    f"{VLM}@http://127.0.0.1:8091,{VLM}@http://127.0.0.1:8092",
])
def test_bad_trusted_lists_are_config_errors(tmp_path, trusted):
    with pytest.raises(ConfigError, match="LEDGERLINE_GATEWAY_TRUSTED"):
        gateway_settings(env(tmp_path, LEDGERLINE_GATEWAY_TRUSTED=trusted))


def test_https_remote_miner_is_allowed(tmp_path):
    s = gateway_settings(env(tmp_path, LEDGERLINE_GATEWAY_TRUSTED=f"{VLM}@https://m.example"))
    assert s.trusted == ((VLM, "https://m.example"),)


def test_gateway_dir_is_never_inside_the_public_dir(tmp_path):
    with pytest.raises(ConfigError, match="overlap"):
        gateway_dir(env(tmp_path, LEDGERLINE_GATEWAY_DIR=str(tmp_path / "public" / "gw")))


def test_identity_guard_refuses_validator_registered_and_miner_hotkeys():
    book = Book(validator=VALI, registered=frozenset({VALI, VLM, "other"}))
    assert "validator" in identity_problem(VALI, [VLM], book)
    assert "registered" in identity_problem("other", [VLM], book)
    assert "trusted" in identity_problem(VLM, [VLM], book)
    assert identity_problem("gw-unregistered", [VLM], book) == ""


def test_gateway_key_cli_prints_the_key_once(tmp_path, monkeypatch, capsys):
    for k, v in env(tmp_path).items():
        monkeypatch.setenv(k, v)
    assert cli.main(["gateway-key", "new", "--label", "judge 1", "--daily", "7"]) == 0
    out, err = capsys.readouterr()
    key = out.strip()
    assert KEY_RE.fullmatch(key) and key not in err
    entry = KeyStore(tmp_path / "gateway" / "keys.json").lookup(key)
    assert (entry.label, entry.daily) == ("judge 1", 7)
    assert cli.main(["gateway-key", "list"]) == 0
    out, _ = capsys.readouterr()
    assert entry.id in out and "0/7 today" in out and key not in out
    assert cli.main(["gateway-key", "revoke", entry.id]) == 0
    assert cli.main(["gateway-key", "revoke", entry.id]) == 1
    assert cli.main(["gateway-key", "new", "--label", "bad\tlabel"]) == 2


@pytest.mark.parametrize("argv", [["new", "--label", "x"], ["list"], ["revoke", "abc"]])
def test_gateway_key_cli_malformed_store_is_one_line_exit_2(tmp_path, monkeypatch, capsys, argv):
    for k, v in env(tmp_path).items():
        monkeypatch.setenv(k, v)
    (tmp_path / "gateway").mkdir()
    secret = "ab" * 32  # looks like a key hash: it must never be echoed
    (tmp_path / "gateway" / "keys.json").write_text('{"keys": {"x": {"sha256": "' + secret + '"')
    assert cli.main(["gateway-key", *argv]) == 2
    out, err = capsys.readouterr()
    assert out == "" and secret not in err and "Traceback" not in err
    assert len(err.strip().splitlines()) == 1 and "keys.json" in err


def test_cmd_gateway_wires_settings_and_refuses_the_validator_hotkey(tmp_path, monkeypatch):
    for k, v in env(tmp_path, LEDGERLINE_PUBLIC_URL="http://203.0.113.7:8100").items():
        monkeypatch.setenv(k, v)
    hotkey = types.SimpleNamespace(ss58_address="5" + "G" * 47)
    monkeypatch.setattr(cli, "_wallet", lambda ws: types.SimpleNamespace(hotkey=hotkey))
    ran = {}
    import uvicorn
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: ran.update(app=app, **kw))
    assert cli.main(["gateway"]) == 0
    assert (ran["host"], ran["port"], ran["access_log"], ran["proxy_headers"]) == (
        "127.0.0.1", 8101, False, False)
    assert (ran["server_header"], ran["limit_concurrency"], ran["timeout_keep_alive"],
            ran["workers"]) == (False, 256, 5, 1)
    assert (ran["http"], ran["ws"]) == (GuardedH11Protocol, "none")
    assert issubclass(ran["http"], H11Protocol)
    assert (tmp_path / "gateway").is_dir()
    # A published round names this hotkey as the validator: the gateway must not start.
    log = {"version": "ll-round/3", "round": 1, "end_block": 100, "formula": "v4-syn-llr",
           "validator": {"hotkey": hotkey.ss58_address, "uid": 0},
           "registered": [hotkey.ss58_address], "docs": [], "miners": [], "skills": {},
           "post_state": {"miners": {}}}
    write_log(tmp_path / "rounds", log)
    publish_due(tmp_path / "rounds", tmp_path / "public", current_block=10**9, tempo=10)
    ran.clear()
    assert cli.main(["gateway"]) == 2 and ran == {}


def test_cmd_gateway_warns_when_no_published_round_backs_the_identity_guard(tmp_path,
                                                                           monkeypatch, caplog):
    for k, v in env(tmp_path).items():
        monkeypatch.setenv(k, v)
    hotkey = types.SimpleNamespace(ss58_address="5" + "G" * 47)
    monkeypatch.setattr(cli, "_wallet", lambda ws: types.SimpleNamespace(hotkey=hotkey))
    import uvicorn
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: None)
    caplog.set_level(logging.INFO)

    def guard_warnings():
        return [r for r in caplog.records
                if r.levelno == logging.WARNING and "identity guard" in r.getMessage()]

    assert cli.main(["gateway"]) == 0  # nothing published: it starts, and says so
    assert len(guard_warnings()) == 1
    log = {"version": "ll-round/3", "round": 1, "end_block": 100, "formula": "v4-syn-llr",
           "validator": {"hotkey": VALI, "uid": 0}, "registered": [VALI, VLM], "docs": [],
           "miners": [], "skills": {}, "post_state": {"miners": {}}}
    write_log(tmp_path / "rounds", log)
    publish_due(tmp_path / "rounds", tmp_path / "public", current_block=10**9, tempo=10)
    caplog.clear()
    assert cli.main(["gateway"]) == 0  # a round to check against: no warning
    assert guard_warnings() == []
