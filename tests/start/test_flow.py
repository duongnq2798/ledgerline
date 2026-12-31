"""`ledgerline start`, step by step, with a fake machine, chain and person (conftest.py)."""

import json
import os
import stat

import pytest

from ledgerline.config import ConfigError, miner_settings, vlm_config
from ledgerline.start import envfile, flow, models, reach
from ledgerline.start.ui import DONE, FAILED, WAITING, Stop
from tests.start.conftest import COLD, HOT, IP, KEY, make_wallet

CLOSED = reach.Reach(False, IP, "timeout")


def stop(s):
    with pytest.raises(Stop) as e:
        s.go()
    return e.value


def test_a_new_miner_from_a_key_to_a_registration(world):
    s = world(KEY, "", "y")  # the key, Enter for the first model, yes to the registration
    assert s.go() == DONE
    env = envfile.read(s.env_file)
    assert vlm_config(env).model in models.SUGGESTED
    assert miner_settings(env, "vlm").allowlist == (flow.VALIDATOR,)
    if os.name == "posix":
        assert stat.S_IMODE(s.env_file.stat().st_mode) == 0o600
    m = s.machine
    assert m.count("btcli", "create") == m.count("btcli", "register") == 1
    assert m.count("btcli", "serve-axon", IP, "8091") == 1
    assert s.chain.rows[HOT].axon == f"{IP}:8091"
    said = s.person.text
    assert "/leaderboard" in said and "2.5 hours" in said and "remove" in said
    assert KEY not in said


def test_a_second_run_changes_nothing(world):
    world(KEY, "", "y").go()
    before = world().env_file.read_bytes()
    ran, calls = len(world.machine.ran), dict(world.calls, model=len(world.calls["model"]))
    s = world()  # nobody is there to answer: a question would fail the test
    assert s.go() == DONE
    new = world.machine.ran[ran:]
    assert not [a for a in new if a[0] == "btcli" or {"restart", "enable", "sudo"} & set(a)]
    assert s.env_file.read_bytes() == before
    assert (len(s.calls["model"]), s.calls["score"]) == (calls["model"], calls["score"])
    assert "Nothing to change" in s.person.text and "already says" in s.person.text


def test_new_code_restarts_the_service_and_nothing_else(world, monkeypatch):
    world(KEY, "", "y").go()
    monkeypatch.setattr(flow.Start, "code", lambda self: "a" * 40)
    s = world()
    s.go()
    assert s.machine.count("systemctl", "restart") == 2 and s.calls["score"] == 1
    assert s.machine.count("btcli") == 3


def test_nothing_is_registered_while_the_port_is_closed(world):
    s = world(KEY, "", "", "q", looks=(CLOSED,))
    e = stop(s)
    assert e.code == WAITING and "Nothing was registered" in str(e)
    assert s.calls["look"] == [8091, 8091]  # Enter looks again
    assert not s.machine.count("btcli", "register") and not s.machine.count("btcli", "serve-axon")
    assert "TCP 8091" in s.person.text and "router" in s.person.text
    # the same command goes on from here, with one question left
    s = world("y")
    assert s.go() == DONE and s.machine.count("btcli", "register") == 1


def test_enter_is_not_a_yes_to_the_transaction(world):
    s = world(KEY, "", "")
    assert s.go() == DONE
    assert not s.machine.count("btcli", "register") and not s.chain.rows
    assert "Nothing was sent" in s.person.text and "Not registered" in s.person.text


def test_without_a_terminal_registration_needs_its_own_flag(world):
    make_wallet(world.machine.wallets)
    env = {"LEDGERLINE_VLM_API_KEY": KEY}
    s = world(environ=env, interactive=False)
    assert s.go() == DONE and not s.machine.count("btcli")
    assert "--register" in s.person.text
    s = world(environ=env, interactive=False, register=True)
    assert s.go() == DONE and s.machine.count("btcli", "register") == 1


def test_a_short_balance_waits_and_shows_the_faucet(world):
    world.chain.balance = 0
    s = world(KEY, "", "", "q")
    assert "goes on from here" in str(stop(s))
    assert COLD in s.person.text and flow.FAUCET in s.person.text
    assert s.person.text.count("That is not enough") == 2 and not s.machine.count("register")


