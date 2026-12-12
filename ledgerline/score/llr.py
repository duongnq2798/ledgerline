"""Statistical links (spec §6.5): a log-likelihood ratio over shared wrong values. Pure.

Rarity is measured among the OTHER operators: for a pair (a, b) on one document and field,
p-hat(v) = (n + 1) / (M + 2), where M counts the hard-link groups (coldkey/identity clusters,
each counted once) other than a's and b's that passed the gate on the document, and n of them
gave the canonical value v. Leaving the pair out keeps a's and b's own answers from making
their shared mistake look common; counting a group once keeps exact copies from doing so.
Values with p-hat > informative_p are common mistakes and carry no evidence. An abstention
(`fingerprint.is_abstention`: an empty header field, or no rows) is not a value at all, so it
is never a wrong value (final review I4): never tested, never shared, never in p-hat's
numerator (a value of a's that b abstains on is still tested, and missed). Honest models leave
the same hard fields empty: in live rounds 15-27 shared abstentions alone linked two honest
miners.

For an ordered pair (source a, copy b), every informative wrong value of a is a test:
- H0, independent models: b repeats it with probability p-hat;
- H1, b copies a: b repeats it with probability phi + (1 - phi) p-hat (phi = llr_fidelity).
A repeat adds log((phi + (1 - phi) p) / p); a miss adds log(1 - phi). L(a -> b) is their sum.
Only the source's mistakes are tested, so noise a copy adds (perturbation) costs it nothing in
the source -> copy direction. The pair's LLR is max(L(a -> b), L(b -> a)), plus ip_bonus when
both axons have the same IP. A pair links when it shares >= llr_min_informative informative
wrong values AND its LLR >= llr_tau, so IP equality alone never links two miners.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations

from .fingerprint import is_abstention
from .mechanism import Mechanism
from .window import DocObs


@dataclass(frozen=True)
class PairEvidence:
    docs: int  # documents where both passed the gate
    informative: int  # shared wrong values with p-hat <= informative_p
    llr: float  # including the IP bonus


def _who_said(o: DocObs, group: Mapping[str, str]) -> list[dict[str, set[str]]]:
    """Per field: canonical value -> the groups with a member that gave it."""
    out: list[dict[str, set[str]]] = [{} for _ in o.fields]
    for hk, vals in o.values.items():
        for k, v in enumerate(vals):
            out[k].setdefault(v, set()).add(group[hk])
    return out


def pair_evidence(window: Sequence[DocObs], a: str, b: str, mech: Mechanism, *,
                  same_ip: bool = False, group: Mapping[str, str] | None = None,
                  said: Mapping[int, list[dict[str, set[str]]]] | None = None) -> PairEvidence:
    """`group` maps every hotkey in the window to its hard-link group (default: itself);
    `said` is the per-document `_who_said` table, precomputed by `llr_evidence`."""
    phi, cut = mech.llr_fidelity, mech.informative_p
    if not 0.0 < phi < 1.0:
        raise ValueError(f"llr_fidelity must be in (0, 1), got {phi}")
    miss = math.log(1.0 - phi)
    group = group if group is not None else {h: h for o in window for h in o.values}
    pair = {group.get(a, a), group.get(b, b)}
    a_to_b: list[float] = []
    b_to_a: list[float] = []
    docs = informative = 0
    for n, o in enumerate(window):
        if a not in o.values or b not in o.values:
            continue
        docs += 1
        table = said[n] if said is not None else _who_said(o, group)
        m = len({group[h] for h in o.values} - pair)

        def p_hat(k: int, v: str, table: list[dict[str, set[str]]] = table, m: int = m) -> float:
            return (len(table[k].get(v, set()) - pair) + 1) / (m + 2)

        va, vb = o.values[a], o.values[b]
        for k, name in enumerate(o.fields):  # a wrong value: an error that is not an abstention
            wa = o.errors[a][k] and not is_abstention(name, va[k])
            wb = o.errors[b][k] and not is_abstention(name, vb[k])
            repeat = wa and wb and va[k] == vb[k]
            for wrong, v, terms in ((wa, va[k], a_to_b), (wb, vb[k], b_to_a)):
                if wrong and (p := p_hat(k, v)) <= cut:
                    terms.append(math.log((phi + (1.0 - phi) * p) / p) if repeat else miss)
            if repeat and p_hat(k, va[k]) <= cut:
                informative += 1
    llr = max(math.fsum(a_to_b), math.fsum(b_to_a)) + (mech.ip_bonus if same_ip else 0.0)
    return PairEvidence(docs, informative, round(llr, 9))


def same_ip(ips: Mapping[str, str | None], a: str, b: str) -> bool:
    ia, ib = ips.get(a), ips.get(b)
    return ia is not None and ia == ib


def llr_evidence(window: Sequence[DocObs], hotkeys: Sequence[str], mech: Mechanism,
                 ips: Mapping[str, str | None],
                 groups: Sequence[Sequence[str]] = ()) -> dict[tuple[str, str], PairEvidence]:
    """Evidence for every pair of `hotkeys` in different `groups` (hard-link components;
    hotkeys not in any group are their own)."""
    group = {h: h for o in window for h in o.values}
    for g in groups:
        for h in g:
            group[h] = min(g)
    hks = sorted(set(hotkeys))
    group.update({h: group.get(h, h) for h in hks})
    said = {n: _who_said(o, group) for n, o in enumerate(window)}
    return {(a, b): pair_evidence(window, a, b, mech, same_ip=same_ip(ips, a, b), group=group,
                                  said=said)
            for a, b in combinations(hks, 2) if group[a] != group[b]}


def is_linked(ev: PairEvidence, mech: Mechanism) -> bool:
    return (mech.llr_tau is not None and ev.informative >= mech.llr_min_informative
            and ev.llr >= mech.llr_tau)
