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
NEAR_PERFECT_ERRORS = (0.005, 0.002)  # an operator far ahead: it makes few wrong values to repeat
STRATEGY_NOISE = {"perturb": 0.03, "blank": 0.20}  # blank: the live noisy miner's NOISY_RATE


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


def operator_world(strategy: str, k: int, noise: float = 0.03,
                   op_error: float = OPERATOR_ERROR) -> list[Miner]:
    """Six honest miners plus one operator running k hotkeys on its own coldkeys and one IP.
    The operator's own answers have per-field error `op_error`."""
    honest = [Miner(f"h{j}", e, ip=f"10.0.0.{j + 1}") for j, e in enumerate(HONEST_ERRORS)]
    ip = "10.9.9.9"
    if strategy == "partition":
        ops = [Miner("op-src", op_error, kind="hidden")]
        ops += [Miner(f"op{j}", kind="partition", source="op-src", index=j, k=k, ip=ip)
                for j in range(k)]
    else:
        ops = [Miner("op0", op_error, ip=ip)]
        ops += [Miner(f"op{j}", kind=strategy, source="op0", noise=noise, ip=ip)
                for j in range(1, k)]
    return honest + ops


def operator_share(strategy: str, k: int, formula: str, seeds: int = 3, rounds: int = 60,
                   last: int = 10, op_error: float = OPERATOR_ERROR) -> float:
    """Mean over seeds and the last `last` rounds of the operator's total weight. The seed does
    not depend on the strategy, k or the operator's error (common random numbers), so rows
    differ only by them."""
    return _operator_runs(strategy, k, formula, seeds, rounds, last, op_error)[0]


def operator_links(strategy: str, k: int, formula: str, seeds: int = 3, rounds: int = 60,
                   last: int = 10, op_error: float = OPERATOR_ERROR) -> dict[str, Any]:
    """How the operator's hotkeys were clustered in those rounds: "clusters", the mean number
    of clusters holding them (k: no two linked; 1: one cluster), and "kinds", the kinds of link
    found between two of them in any round, joined by "+" ("none" when there was none)."""
    _, kinds, clusters = _operator_runs(strategy, k, formula, seeds, rounds, last, op_error)
    return {"clusters": clusters, "kinds": kinds}


def _operator_runs(strategy: str, k: int, formula: str, seeds: int, rounds: int, last: int,
                   op_error: float) -> tuple[float, str, float | None]:
    shares: list[float] = []
    kinds: set[str] = set()
    counts: list[int] = []
    world = operator_world(strategy, k, STRATEGY_NOISE.get(strategy, 0.03), op_error)
    for s in range(seeds):
        run = run_world(world, formula, f"share/{s}",
                        rounds=rounds, evaluate_from=rounds - last + 1)
        shares += [math.fsum(w for hk, w in res.weights.items() if hk.startswith("op"))
                   for res in run.results]
        for res in run.results:
            if res.clustering is None:
                continue
            kinds |= {lk.kind for lk in res.clustering.links
                      if lk.a.startswith("op") and lk.b.startswith("op")}
            counts.append(sum(any(hk.startswith("op") for hk in c)
                              for c in res.clustering.clusters))
    return (statistics.fmean(shares), "+".join(sorted(kinds)) or "none",
            statistics.fmean(counts) if counts else None)


def near_perfect(quick: bool = False) -> dict[str, dict[str, Any]]:
    """Operator share and operator links when the operator is near-perfect (per-field error
    0.005 or 0.002) and its copies perturb or blank one field. Keys "error/strategy/k/formula"
    (shares) and "error/strategy/k" (`operator_links` under the current formula v4-syn-llr)."""
    ks = (1, 4) if quick else (1, 4, 8)
    seeds = 1 if quick else 3
    formulas = [f for f in ("v1-syn", "v3-syn-hard", "v4-syn-llr") if _known(f)]
    share: dict[str, Any] = {}
    links: dict[str, Any] = {}
    for e in NEAR_PERFECT_ERRORS:
        for st in ("perturb", "blank"):
            for k in ks:
                for f in formulas:
                    sh, kinds, clusters = _operator_runs(st, k, f, seeds, 60, 10, e)
                    share[f"{e:g}/{st}/{k}/{f}"] = round(sh, 4)
                    if f == "v4-syn-llr" and clusters is not None:
                        links[f"{e:g}/{st}/{k}"] = {"clusters": round(clusters, 4),
                                                    "kinds": kinds}
    return {"ks": list(ks), "errors": [f"{e:g}" for e in NEAR_PERFECT_ERRORS],
            "noise": dict(STRATEGY_NOISE), "operator_share": share, "operator_links_v4": links}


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
            "identity_false_links": identity_false_links(seeds=5 if quick else 20),
            "near_perfect": near_perfect(quick)}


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
    if "near_perfect" in res:
        lines += _near_perfect_markdown(res["near_perfect"], fs)
    return "\n".join(lines) + "\n"