def test_an_address_that_changed_is_published_again_and_only_that(world):
    world(KEY, "", "y").go()
    s = world("y", looks=(reach.Reach(True, "9.9.9.9"),))
    assert s.go() == DONE
    assert s.machine.count("btcli", "register") == 1 and s.machine.count("serve-axon") == 2
    assert s.chain.rows[HOT].axon == "9.9.9.9:8091"


def test_a_failed_transaction_is_not_called_a_success(world):
    make_wallet(world.machine.wallets)
    world.machine.btcli_works = False
    s = world(KEY, "", "y")
    assert "not on the subnet yet" in str(stop(s)) and s.chain.closed == 1


def test_check_only_leaves_no_service_and_no_transaction(world):
    s = world(KEY, "", check_only=True)
    assert s.go() == DONE
    assert not s.machine.count("systemctl") and not s.calls["look"]


def test_a_low_score_asks_before_going_on(world):
    s = world(KEY, "", "q", means=(0.4,))
    assert "after the test" in str(stop(s))
    # another model, with the same key pasted again, then on
    s = world("m", KEY, "", "", means=(0.4, 0.9), check=True)
    assert s.go() == DONE and s.calls["score"] == 3


def test_without_a_terminal_a_worthless_miner_is_not_registered(world):
    make_wallet(world.machine.wallets)
    for _ in range(2):  # the second run remembers the score
        s = world(environ={"LEDGERLINE_VLM_API_KEY": KEY}, interactive=False, register=True,
                  means=(0.1,))
        assert stop(s).code == WAITING
    assert s.calls["score"] == 1 and not s.machine.count("btcli")


def test_our_own_models_are_not_suggested_and_need_a_yes(world):
    s = world(KEY, "anthropic/claude-haiku-5.5", "n", "", "", check_only=True)
    s.go()
    assert not models.runs_like_ours(envfile.read(s.env_file)["LEDGERLINE_VLM_MODEL"])
    offered = [x for x in s.person.heard if "a day" in x and "/" in x]
    assert offered and not any(models.runs_like_ours(x) for x in offered)
    assert "share one payment" in s.person.text


def test_a_failed_model_call_is_explained_and_changes_nothing(world):
    bad = models.Tried(False, 1.0, 0.0, "the provider refused the key (HTTP 401).", 401)
    s = world(KEY, "", "q")
    s.call_model = lambda env, page: bad
    stop(s)
    assert "refused the key" in s.person.text and not s.env_file.exists()
    s = world(environ={"LEDGERLINE_VLM_API_KEY": KEY}, interactive=False)
    s.call_model = lambda env, page: bad
    assert stop(s).code == FAILED


def test_enter_after_a_model_that_is_gone_leads_to_another_one(world):
    """A miner.env from last month can name a model that the provider has retired since."""
    s = world("", "", check_only=True)  # Enter, then Enter for the first model on the list
    s.save_env({"LEDGERLINE_VLM_PROVIDER": "openai", "LEDGERLINE_VLM_API_KEY": KEY,
                "LEDGERLINE_VLM_BASE_URL": "https://openrouter.ai/api/v1",
                "LEDGERLINE_VLM_MODEL": "old/retired-1"})
    works, asked = s.call_model, []

    def call(env, page):
        asked.append(env["LEDGERLINE_VLM_MODEL"])
        if asked[-1] == "old/retired-1":
            return models.Tried(False, 0.2, 0.0, "the provider does not have the model", 404)
        return works(env, page)

    s.call_model = call
    assert s.go() == DONE
    assert asked[0] == "old/retired-1" and asked[1] in models.SUGGESTED and len(asked) == 2
    env = envfile.read(s.env_file)
    assert env["LEDGERLINE_VLM_MODEL"] == asked[1] and env["LEDGERLINE_VLM_API_KEY"] == KEY
    assert "try again" not in s.person.text


def test_an_unknown_key_is_asked_about_never_guessed(world):
    s = world("sk-abcdefabcdef", "5", "https://api.example.com/v1/", "big-vision", check_only=True)
    s.go()
    env = envfile.read(s.env_file)
    assert (env["LEDGERLINE_VLM_BASE_URL"], env["LEDGERLINE_VLM_MODEL"]) == (
        "https://api.example.com/v1", "big-vision")


