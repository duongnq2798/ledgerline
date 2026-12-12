import os
import threading
import urllib.error
import urllib.request

import pytest

from ledgerline.cli import check_public_dir, main, make_public_server
from ledgerline.config import ConfigError
from ledgerline.miner.backends import BACKENDS, make_backend


def test_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--help"])
    assert e.value.code == 0
    assert "validator" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["random", "prior", "oversize"])
def test_make_backend_adversarial(name):
    assert make_backend(name, {}).name == name


def test_make_backend_proxy_and_unknown():
    env = {"LEDGERLINE_UPSTREAM_URL": "http://1.2.3.4:8091",
           "LEDGERLINE_UPSTREAM_HOTKEY": "5" + "U" * 47}

    class S:
        hotkey = "me"

        def headers(self, **k):
            return {}

    assert make_backend("perturb", env, S()).mode == "perturb"
    assert make_backend("copy", env, S()).mode == "copy"
    noisy = make_backend("noisy", env, S())
    assert noisy.mode == "noisy" and noisy.name == "noisy"
    assert noisy.upstream_url == "http://1.2.3.4:8091"
    with pytest.raises(ConfigError, match="LEDGERLINE_UPSTREAM_URL"):
        make_backend("noisy", {**env, "LEDGERLINE_UPSTREAM_URL": "javascript:x"}, S())
    with pytest.raises(ValueError, match="unknown backend"):
        make_backend("gpt", {})
    with pytest.raises(ConfigError, match="LEDGERLINE_UPSTREAM_URL"):
        make_backend("copy", {**env, "LEDGERLINE_UPSTREAM_URL": "javascript:x"}, S())
    assert set(BACKENDS) >= {"vlm", "vlm-b", "baseline", "copy", "noisy"}


def test_make_backend_vlm_names_and_hides_key():
    env = {"LEDGERLINE_VLM_BASE_URL": "https://x/v1", "LEDGERLINE_VLM_MODEL": "m",
           "LEDGERLINE_VLM_API_KEY": "sk-secret"}
    b = make_backend("vlm-b", env)
    assert b.name == "vlm-b" and b.cfg.prompt_variant == "b"
    assert make_backend("vlm", env).name == "vlm"
    assert type(make_backend("vlm", env)).__name__ == "VlmBackend"


def test_make_backend_vlm_anthropic_provider():
    env = {"LEDGERLINE_VLM_PROVIDER": "anthropic", "LEDGERLINE_VLM_MODEL": "claude-haiku-5-5",
           "LEDGERLINE_VLM_API_KEY": "sk-ant-secret"}
    a = make_backend("vlm", env)
    assert type(a).__name__ == "ClaudeBackend" and a.name == "vlm"
    assert a.cfg.prompt_variant == "a" and a.cfg.effort == "low"
    b = make_backend("vlm-b", env)
    assert type(b).__name__ == "ClaudeBackend" and b.name == "vlm-b"
    assert b.cfg.prompt_variant == "b"


def test_config_error_exits_2_without_printing_env(monkeypatch, capsys):
    for k in list(os.environ):
        if k.startswith("LEDGERLINE_"):
            monkeypatch.delenv(k)
    monkeypatch.setenv("LEDGERLINE_VLM_API_KEY", "sk-never-print")
    assert main(["miner", "--backend", "random"]) == 2
    err = capsys.readouterr().err
    assert "LEDGERLINE_ALLOWLIST" in err and "sk-never-print" not in err


