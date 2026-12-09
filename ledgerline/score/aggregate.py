"""Per-hotkey, per-stratum EMA; baseline-relative skill; latency multiplier (spec §6.1-6.4)."""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from typing import Any

from ..canon import canonical_json, sha256_hex

ALPHA_MIN = 0.1
SKILL_FLOOR = 0.02
LAT_WINDOW = 20
LAT_FREE_S = 8.0
LAT_MAX_S = 20.0
LAT_MIN_MULT = 0.95
FORMULAS: dict[str, dict[str, float]] = {
    "v1-syn": {"syn": 1.0},
    "v2-syn-photo": {"syn": 0.7, "photo": 0.3},
}


def _mean(xs: list[float]) -> float:
    return math.fsum(xs) / len(xs)


@dataclass
class Track:
    n: dict[str, int] = field(default_factory=dict)
    ema: dict[str, float] = field(default_factory=dict)
    latencies: list[list[float]] = field(default_factory=list)

    def observe(self, stratum: str, mean_score: float) -> None:
        n = self.n.get(stratum, 0) + 1
        alpha = max(ALPHA_MIN, 1.0 / n)
        self.ema[stratum] = (1.0 - alpha) * self.ema.get(stratum, 0.0) + alpha * mean_score
        self.n[stratum] = n


@dataclass
class ScoreState:
    formula: str = "v1-syn"
    miners: dict[str, Track] = field(default_factory=dict)
    baseline: Track = field(default_factory=Track)


def update_round(state: ScoreState, miner_scores: dict[str, dict[str, list[float]]],
                 miner_latency: dict[str, list[float]],
                 baseline_scores: dict[str, list[float]]) -> ScoreState:
    for stratum in sorted(baseline_scores):
        if baseline_scores[stratum]:
            state.baseline.observe(stratum, _mean(baseline_scores[stratum]))
    for hk in sorted(miner_scores):
        track = state.miners.setdefault(hk, Track())
        for stratum in sorted(miner_scores[hk]):
            if miner_scores[hk][stratum]:
                track.observe(stratum, _mean(miner_scores[hk][stratum]))
        if miner_latency.get(hk):
            track.latencies.append([float(x) for x in miner_latency[hk]])
            del track.latencies[:-LAT_WINDOW]
    return state


def stratum_skill(a: float, ref: float) -> float:
    if ref >= 1.0:
        return 0.0
    s = max(0.0, (a - ref) / (1.0 - ref))
    return 0.0 if s <= SKILL_FLOOR else s


def latency_multiplier(track: Track) -> float:
    flat = [x for rnd in track.latencies for x in rnd]
    if not flat:
        return 1.0
    med = statistics.median(flat)
    if med <= LAT_FREE_S:
        return 1.0
    if med >= LAT_MAX_S:
        return LAT_MIN_MULT
    return 1.0 - (1.0 - LAT_MIN_MULT) * (med - LAT_FREE_S) / (LAT_MAX_S - LAT_FREE_S)


def skill(state: ScoreState, hk: str) -> float:
    track = state.miners.get(hk)
    if track is None:
        return 0.0
    out = 1.0
    for stratum, w in FORMULAS[state.formula].items():
        if stratum not in track.ema or stratum not in state.baseline.ema:
            return 0.0
        s = stratum_skill(track.ema[stratum], state.baseline.ema[stratum])
        if s == 0.0:
            return 0.0
        out *= s**w
    return out * latency_multiplier(track)


def skills(state: ScoreState) -> dict[str, float]:
    return {hk: skill(state, hk) for hk in sorted(state.miners)}


def forget(state: ScoreState, hk: str) -> None:
    state.miners.pop(hk, None)


def _track_dict(t: Track) -> dict[str, Any]:
    return {"n": dict(t.n), "ema": dict(t.ema), "latencies": [list(r) for r in t.latencies]}


def _track_from(d: dict[str, Any]) -> Track:
    return Track(n=dict(d["n"]), ema=dict(d["ema"]), latencies=[list(r) for r in d["latencies"]])


def to_dict(state: ScoreState) -> dict[str, Any]:
    return {"formula": state.formula, "baseline": _track_dict(state.baseline),
            "miners": {hk: _track_dict(t) for hk, t in sorted(state.miners.items())}}


def from_dict(d: dict[str, Any]) -> ScoreState:
    return ScoreState(formula=d["formula"], baseline=_track_from(d["baseline"]),
                      miners={hk: _track_from(t) for hk, t in d["miners"].items()})


def state_hash(state: ScoreState) -> str:
    return sha256_hex(canonical_json(to_dict(state)))