# The live-log replay quoted at the end of the near-perfect section. Its numbers are fixed text;
# tests/sim/test_experiments.py checks that every number in those lines appears in this file, so
# a re-run of the replay that changes them fails the test until the text is updated.
REPLAY = "docs/evidence/plan7/replay.md"


def _near_perfect_markdown(np_: dict[str, Any], fs: list[str]) -> list[str]:
    share, links = np_["operator_share"], np_["operator_links_v4"]
    lines = ["", "## Limit: copies of a near-perfect miner", "",
             ("The statistical link scores only the source's wrong values: each rare wrong value "
              "of the source that the copy repeats is evidence of copying, and each one it does "
              "not repeat counts against it. A pair needs at least 10 such shared rare wrong "
              "values (informative values) and an LLR of at least tau. A near-perfect source "
              "makes few wrong values, so its copies share few of them; with fewer than 10 they are "
              "not linked, whatever else the copies change. The identity link "
              "needs canonically identical answers on at least 90% of shared documents, so a "
              "copy that changes one field on more than 10% of documents escapes it. Copies on "
              "their own coldkeys that escape both links are paid as separate miners."),
             "",
             ("The rows below run the operator-share experiment above with a near-perfect "
              f"operator (per-field error {', '.join(np_['errors'])}; the table above uses "
              f"{OPERATOR_ERROR:g}). `perturb` copies replace each field with a fresh wrong value "
              f"with probability {np_['noise']['perturb']:g}; `blank` copies set one answered "
              f"field to empty on {np_['noise']['blank']:.0%} of documents (modelled on the live "
              "`noisy` miner's rule; the simulator has no header/line-item split, so it blanks "
              "any answered field). k counts the operator's hotkeys: the operator and k - 1 "
              "copies, so the k = 1 row is the operator alone. Under `v4-syn-llr`, "
              "\"clusters\" is the mean number of clusters holding the operator's k hotkeys over "
              "the evaluated rounds (k: no two linked; 1: all in one cluster) and \"links\" the "
              "kinds of link found between two of them in any evaluated round."), "",
             "| operator error | strategy | k | " + " | ".join(fs)
             + " | clusters (v4) | links (v4) |",
             "|---|---|---|" + "---|" * len(fs) + "---|---|"]
    for e in np_["errors"]:
        for st in ("perturb", "blank"):
            for k in np_["ks"]:
                cells = " | ".join(f"{share[f'{e}/{st}/{k}/{f}']:.3f}" for f in fs)
                ln = links.get(f"{e}/{st}/{k}")
                tail = "- | -" if ln is None else f"{ln['clusters']:.1f} | {ln['kinds']}"
                lines.append(f"| {e} | {st} | {k} | {cells} | {tail} |")
    lines += ["", ("On the live logs `vlm` makes enough rare wrong values for a blanking copy to "
                   f"be linked, and a typo copy is still not linked ({REPLAY}, "
                   "`scripts/copy_replay.py` over the published rounds 72 to 121 of netuid 697, "
                   "a synthetic copier of `vlm`, uid 11, run through the production clustering):"),
              "",
              ("- `noisy` (one present header field blanked on about 20% of documents): 321 of "
               "400 shared documents identical (0.802), so no identity link; LLR 78.36 with 95 "
               "informative values against tau 6.908 and a minimum of 10, so linked by the "
               "statistical link."),
              ("- `typo` (one character changed in every non-empty text field): 0 of 400 "
               "identical; LLR 0.52 with 46 informative values, under tau, so not linked. Every "
               "wrong text value of `vlm` it no longer repeats counts against the link."),
              ("- `exact`: 400 of 400 identical, linked by identity.")]
    return lines
