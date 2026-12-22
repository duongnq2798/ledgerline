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
    "v3-syn-hard": {"syn": 1.0},
    "v4-syn-llr": {"syn": 1.0},
    "v5-hard-docs": {"syn": 1.0},
    "v6-service-charge": {"syn": 1.0},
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
    # Representative hotkey of the cluster holding the winner pool (spec §6.6); None until a
    # clustered formula picks one. Omitted from to_dict when None, so v1-syn hashes are unchanged.
    incumbent: str | None = None


def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _check_inputs(miner_scores: dict[str, dict[str, list[float]]],
                  miner_latency: dict[str, list[float]],
                  baseline_scores: dict[str, list[float]]) -> None:
    def scores(where: str, xs: list[float]) -> None:
        for x in xs:
            if not _num(x) or not 0.0 <= x <= 1.0:
                raise ValueError(f"{where}: doc score must be finite in [0,1], got {x!r}")

    for stratum, xs in baseline_scores.items():
        scores(f"baseline[{stratum}]", xs)
    for hk, strata in miner_scores.items():
        for stratum, xs in strata.items():
            scores(f"miner {hk}[{stratum}]", xs)
    for hk, xs in miner_latency.items():
        for x in xs:
            if not _num(x) or x < 0.0:
                raise ValueError(f"miner {hk}: latency must be finite and >= 0, got {x!r}")


def update_round(state: ScoreState, miner_scores: dict[str, dict[str, list[float]]],
                 miner_latency: dict[str, list[float]],
                 baseline_scores: dict[str, list[float]]) -> ScoreState:
    _check_inputs(miner_scores, miner_latency, baseline_scores)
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
        # NOTE: float exponent uses libm pow; revisit determinism if w is ever non-integer.
        out *= s**w
    result = out * latency_multiplier(track)
    return result if math.isfinite(result) else 0.0


def skills(state: ScoreState) -> dict[str, float]:
    return {hk: skill(state, hk) for hk in sorted(state.miners)}


def forget(state: ScoreState, hk: str) -> None:
    state.miners.pop(hk, None)


def _track_dict(t: Track) -> dict[str, Any]:
    return {"n": dict(t.n), "ema": dict(t.ema), "latencies": [list(r) for r in t.latencies]}


def _track_from(d: Any, where: str) -> Track:
    if not isinstance(d, dict):
        raise ValueError(f"{where}: expected a dict")  # noqa: TRY004 - strict ValueError contract
    try:
        n, ema, lats = d["n"], d["ema"], d["latencies"]
    except KeyError as e:
        raise ValueError(f"{where}: missing key {e}") from e
    if not isinstance(n, dict) or not isinstance(ema, dict) or not isinstance(lats, list):
        raise ValueError(f"{where}: n/ema must be dicts and latencies a list")  # noqa: TRY004 - strict ValueError contract
    if set(n) != set(ema):
        raise ValueError(f"{where}: n and ema must cover the same strata")
    for k, v in n.items():
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            raise ValueError(f"{where}: n[{k!r}] must be an int >= 1, got {v!r}")
    for k, v in ema.items():
        if not _num(v) or not 0.0 <= v <= 1.0:
            raise ValueError(f"{where}: ema[{k!r}] must be a finite number in [0,1], got {v!r}")
    for rnd in lats:
        if not isinstance(rnd, list):
            raise ValueError(f"{where}: each latencies entry must be a list")  # noqa: TRY004 - strict ValueError contract
        for x in rnd:
            if not _num(x) or x < 0.0:
                raise ValueError(f"{where}: latency must be finite and >= 0, got {x!r}")
    return Track(n=dict(n), ema={k: float(v) for k, v in ema.items()},
                 latencies=[[float(x) for x in r] for r in lats])


def to_dict(state: ScoreState) -> dict[str, Any]:
    d: dict[str, Any] = {"formula": state.formula, "baseline": _track_dict(state.baseline),
                         "miners": {hk: _track_dict(t) for hk, t in sorted(state.miners.items())}}
    if state.incumbent is not None:
        d["incumbent"] = state.incumbent
    return d


def from_dict(d: dict[str, Any]) -> ScoreState:
    if not isinstance(d, dict):
        raise ValueError("state: expected a dict")  # noqa: TRY004 - strict ValueError contract
    try:
        formula, baseline, miners = d["formula"], d["baseline"], d["miners"]
    except KeyError as e:
        raise ValueError(f"state: missing key {e}") from e
    if formula not in FORMULAS:
        raise ValueError(f"state: unknown formula {formula!r}")
    if not isinstance(miners, dict):
        raise ValueError("state: miners must be a dict")  # noqa: TRY004 - strict ValueError contract
    incumbent = d.get("incumbent")  # absent in v1-syn state files: None
    if incumbent is not None and (not isinstance(incumbent, str) or not incumbent):
        raise ValueError("state: incumbent must be a non-empty string when present")
    return ScoreState(formula=formula, baseline=_track_from(baseline, "baseline"),
                      miners={hk: _track_from(t, f"miner {hk}") for hk, t in miners.items()},
                      incumbent=incumbent)


def state_hash(state: ScoreState) -> str:
    return sha256_hex(canonical_json(to_dict(state)))
