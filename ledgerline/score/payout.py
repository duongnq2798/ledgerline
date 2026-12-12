"""Clusters + winner pool + challenger rule -> float weights (spec §6.5-6.6). Pure; no I/O.

`run_mechanism` is the one entry point the validator and `ledgerline recompute` share.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from .clusters import Clustering, find_clusters
from .mechanism import Mechanism, mechanism
from .weights import pool_weights, winner_pool_weights
from .window import DocObs


@dataclass(frozen=True)
class Challenge:
    incumbent: str  # representative hotkey of the incumbent cluster
    challenger: str  # representative hotkey of the highest-skill other cluster
    n: int  # documents both representatives were judged on, in the window
    mean: float  # mean of (challenger score - incumbent score) over them
    se: float | None  # standard error of that mean; None when n < 2
    delta: float | None  # max(delta_floor, se_mult * se); None when n < 2
    replaced: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MechResult:
    formula: str
    weights: dict[str, float]
    clustering: Clustering | None  # None for formulas without clusters
    top: tuple[str, ...]  # members of the top cluster; () when none
    incumbent: str | None  # the incumbent after this round (state)
    challenge: Challenge | None

    def log_fields(self) -> dict[str, Any]:
        return {"clusters": None if self.clustering is None else self.clustering.to_dict(),
                "payout": {"weights": dict(sorted(self.weights.items())), "top": list(self.top),
                           "incumbent": self.incumbent,
                           "challenge": None if self.challenge is None
                           else self.challenge.to_dict()}}


def cluster_skill(members: Sequence[str], skills: Mapping[str, float]) -> float:
    return max(skills.get(h, 0.0) for h in members)


def representative(members: Sequence[str], skills: Mapping[str, float]) -> str:
    """The member with the highest skill; ties go to the smallest hotkey."""
    return min(members, key=lambda h: (-skills.get(h, 0.0), h))


def paired_stats(window: Sequence[DocObs], a: str, b: str) -> tuple[int, float, float | None]:
    """(n, mean, se) of score_b - score_a over documents both were judged on."""
    d = [o.scores[b] - o.scores[a] for o in window if a in o.scores and b in o.scores]
    n = len(d)
    if n == 0:
        return 0, 0.0, None
    mean = math.fsum(d) / n
    if n < 2:
        return n, mean, None
    return n, mean, statistics.stdev(d) / math.sqrt(n)


def choose_top(clustering: Clustering, skills: Mapping[str, float], window: Sequence[DocObs],
               incumbent: str | None, mech: Mechanism
               ) -> tuple[tuple[str, ...], str | None, Challenge | None]:
    """(top cluster, new incumbent, challenge). The incumbent keeps the winner pool unless the
    best other cluster has strictly higher skill AND beats it on paired documents by delta."""
    ranked = sorted((c for c in clustering.clusters if cluster_skill(c, skills) > 0.0),
                    key=lambda c: (-cluster_skill(c, skills), representative(c, skills)))
    if not ranked:
        return (), None, None
    best = ranked[0]
    inc = clustering.cluster_of(incumbent) if incumbent else None
    if inc is None or cluster_skill(inc, skills) <= 0.0:
        return best, representative(best, skills), None
    if best == inc or cluster_skill(best, skills) <= cluster_skill(inc, skills):
        return inc, representative(inc, skills), None
    a, b = representative(inc, skills), representative(best, skills)
    n, mean, se = paired_stats(window, a, b)
    delta = None if se is None else max(mech.delta_floor, mech.se_mult * se)
    replaced = delta is not None and mean > delta
    top = best if replaced else inc
    return top, representative(top, skills), Challenge(a, b, n, mean, se, delta, replaced)


def run_mechanism(formula: str, skills: Mapping[str, float], coldkeys: Mapping[str, str],
                  window: Sequence[DocObs], incumbent: str | None, *,
                  ips: Mapping[str, str | None] | None = None,
                  coldkey_exempt: frozenset[str] = frozenset(),
                  mech: Mechanism | None = None) -> MechResult:
    """Float weights for the eligible hotkeys in `skills` (spec §6.5-6.6).

    `window` holds the observations of the last `mechanism(formula).window` rounds, this round
    included. `mech` overrides the registered constants (the simulator's sweeps only; the
    validator and recompute never pass it). Raises ValueError for an unknown formula or
    invalid skills.
    """
    mech = mech if mech is not None else mechanism(formula)
    sk = {hk: float(s) for hk, s in sorted(skills.items())}
    if not mech.clusters:
        return MechResult(formula, pool_weights(sk, power=mech.power), None, (), None, None)
    clustering = find_clusters(window, sk, coldkeys, mech, ips=ips,
                               coldkey_exempt=coldkey_exempt)
    top, new_incumbent, challenge = choose_top(clustering, sk, window, incumbent, mech)
    weights = winner_pool_weights(sk, [set(c) for c in clustering.clusters], top or None,
                                  mech.winner_share, mech.power)
    return MechResult(formula, weights, clustering, top, new_incumbent, challenge)
