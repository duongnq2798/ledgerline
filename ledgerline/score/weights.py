"""Skill -> weights (skill^3 pool) and the SDK's u16 quantization, mirrored exactly."""

from __future__ import annotations

import math

U16_MAX = 65535


def _pow(x: float, power: int) -> float:
    """Integer powers by repeated multiplication: exact IEEE ops, no libm pow."""
    if isinstance(power, int) and not isinstance(power, bool) and power >= 0:
        out = 1.0
        for _ in range(power):
            out *= x
        return out
    return x ** power


def pool_weights(skills: dict[str, float], clusters: list[set[str]] | None = None,
                 power: int = 3) -> dict[str, float]:
    """Skill^power pool weights, summing to 1 (or all 0.0 when no skill is positive).

    Precondition: `clusters` must be disjoint (transitively merged). Overlapping clusters are
    resolved first-come, so a copy-set split across two clusters can gain extra shares.
    """
    for hk, s in skills.items():
        if not math.isfinite(s) or s < 0:
            raise ValueError(f"invalid skill for {hk!r}: {s!r}")
    groups: list[list[str]] = []
    seen: set[str] = set()
    for c in clusters or []:
        members = sorted(hk for hk in c if hk in skills and hk not in seen)
        if members:
            groups.append(members)
            seen.update(members)
    groups += [[hk] for hk in sorted(skills) if hk not in seen]

    raw = [_pow(max(skills[hk] for hk in g), power) for g in groups]
    total = math.fsum(raw)
    out = {hk: 0.0 for hk in skills}
    if total <= 0.0:
        return out
    for g, r in zip(groups, raw):
        for hk in g:
            out[hk] = r / total / len(g)
    return out


def quantize_u16(uids: list[int], weights: list[float]) -> tuple[list[int], list[int]]:
    if len(uids) != len(weights):
        raise ValueError("uids and weights differ in length")
    for w in weights:
        if not math.isfinite(w) or w < 0:
            raise ValueError(f"invalid weight {w!r}")
    top = max(weights, default=0.0)
    if top <= 0.0:
        return [], []
    out_uids, out_w = [], []
    for uid, w in zip(uids, weights):
        q = round((w / top) * U16_MAX)
        if q > 0:
            out_uids.append(uid)
            out_w.append(q)
    return out_uids, out_w
