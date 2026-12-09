"""Process settings from environment variables. Values are never logged.

Error messages name the variable, never its value (some of them are secrets).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .miner.backends.vlm import VlmConfig


class ConfigError(ValueError):
    pass


def _req(env: Mapping[str, str], key: str) -> str:
    v = env.get(key, "").strip()
    if not v:
        raise ConfigError(f"{key} is required")
    return v


def _csv(v: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in v.split(",") if x.strip())


def _bool(v: str) -> bool:
    return v.strip().lower() in ("1", "true", "yes", "on")


def _int(env: Mapping[str, str], key: str, default: str | None) -> int:
    v = _req(env, key) if default is None else env.get(key, default).strip()
    if not v.isascii() or not v.isdigit():
        raise ConfigError(f"{key} must be a non-negative integer")
    return int(v)


def _pos_float(env: Mapping[str, str], key: str, default: str) -> float:
    try:
        v = float(env.get(key, default))
    except ValueError:
        raise ConfigError(f"{key} must be a positive number") from None
    if not math.isfinite(v) or v <= 0:
        raise ConfigError(f"{key} must be a positive number")
    return v


@dataclass(frozen=True)
class WalletSettings:
    name: str
    hotkey: str
    path: str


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


def miner_settings(env: Mapping[str, str], backend: str) -> MinerSettings:
    allow = _csv(_req(env, "LEDGERLINE_ALLOWLIST"))
    up_url = up_hk = ""
    if backend in ("copy", "perturb"):
        up_url = _req(env, "LEDGERLINE_UPSTREAM_URL")
        up_hk = _req(env, "LEDGERLINE_UPSTREAM_HOTKEY")
    port = _int(env, "LEDGERLINE_PORT", "8091")
    if not 1 <= port <= 65535:
        raise ConfigError("LEDGERLINE_PORT must be in 1..65535")
    return MinerSettings(wallet_settings(env), backend, env.get("LEDGERLINE_HOST", "0.0.0.0"),
                         port, allow, up_url, up_hk)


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


def validator_settings(env: Mapping[str, str]) -> ValidatorSettings:
    return ValidatorSettings(
        wallet=wallet_settings(env),
        network=env.get("LEDGERLINE_NETWORK", "test"),
        netuid=_int(env, "LEDGERLINE_NETUID", None),
        data_dir=Path(env.get("LEDGERLINE_DATA_DIR", "~/ledgerline/data")).expanduser(),
        public_dir=Path(env.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")).expanduser(),
        allow_local=_bool(env.get("LEDGERLINE_ALLOW_LOCAL", "0")),
        exclude_hotkeys=frozenset(_csv(env.get("LEDGERLINE_EXCLUDE_HOTKEYS", ""))),
        poll_s=_pos_float(env, "LEDGERLINE_POLL_S", "12"),
    )


def vlm_config(env: Mapping[str, str], *, default_variant: str = "a") -> VlmConfig:
    return VlmConfig(base_url=_req(env, "LEDGERLINE_VLM_BASE_URL"),
                     model=_req(env, "LEDGERLINE_VLM_MODEL"),
                     api_key=_req(env, "LEDGERLINE_VLM_API_KEY"),
                     prompt_variant=env.get("LEDGERLINE_VLM_PROMPT_VARIANT", default_variant),
                     json_mode=_bool(env.get("LEDGERLINE_VLM_JSON_MODE", "1")))
