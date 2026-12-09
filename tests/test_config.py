from pathlib import Path

import pytest

from ledgerline.config import ConfigError, miner_settings, validator_settings, vlm_config

VALI = "5" + "A" * 47
COPY = "5" + "B" * 47
BASE = {"LEDGERLINE_WALLET_HOTKEY": "m1", "LEDGERLINE_ALLOWLIST": f"{VALI}, {COPY} ,"}


def test_miner_settings_defaults():
    s = miner_settings(BASE, "random")
    assert (s.wallet.name, s.wallet.hotkey, s.host, s.port) == ("ledgerline", "m1", "0.0.0.0", 8091)
    assert s.allowlist == (VALI, COPY)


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
                            "LEDGERLINE_EXCLUDE_HOTKEYS": f"{VALI},{COPY}", "LEDGERLINE_ALLOW_LOCAL": "1"})
    assert s.network == "test" and s.netuid == 412 and s.allow_local is True
    assert s.exclude_hotkeys == frozenset({VALI, COPY})
    assert s.data_dir == Path("~/ledgerline/data").expanduser()
    assert s.poll_s == 12.0


def test_validator_netuid_required_and_poll_validated():
    base = {"LEDGERLINE_WALLET_HOTKEY": "v"}
    with pytest.raises(ConfigError, match="LEDGERLINE_NETUID"):
        validator_settings(base)
    for bad in ("soon", "0", "0.5", "-3", "nan", "inf"):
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


UP = {"LEDGERLINE_UPSTREAM_URL": "http://1.2.3.4:8091", "LEDGERLINE_UPSTREAM_HOTKEY": COPY}


def test_allowlist_must_be_nonempty_ss58():
    for bad in (",", "5Vali", "xyz" + "A" * 45):
        with pytest.raises(ConfigError, match="LEDGERLINE_ALLOWLIST") as e:
            miner_settings({**BASE, "LEDGERLINE_ALLOWLIST": bad}, "random")
        assert bad not in str(e.value) or bad == ","


def test_upstream_validated():
    s = miner_settings({**BASE, **UP}, "copy")
    assert s.upstream_url == UP["LEDGERLINE_UPSTREAM_URL"] and s.upstream_hotkey == COPY
    for url in ("ftp://x:1", "1.2.3.4:8091", "http://", "notaurl"):
        with pytest.raises(ConfigError, match="LEDGERLINE_UPSTREAM_URL"):
            miner_settings({**BASE, **UP, "LEDGERLINE_UPSTREAM_URL": url}, "perturb")
    with pytest.raises(ConfigError, match="LEDGERLINE_UPSTREAM_HOTKEY"):
        miner_settings({**BASE, **UP, "LEDGERLINE_UPSTREAM_HOTKEY": "5Up"}, "copy")


def test_exclude_hotkeys_validated():
    with pytest.raises(ConfigError, match="LEDGERLINE_EXCLUDE_HOTKEYS"):
        validator_settings({"LEDGERLINE_WALLET_HOTKEY": "v", "LEDGERLINE_NETUID": "1",
                            "LEDGERLINE_EXCLUDE_HOTKEYS": "nope"})


def test_bool_strict_and_netuid_range():
    base = {"LEDGERLINE_WALLET_HOTKEY": "v", "LEDGERLINE_NETUID": "1"}
    with pytest.raises(ConfigError, match="LEDGERLINE_ALLOW_LOCAL"):
        validator_settings({**base, "LEDGERLINE_ALLOW_LOCAL": "maybe"})
    assert validator_settings({**base, "LEDGERLINE_ALLOW_LOCAL": "No"}).allow_local is False
    with pytest.raises(ConfigError, match="LEDGERLINE_NETUID"):
        validator_settings({**base, "LEDGERLINE_NETUID": "65536"})
    assert validator_settings({**base, "LEDGERLINE_NETUID": "65535"}).netuid == 65535


