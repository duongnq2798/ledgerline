"""A miner that was started by hand holds the port. On 2026-12-31 one did: it had lost its model, the
installer let it be, and every page of its rounds failed while `--status` said "running"."""

import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from ledgerline.start import flow, service
from ledgerline.start.ui import DONE, WAITING, Stop
from tests.start.conftest import HOT, KEY

MODEL = "LEDGERLINE_VLM_MODEL"


def stop(s):
    with pytest.raises(Stop) as e:
        s.go()
    return e.value


def old_miner(settings, **other):
    argv = ("/x/python", "/root/ledgerline/.venv/bin/ledgerline", "miner", "--backend", "vlm")
    return service.Holder(280902, argv, "77", {k: v for k, v in {**settings, **other}.items() if v})


def set_up(world, *answers, **options):
    """Set up once, up to the score. Then an older miner answers on the port."""
    first = world(KEY, "", check_only=True)
    first.go()
    world.machine.old = old_miner(first.env(), **{MODEL: "claude-sonnet-4-5"})
    return world(*answers, **options)


def test_after_a_yes_the_old_miner_makes_way_for_the_service(world):
    s = set_up(world, "", "y")  # Enter: stop it. y: register
    assert s.go() == DONE
    assert world.machine.stopped == [280902] and world.machine.active and not s.hand_made
    said = s.person.text
    assert "An older miner already answers on port 8091" in said
    assert "Process 280902" in said and "Its model is claude-sonnet-4-5" in said
    assert "Starting it as a systemd service" in said


def untouched(world):
    m = world.machine
    return not m.stopped and not m.active and not m.count("register") and not m.count("serve-axon")


def test_after_a_no_nothing_is_registered_for_a_miner_with_another_model(world):
    s = set_up(world, "n")
    assert stop(s).code == WAITING
    assert untouched(world) and "kill 280902" in s.person.text


def test_after_a_no_a_miner_with_the_same_settings_may_go_on(world):
    s = set_up(world, "n", "y")
    world.machine.old = old_miner(s.env())
    assert s.go() == DONE and s.hand_made
    assert not world.machine.stopped and world.machine.count("serve-axon")


@pytest.mark.parametrize("options", [{}, {"yes": True}, {"yes": True, "register": True}])
def test_without_a_person_nothing_is_stopped(world, options):
    s = set_up(world, interactive=False, **options)
    assert stop(s).code == WAITING
    assert untouched(world) and "left alone" in s.person.text


@pytest.mark.parametrize("other", [
    {"LEDGERLINE_WALLET_HOTKEY": "second"},
    {"LEDGERLINE_WALLET_PATH": "/home/you/.bittensor/wallets"},  # the same names in another folder
    {"LEDGERLINE_WALLET_NAME": ""},  # it was not set, so that miner took the default name
    {"LEDGERLINE_WALLET_HOTKEY": ""}])
def test_a_miner_of_another_wallet_is_not_stopped_by_enter(world, other):
    s = set_up(world, "")
    world.machine.old = old_miner(s.env(), **other)
    stop(s)
    assert untouched(world)
    assert "another wallet" in s.person.text and "LEDGERLINE_PORT" in s.person.text


def test_a_wallet_path_in_the_home_folder_is_the_same_path(world):
    s = set_up(world)
    env = s.env()
    home = s.home.as_posix()
    assert env["LEDGERLINE_WALLET_PATH"].startswith(home + "/")
    short = "~" + env["LEDGERLINE_WALLET_PATH"][len(home):]
    old = old_miner(env, LEDGERLINE_WALLET_PATH=short, HOME=home)
    assert s.like_ours(old) == (True, True)
    assert s.like_ours(old_miner(env, LEDGERLINE_WALLET_PATH=short, HOME="/home/b")) == (False, True)


def test_our_own_service_does_not_hide_an_old_miner(world, monkeypatch):
    """The old one has the port. Our service fails to get it and is `active` during every try."""
    monkeypatch.setattr(flow.Start, "newest", lambda self: {"round": 1, "miners": []})
    s = set_up(world, "", "y")
    world.machine.active = True
    assert world().status() == WAITING
    assert s.go() == DONE
    ran = [a for a in world.machine.ran if a[0] == "systemctl"]
    assert world.machine.stopped == [280902]
    stops, starts = (next(i for i, a in enumerate(ran) if w in a) for w in ("stop", "restart"))
    assert stops < starts


def test_an_old_miner_that_takes_the_port_first_stops_the_run(world, monkeypatch):
    s = set_up(world, "")
    old = world.machine.old

    def wait(port, alive):
        world.machine.old = old  # its own service was slower than our watch
        return True

    monkeypatch.setattr(service, "wait_healthy", wait)
    assert "is back on port 8091" in str(stop(s))
    assert not s.state().get("service") and "It runs, and starts again" not in s.person.text


@pytest.mark.parametrize("systemd", [True, False])
def test_the_service_of_another_login_is_not_an_old_miner(world, monkeypatch, systemd):
    """After `su - user`, or as root when a user's service runs the miner."""
    monkeypatch.setattr(flow.Start, "newest", lambda self: {"round": 1, "miners": []})
    s = set_up(world, systemd=systemd)
    world.machine.old = replace(world.machine.old, service=True)
    assert "does not manage that service" in str(stop(s)) and untouched(world)
    s = world(systemd=systemd)
    assert s.status() == DONE and "the service of another login" in s.person.text


