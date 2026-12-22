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
    assert miner_settings({**BASE, **UP}, "noisy").upstream_hotkey == COPY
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


ANT = {"LEDGERLINE_VLM_PROVIDER": "anthropic", "LEDGERLINE_VLM_MODEL": "claude-haiku-5-5",
       "LEDGERLINE_VLM_API_KEY": "sk-ant-secret"}
OAI = {"LEDGERLINE_VLM_BASE_URL": "https://x/v1", "LEDGERLINE_VLM_MODEL": "m",
       "LEDGERLINE_VLM_API_KEY": "sk-secret"}


def test_vlm_provider_defaults_to_openai():
    c = vlm_config(OAI)
    assert c.provider == "openai" and c.max_tokens == 4096 and c.reasoning_effort is None


def test_vlm_provider_anthropic_defaults():
    c = vlm_config(ANT)
    assert c.provider == "anthropic" and c.model == "claude-haiku-5-5"
    assert c.base_url == "" and c.effort == "low" and c.max_tokens == 8000
    assert "sk-ant-secret" not in repr(c) and "sk-ant-secret" not in str(c)
    # JSON_MODE is ignored for anthropic, even if it is not a boolean
    assert vlm_config({**ANT, "LEDGERLINE_VLM_JSON_MODE": "x"}).provider == "anthropic"
    for k in ("LEDGERLINE_VLM_MODEL", "LEDGERLINE_VLM_API_KEY"):
        with pytest.raises(ConfigError, match=k) as e:
            vlm_config({kk: v for kk, v in ANT.items() if kk != k})
        assert "sk-ant-secret" not in str(e.value)


def test_vlm_provider_anthropic_base_url_optional_but_https():
    for ok in ("https://api.anthropic.com", "https://api.anthropic.com/",
               "https://API.anthropic.com", "http://localhost:8080", "http://127.0.0.1:9/a"):
        assert vlm_config({**ANT, "LEDGERLINE_VLM_BASE_URL": ok}).base_url == ok
    assert vlm_config({**ANT, "LEDGERLINE_VLM_BASE_URL": " "}).base_url == ""
    with pytest.raises(ConfigError, match="LEDGERLINE_VLM_BASE_URL"):
        vlm_config({**ANT, "LEDGERLINE_VLM_BASE_URL": "http://api.anthropic.com"})


def test_vlm_anthropic_base_url_must_be_an_anthropic_endpoint():
    for bad, host in (("https://gw.x", "gw.x"),
                      ("https://api.anthropic.com.evil.test/v1", "api.anthropic.com.evil.test"),
                      ("https://vlm.example.invalid/v1", "vlm.example.invalid"),
                      ("https://anthropic.com", "anthropic.com")):
        with pytest.raises(ConfigError, match="LEDGERLINE_VLM_BASE_URL") as e:
            vlm_config({**ANT, "LEDGERLINE_VLM_BASE_URL": bad})
        assert (f"points the Anthropic key at {host}; remove the line or use an Anthropic "
                "endpoint") in str(e.value)
        assert "sk-ant-secret" not in str(e.value)


def test_vlm_provider_rejected():
    for bad in ("claude", "", "openai2"):
        with pytest.raises(ConfigError, match="LEDGERLINE_VLM_PROVIDER"):
            vlm_config({**OAI, "LEDGERLINE_VLM_PROVIDER": bad})
    assert vlm_config({**OAI, "LEDGERLINE_VLM_PROVIDER": "OpenAI"}).provider == "openai"


def test_vlm_effort_validated():
    for ok in ("low", "medium", "high", "xhigh", "max"):
        assert vlm_config({**ANT, "LEDGERLINE_VLM_EFFORT": ok}).effort == ok
    for bad in ("", "none", "minimal", "huge"):
        with pytest.raises(ConfigError, match="LEDGERLINE_VLM_EFFORT"):
            vlm_config({**ANT, "LEDGERLINE_VLM_EFFORT": bad})


def test_vlm_max_tokens_bounds():
    for env in (OAI, ANT):
        assert vlm_config({**env, "LEDGERLINE_VLM_MAX_TOKENS": "256"}).max_tokens == 256
        assert vlm_config({**env, "LEDGERLINE_VLM_MAX_TOKENS": "32000"}).max_tokens == 32000
        for bad in ("255", "32001", "-1", "4k", ""):
            with pytest.raises(ConfigError, match="LEDGERLINE_VLM_MAX_TOKENS"):
                vlm_config({**env, "LEDGERLINE_VLM_MAX_TOKENS": bad})


def test_vlm_reasoning_effort_openai_only():
    for ok in ("none", "minimal", "low", "medium", "high", "max"):
        assert vlm_config({**OAI, "LEDGERLINE_VLM_REASONING_EFFORT": ok}).reasoning_effort == ok
    for bad in ("", "xhigh", "fast"):
        with pytest.raises(ConfigError, match="LEDGERLINE_VLM_REASONING_EFFORT"):
            vlm_config({**OAI, "LEDGERLINE_VLM_REASONING_EFFORT": bad})


