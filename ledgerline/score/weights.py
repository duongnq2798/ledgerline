"""Skill -> weights (skill^3 pool) and the SDK's u16 quantization, mirrored exactly."""

from __future__ import annotations

import math
from itertools import accumulate

U16_MAX = 65535


def _pow(x: float, power: int) -> float:
    """Integer powers by repeated multiplication: exact IEEE ops, no libm pow."""
    if isinstance(power, int) and not isinstance(power, bool) and power >= 0:
        out = 1.0
        for _ in range(power):
            out *= x
        return out
    return x ** power


def _groups(skills: dict[str, float], clusters) -> list[list[str]]:
    """Validated skills -> disjoint groups (given clusters, then singletons), sorted.

    Overlapping clusters raise ValueError: resolving them first-come would let a copy-set split
    across two clusters gain extra shares (Plan 1 carry-forward).
    """
    for hk, s in skills.items():
        if not math.isfinite(s) or s < 0:
            raise ValueError(f"invalid skill for {hk!r}: {s!r}")
    groups: list[list[str]] = []
    seen: set[str] = set()
    for c in clusters or []:
        members = sorted(hk for hk in c if hk in skills)
        if seen.intersection(members):
            raise ValueError(f"overlapping clusters: {sorted(seen.intersection(members))}")
        if members:
            groups.append(members)
            seen.update(members)
    return groups + [[hk] for hk in sorted(skills) if hk not in seen]


def _group_shares(skills: dict[str, float], clusters, power: int
                  ) -> tuple[list[list[str]], list[float], float]:
    """Groups with their raw skill^power weight (max member skill) and the fsum total."""
    groups = _groups(skills, clusters)
    raw = [_pow(max(skills[hk] for hk in g), power) for g in groups]
    return groups, raw, math.fsum(raw)


def pool_weights(skills: dict[str, float], clusters: list[set[str]] | None = None,
                 power: int = 3) -> dict[str, float]:
    """Skill^power pool weights, summing to 1 (or all 0.0 when no skill is positive).

    `clusters` must be disjoint (ValueError otherwise); members split their cluster's share.
    """
    groups, raw, total = _group_shares(skills, clusters, power)
    out = {hk: 0.0 for hk in skills}
    if total <= 0.0:
        return out
    for g, r in zip(groups, raw):
        for hk in g:
            out[hk] = r / total / len(g)
    return out


def winner_pool_weights(skills: dict[str, float], clusters, top, winner_share: float = 0.4,
                        power: int = 3) -> dict[str, float]:
    """Spec §6.6: `winner_share` to the `top` cluster, the rest proportional to cluster
    skill^power over all clusters (top included); members split their cluster's weight equally.

    `top` must be exactly one of the groups and have positive skill whenever any skill is
    positive (ValueError otherwise). All 0.0 when no skill is positive.
    """
    if not 0.0 <= winner_share <= 1.0:
        raise ValueError(f"winner_share must be in [0, 1], got {winner_share!r}")
    groups, raw, total = _group_shares(skills, clusters, power)
    out = {hk: 0.0 for hk in skills}
    if total <= 0.0:
        return out
    want = sorted(top or ())
    hits = [k for k, g in enumerate(groups) if g == want]
    if len(hits) != 1 or raw[hits[0]] <= 0.0:
        raise ValueError(f"top cluster {want} is not a positive-skill group")
    for k, (g, r) in enumerate(zip(groups, raw)):
        w = (1.0 - winner_share) * r / total + (winner_share if k == hits[0] else 0.0)
        for hk in g:
            out[hk] = w / len(g)
    return out


def quantize_u16(uids: list[int], weights: list[float]) -> tuple[list[int], list[int]]:
    if len(uids) != len(weights):
        raise ValueError("uids and weights differ in length")
    for u in uids:
        if not 0 <= u <= U16_MAX:
            raise ValueError(f"uid {u!r} outside 0..65535")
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


def clip_to_max_weight(weights: list[float], limit: float) -> list[float]:
    """Port of bittensor 11.3.8 intents/weights.py::clip_to_max_weight (Apache License 2.0,
    https://www.apache.org/licenses/LICENSE-2.0). Changed: raises ValueError where the SDK
    raises BittensorError.

    Normalizes to sum 1 with no element above `limit`. Float `sum` (not fsum) on purpose:
    the mirror must round exactly like the SDK. Raises ValueError where the SDK raises
    BittensorError.
    """
    n = len(weights)
    total = float(sum(weights))
    if n == 0 or total <= 0:
        raise ValueError("All weights are zero; nothing to set.")
    if n * limit <= 1:
        return [1.0 / n] * n
    estimation = sorted(w / total for w in weights)
    if estimation[-1] <= limit:
        return [w / total for w in weights]
    epsilon = 1e-7
    cumsum = list(accumulate(estimation))
    n_values = sum(
        1 for i, e in enumerate(estimation) if e / ((n - i - 1) * e + cumsum[i] + epsilon) < limit
    )
    cutoff_scale = (limit * cumsum[n_values - 1] - epsilon) / (1 - limit * (n - n_values))
    cutoff = cutoff_scale * total
    clipped = [min(float(w), cutoff) for w in weights]
    clipped_total = sum(clipped)
    return [w / clipped_total for w in clipped]


def chain_u16(uids: list[int], weights: list[float], max_weights_limit: int = U16_MAX,
              self_uid: int | None = None) -> tuple[list[int], list[int]]:
    """The (uids, u16) pair bt.SetWeights submits for these float weights (SDK `_conform`)."""
    floats = list(weights)
    is_self_weight = self_uid is not None and list(uids) == [self_uid]
    if not is_self_weight and max_weights_limit < U16_MAX:
        floats = clip_to_max_weight(floats, max_weights_limit / U16_MAX)
    return quantize_u16(list(uids), floats)