def _serve(directory):
    srv = make_public_server(directory, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _status(url):
    try:
        return urllib.request.urlopen(url).status
    except urllib.error.HTTPError as e:
        return e.code


def test_public_server_serves_files_only(tmp_path):
    (tmp_path / "leaderboard.json").write_text('{"round": 1}')
    (tmp_path / "rounds").mkdir()
    srv, base = _serve(tmp_path)
    try:
        assert urllib.request.urlopen(base + "/leaderboard.json").read() == b'{"round": 1}'
        for path in ("/rounds/", "/../pyproject.toml"):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(base + path)
            assert e.value.code == 404
    finally:
        srv.shutdown()


def test_public_server_blocks_traversal_and_symlinks(tmp_path):
    root = tmp_path / "pub"
    root.mkdir()
    (root / "ok.json").write_text("{}")
    (tmp_path / "secret.txt").write_text("top secret")
    link = root / "escape.txt"
    try:
        link.symlink_to(tmp_path / "secret.txt")
    except (OSError, NotImplementedError):
        link = None  # symlinks need privileges on Windows
    srv, base = _serve(root)
    try:
        assert _status(base + "/ok.json") == 200
        paths = ["/%2e%2e/secret.txt", "/..%2fsecret.txt", "/%2e%2e%2fsecret.txt",
                 "/foo/..%2f..%2fsecret.txt", "//etc/passwd", "/..%5csecret.txt",
                 "/C:/Windows/win.ini", "/%2e%2e/%2e%2e/pyproject.toml", "/%00", "/ok.json%00.txt"]
        if link is not None:
            paths.append("/escape.txt")
        for p in paths:
            assert _status(base + p) in (404, 400), p
    finally:
        srv.shutdown()


def test_public_server_binds_given_host(tmp_path):
    srv = make_public_server(tmp_path, "127.0.0.1", 0)
    try:
        assert srv.server_address[0] == "127.0.0.1"
    finally:
        srv.server_close()


def test_public_server_hides_dotfiles_and_odd_suffixes(tmp_path):
    (tmp_path / "ok.json").write_text("{}")
    (tmp_path / "x.gz").write_bytes(b"z")
    (tmp_path / ".env").write_text("LEDGERLINE_VLM_API_KEY=sk-x")
    (tmp_path / "key.pem").write_text("k")
    (tmp_path / "noext").write_text("n")
    (tmp_path / ".hid").mkdir()
    (tmp_path / ".hid" / "a.json").write_text("{}")
    srv, base = _serve(tmp_path)
    try:
        assert _status(base + "/ok.json") == 200 and _status(base + "/x.gz") == 200
        for p in ("/.env", "/key.pem", "/noext", "/.hid/a.json", "/%2eenv", "/.hid%2fa.json"):
            assert _status(base + p) == 404, p
        r = urllib.request.urlopen(base + "/ok.json")
        assert r.headers["Server"] == "ledgerline"
    finally:
        srv.shutdown()


def test_public_server_has_idle_timeout(tmp_path):
    srv = make_public_server(tmp_path, "127.0.0.1", 0)
    try:
        assert srv.RequestHandlerClass.func.timeout == 15
    finally:
        srv.server_close()


def test_check_public_dir_refusals(tmp_path):
    env = {"LEDGERLINE_DATA_DIR": str(tmp_path / "data"),
           "LEDGERLINE_WALLET_PATH": str(tmp_path / "wallets")}
    pub = tmp_path / "pub"
    pub.mkdir()
    check_public_dir(pub, env)  # fine
    for name in ("secret.bin", "state.json", "anchor.json", "anchor_commit.json"):
        (pub / name).write_text("x")
        with pytest.raises(ConfigError, match="refusing"):
            check_public_dir(pub, env)
        (pub / name).unlink()
    (pub / "sub").mkdir()
    (pub / "sub" / "wallets").mkdir()
    with pytest.raises(ConfigError, match="refusing"):
        check_public_dir(pub, env)
    (pub / "sub" / "wallets").rmdir()
    (pub / "env").write_text("x")
    with pytest.raises(ConfigError, match="refusing"):
        check_public_dir(pub, env)
    (pub / "env").unlink()
    # equal to, or an ancestor of, the data / wallet dirs
    for d in (tmp_path / "data", tmp_path):
        d.mkdir(exist_ok=True)
        with pytest.raises(ConfigError, match="overlaps"):
            check_public_dir(d, env)


def test_serve_public_refuses_and_exits_2(tmp_path, monkeypatch, capsys):
    (tmp_path / "secret.bin").write_text("x")
    assert main(["serve-public", "--dir", str(tmp_path), "--port", "8099"]) == 2
    assert "refusing" in capsys.readouterr().err


def test_serve_public_port_range():
    for bad in ("0", "70000", "x"):
        with pytest.raises(SystemExit):
            main(["serve-public", "--port", bad])


def test_errors_map_to_exit_1_and_traceback_switch(monkeypatch, capsys):
    from ledgerline import cli

    def boom(args):
        raise KeyError("k")

    monkeypatch.setattr(cli, "cmd_chain_info", boom)
    # build_parser captured the old function via set_defaults at build time; patch via parser
    monkeypatch.setattr(cli, "build_parser", lambda: _parser_with(boom))
    assert main(["chain-info"]) == 1
    assert "KeyError" in capsys.readouterr().err
    monkeypatch.setenv("LEDGERLINE_TRACEBACK", "1")
    with pytest.raises(KeyError):
        main(["chain-info"])


def _parser_with(fn):
    import argparse

    p = argparse.ArgumentParser()
    p.add_subparsers(dest="cmd", required=True).add_parser("chain-info").set_defaults(fn=fn)
    return p


def test_code_sha_from_deploy_file_git_or_unknown(tmp_path):
    from ledgerline import cli

    sha = "0123456789abcdef0123456789abcdef01234567"
    f = tmp_path / "DEPLOYED_SHA"
    f.write_text(sha + "\n")
    assert cli.code_sha(f) == sha
    f.write_text("not-a-sha")
    assert cli.code_sha(f) == "unknown"
    assert cli.code_sha(tmp_path / "missing") == "unknown"
    got = cli.code_sha(None)  # this test runs from a git checkout
    assert got == "unknown" or (len(got.removesuffix("-dirty")) == 40)


def test_validator_settings_code_sha_file():
    from ledgerline.config import validator_settings

    env = {"LEDGERLINE_WALLET_HOTKEY": "v", "LEDGERLINE_NETUID": "1"}
    assert validator_settings(env).code_sha_file is None
    s = validator_settings({**env, "LEDGERLINE_CODE_SHA_FILE": "/x/DEPLOYED_SHA"})
    assert s.code_sha_file is not None and s.code_sha_file.name == "DEPLOYED_SHA"


def test_stuck_validator_exits_1(monkeypatch, capsys):
    from ledgerline import cli
    from ledgerline.validator.loop import JournalError, ValidatorStuck

    for exc, code in ((ValidatorStuck("10 consecutive failed polls"), 1),
                      (JournalError("pending-3.json"), 3)):
        def boom(args, exc=exc):
            raise exc

        monkeypatch.setattr(cli, "build_parser", lambda boom=boom: _parser_with(boom))
        assert main(["chain-info"]) == code
        assert type(exc).__name__ in capsys.readouterr().err


def test_corrupt_journal_has_its_own_exit_code_and_others_do_not(monkeypatch, capsys):
    """Review N2: only JournalError is not restarted by supervisord (exitcodes=0,3)."""
    from ledgerline import cli
    from ledgerline.validator.chain import ChainFailure
    from ledgerline.validator.loop import JournalError
    from ledgerline.validator.randomness import ChainExhausted

    assert cli.EXIT_JOURNAL == 3
    codes = {}
    for exc in (JournalError("j"), ChainFailure("rpc"), ChainExhausted("x"), ValueError("v")):
        def boom(args, exc=exc):
            raise exc

        monkeypatch.setattr(cli, "build_parser", lambda boom=boom: _parser_with(boom))
        codes[type(exc).__name__] = main(["chain-info"])
    assert "re-initialise" in capsys.readouterr().err
    assert codes == {"JournalError": 3, "ChainFailure": 1, "ChainExhausted": 3, "ValueError": 1}


def test_max_failures_setting():
    from ledgerline.config import validator_settings

    env = {"LEDGERLINE_WALLET_HOTKEY": "v", "LEDGERLINE_NETUID": "1"}
    assert validator_settings(env).max_failures == 10
    assert validator_settings({**env, "LEDGERLINE_MAX_FAILURES": "3"}).max_failures == 3
    for bad in ("0", "-1", "x"):
        with pytest.raises(ConfigError, match="LEDGERLINE_MAX_FAILURES"):
            validator_settings({**env, "LEDGERLINE_MAX_FAILURES": bad})


def test_cmd_miner_wires_concurrency_and_server_limits(monkeypatch):
    """Reviews I6/I7: the env settings reach create_app and uvicorn (no bittensor needed)."""
    from types import SimpleNamespace

    import uvicorn

    from ledgerline import cli
    from ledgerline.miner import server
    from ledgerline.protocol import auth

    for k in list(os.environ):
        if k.startswith("LEDGERLINE_"):
            monkeypatch.delenv(k)
    monkeypatch.setenv("LEDGERLINE_WALLET_HOTKEY", "m")
    monkeypatch.setenv("LEDGERLINE_ALLOWLIST", "5" + "U" * 47)
    monkeypatch.setenv("LEDGERLINE_MAX_CONCURRENCY", "12")
    monkeypatch.setenv("LEDGERLINE_KEEPALIVE_S", "7")
    kp = SimpleNamespace(ss58_address="5" + "M" * 47, sign=lambda m: b"s" * 64)
    monkeypatch.setattr(cli, "_wallet", lambda ws: SimpleNamespace(hotkey=kp))
    monkeypatch.setattr(auth, "BtRequestVerifier", lambda me, trusted: object())
    seen = {}

    def fake_create_app(**kw):
        seen["max_concurrency"] = kw["max_concurrency"]
        return "app"

    monkeypatch.setattr(server, "create_app", fake_create_app)
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: seen.update(app=app, **kw))
    assert main(["miner", "--backend", "random"]) == 0
    assert seen["max_concurrency"] == 12 and seen["app"] == "app"
    from ledgerline.config import DEFAULT_LIMIT_CONCURRENCY

    # the default (900, review N1) reaches uvicorn untouched
    assert seen["limit_concurrency"] == DEFAULT_LIMIT_CONCURRENCY == 900
    assert seen["timeout_keep_alive"] == 7
    assert seen["access_log"] is False


