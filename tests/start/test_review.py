"""Faults found in review: each of these failed before its fix."""

import os
import signal
from pathlib import Path

import httpx
import pytest

from ledgerline.config import ConfigError
from ledgerline.start import envfile, flow, models, wallets
from ledgerline.start.ui import DONE, Stop
from tests.start.conftest import HOT, KEY, make_wallet


def systemd_reads(path: Path) -> dict[str, str]:
    """An EnvironmentFile as systemd reads it (src/basic/env-file.c): a comment is only a line that
    starts with # or ;, text after a closing quote is part of the value, `export` is not known."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip()[0] in "#;":
            continue
        key, _, rest = line.strip().partition("=")
        value, rest = "", rest.strip()
        while rest and rest[0] in "'\"":
            part, _, rest = rest[1:].partition(rest[0])
            value, rest = value + part, rest.lstrip()
        if key.isidentifier():
            out[key] = value + rest
    return out


def test_the_service_reads_a_hand_written_file_as_the_test_did(world):
    make_wallet(world.machine.wallets)
    f = world.clone / "miner.env"
    f.write_text("# mine\n"
                 f"LEDGERLINE_WALLET_PATH='{world.machine.wallets.as_posix()}'   # btcli's default\n"
                 f"export LEDGERLINE_VLM_API_KEY='{KEY}'\nOTHER=1 # stays\n"
                 "LEDGERLINE_VLM_BASE_URL='https://openrouter.ai/api/v1'\n"
                 "LEDGERLINE_VLM_MODEL=\"x/y\"  # good one\n")
    assert world("y").go() == DONE
    ours = {k: v for k, v in envfile.read(f).items() if k.startswith("LEDGERLINE_")}
    got = systemd_reads(f)
    assert {k: got.get(k) for k in ours} == ours
    assert "# mine\n" in f.read_text() and "OTHER=1 # stays\n" in f.read_text()
    before = f.read_bytes()
    world().go()
    assert f.read_bytes() == before


def test_remove_never_deletes_a_wallet_or_another_folder(world):
    inside = world.clone / "wallets"
    make_wallet(inside)
    s = world(KEY, "", "", environ={"LEDGERLINE_WALLET_PATH": str(inside)})
    s.go()
    remove = next(x for x in s.person.heard if x.strip().startswith("remove"))
    assert "rm -rf" not in remove and "whatever you remove" not in s.person.text
    assert "Move" in s.person.text


def test_commands_to_copy_are_quoted(world, tmp_path):
    s = world(KEY, "", "")
    s.go()
    s.root = Path("/srv/my miner")
    said = dict(s.commands())
    assert "rm -rf /srv/my miner" not in said["remove"].replace("\\", "/")


def test_a_lock_file_is_not_a_hotkey(tmp_path):
    make_wallet(tmp_path, "old", "h1")
    (tmp_path / "old" / "hotkeys" / "h1.lock").write_text("")
    assert [w.hotkey for w in wallets.find_wallets(tmp_path)] == ["h1"]


def test_a_price_that_rose_while_the_question_was_open_is_asked_again(world):
    make_wallet(world.machine.wallets)
    s = world(KEY, "", "y", "n")
    prices = iter([500_000, 900_000, 900_000])
    s.chain.burn_rao = lambda: next(prices)
    s.go()
    assert not s.machine.count("btcli", "register") and "0.0009" in s.person.text


def test_a_key_and_a_model_are_enough_when_the_prefix_is_known(world):
    s = world(environ={"LEDGERLINE_VLM_API_KEY": KEY, "LEDGERLINE_VLM_MODEL": "a/b"},
              interactive=False, check_only=True)
    make_wallet(world.machine.wallets)
    assert s.go() == DONE
    env = envfile.read(s.env_file)
    assert env["LEDGERLINE_VLM_BASE_URL"] == "https://openrouter.ai/api/v1"
    assert env["LEDGERLINE_VLM_MODEL"] == "a/b"
    # and again, for a new model, with the same environment
    s = world(environ={"LEDGERLINE_VLM_API_KEY": KEY}, interactive=False, check_only=True,
              new_model=True)
    assert s.go() == DONE


def test_the_key_does_not_reach_other_programs(monkeypatch, tmp_path):
    monkeypatch.setenv("LEDGERLINE_VLM_API_KEY", KEY)
    seen = {}
    monkeypatch.setattr(flow.Start, "plan", lambda s: seen.update(
        given=dict(s.given), env=dict(os.environ)) or 0)
    assert flow.main(flow.Options(yes=True), dry_run=True) == 0
    assert seen["given"]["LEDGERLINE_VLM_API_KEY"] == KEY
    assert "LEDGERLINE_VLM_API_KEY" not in seen["env"]


def test_kill_stops_the_miner_too(monkeypatch):
    """SIGTERM must run the clean-up that Ctrl-C runs, or the miner child stays behind."""
    before = signal.getsignal(signal.SIGTERM)
    done = []

    def go(self):
        try:
            signal.raise_signal(signal.SIGTERM)
        finally:
            done.append("cleaned")

    monkeypatch.setattr(flow.Start, "go", go)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    try:
        assert flow.main(flow.Options(yes=True)) == 130
    finally:
        signal.signal(signal.SIGTERM, before)
    assert done == ["cleaned"]


def test_status_of_a_file_without_a_wallet_path(world):
    make_wallet(world.machine.wallets)
    (world.clone / "miner.env").write_text("LEDGERLINE_WALLET_NAME='ll-miner'\n")
    s = world()
    s.status()
    assert HOT in s.person.text


def test_a_key_is_never_sent_without_encryption(world):
    """The list of models was asked for before anything looked at the address."""
    asked = []

    def web(request):
        asked.append((str(request.url), request.headers.get("authorization")))
        return httpx.Response(404)

    s = world("sk-abcdefabcdef", "5", "http://api.example.com/v1", "5", "https://api.example.com/v1",
              "big-vision", check_only=True)
    s.http = httpx.Client(transport=httpx.MockTransport(web))
    assert s.go() == DONE and "https" in s.person.text
    assert not [a for a in asked if a[0].startswith("http://") and a[1]]
    s = world(environ={"LEDGERLINE_VLM_API_KEY": "sk-abcdefabcdef",
                       "LEDGERLINE_VLM_BASE_URL": "http://api.example.com/v1"}, interactive=False)
    s.http = httpx.Client(transport=httpx.MockTransport(web))
    with pytest.raises(ConfigError, match="https"):
        s.go()
    assert not [a for a in asked if a[0].startswith("http://") and a[1]]


@pytest.mark.parametrize("key", ["sk-or-v1-\u00e9\u00e9\u00e9\u00e9\u00e9", "sk-or-v1 with a space"])
def test_a_key_that_cannot_be_a_key_is_refused_in_words(world, key):
    s = world(environ={"LEDGERLINE_VLM_API_KEY": key, "LEDGERLINE_VLM_MODEL": "a/b"},
              interactive=False)
    s.call_model = models.try_model
    with pytest.raises(ConfigError, match="LEDGERLINE_VLM_API_KEY") as e:
        s.go()
    assert key not in str(e.value) and key not in s.person.text


def test_a_second_folder_does_not_take_over_the_service_of_the_first(world, tmp_path):
    """LEDGERLINE_DIR gives another folder, and there is one service name."""
    world(KEY, "", "y").go()
    unit = tmp_path / "units" / "ledgerline-miner.service"
    other = tmp_path / "first miner"
    other.mkdir()
    theirs = unit.read_text(encoding="utf-8").replace(
        f"WorkingDirectory={world.clone}", f"WorkingDirectory={other}")
    unit.write_text(theirs, encoding="utf-8")
    restarts = world.machine.count("restart")
    with pytest.raises(Stop, match="first miner"):
        world().go()
    assert unit.read_text(encoding="utf-8") == theirs
    assert world.machine.count("restart") == restarts
    other.rmdir()  # a folder that is gone holds nothing back
    assert world().go() == DONE and world.machine.count("restart") == restarts + 1