def test_vlm_base_url_https_unless_loopback():
    env = {"LEDGERLINE_VLM_MODEL": "m", "LEDGERLINE_VLM_API_KEY": "k"}
    for ok in ("https://api.x/v1", "http://localhost:8000/v1", "http://127.0.0.2/v1",
               "http://[::1]:9/v1"):
        assert vlm_config({**env, "LEDGERLINE_VLM_BASE_URL": ok}).base_url == ok
    for bad in ("http://api.x/v1", "ftp://localhost", "https://"):
        with pytest.raises(ConfigError, match="LEDGERLINE_VLM_BASE_URL"):
            vlm_config({**env, "LEDGERLINE_VLM_BASE_URL": bad})
    with pytest.raises(ConfigError, match="LEDGERLINE_VLM_JSON_MODE"):
        vlm_config({**env, "LEDGERLINE_VLM_BASE_URL": "https://x", "LEDGERLINE_VLM_JSON_MODE": "x"})


def test_wallet_path_not_in_repr():
    assert "wallets" not in repr(miner_settings(BASE, "random").wallet)


def test_miner_max_concurrency():
    from ledgerline.config import ConfigError, miner_settings

    env = {"LEDGERLINE_WALLET_HOTKEY": "m", "LEDGERLINE_ALLOWLIST": "5" + "U" * 47}
    assert miner_settings(env, "vlm").max_concurrency == 8  # review I6: the vlm fan-in
    assert miner_settings({**env, "LEDGERLINE_MAX_CONCURRENCY": "16"}, "vlm").max_concurrency == 16
    for bad in ("0", "65", "x"):
        with pytest.raises(ConfigError, match="LEDGERLINE_MAX_CONCURRENCY"):
            miner_settings({**env, "LEDGERLINE_MAX_CONCURRENCY": bad}, "vlm")


def test_miner_server_limits():
    from ledgerline.config import ConfigError, miner_settings

    env = {"LEDGERLINE_WALLET_HOTKEY": "m", "LEDGERLINE_ALLOWLIST": "5" + "U" * 47}
    s = miner_settings(env, "random")
    assert (s.limit_concurrency, s.keepalive_s) == (900, 5)  # review I7/N1 defaults (idle sockets hold slots)
    for key, bad in (("LEDGERLINE_LIMIT_CONCURRENCY", "8"),  # not above MAX_CONCURRENCY (8)
                     ("LEDGERLINE_LIMIT_CONCURRENCY", "x"), ("LEDGERLINE_KEEPALIVE_S", "0")):
        with pytest.raises(ConfigError, match=key):
            miner_settings({**env, key: bad}, "random")


def test_control_characters_in_env_values_are_rejected_not_stripped():
    """A CRLF env file must fail loudly, naming the variable."""
    from ledgerline.config import ConfigError, miner_settings, validator_settings

    base = {"LEDGERLINE_WALLET_HOTKEY": "v", "LEDGERLINE_NETUID": "1"}
    with pytest.raises(ConfigError, match="LEDGERLINE_NETWORK.*carriage return.*LF"):
        validator_settings({**base, "LEDGERLINE_NETWORK": "test\r"})
    with pytest.raises(ConfigError, match="LEDGERLINE_NETUID.*carriage return"):
        validator_settings({**base, "LEDGERLINE_NETUID": "1\r"})
    with pytest.raises(ConfigError, match="LEDGERLINE_HOST.*control character"):
        miner_settings({"LEDGERLINE_WALLET_HOTKEY": "m", "LEDGERLINE_ALLOWLIST": "5" + "U" * 47,
                        "LEDGERLINE_HOST": "0.0.0.0\x00"}, "random")
    assert validator_settings({**base, "LEDGERLINE_NETWORK": "test"}).network == "test"


def test_leading_or_trailing_tab_is_rejected_but_an_inner_tab_is_fine():
    from ledgerline.config import ConfigError, check_env_clean

    for bad in ("\tx", "x\t", "\t"):
        with pytest.raises(ConfigError, match="LEDGERLINE_X.*tab"):
            check_env_clean({"LEDGERLINE_X": bad})
    check_env_clean({"LEDGERLINE_X": "a\tb", "OTHER": "\tx\r"})  # inner tab ok; not ours