def test_wedged_renderer_exit_code_matches_main():
    from ledgerline.cli import _exit_code_for
    from ledgerline.validator.chain import ChainFailure
    from ledgerline.validator.loop import JournalError
    from ledgerline.validator.randomness import ChainExhausted

    assert _exit_code_for(JournalError("j")) == 3
    assert _exit_code_for(ChainExhausted("x")) == 3
    assert _exit_code_for(ChainFailure("rpc")) == 1
    assert _exit_code_for(None) == 1


def test_serve_public_rejects_a_crlf_env_value_and_creates_nothing(tmp_path, monkeypatch, capsys):
    """The env check runs for every subcommand, including ones reading os.environ directly."""
    target = tmp_path / "public"
    monkeypatch.setenv("LEDGERLINE_PUBLIC_DIR", str(target) + "\r")
    assert main(["serve-public"]) == 2
    assert "LEDGERLINE_PUBLIC_DIR" in capsys.readouterr().err
    assert sorted(p.name for p in tmp_path.iterdir()) == []


def _validator_env(monkeypatch, tmp_path, **extra):
    for k in list(os.environ):
        if k.startswith("LEDGERLINE_"):
            monkeypatch.delenv(k)
    monkeypatch.setenv("LEDGERLINE_WALLET_HOTKEY", "vali")
    monkeypatch.setenv("LEDGERLINE_NETUID", "1")
    monkeypatch.setenv("LEDGERLINE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LEDGERLINE_PUBLIC_DIR", str(tmp_path / "public"))
    for k, v in extra.items():
        monkeypatch.setenv(k, v)
    (tmp_path / "data").mkdir(exist_ok=True)