def test_a_miner_set_up_by_hand_is_taken_over(world):
    make_wallet(world.machine.wallets)
    env_file = world.clone / "miner.env"
    env_file.write_text(f"# mine\nLEDGERLINE_WALLET_NAME='ll-miner'\nLEDGERLINE_PORT=8095\n"
                        f"LEDGERLINE_ALLOWLIST='{flow.VALIDATOR},{HOT}'\n"
                        f"LEDGERLINE_VLM_BASE_URL='https://openrouter.ai/api/v1'\n"
                        f"LEDGERLINE_VLM_MODEL=\"x/y\"  # good one\nLEDGERLINE_VLM_API_KEY='{KEY}'\n"
                        "LEDGERLINE_VLM_UPRIGHT='0'\n")
    s = world("y")
    assert s.go() == DONE
    env = envfile.read(env_file)
    assert env["LEDGERLINE_ALLOWLIST"] == flow.VALIDATOR and "Only the validator stays" in s.person.text
    assert (env["LEDGERLINE_PORT"], env["LEDGERLINE_VLM_MODEL"]) == ("8095", "x/y")
    assert env["LEDGERLINE_VLM_UPRIGHT"] == "0" and env_file.read_text().startswith("# mine\n")


def test_an_edit_by_hand_is_tested_again(world):
    world(KEY, "", check_only=True).go()
    f = world.clone / "miner.env"
    f.write_text(f.read_text().replace(KEY, KEY[:-1] + "0"))
    os.utime(f, ns=(1, 1))
    s = world(check_only=True)
    s.go()
    assert len(s.calls["model"]) == 2 and s.calls["score"] == 2


def test_wallets_on_this_machine_are_offered_not_guessed(world):
    make_wallet(world.machine.wallets, "old", "h1")
    s = world(KEY, "", "2", check_only=True)
    s.go()
    assert envfile.read(s.env_file)["LEDGERLINE_WALLET_NAME"] == "ll-miner"
    assert s.machine.count("btcli", "create") == 1
    s = world(environ={"LEDGERLINE_WALLET_NAME": "../x"}, check_only=True)
    with pytest.raises(ConfigError):
        s.go()


def test_a_hotkey_with_a_password_is_refused(world):
    make_wallet(world.machine.wallets, locked=True)
    assert "password" in str(stop(world(KEY, "")))


def test_linger_is_asked_for_before_sudo(world):
    world.machine.linger = False
    s = world(KEY, "", "n", "y")
    s.go()
    assert not s.machine.count("sudo") and "stops when you log out" in s.person.text


def test_dry_run_only_prints(world):
    s = world()
    assert s.plan() == DONE
    assert not s.env_file.exists() and not s.work.exists()
    assert not s.calls["model"] and not s.calls["look"] and not s.machine.count("btcli")
    assert "btcli -n test subnets register --netuid 697" in s.person.text


def test_dry_run_asks_nothing(world):
    make_wallet(world.machine.wallets, "old", "h1")
    s = world()  # a question would fail the test
    assert s.plan() == DONE and "ask which to use" in s.person.text


def test_status_reads_and_changes_nothing(world, monkeypatch):
    world(KEY, "", "y").go()
    log = {"round": 1032, "miners": [{"hotkey": HOT, "results": [
        {"score": 1.0, "valid": True, "reason": ""}, {"score": 0.0, "valid": False,
                                                      "reason": "timeout"}]}]}
    monkeypatch.setattr(flow.Start, "newest", lambda self: log)
    ran = len(world.machine.ran)
    s = world()
    assert s.status() == DONE
    said = s.person.text
    for part in ("running (systemd) on port 8091", f"reachable at {IP}:8091", "uid 17",
                 "round 1032: 0.500, 1 of 2 answers valid (timeout)"):
        assert part in said
    assert KEY not in said
    assert not [a for a in world.machine.ran[ran:] if a[0] == "btcli" or "restart" in a]


def test_status_before_the_setup(world):
    with pytest.raises(Stop, match="nothing is set up"):
        world().status()


def test_the_validator_is_the_one_the_site_names(world):
    text = (flow.Path(__file__).resolve().parents[2] / "README.md").parent
    docs = (text / "site" / "content" / "docs" / "troubleshooting.md").read_text(encoding="utf-8")
    assert flow.VALIDATOR in docs


def test_state_never_holds_the_key(world):
    world(KEY, "", "y").go()
    state = (world.clone / ".start" / "state.json").read_text()
    assert KEY not in state and set(json.loads(state)) <= {"env_stamp", "tested", "scored",
                                                          "service"}
