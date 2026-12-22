"""Process settings from environment variables. Values are never logged.

Error messages name the variable, never its value (some of them are secrets).
"""

from __future__ import annotations

import functools
import importlib.util
import ipaddress
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from .miner.backends.vlm import VlmConfig
from .score.mechanism import MECHANISMS

# Review N1: see MinerSettings.limit_concurrency.
DEFAULT_LIMIT_CONCURRENCY = 900


class ConfigError(ValueError):
    pass


def check_env_clean(env: Mapping[str, str]) -> None:
    """Reject (never strip) LEDGERLINE_* values with a control character. A CRLF env file read
    by `set -a; . file` yields values ending in a carriage return that would otherwise be
    silently mis-parsed ("Unknown network 'test\r'")."""
    for k, v in env.items():
        if not k.startswith("LEDGERLINE_"):
            continue
        if v != v.strip("\t"):
            raise ConfigError(f"{k} starts or ends with a tab: fix the env file")
        for ch in v:
            if ch == "\r":
                raise ConfigError(f"{k} contains a carriage return: convert the env file to "
                                  "LF line endings")
            if (ord(ch) < 32 and ch not in "\t\n") or ord(ch) == 127:
                raise ConfigError(f"{k} contains a control character (U+{ord(ch):04X}): "
                                  "fix the env file")


def _clean_env(fn):
    @functools.wraps(fn)
    def wrapper(env, *a, **kw):
        check_env_clean(env)
        return fn(env, *a, **kw)

    return wrapper


def _req(env: Mapping[str, str], key: str) -> str:
    v = env.get(key, "").strip()
    if not v:
        raise ConfigError(f"{key} is required")
    return v


def _csv(v: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in v.split(",") if x.strip())


SS58 = re.compile(r"^5[1-9A-HJ-NP-Za-km-z]{47}$")
_TRUE = ("1", "true", "yes", "on")
_FALSE = ("0", "false", "no", "off")


def _bool(env: Mapping[str, str], key: str, default: str) -> bool:
    v = env.get(key, default).strip().lower()
    if v in _TRUE:
        return True
    if v in _FALSE:
        return False
    raise ConfigError(f"{key} must be one of 1/0/true/false/yes/no/on/off")


def _ss58_list(env: Mapping[str, str], key: str, *, required: bool) -> tuple[str, ...]:
    items = _csv(_req(env, key) if required else env.get(key, ""))
    if required and not items:
        raise ConfigError(f"{key} must list at least one hotkey")
    if not all(SS58.match(x) for x in items):
        raise ConfigError(f"{key} entries must be ss58 hotkeys (48 characters, starting with 5)")
    return items


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _url(env: Mapping[str, str], key: str, *, https_only: bool = False) -> str:
    v = _req(env, key)
    try:
        u = urlsplit(v)
        host = u.hostname
    except ValueError:
        raise ConfigError(f"{key} is not a valid URL") from None
    if u.scheme not in ("http", "https") or not host:
        raise ConfigError(f"{key} must be an http(s) URL with a host")
    if https_only and u.scheme != "https" and not _is_loopback(host):
        raise ConfigError(f"{key} must be https unless the host is loopback")
    return v


@_clean_env
def upstream_from_env(env: Mapping[str, str]) -> tuple[str, str]:
    """Validated (url, hotkey) of the miner a copy/perturb backend forwards to."""
    url = _url(env, "LEDGERLINE_UPSTREAM_URL")
    hk = _req(env, "LEDGERLINE_UPSTREAM_HOTKEY")
    if not SS58.match(hk):
        raise ConfigError("LEDGERLINE_UPSTREAM_HOTKEY must be an ss58 hotkey")
    return url, hk


def _int(env: Mapping[str, str], key: str, default: str | None) -> int:
    v = _req(env, key) if default is None else env.get(key, default).strip()
    if not v.isascii() or not v.isdigit():
        raise ConfigError(f"{key} must be a non-negative integer")
    return int(v)


def _int_range(env: Mapping[str, str], key: str, default: str, lo: int, hi: int) -> int:
    n = _int(env, key, default)
    if not lo <= n <= hi:
        raise ConfigError(f"{key} must be in {lo}..{hi}")
    return n


def _pos_float(env: Mapping[str, str], key: str, default: str, minimum: float = 0.0) -> float:
    try:
        v = float(env.get(key, default))
    except ValueError:
        raise ConfigError(f"{key} must be a positive number") from None
    if not math.isfinite(v) or v <= 0 or v < minimum:
        raise ConfigError(f"{key} must be a number >= {minimum:g}" if minimum
                          else f"{key} must be a positive number")
    return v