def _fake_parts(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from ledgerline import cli
    from ledgerline.validator.chain import Neuron
    from ledgerline.validator.fakechain import FakeChain
    from ledgerline.validator.loop import ValidatorConfig

    chain = FakeChain([Neuron(0, "owner", "ck0", None, True, 1.0)])
    chain.close = lambda: None
    cfg = ValidatorConfig(data_dir=tmp_path / "data", public_dir=tmp_path / "public")
    wallet = SimpleNamespace(hotkey=SimpleNamespace(ss58_address="5" + "V" * 47))
    monkeypatch.setattr(cli, "_validator_parts", lambda s: (wallet, chain, cfg))
    return chain, cfg


@pytest.mark.parametrize("env_delta,expected", [(None, 200), ("600", 600)])
def test_validator_init_reads_round_delta(monkeypatch, tmp_path, capsys, env_delta, expected):
    from ledgerline.validator.state import load_anchor

    extra = {} if env_delta is None else {"LEDGERLINE_ROUND_DELTA": env_delta}
    _validator_env(monkeypatch, tmp_path, **extra)
    _, cfg = _fake_parts(monkeypatch, tmp_path)
    assert main(["validator", "init"]) == 0
    assert load_anchor(cfg.anchor_path).delta == expected


def test_validator_init_rejects_bad_round_delta(monkeypatch, tmp_path, capsys):
    _validator_env(monkeypatch, tmp_path, LEDGERLINE_ROUND_DELTA="19")
    _, cfg = _fake_parts(monkeypatch, tmp_path)
    assert main(["validator", "init"]) == 2
    assert "LEDGERLINE_ROUND_DELTA" in capsys.readouterr().err
    assert not cfg.anchor_path.exists()


def test_validator_run_takes_delta_from_the_anchor_and_warns(monkeypatch, tmp_path, caplog):
    import contextlib
    from types import SimpleNamespace

    from ledgerline import cli
    from ledgerline.validator.randomness import Anchor

    _validator_env(monkeypatch, tmp_path, LEDGERLINE_ROUND_DELTA="200")
    _fake_parts(monkeypatch, tmp_path)
    ran = []
    v = SimpleNamespace(anchor=Anchor(s0=bytes(32), r_start=1, delta=600),
                        run_round=lambda: ran.append(1))

    @contextlib.contextmanager
    def session(*a, **k):
        yield v

    monkeypatch.setattr(cli, "validator_session", session)
    with caplog.at_level("WARNING"):
        assert main(["validator", "run", "--once"]) == 0
    assert ran == [1] and v.anchor.delta == 600
    assert any("LEDGERLINE_ROUND_DELTA" in r.getMessage() for r in caplog.records)
    # an out-of-range env value never stops `run`: Δ comes from the anchor
    monkeypatch.setenv("LEDGERLINE_ROUND_DELTA", "5")
    assert main(["validator", "run", "--once"]) == 0 and ran == [1, 1]


def test_validator_reinit_warns_about_delta_only_when_the_variable_is_set(monkeypatch, tmp_path,
                                                                         capsys, caplog):
    _validator_env(monkeypatch, tmp_path, LEDGERLINE_ROUND_DELTA="600")
    _fake_parts(monkeypatch, tmp_path)
    assert main(["validator", "init"]) == 0
    monkeypatch.delenv("LEDGERLINE_ROUND_DELTA")
    with caplog.at_level("WARNING"):
        assert main(["validator", "init"]) == 0
    assert not [r for r in caplog.records if "ROUND_DELTA" in r.getMessage()]
    monkeypatch.setenv("LEDGERLINE_ROUND_DELTA", "200")
    with caplog.at_level("WARNING"):
        assert main(["validator", "init"]) == 0
    assert [r for r in caplog.records if "ROUND_DELTA" in r.getMessage()]


# -- Minor 1 / review I-1: permanent start-up errors exit 2 or 3, before Chromium/OCR --------


class _NoRenderer:
    """Stands in for RenderThread: entering it means the expensive start-up was reached."""

    entered = 0

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        type(self).entered += 1
        raise AssertionError("the renderer must not start before the data dir is checked")

    def __exit__(self, *exc):
        return None


def _run_without_renderer(monkeypatch):
    from ledgerline.gen import render

    _NoRenderer.entered = 0
    monkeypatch.setattr(render, "RenderThread", _NoRenderer)


def test_validator_run_without_init_exits_3_before_the_renderer(monkeypatch, tmp_path, capsys):
    _validator_env(monkeypatch, tmp_path)
    _fake_parts(monkeypatch, tmp_path)
    _run_without_renderer(monkeypatch)
    assert main(["validator", "run"]) == 3
    assert "validator init" in capsys.readouterr().err and _NoRenderer.entered == 0


@pytest.mark.parametrize("damage", ["state", "anchor", "secret"])
def test_validator_run_data_errors_exit_3_before_the_renderer(monkeypatch, tmp_path, capsys,
                                                             damage):
    import json

    _validator_env(monkeypatch, tmp_path)
    _, cfg = _fake_parts(monkeypatch, tmp_path)
    assert main(["validator", "init"]) == 0
    if damage == "state":
        cfg.state_path.write_bytes(b"{corrupt")
    elif damage == "anchor":  # anchor.json no longer what was committed
        a = json.loads(cfg.anchor_path.read_bytes())
        a["r_start"] += 1
        cfg.anchor_path.write_text(json.dumps(a))
    else:
        cfg.secret_path.unlink()
    _run_without_renderer(monkeypatch)
    capsys.readouterr()
    assert main(["validator", "run"]) == 3
    assert "error: DataError" in capsys.readouterr().err
    assert _NoRenderer.entered == 0


def test_validator_run_with_a_stale_state_exits_3(monkeypatch, tmp_path, capsys):
    """Review I-1 at the CLI: a state.json from another anchor is exit 3 (EXITED), not a
    silent stall, and the message names the one procedure."""
    from ledgerline.validator.state import ValidatorState, save_state

    _validator_env(monkeypatch, tmp_path)
    _, cfg = _fake_parts(monkeypatch, tmp_path)
    assert main(["validator", "init"]) == 0
    stale = ValidatorState(last_round=40, anchor={"sha256": "ab" * 32, "r_start": 1,
                                                  "delta": 200})
    save_state(cfg.state_path, stale)
    _run_without_renderer(monkeypatch)
    capsys.readouterr()
    assert main(["validator", "run"]) == 3
    err = capsys.readouterr().err
    assert "DataDirMismatch" in err and "another anchor" in err and "validator init" in err
    assert str(cfg.public_dir / "rounds") in err and _NoRenderer.entered == 0


def test_data_errors_exit_3_and_name_the_one_procedure(monkeypatch, capsys):
    from ledgerline import cli
    from ledgerline.validator.loop import DataDirMismatch, DataError
    from ledgerline.validator.randomness import ChainExhausted

    codes = {}
    for exc in (DataError("d"), DataDirMismatch("m"), ChainExhausted("x")):
        def boom(args, exc=exc):
            raise exc

        monkeypatch.setattr(cli, "build_parser", lambda boom=boom: _parser_with(boom))
        codes[type(exc).__name__] = main(["chain-info"])
    assert codes == {"DataError": 3, "DataDirMismatch": 3, "ChainExhausted": 3}
    err = capsys.readouterr().err
    # ChainExhausted: move data/ AND public/rounds aside, then init (review I-1)
    assert "data" in err and "public/rounds" in err and "validator init" in err
    assert "secret.bin" not in err
    assert cli._exit_code_for(DataDirMismatch("m")) == 3


class _BadWallet:
    def __init__(self, name, hotkey, path=None):
        self.name = name

    @property
    def hotkey(self):
        raise OSError("Keyfile at: /root/ledgerline/wallets/ledgerline/hotkeys/<set-me> "
                      "does not exist")


def _fake_bittensor(monkeypatch):
    import sys
    import types

    bt = types.ModuleType("bittensor")
    bt.Wallet = _BadWallet
    monkeypatch.setitem(sys.modules, "bittensor", bt)


def test_miner_wallet_that_does_not_load_exits_2(monkeypatch, capsys):
    """Minor 1: the '<set-me>' placeholder (or a wrong hotkey name) is a config error, so the
    miner stays EXITED (exitcodes=0,2) instead of restarting forever."""
    for k in list(os.environ):
        if k.startswith("LEDGERLINE_"):
            monkeypatch.delenv(k)
    monkeypatch.setenv("LEDGERLINE_WALLET_HOTKEY", "<set-me>")
    monkeypatch.setenv("LEDGERLINE_ALLOWLIST", "5" + "U" * 47)
    _fake_bittensor(monkeypatch)
    assert main(["miner", "--backend", "random"]) == 2
    err = capsys.readouterr().err
    assert "LEDGERLINE_WALLET_HOTKEY" in err and "<set-me>" not in err


def test_validator_wallet_that_does_not_load_exits_2(monkeypatch, tmp_path, capsys):
    _validator_env(monkeypatch, tmp_path)
    _fake_bittensor(monkeypatch)
    assert main(["validator", "run"]) == 2
    assert "LEDGERLINE_WALLET_HOTKEY" in capsys.readouterr().err


# -- review I-2: the public server is bounded (it is open on 0.0.0.0:8100 after D4) ----------


def _serve_bounded(directory, **kw):
    srv = make_public_server(directory, "127.0.0.1", 0, **kw)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05},
                     daemon=True).start()
    return srv


