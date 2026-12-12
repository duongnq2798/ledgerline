"""Miner backend contract. A backend returns a `result` dict, or raw body bytes (adversarial)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

MinerOutput = dict[str, Any] | bytes


@dataclass(frozen=True)
class Job:
    request_id: str
    schema_id: str
    image: bytes
    mime: str
    deadline_s: float  # time left for this job when the backend starts it (not the request's)


class Backend(Protocol):
    name: str

    async def extract(self, job: Job) -> MinerOutput: ...


BACKENDS = ("vlm", "vlm-b", "baseline", "random", "prior", "oversize", "copy", "perturb",
            "noisy")


def make_backend(name: str, env: Mapping[str, str], signer: Any = None) -> Backend:
    """Build a backend by name. Heavy dependencies are imported only for the one chosen."""
    if name in ("random", "prior", "oversize", "copy", "perturb", "noisy"):
        from .adversarial import OversizeBackend, PriorBackend, ProxyBackend, RandomBackend

        if name == "random":
            return RandomBackend()
        if name == "prior":
            return PriorBackend()
        if name == "oversize":
            return OversizeBackend()
        from ...config import ConfigError, upstream_from_env

        url, hk = upstream_from_env(env)  # same validation as miner_settings
        if signer is None:
            raise ConfigError(f"{name} needs a request signer")
        return ProxyBackend(name, url, hk, signer, mode=name)
    if name in ("vlm", "vlm-b"):
        from ...config import result_cache_settings, vlm_config

        cfg = vlm_config(env, default_variant="b" if name == "vlm-b" else "a")
        rc = result_cache_settings(env)
        if cfg.provider == "anthropic":
            from .claude import ClaudeBackend

            b: Any = ClaudeBackend(cfg)
        else:
            from .vlm import VlmBackend

            b = VlmBackend(cfg)
        b.name = name
        if rc.enabled:  # never for copy/perturb/noisy/adversarial: spec §9, the copies do not cache
            from .cache import CachingBackend

            return CachingBackend(b, rc.ttl_s, rc.max_entries)
        return b
    if name == "baseline":
        from .baseline import BaselineBackend

        return BaselineBackend()
    raise ValueError(f"unknown backend {name!r}; choose from {', '.join(BACKENDS)}")
