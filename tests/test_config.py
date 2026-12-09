from pathlib import Path

import pytest

from ledgerline.config import ConfigError, miner_settings, validator_settings, vlm_config

BASE = {"LEDGERLINE_WALLET_HOTKEY": "m1", "LEDGERLINE_ALLOWLIST": "5Vali, 5Copy ,"}


def test_miner_settings_defaults():
    s = miner_settings(BASE, "random")
    assert (s.wallet.name, s.wallet.hotkey, s.host, s.port) == ("ledgerline", "m1", "0.0.0.0", 8091)
    assert s.allowlist == ("5Vali", "5Copy")


def test_missing_required_names_the_variable():
    with pytest.raises(ConfigError, match="LEDGERLINE_ALLOWLIST"):
        miner_settings({"LEDGERLINE_WALLET_HOTKEY": "m1"}, "random")
    with pytest.raises(ConfigError, match="LEDGERLINE_UPSTREAM_URL"):
        miner_settings(BASE, "copy")


def test_bad_port_rejected():
    with pytest.raises(ConfigError, match="LEDGERLINE_PORT"):
        miner_settings({**BASE, "LEDGERLINE_PORT": "http"}, "random")
    with pytest.raises(ConfigError, match="LEDGERLINE_PORT"):
        miner_settings({**BASE, "LEDGERLINE_PORT": "70000"}, "random")


def test_validator_settings():
    s = validator_settings({"LEDGERLINE_WALLET_HOTKEY": "v", "LEDGERLINE_NETUID": "412",
                            "LEDGERLINE_EXCLUDE_HOTKEYS": "a,b", "LEDGERLINE_ALLOW_LOCAL": "1"})
    assert s.network == "test" and s.netuid == 412 and s.allow_local is True
    assert s.exclude_hotkeys == frozenset({"a", "b"})
    assert s.data_dir == Path("~/ledgerline/data").expanduser()
    assert s.poll_s == 12.0


def test_validator_netuid_required_and_poll_validated():
    base = {"LEDGERLINE_WALLET_HOTKEY": "v"}
    with pytest.raises(ConfigError, match="LEDGERLINE_NETUID"):
        validator_settings(base)
    for bad in ("soon", "0", "-3", "nan", "inf"):
        with pytest.raises(ConfigError, match="LEDGERLINE_POLL_S"):
            validator_settings({**base, "LEDGERLINE_NETUID": "1", "LEDGERLINE_POLL_S": bad})


def test_vlm_config_hides_key():
    env = {"LEDGERLINE_VLM_BASE_URL": "https://x/v1", "LEDGERLINE_VLM_MODEL": "m",
           "LEDGERLINE_VLM_API_KEY": "sk-secret"}
    c = vlm_config(env, default_variant="b")
    assert c.prompt_variant == "b" and c.json_mode is True
    assert "sk-secret" not in repr(c) and "sk-secret" not in str(c)
    with pytest.raises(ConfigError, match="LEDGERLINE_VLM_API_KEY"):
        vlm_config({k: v for k, v in env.items() if "KEY" not in k})


def test_config_errors_never_contain_the_key():
    key = "sk-top-secret-123"
    env = {"LEDGERLINE_VLM_BASE_URL": "https://x/v1", "LEDGERLINE_VLM_API_KEY": key}
    with pytest.raises(ConfigError, match="LEDGERLINE_VLM_MODEL") as e:
        vlm_config(env)
    assert key not in str(e.value) and key not in repr(e.value)
    with pytest.raises(ConfigError) as e2:
        vlm_config({**env, "LEDGERLINE_VLM_MODEL": "m", "LEDGERLINE_VLM_BASE_URL": " "})
    assert key not in str(e2.value)