@dataclass(frozen=True)
class WalletSettings:
    name: str
    hotkey: str
    path: str = field(repr=False)


@_clean_env
def wallet_settings(env: Mapping[str, str]) -> WalletSettings:
    return WalletSettings(env.get("LEDGERLINE_WALLET_NAME", "ledgerline"),
                          _req(env, "LEDGERLINE_WALLET_HOTKEY"),
                          env.get("LEDGERLINE_WALLET_PATH", "~/ledgerline/wallets"))


@dataclass(frozen=True)
class MinerSettings:
    wallet: WalletSettings
    backend: str
    host: str
    port: int
    allowlist: tuple[str, ...]
    upstream_url: str
    upstream_hotkey: str
    # Backends running at once. 8 covers the validator's fan-in at miner-vlm: 2 in flight from
    # the validator itself plus 2 each relayed by copy-1, copy-2 and perturb (review I6).
    max_concurrency: int = 8
    # uvicorn: connections + in-flight requests before 503s, and idle keep-alive seconds. The
    # axon port is public on chain. uvicorn counts a connection from the moment it opens and has
    # no header-read timeout, so idle sockets hold slots indefinitely: the limit must be high
    # enough that a trivial idle-connection flood cannot 503 the validator (review N1). Worst
    # case memory: a connection failing the header pre-check buffers <= ~64 KB (h11 high-water
    # mark), so 900 * 64 KB ~= 58 MB per miner, ~0.5 GB for 9 miners; idle ones hold ~0.
    limit_concurrency: int = DEFAULT_LIMIT_CONCURRENCY
    keepalive_s: int = 5


@_clean_env
def miner_settings(env: Mapping[str, str], backend: str) -> MinerSettings:
    allow = _ss58_list(env, "LEDGERLINE_ALLOWLIST", required=True)
    up_url = up_hk = ""
    if backend in ("copy", "perturb", "noisy"):
        up_url, up_hk = upstream_from_env(env)
    port = _int(env, "LEDGERLINE_PORT", "8091")
    if not 1 <= port <= 65535:
        raise ConfigError("LEDGERLINE_PORT must be in 1..65535")
    conc = _int_range(env, "LEDGERLINE_MAX_CONCURRENCY", "8", 1, 64)
    limit = _int_range(env, "LEDGERLINE_LIMIT_CONCURRENCY",
                        str(DEFAULT_LIMIT_CONCURRENCY), 2, 4096)
    if limit <= conc:
        raise ConfigError("LEDGERLINE_LIMIT_CONCURRENCY must be greater than "
                          "LEDGERLINE_MAX_CONCURRENCY")
    return MinerSettings(wallet_settings(env), backend, env.get("LEDGERLINE_HOST", "0.0.0.0"),
                         port, allow, up_url, up_hk, max_concurrency=conc,
                         limit_concurrency=limit,
                         keepalive_s=_int_range(env, "LEDGERLINE_KEEPALIVE_S", "5", 1, 120))


@dataclass(frozen=True)
class ValidatorSettings:
    wallet: WalletSettings
    network: str
    netuid: int
    data_dir: Path
    public_dir: Path
    allow_local: bool
    exclude_hotkeys: frozenset[str]
    poll_s: float
    code_sha_file: Path | None = None
    max_failures: int = 10
    poll_deadline_s: int = 900
    formula: str | None = None
    coldkey_exempt: frozenset[str] = frozenset()


def _formula(env: Mapping[str, str]) -> str | None:
    """LEDGERLINE_FORMULA: the weight formula to switch to (logged as formula_change). Unset or
    empty keeps the formula in state.json, so deploying new code alone changes no payout."""
    v = env.get("LEDGERLINE_FORMULA", "").strip()
    if not v:
        return None
    if v not in MECHANISMS:
        raise ConfigError(f"LEDGERLINE_FORMULA must be one of {'/'.join(sorted(MECHANISMS))}")
    return v


def _netuid(env: Mapping[str, str]) -> int:
    n = _int(env, "LEDGERLINE_NETUID", None)
    if n > 65535:
        raise ConfigError("LEDGERLINE_NETUID must be at most 65535")
    return n