def test_a_process_that_cannot_be_named_is_not_offered_to_stop(world, monkeypatch):
    s = set_up(world, "y")
    monkeypatch.setattr(service, "holder", lambda port: None)  # macOS, or another user's
    s.go()
    assert not world.machine.stopped and "stop it where you started it" in s.person.text


def test_an_old_miner_that_comes_back_stops_the_run(world):
    s = set_up(world, "")
    old, naps = world.machine.old, []

    def sleep(seconds):
        naps.append(seconds)
        if len(naps) == 5:
            world.machine.old = old

    s.sleep = sleep
    said = str(stop(s))
    assert "is back on port 8091" in said and not world.machine.active


def test_an_old_miner_that_does_not_end_stops_the_run(world, monkeypatch):
    s = set_up(world, "")
    monkeypatch.setattr(service, "stop_holder", lambda old, port: False)
    assert "still holds port 8091" in str(stop(s)) and not world.machine.active


def test_without_systemd_enter_leaves_the_old_miner_alone(world):
    s = set_up(world, "", systemd=False)
    stop(s)
    assert untouched(world) and "in this terminal" in s.person.text


def test_status_without_systemd_tells_an_old_miner_by_its_settings(world, monkeypatch):
    monkeypatch.setattr(flow.Start, "newest", lambda self: {"round": 1, "miners": []})
    s = set_up(world, systemd=False)
    assert s.status() == WAITING and "NOT running. An older miner" in s.person.text
    world.machine.old = old_miner(s.env())
    s = world(systemd=False)
    assert s.status() == DONE and "running on port 8091" in s.person.text


def test_status_does_not_call_an_old_miner_ours(world, monkeypatch):
    log = {"round": 1044, "miners": [{"hotkey": HOT, "results": [
        {"score": 0.0, "valid": False, "reason": "http_500"}] * 8}]}
    monkeypatch.setattr(flow.Start, "newest", lambda self: log)
    s = set_up(world)
    assert s.status() == WAITING
    said = s.person.text
    chosen = s.env()[MODEL]
    for part in ("service     NOT running", "(process 280902)", f"claude-sonnet-4-5, not {chosen}",
                 "(it asks first)", "last 24 h   not known", "0 of 8 answers valid (http_500)"):
        assert part in said
    assert "running (systemd)" not in said and not world.machine.stopped


def test_a_dry_run_names_the_old_miner_and_leaves_it(world):
    s = set_up(world)
    assert s.plan() == DONE
    assert "ask whether to stop the older miner on port 8091" in s.person.text
    assert not world.machine.stopped


@pytest.mark.parametrize("argv, yes", [
    (("python", "/a/.venv/bin/ledgerline", "miner", "--backend", "vlm"), True),
    (("python", "-m", "ledgerline.cli", "miner"), True),
    (("python", "/a/ledgerline", "validator"), False),
    (("nginx", "miner"), False),
    (("",), False)])
def test_only_a_miner_of_ours_counts(argv, yes):
    assert service.Holder(1, argv, "1", {}).miner is yes


# --- the real thing: a process, a port and /proc ----------------------------------------------------

SERVE = """import http.server as h, os
class H(h.BaseHTTPRequestHandler):
    def do_GET(s):
        s.send_response(200); s.end_headers(); s.wfile.write(b'{"ok":true}')
h.HTTPServer(("0.0.0.0", int(os.environ["LEDGERLINE_PORT"])), H).serve_forever()
"""


@pytest.fixture
def real(tmp_path):
    """A script called `ledgerline`, started with `miner`, as a person would start one."""
    script, port = tmp_path / "ledgerline", service.any_free_port()
    script.write_text(SERVE)
    p = subprocess.Popen([sys.executable, str(script), "miner", "--backend", "vlm"], env={
        **os.environ, "LEDGERLINE_PORT": str(port), MODEL: "old/model",
        "LEDGERLINE_VLM_API_KEY": KEY}, stderr=subprocess.DEVNULL)
    try:
        assert service.wait_healthy(port, lambda: p.poll() is None, 30)
        yield p, port
    finally:
        p.kill()
        p.wait()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="reads /proc")
def test_the_holder_of_a_port_is_found_and_stopped(real):
    p, port = real
    old = service.holder(port)
    assert old.pid == p.pid and old.miner and not old.service
    assert old.settings[MODEL] == "old/model" and set(old.settings) <= set(service.SHOWN)
    assert KEY not in repr(old)
    other = service.Holder(old.pid, old.argv, "1", old.settings)  # the same number, another process
    assert not service.stop_holder(other, port) and p.poll() is None
    assert service.stop_holder(old, port) and p.wait(10) is not None
    assert service.port_free(port) and service.holder(port) is None


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="Linux can tell")
def test_elsewhere_the_holder_is_not_known(real):
    assert service.holder(real[1]) is None


def test_a_port_whose_process_is_hidden_has_no_known_holder(tmp_path):
    (tmp_path / "net").mkdir()
    row = "0: 00000000:1F9B 00000000:0000 0A 00000000:00000000 00:00000000 00000000 0 0 4242 1"
    (tmp_path / "net" / "tcp").write_text(f"head\n{row}\n")
    assert service.holder(8091, Path(tmp_path)) is None