def _wait_for(cond, timeout=5.0):
    import time

    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def _closed_by_server(sock, timeout):
    """True when the server closes `sock` (EOF or reset) within `timeout` seconds."""
    sock.settimeout(timeout)
    try:
        return sock.recv(1) == b""
    except (ConnectionResetError, ConnectionAbortedError):
        return True
    except TimeoutError:
        return False


def test_public_server_default_limits(tmp_path):
    from ledgerline import cli

    srv = make_public_server(tmp_path, "127.0.0.1", 0)
    try:
        assert srv.max_connections == cli.PUBLIC_MAX_CONNECTIONS == 64
        assert srv.deadline_s == cli.PUBLIC_CONN_DEADLINE_S == 20.0
    finally:
        srv.server_close()


def test_public_server_cuts_a_slow_client_at_its_total_deadline(tmp_path):
    """Review I-2: the 15 s read timeout restarts on every byte, so a client sending one byte
    at a time held its thread forever. The connection now has a total deadline."""
    import socket
    import time

    srv = _serve_bounded(tmp_path, deadline_s=1.0)
    s = socket.create_connection(srv.server_address[:2])
    try:
        t0, cut = time.monotonic(), False
        while not cut and time.monotonic() - t0 < 8:
            try:
                s.send(b"G")  # never finishes the request line
            except OSError:
                cut = True
                break
            s.settimeout(0.1)
            try:
                cut = s.recv(1) == b""
            except TimeoutError:
                pass
            except (ConnectionResetError, ConnectionAbortedError):
                cut = True
        elapsed = time.monotonic() - t0
        assert cut and 0.9 <= elapsed < 4, elapsed
    finally:
        s.close()
        try:
            assert _wait_for(lambda: srv.active == 0)  # its slot is free again
        finally:
            srv.shutdown()
            srv.server_close()