@_clean_env
def chain_read_target(env: Mapping[str, str], network: str | None, netuid: int | None,
                      logged_netuid: int | None = None) -> tuple[str, int]:
    """(network, netuid) for a read-only chain check (`ledgerline recompute --chain`): a judge
    needs no wallet and no validator settings (final review I3). The network is `network`,
    else LEDGERLINE_NETWORK, else test; the netuid is `netuid`, else LEDGERLINE_NETUID, else
    the netuid the logs carry."""
    net = network or env.get("LEDGERLINE_NETWORK", "").strip() or "test"
    if netuid is not None:
        return net, netuid
    if env.get("LEDGERLINE_NETUID", "").strip():
        return net, _netuid(env)
    if logged_netuid is not None:
        return net, logged_netuid
    raise ConfigError("the subnet to read is unknown: pass --netuid (697 for Ledgerline on "
                      "testnet) or set LEDGERLINE_NETUID")


@_clean_env
def validator_settings(env: Mapping[str, str]) -> ValidatorSettings:
    return ValidatorSettings(
        wallet=wallet_settings(env),
        network=env.get("LEDGERLINE_NETWORK", "test"),
        netuid=_netuid(env),
        data_dir=Path(env.get("LEDGERLINE_DATA_DIR", "~/ledgerline/data")).expanduser(),
        public_dir=Path(env.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")).expanduser(),
        allow_local=_bool(env, "LEDGERLINE_ALLOW_LOCAL", "0"),
        exclude_hotkeys=frozenset(_ss58_list(env, "LEDGERLINE_EXCLUDE_HOTKEYS", required=False)),
        poll_s=_pos_float(env, "LEDGERLINE_POLL_S", "12", 1.0),
        code_sha_file=(Path(v).expanduser() if (v := env.get("LEDGERLINE_CODE_SHA_FILE", "")
                                                .strip()) else None),
        max_failures=_int_range(env, "LEDGERLINE_MAX_FAILURES", "10", 1, 10_000),
        # Poll watchdog (review Minor 7): at least 5 min, above a worst-case round (~3 min).
        poll_deadline_s=_int_range(env, "LEDGERLINE_POLL_DEADLINE_S", "900", 300, 86_400),
        formula=_formula(env),
        coldkey_exempt=frozenset(_ss58_list(env, "LEDGERLINE_COLDKEY_LINK_EXEMPT",
                                            required=False)),
    )


VLM_PROVIDERS = ("openai", "anthropic")
VLM_EFFORTS = ("low", "medium", "high", "xhigh", "max")  # anthropic output_config.effort
VLM_REASONING_EFFORTS = ("none", "minimal", "low", "medium", "high", "max")  # openai payload
ANTHROPIC_HOST = "api.anthropic.com"
_WORKSPACE_ID = re.compile(r"wrkspc_[A-Za-z0-9]+")
_VLM_MAX_TOKENS = {"openai": "4096", "anthropic": "8000"}  # Claude counts thinking tokens too


def _choice(env: Mapping[str, str], key: str, default: str, choices: tuple[str, ...]) -> str:
    v = env.get(key, default).strip().lower()
    if v not in choices:
        raise ConfigError(f"{key} must be one of {'/'.join(choices)}")
    return v


@_clean_env
def vlm_config(env: Mapping[str, str], *, default_variant: str = "a") -> VlmConfig:
    provider = _choice(env, "LEDGERLINE_VLM_PROVIDER", "openai", VLM_PROVIDERS)
    common = {"model": _req(env, "LEDGERLINE_VLM_MODEL"),
              "api_key": _req(env, "LEDGERLINE_VLM_API_KEY"),
              "prompt_variant": env.get("LEDGERLINE_VLM_PROMPT_VARIANT", default_variant),
              "max_tokens": _int_range(env, "LEDGERLINE_VLM_MAX_TOKENS",
                                       _VLM_MAX_TOKENS[provider], 256, 32000),
              "provider": provider,
              "upright": _bool(env, "LEDGERLINE_VLM_UPRIGHT", "0")}
    if common["upright"] and importlib.util.find_spec("rapidocr") is None:
        raise ConfigError("LEDGERLINE_VLM_UPRIGHT needs the ocr extra (rapidocr)")
    if provider == "anthropic":
        # BASE_URL optional (unset = https://api.anthropic.com, passed explicitly by the
        # backend); JSON_MODE and REASONING_EFFORT ignored.
        base_url = (_url(env, "LEDGERLINE_VLM_BASE_URL", https_only=True)
                    if env.get("LEDGERLINE_VLM_BASE_URL", "").strip() else "")
        host = (urlsplit(base_url).hostname or "") if base_url else ""
        if base_url and host != ANTHROPIC_HOST and not _is_loopback(host):
            # The key is sent to whatever this names: only Anthropic, or a local test server.
            raise ConfigError(f"LEDGERLINE_VLM_BASE_URL points the Anthropic key at {host}; "
                              "remove the line or use an Anthropic endpoint")
        ws = env.get("LEDGERLINE_VLM_WORKSPACE_ID")
        if ws is not None and not _WORKSPACE_ID.fullmatch(ws):
            raise ConfigError("LEDGERLINE_VLM_WORKSPACE_ID must look like wrkspc_<letters and "
                              "digits> (Console > Settings > Workspaces)")
        return VlmConfig(base_url=base_url,
                         effort=_choice(env, "LEDGERLINE_VLM_EFFORT", "low", VLM_EFFORTS),
                         workspace_id=ws, **common)
    reasoning = None
    if "LEDGERLINE_VLM_REASONING_EFFORT" in env:
        reasoning = _choice(env, "LEDGERLINE_VLM_REASONING_EFFORT", "", VLM_REASONING_EFFORTS)
    return VlmConfig(base_url=_url(env, "LEDGERLINE_VLM_BASE_URL", https_only=True),
                     json_mode=_bool(env, "LEDGERLINE_VLM_JSON_MODE", "1"),
                     reasoning_effort=reasoning, **common)


@dataclass(frozen=True)
class ResultCacheSettings:
    enabled: bool = False
    ttl_s: int = 1800
    max_entries: int = 512


@_clean_env
def result_cache_settings(env: Mapping[str, str]) -> ResultCacheSettings:
    """The vlm miners' single-flight result cache (relays resend the same image in a round)."""
    return ResultCacheSettings(
        enabled=_bool(env, "LEDGERLINE_RESULT_CACHE", "0"),
        ttl_s=_int_range(env, "LEDGERLINE_RESULT_CACHE_TTL_S", "1800", 1, 86400),
        max_entries=_int_range(env, "LEDGERLINE_RESULT_CACHE_MAX", "512", 1, 10_000))


ROUND_DELTA_ENV = "LEDGERLINE_ROUND_DELTA"
DEFAULT_ROUND_DELTA = 200  # = validator.randomness.DELTA (spec §4.1); a test pins the two equal
# Floor, 100 drand rounds = 5 min (review Minor 4). Two limits; the higher floor wins:
# - Commitment budget (spec §4.3): 3,100 bytes per tempo, and each round commits once (the
#   fields are Sha256 32 + Raw 24 + Sha256 32 = 88 bytes, ~100 encoded). A tempo is
#   360 blocks x 12 s = 4,320 s = 1,440 drand rounds, so it holds ceil(1440 / D) rounds:
#   at most 31 commits needs D >= 47. D = 100 gives at most 15 a tempo (~1,500 bytes, under
#   half the budget, which leaves room for the init commit and anything else on the hotkey).
# - A round must fit in its interval, or the next index is due before this one ends and is
#   recorded as missed. Worst case per round: K = 8 documents at 2 in flight per miner and a
#   20 s timeout is 4 x 20 = 80 s of queries, plus rendering and OCR-scoring 8 documents
#   (an estimate of ~1 min), plus the commit and set_weights extrinsics (a block or two each):
#   about 3 min. D = 60 (3 min) would leave no margin; 100 leaves about 2 min.
# The live testnet anchor uses 600 (30 min); the default is the spec's 200 (10 min).
MIN_ROUND_DELTA = 100
# 7200 drand rounds = 6 h. Weights go out at most once per round, and the activity cutoff is
# 5000 blocks (~16.7 h): above ~20000 the validator could go inactive, and one missed round
# halves the margin, so the ceiling stays far below that.
MAX_ROUND_DELTA = 7200


@_clean_env
def round_delta(env: Mapping[str, str]) -> int:
    """Δ in drand quicknet rounds (3 s each) for a NEW anchor. Read only by `validator init`:
    `validator run` takes Δ from the committed anchor."""
    return _int_range(env, ROUND_DELTA_ENV, str(DEFAULT_ROUND_DELTA), MIN_ROUND_DELTA,
                      MAX_ROUND_DELTA)


# --- Public gateway (Plan 4, spec §10) ---------------------------------------------------------


@dataclass(frozen=True)
class GatewaySettings:
    wallet: WalletSettings
    trusted: tuple[tuple[str, str], ...]  # (miner hotkey, base URL), in fallback order
    public_dir: Path
    gateway_dir: Path
    public_url: str
    ip_per_hour: int
    daily_calls: int
    keyed_reserve: int
    timeout_s: float
    max_inflight: int


def _overlap(a: Path, b: Path) -> bool:
    a, b = a.expanduser().resolve(), b.expanduser().resolve()
    return a == b or a in b.parents or b in a.parents


@_clean_env
def gateway_dir(env: Mapping[str, str]) -> Path:
    """Where keys.json and usage.json live. Never inside the public dir, which port 8100 serves
    (it serves any .json file there)."""
    d = Path(env.get("LEDGERLINE_GATEWAY_DIR", "~/ledgerline/gateway")).expanduser()
    pub = Path(env.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")).expanduser()
    if _overlap(d, pub):
        raise ConfigError("LEDGERLINE_GATEWAY_DIR must not overlap LEDGERLINE_PUBLIC_DIR")
    return d


@_clean_env
def gateway_key_daily(env: Mapping[str, str]) -> int:
    return _int_range(env, "LEDGERLINE_GATEWAY_KEY_DAILY", "20", 1, 10_000)


def _trusted(env: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    """LEDGERLINE_GATEWAY_TRUSTED: comma-separated <ss58 hotkey>@<base URL>. A URL is http only
    on a loopback host: an upload never crosses the internet in clear text."""
    key = "LEDGERLINE_GATEWAY_TRUSTED"
    out: list[tuple[str, str]] = []
    for item in _csv(_req(env, key)):
        hk, sep, url = item.partition("@")
        bad = ConfigError(f"{key} entries must be <ss58 hotkey>@<http(s) URL>")
        try:
            u = urlsplit(url)
            host, _ = u.hostname, u.port  # .port raises on a bad port
        except ValueError:
            raise bad from None
        if not sep or not SS58.match(hk) or u.scheme not in ("http", "https") or not host:
            raise bad
        if u.scheme == "http" and not _is_loopback(host):
            raise ConfigError(f"{key}: a URL must be https unless the host is loopback")
        if u.path not in ("", "/") or u.query or u.fragment or u.username:
            raise ConfigError(f"{key}: a URL is a base URL (scheme, host, port) only")
        out.append((hk, url.rstrip("/")))
    if len({hk for hk, _ in out}) != len(out):
        raise ConfigError(f"{key} lists a hotkey twice")
    return tuple(out)


@_clean_env
def gateway_settings(env: Mapping[str, str]) -> GatewaySettings:
    public_url = env.get("LEDGERLINE_PUBLIC_URL", "").strip()
    if public_url:
        _url(env, "LEDGERLINE_PUBLIC_URL")
    daily_calls = _int_range(env, "LEDGERLINE_GATEWAY_DAILY_CALLS", "200", 1, 100_000)
    return GatewaySettings(
        wallet=wallet_settings(env), trusted=_trusted(env),
        public_dir=Path(env.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")).expanduser(),
        gateway_dir=gateway_dir(env), public_url=public_url.rstrip("/"),
        ip_per_hour=_int_range(env, "LEDGERLINE_GATEWAY_IP_PER_HOUR", "10", 1, 10_000),
        daily_calls=daily_calls,
        # miner calls a day that only requests with an API key may spend
        keyed_reserve=_int_range(env, "LEDGERLINE_GATEWAY_KEYED_RESERVE", "50", 0, daily_calls),
        timeout_s=float(_int_range(env, "LEDGERLINE_GATEWAY_TIMEOUT_S", "20", 5, 60)),
        max_inflight=_int_range(env, "LEDGERLINE_GATEWAY_MAX_INFLIGHT", "2", 1, 8))


@dataclass(frozen=True)
class SelfcheckSettings:
    public_dir: Path
    public_url: str
    network: str
    netuid: int
    code_sha_file: Path | None


@_clean_env
def selfcheck_settings(env: Mapping[str, str]) -> SelfcheckSettings:
    """`ledgerline selfcheck` reads validator.env: the same public dir, network and netuid."""
    public_url = env.get("LEDGERLINE_PUBLIC_URL", "").strip()
    if public_url:
        _url(env, "LEDGERLINE_PUBLIC_URL")
    network, netuid = chain_read_target(env, None, None)
    sha = env.get("LEDGERLINE_CODE_SHA_FILE", "").strip()
    return SelfcheckSettings(
        public_dir=Path(env.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")).expanduser(),
        public_url=public_url.rstrip("/"), network=network, netuid=netuid,
        code_sha_file=Path(sha).expanduser() if sha else None)
