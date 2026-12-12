import gzip
import hashlib
import json
from pathlib import Path

import httpx
import pytest

from ledgerline import verify as v


def _tree(rounds, bad=None, missing=None, nosha=None):
    """In-memory published tree: {path: bytes}. Round bodies are tiny gz JSON blobs."""
    files, index = {}, {}
    for r in rounds:
        raw = json.dumps({"round": r}).encode()
        body = gzip.compress(raw, mtime=0)
        name = f"rounds/round-{r:06d}.json.gz"
        if r != missing:
            files[name] = b"tampered" if r == bad else body
        entry = {"end_block": 1000 + r}
        if r != nosha:
            entry["sha256"] = hashlib.sha256(raw).hexdigest()  # of the gunzipped bytes
        index[str(r)] = entry
    files["rounds/index.json"] = json.dumps(index).encode()
    return files


def _client(files):
    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path.split("/data/", 1)[-1]
        return httpx.Response(200, content=files[path]) if path in files else httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(handler))


URL = "https://example.test/data"


def test_downloads_the_window_and_returns_newest(tmp_path):
    files = _tree(range(1, 61))
    i = v.fetch_window(URL, tmp_path, None, client=_client(files))
    assert i == 60
    got = sorted(p.name for p in (tmp_path / "rounds").glob("round-*.json.gz"))
    assert got == [f"round-{r:06d}.json.gz" for r in range(11, 61)]  # (60-50, 60]
    assert (tmp_path / "rounds" / "index.json").exists()


def test_window_includes_next_round_when_published(tmp_path):
    files = _tree(range(1, 61))
    v.fetch_window(URL, tmp_path, 55, client=_client(files))
    names = {p.name for p in (tmp_path / "rounds").glob("round-*.json.gz")}
    assert "round-000056.json.gz" in names and "round-000006.json.gz" in names
    assert "round-000005.json.gz" not in names


def test_sha_mismatch_raises(tmp_path):
    with pytest.raises(v.FetchError, match="sha256"):
        v.fetch_window(URL, tmp_path, 60, client=_client(_tree(range(1, 61), bad=59)))


def test_missing_file_raises(tmp_path):
    with pytest.raises(v.FetchError, match="404"):
        v.fetch_window(URL, tmp_path, 60, client=_client(_tree(range(1, 61), missing=58)))


def test_round_not_published_raises(tmp_path):
    with pytest.raises(v.FetchError, match="not published"):
        v.fetch_window(URL, tmp_path, 99, client=_client(_tree(range(1, 61))))


def test_index_without_sha_warns_and_continues(tmp_path, capsys):
    v.fetch_window(URL, tmp_path, 60, client=_client(_tree(range(1, 61), nosha=57)))
    assert "no sha256 for round 57" in capsys.readouterr().err


def test_refuses_plain_http_except_localhost():
    with pytest.raises(v.FetchError, match="https"):
        v.check_url("http://example.com/data")
    v.check_url("http://127.0.0.1:8100")
    v.check_url("http://localhost:8100")
    v.check_url("https://ledgerline-subnet.vercel.app/data")


def test_cmd_verify_calls_recompute_with_downloaded_dir(tmp_path, monkeypatch):
    from ledgerline import cli

    files = _tree(range(1, 61))
    monkeypatch.setattr(v, "_default_client", lambda: _client(files))
    seen = {}

    def fake_recompute(args):
        seen.update(vars(args))
        seen["listed"] = sorted(p.name for p in (Path(args.public) / "rounds").glob("*.gz"))
        return 0

    monkeypatch.setattr(cli, "cmd_recompute", fake_recompute)
    keep = tmp_path / "keep"
    code = cli.main(["verify", "--round", "60", "--public-url", URL, "--keep", str(keep),
                     "--skip-signatures"])
    assert code == 0
    assert seen["round"] == 60 and seen["public"] == str(keep) and seen["skip_signatures"] is True
    assert seen["chain"] is False and seen["what_if"] is None
    assert len(seen["listed"]) == 50 and keep.exists()


def test_cmd_verify_temp_dir_is_removed(tmp_path, monkeypatch):
    from ledgerline import cli

    files = _tree(range(1, 61))
    monkeypatch.setattr(v, "_default_client", lambda: _client(files))
    dirs = []
    monkeypatch.setattr(cli, "cmd_recompute", lambda a: dirs.append(Path(a.public)) or 0)
    assert cli.main(["verify", "--public-url", URL, "--skip-signatures"]) == 0
    assert dirs and not dirs[0].exists()


def test_cmd_verify_falls_back_to_skip_signatures_without_bittensor(monkeypatch, capsys):
    from ledgerline import cli

    files = _tree(range(1, 61))
    monkeypatch.setattr(v, "_default_client", lambda: _client(files))
    monkeypatch.setattr(v, "signatures_available", lambda: False)
    seen = {}
    monkeypatch.setattr(cli, "cmd_recompute", lambda a: seen.update(vars(a)) or 0)
    assert cli.main(["verify", "--public-url", URL]) == 0
    assert seen["skip_signatures"] is True
    out = capsys.readouterr().out
    assert "signatures taken from the log" in out
    # The note says how to get the signature checks: the `chain` extra, in the uvx form.
    assert ('uvx --python 3.12 --from "ledgerline[chain] @ git+https://github.com/duongnq2798/ledgerline" '
            "ledgerline verify") in out


def test_cmd_verify_fetch_error_exits_2(monkeypatch, capsys):
    from ledgerline import cli

    monkeypatch.setattr(v, "_default_client", lambda: _client(_tree(range(1, 61), bad=60)))
    assert cli.main(["verify", "--public-url", URL, "--skip-signatures"]) == 2
    assert "sha256" in capsys.readouterr().err


def _seen_args(monkeypatch, argv, env=None):
    from ledgerline import cli

    monkeypatch.setattr(v, "_default_client", lambda: _client(_tree(range(1, 61))))
    monkeypatch.delenv("LEDGERLINE_NETUID", raising=False)
    monkeypatch.delenv("LEDGERLINE_NETWORK", raising=False)
    for k, val in (env or {}).items():
        monkeypatch.setenv(k, val)
    seen = {}
    monkeypatch.setattr(cli, "cmd_recompute", lambda a: seen.update(vars(a)) or 0)
    assert cli.main(["verify", "--public-url", URL, "--skip-signatures", *argv]) == 0
    return seen


def test_cmd_verify_defaults_to_the_public_subnet(monkeypatch):
    seen = _seen_args(monkeypatch, ["--chain"])
    assert seen["network"] == "test" and seen["netuid"] == 697


def test_cmd_verify_explicit_flags_pass_through(monkeypatch):
    seen = _seen_args(monkeypatch, ["--chain", "--network", "finney", "--netuid", "5"])
    assert seen["network"] == "finney" and seen["netuid"] == 5


def test_cmd_verify_env_netuid_is_not_overridden(monkeypatch):
    seen = _seen_args(monkeypatch, ["--chain"], {"LEDGERLINE_NETUID": "12"})
    assert seen["netuid"] is None