def test_public_server_refuses_connections_over_the_cap(tmp_path):
    """Review I-2: past max_connections a new connection is closed at once, unread, so no
    client can grow the thread count; the slots come back when connections end."""
    import socket

    (tmp_path / "ok.json").write_text("{}")
    srv = _serve_bounded(tmp_path, max_connections=2, deadline_s=30.0)
    addr = srv.server_address[:2]
    held = []
    try:
        held = [socket.create_connection(addr) for _ in range(2)]  # idle: hold their slots
        assert _wait_for(lambda: srv.active == 2)
        extra = socket.create_connection(addr)
        try:
            assert _closed_by_server(extra, 3)
        finally:
            extra.close()
        assert srv.refused == 1 and srv.active == 2
        for s in held:
            s.close()
        assert _wait_for(lambda: srv.active == 0)
        base = f"http://127.0.0.1:{addr[1]}"
        assert urllib.request.urlopen(base + "/ok.json", timeout=5).read() == b"{}"
    finally:
        for s in held:
            s.close()
        srv.shutdown()
        srv.server_close()


def test_serve_public_default_port_is_not_a_miner_port():
    from ledgerline.cli import build_parser

    args = build_parser().parse_args(["serve-public"])
    assert args.port == 8100  # 8091-8099 are the miners (miner-perturb is 8099)


