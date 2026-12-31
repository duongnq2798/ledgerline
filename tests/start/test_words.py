"""What `ledgerline start` tells a person who has never seen it, and when."""

import pytest

from ledgerline.start import flow, pages, reach
from ledgerline.start.ui import WAITING, Stop
from tests.start.conftest import IP, KEY

CLOSED = reach.Reach(False, IP, "timeout")


def stop(s):
    with pytest.raises(Stop):
        s.go()


def test_a_reboot_is_only_promised_when_it_is_true(world):
    world.machine.linger = False
    s = world(KEY, "", "n", "y")
    s.go()
    assert "or a reboot" not in s.person.text and "stops when you log out" in s.person.text
    world.machine.linger = True
    s = world(new_model=True)
    s.remember(service=None)
    s.step_wallet(), s.step_env(), s.step_service()
    assert "starts again after a crash or a reboot" in s.person.text


def test_a_stop_after_the_service_started_says_that_it_still_runs(world):
    s = world(KEY, "", "q", looks=(CLOSED,))
    stop(s)
    assert "keeps running" in s.person.text
    assert "systemctl --user stop ledgerline-miner" in s.person.text
    s = world("q", check=True, means=(0.4,))  # this run did not come to the service
    stop(s)
    assert "keeps running" not in s.person.text


def test_a_login_without_a_user_session_is_not_called_a_machine_without_systemd(world, monkeypatch):
    class Child:
        tail, alive, stop = (), lambda self: True, lambda self: None

        def __init__(self, *a): pass

    monkeypatch.setattr(flow.service, "Child", Child)
    monkeypatch.setattr(flow.service, "healthy", lambda port, seen=[]: bool(seen) or seen.append(1))
    for here, words in ((True, "ssh"), (False, "There is no systemd here")):
        monkeypatch.setattr(flow.service, "has_systemd", lambda here=here: here)
        monkeypatch.setattr(flow.service, "healthy",
                            lambda port, seen=[]: bool(seen) or seen.append(1))
        s = world(systemd=False)
        s.port = 8091
        s.run_here()
        assert words in s.person.text


def test_every_wait_says_what_it_waits_for(world):
    s = world(KEY, "", "y")
    s.go()
    said = s.person.heard
    for step, words in (("== 6.", "Asking our site"), ("== 7.", "Reading the subnet")):
        i = next(i for i, x in enumerate(said) if step in x)
        assert words in said[i + 1]


def test_a_second_run_says_how_to_score_again(world):
    world(KEY, "", check_only=True).go()
    s = world(check_only=True)
    s.go()
    assert "ledgerline start --check" in s.person.text


def test_status_says_how_to_start_a_miner_that_is_down(world, monkeypatch):
    world(KEY, "", "y").go()
    monkeypatch.setattr(flow.Start, "newest", lambda self: {"round": 1, "miners": []})
    world.machine.active = False
    s = world()
    assert s.status() == WAITING and "miner.sh" in s.person.text


def test_a_first_score_asks_for_no_download(world, monkeypatch):
    def none(seed):
        raise pages.NoBrowser("Chromium is not downloaded", True)

    monkeypatch.setattr(pages, "fresh_pages", none)
    monkeypatch.setattr(pages, "get_chromium", lambda run: pytest.fail("a download nobody asked for"))
    first = world()
    assert len(first.draw_pages(b"")) == 6 and "start --check" in first.person.text
    again = world("n", check=True)  # on request it asks, and no is fine
    assert len(again.draw_pages(b"")) == 6 and "about 100 MB" in again.person.text
