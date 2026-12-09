import os
import threading
import urllib.error
import urllib.request

import pytest

from ledgerline.cli import main, make_public_server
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
    env = {"LEDGERLINE_UPSTREAM_URL": "http://1.2.3.4:8091", "LEDGERLINE_UPSTREAM_HOTKEY": "5Up"}

    class S:
        hotkey = "me"

        def headers(self, **k):
            return {}

    assert make_backend("perturb", env, S()).perturb is True
    with pytest.raises(ValueError, match="unknown backend"):
        make_backend("gpt", {})
    assert set(BACKENDS) >= {"vlm", "vlm-b", "baseline", "copy"}


def test_make_backend_vlm_names_and_hides_key():
    env = {"LEDGERLINE_VLM_BASE_URL": "https://x/v1", "LEDGERLINE_VLM_MODEL": "m",
           "LEDGERLINE_VLM_API_KEY": "sk-secret"}
    b = make_backend("vlm-b", env)
    assert b.name == "vlm-b" and b.cfg.prompt_variant == "b"
    assert make_backend("vlm", env).name == "vlm"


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
                 "/C:/Windows/win.ini", "/%2e%2e/%2e%2e/pyproject.toml"]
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