def test_poll_deadline_setting_reaches_the_validator(monkeypatch):
    """Review Minor 7: the poll watchdog's deadline is configurable, default 15 min, and never
    below a worst-case round (~3 min) with margin."""
    from types import SimpleNamespace

    from ledgerline import cli
    from ledgerline.config import validator_settings

    env = {"LEDGERLINE_WALLET_HOTKEY": "v", "LEDGERLINE_NETUID": "1"}
    assert validator_settings(env).poll_deadline_s == 900
    s = validator_settings({**env, "LEDGERLINE_POLL_DEADLINE_S": "1800"})
    assert s.poll_deadline_s == 1800
    for bad in ("299", "0", "-1", "x", "86401"):
        with pytest.raises(ConfigError, match="LEDGERLINE_POLL_DEADLINE_S"):
            validator_settings({**env, "LEDGERLINE_POLL_DEADLINE_S": bad})
    monkeypatch.setattr(cli, "_wallet", lambda ws: SimpleNamespace())
    monkeypatch.setattr("ledgerline.validator.chain.BittensorChain",
                        lambda *a: SimpleNamespace())
    _, _, cfg = cli._validator_parts(s)
    assert cfg.poll_deadline_s == 1800.0


# -- Plan 2 residuals: review minor C -----------------------------------------------------------