def test_result_cache_settings():
    from ledgerline.config import result_cache_settings

    s = result_cache_settings({})
    assert (s.enabled, s.ttl_s, s.max_entries) == (False, 1800, 512)
    s = result_cache_settings({"LEDGERLINE_RESULT_CACHE": "on",
                               "LEDGERLINE_RESULT_CACHE_TTL_S": "86400",
                               "LEDGERLINE_RESULT_CACHE_MAX": "10000"})
    assert (s.enabled, s.ttl_s, s.max_entries) == (True, 86400, 10000)
    for key, bad in (("LEDGERLINE_RESULT_CACHE", "maybe"),
                     ("LEDGERLINE_RESULT_CACHE_TTL_S", "0"),
                     ("LEDGERLINE_RESULT_CACHE_TTL_S", "86401"),
                     ("LEDGERLINE_RESULT_CACHE_TTL_S", "1.5"),
                     ("LEDGERLINE_RESULT_CACHE_MAX", "0"),
                     ("LEDGERLINE_RESULT_CACHE_MAX", "10001")):
        with pytest.raises(ConfigError, match=key):
            result_cache_settings({key: bad})


def test_round_delta():
    from ledgerline.config import round_delta
    from ledgerline.validator.randomness import DELTA

    assert round_delta({}) == DELTA == 200
    assert round_delta({"LEDGERLINE_ROUND_DELTA": "600"}) == 600
    assert round_delta({"LEDGERLINE_ROUND_DELTA": "100"}) == 100  # the floor: 5 min
    assert round_delta({"LEDGERLINE_ROUND_DELTA": "7200"}) == 7200  # 6 h, well inside the
    # 5000-block (~16.7 h) activity cutoff even with a missed round
    for bad in ("99", "47", "20", "19", "7201", "20000", "28800", "0", "-600", "6e2", "",
                "ten"):
        with pytest.raises(ConfigError, match="LEDGERLINE_ROUND_DELTA"):
            round_delta({"LEDGERLINE_ROUND_DELTA": bad})


def test_vlm_workspace_id_anthropic_only():
    assert vlm_config(ANT).workspace_id is None
    c = vlm_config({**ANT, "LEDGERLINE_VLM_WORKSPACE_ID": "wrkspc_01AbC9"})
    assert c.workspace_id == "wrkspc_01AbC9"
    assert "wrkspc_01AbC9" not in repr(c) and "wrkspc_01AbC9" not in str(c)
    for bad in ("", "wrkspc_", "wrkspc_ab-c", "ws_123", "wrkspc_abc\n", "WRKSPC_abc",
                "wrkspc_abc def"):
        with pytest.raises(ConfigError, match="LEDGERLINE_VLM_WORKSPACE_ID") as e:
            vlm_config({**ANT, "LEDGERLINE_VLM_WORKSPACE_ID": bad})
        assert "sk-ant-secret" not in str(e.value)
    # the openai provider never reads it
    assert vlm_config({**OAI, "LEDGERLINE_VLM_WORKSPACE_ID": "junk"}).workspace_id is None


def test_round_delta_floor_keeps_the_commitment_budget():
    """Spec §4.3: 3,100 bytes of commitments per tempo (360 blocks of 12 s = 1,440 drand rounds
    of 3 s), ~100 bytes a commit, one commit per round (review Minor 4)."""
    import math

    from ledgerline.config import MIN_ROUND_DELTA

    tempo_drand_rounds = 360 * 12 // 3
    assert math.ceil(tempo_drand_rounds / MIN_ROUND_DELTA) * 100 <= 3100 // 2
    assert math.ceil(tempo_drand_rounds / 600) * 100 <= 3100  # the live anchor


# -- Plan 3: formula switch and coldkey-link exemption ---------------------------------------


def test_formula_switch_setting():
    base = {"LEDGERLINE_WALLET_HOTKEY": "v", "LEDGERLINE_NETUID": "1"}
    assert validator_settings(base).formula is None
    assert validator_settings({**base, "LEDGERLINE_FORMULA": ""}).formula is None
    assert validator_settings({**base, "LEDGERLINE_FORMULA": "v3-syn-hard"}).formula == \
        "v3-syn-hard"
    for bad in ("v2-syn-photo", "v9", "V3-SYN-HARD"):
        with pytest.raises(ConfigError, match="LEDGERLINE_FORMULA"):
            validator_settings({**base, "LEDGERLINE_FORMULA": bad})


def test_coldkey_link_exempt_setting():
    base = {"LEDGERLINE_WALLET_HOTKEY": "v", "LEDGERLINE_NETUID": "1"}
    assert validator_settings(base).coldkey_exempt == frozenset()
    s = validator_settings({**base, "LEDGERLINE_COLDKEY_LINK_EXEMPT": f"{VALI}"})
    assert s.coldkey_exempt == frozenset({VALI})
    with pytest.raises(ConfigError, match="LEDGERLINE_COLDKEY_LINK_EXEMPT"):
        validator_settings({**base, "LEDGERLINE_COLDKEY_LINK_EXEMPT": "ledgerline"})


def test_vlm_upright_is_off_unless_set_and_refused_without_the_ocr_extra(monkeypatch):
    assert vlm_config(OAI).upright is False
    pytest.importorskip("rapidocr")
    assert vlm_config({**OAI, "LEDGERLINE_VLM_UPRIGHT": "1"}).upright is True
    with pytest.raises(ConfigError, match="LEDGERLINE_VLM_UPRIGHT"):
        vlm_config({**OAI, "LEDGERLINE_VLM_UPRIGHT": "maybe"})
    monkeypatch.setattr("importlib.util.find_spec", lambda name: None)
    with pytest.raises(ConfigError, match="ocr extra"):
        vlm_config({**OAI, "LEDGERLINE_VLM_UPRIGHT": "1"})
