"""The spec §13 simulator rows: the LLR null and tau, operator share vs k, rank swaps vs delta,
and the identity link's false-link rate. Each function is seeded and returns plain dicts."""

from __future__ import annotations

import dataclasses
import itertools
import math
import random
import statistics
from typing import Any

from ..score.clusters import identity_links
from ..score.llr import llr_evidence
from ..score.mechanism import Mechanism, mechanism
from .model import K, Miner, run_world, simulate_round

TAU_QUANTILE = 0.999
TAU_FLOOR = math.log(1000)  # a statistical link always needs >= 1000:1 evidence
HONEST_ERRORS = (0.04, 0.08, 0.12, 0.16, 0.2, 0.3)
OPERATOR_ERROR = 0.03  # a clear leader: better than the best honest miner (0.04)


def _nearest_rank(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return s[max(0, math.ceil(q * len(s)) - 1)]


def _ceil6(x: float) -> float:
    """Round UP to 6 decimals: the written tau is never below the quantile or the floor."""
    return math.ceil(x * 1e6) / 1e6


def null_llr(worlds: int = 200, seed: int = 0, miners: int = 10, rounds: int = 50, k: int = K,
             base: Mechanism | None = None) -> dict[str, Any]:
    """LLR of every pair of independent honest miners, all behind ONE IP (the IP bonus is in
    every sample), over a full window. Honest error rates are uniform in [0.02, 0.40]. Their
    most popular wrong answer is an empty field (the production abstention), which the LLR
    never counts as a wrong value (final review I4)."""
    mech = dataclasses.replace(base or mechanism("v3-syn-hard"), llr_tau=None)
    llrs: list[float] = []
    informative: list[int] = []
    for w in range(worlds):
        r = random.Random(f"ledgerline-null/{seed}/{w}")
        honest = [Miner(f"h{j}", 0.02 + 0.38 * r.random()) for j in range(miners)]
        obs = [o for i in range(1, rounds + 1) for o in simulate_round(r, i, honest, k)[0]]
        ev = llr_evidence(obs, [m.hotkey for m in honest], mech,
                          {m.hotkey: "10.0.0.1" for m in honest})
        llrs += [e.llr for e in ev.values()]
        informative += [e.informative for e in ev.values()]
    q = _nearest_rank(llrs, TAU_QUANTILE)
    return {
        "formula": "v4-syn-llr", "tau": _ceil6(max(q, TAU_FLOOR)),
        "quantile": TAU_QUANTILE, "q": q, "floor": _ceil6(TAU_FLOOR),
        "pairs": len(llrs), "worlds": worlds, "seed": seed, "miners": miners,
        "rounds": rounds, "docs_per_round": k, "ip_bonus_included": True,
        "llr_max": max(llrs), "llr_median": statistics.median(llrs),
        "informative_median": statistics.median(informative),
        "pairs_with_min_informative": sum(n >= mech.llr_min_informative for n in informative),
    }


def operator_world(strategy: str, k: int, noise: float = 0.03) -> list[Miner]:
    """Six honest miners plus one operator running k hotkeys on its own coldkeys and one IP."""
    honest = [Miner(f"h{j}", e, ip=f"10.0.0.{j + 1}") for j, e in enumerate(HONEST_ERRORS)]
    ip = "10.9.9.9"
    if strategy == "partition":
        ops = [Miner("op-src", OPERATOR_ERROR, kind="hidden")]
        ops += [Miner(f"op{j}", kind="partition", source="op-src", index=j, k=k, ip=ip)
                for j in range(k)]
    else:
        ops = [Miner("op0", OPERATOR_ERROR, ip=ip)]
        ops += [Miner(f"op{j}", kind=strategy, source="op0", noise=noise, ip=ip)
                for j in range(1, k)]
    return honest + ops


def operator_share(strategy: str, k: int, formula: str, seeds: int = 3, rounds: int = 60,
                   last: int = 10) -> float:
    """Mean over seeds and the last `last` rounds of the operator's total weight. The seed does
    not depend on the strategy or k (common random numbers), so rows differ only by them."""
    shares = []
    for s in range(seeds):
        run = run_world(operator_world(strategy, k), formula, f"share/{s}",
                        rounds=rounds, evaluate_from=rounds - last + 1)
        shares += [math.fsum(w for hk, w in res.weights.items() if hk.startswith("op"))
                   for res in run.results]
    return statistics.fmean(shares)


DELTA_SETTINGS = (("no hysteresis", 0.0, 0.0), ("floor 0.01 only", 0.01, 0.0),
                  ("0.01 / 1 SE", 0.01, 1.0), ("0.01 / 2 SE (spec)", 0.01, 2.0),
                  ("0.01 / 3 SE", 0.01, 3.0))


def rank_swaps(floor: float, se_mult: float, seeds: int = 3, rounds: int = 150,
               gap: float = 0.0) -> dict[str, float]:
    """Two leaders, 'a' (error 0.06) and 'b' (0.06 - gap), above four weaker miners, with 'a'
    the incumbent from round 1. Returns winner-pool changes per 100 rounds after the window
    is full (round 51 on) and the first round at which b holds the pool (rounds if never)."""
    mech = dataclasses.replace(mechanism("v3-syn-hard"), delta_floor=floor, se_mult=se_mult)
    swaps, first = [], []
    for s in range(seeds):
        ms = [Miner("a", 0.06), Miner("b", 0.06 - gap)]
        ms += [Miner(f"h{j}", e) for j, e in enumerate(HONEST_ERRORS[2:])]
        run = run_world(ms, "v3-syn-hard", f"swap/{gap}/{s}", rounds=rounds, mech=mech,
                        incumbent="a")
        tops = [res.top for res in run.results]
        late = tops[mech.window:]
        swaps.append(100 * sum(x != y for x, y in itertools.pairwise(late)) / max(1, len(late) - 1))
        first.append(next((n + 1 for n, t in enumerate(tops) if "b" in t), rounds))
    return {"swaps_per_100": statistics.fmean(swaps), "rounds_to_b": statistics.fmean(first)}


def identity_false_links(errors: tuple[float, ...] = (0.002, 0.005, 0.01, 0.02, 0.05),
                         seeds: int = 20, rounds: int = 50) -> dict[str, float]:
    """Share of windows in which two INDEPENDENT honest miners with the same error rate are
    identity-linked (identical on >= 90% of >= 20 shared documents)."""
    mech = mechanism("v3-syn-hard")
    out = {}
    for e in errors:
        hits = 0
        for s in range(seeds):
            r = random.Random(f"identity/{e}/{s}")
            ms = [Miner("a", e), Miner("b", e)]
            obs = [o for i in range(1, rounds + 1) for o in simulate_round(r, i, ms)[0]]
            hits += bool(identity_links(obs, ["a", "b"], mech.identity_min_docs,
                                        mech.identity_share))
        out[f"{e:g}"] = hits / seeds
    return out


def experiments(quick: bool = False) -> dict[str, Any]:
    ks = (1, 2, 4) if quick else (1, 2, 4, 8)
    seeds = 1 if quick else 3
    formulas = [f for f in ("v1-syn", "v3-syn-hard", "v4-syn-llr") if _known(f)]
    share = {f"{st}/{k}/{f}": round(operator_share(st, k, f, seeds=seeds), 4)
             for st in ("exact", "perturb", "partition") for k in ks for f in formulas}
    swaps = {name: rank_swaps(fl, se, seeds=seeds, rounds=110 if quick else 150)
             for name, fl, se in DELTA_SETTINGS}
    catch = {name: rank_swaps(fl, se, seeds=seeds, rounds=110 if quick else 150, gap=0.02)
             for name, fl, se in DELTA_SETTINGS}
    return {"ks": list(ks), "formulas": formulas, "seeds": seeds, "operator_share": share,
            "rank_swaps_equal": swaps, "rank_swaps_gap_0.02": catch,
            "identity_false_links": identity_false_links(seeds=5 if quick else 20)}


def _known(formula: str) -> bool:
    try:
        mechanism(formula)
    except ValueError:
        return False
    return True


def markdown(res: dict[str, Any]) -> str:
    ks, fs = res["ks"], res["formulas"]
    lines = ["# Ledgerline mechanism simulations (spec §13)", "",
             "Generated by `ledgerline sim experiments`; do not edit by hand.", "",
             "## Operator share vs k", "",
             ("Total weight of one operator running k hotkeys (6 honest miners, the operator "
              "better than the best of them; mean of the last 10 of 60 rounds over "
              f"{res['seeds']} seed(s)). Fair share at k = 1 is the k = 1 row."), "",
             "| strategy | k | " + " | ".join(fs) + " |", "|---|---|" + "---|" * len(fs)]
    for st in ("exact", "perturb", "partition"):
        for k in ks:
            cells = " | ".join(f"{res['operator_share'][f'{st}/{k}/{f}']:.3f}" for f in fs)
            lines.append(f"| {st} | {k} | {cells} |")
    for title, key in (("Rank swaps vs delta (equal leaders)", "rank_swaps_equal"),
                       ("A better challenger (error 0.04 vs 0.06)", "rank_swaps_gap_0.02")):
        lines += ["", f"## {title}", "", ("'a' is the incumbent from round 1; swaps are "
                                            "counted once the 50-round window is full."), "",
                  "| delta rule | swaps / 100 rounds | first round b holds the pool |",
                  "|---|---|---|"]
        lines += [f"| {name} | {v['swaps_per_100']:.1f} | {v['rounds_to_b']:.1f} |"
                  for name, v in res[key].items()]
    lines += ["", "## Identity false links between independent honest miners", "",
              "| per-field error rate | share of windows linked |", "|---|---|"]
    lines += [f"| {e} | {v:.2f} |" for e, v in res["identity_false_links"].items()]
    return "\n".join(lines) + "\n"