def test_public_server_reports_connection_errors_rate_limited(tmp_path, monkeypatch, caplog):
    """Connection errors are routine on a public port, but a flood or a handler bug must be
    visible: one WARNING per interval, with the count since the last one, no client address."""
    import logging
    from types import SimpleNamespace

    import ledgerline.cli as cli_mod

    clock = [100.0]
    monkeypatch.setattr(cli_mod, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    srv = make_public_server(tmp_path, "127.0.0.1", 0)

    def fail(exc):
        try:
            raise exc
        except OSError:
            srv.handle_error(None, ("203.0.113.9", 4242))

    try:
        with caplog.at_level(logging.WARNING, logger=cli_mod.log.name):
            fail(ConnectionResetError())
            clock[0] += 30
            fail(BrokenPipeError())
            fail(TimeoutError())
            clock[0] += 31  # 61 s after the first report
            fail(ConnectionResetError())
    finally:
        srv.server_close()
    recs = [r for r in caplog.records if r.name == cli_mod.log.name]
    head = "public: {} connection(s) ended by an error since the last report; latest: {}"
    assert [r.getMessage() for r in recs] == [head.format(1, "ConnectionResetError"),
                                              head.format(3, "ConnectionResetError")]
    assert {r.levelno for r in recs} == {logging.WARNING} and "203.0.113.9" not in caplog.text
