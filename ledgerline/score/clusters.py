"""Clusters (spec §6.5): hard links (coldkey, identity) and, for formulas with a tau,
statistical links (llr.py) -> connected components. Pure; no I/O."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from itertools import combinations
from typing import Any

from .llr import is_linked, llr_evidence, same_ip
from .mechanism import Mechanism
from .window import DocObs


@dataclass(frozen=True)
class Link:
    a: str
    b: str
    kind: str  # "coldkey" | "identity" | "llr"
    docs: int = 0  # identity: documents where both responses passed the gate
    same: int = 0  # identity: canonically identical among them
    llr: float = 0.0  # llr: the pair's log-likelihood ratio (llr.py), IP bonus included
    informative: int = 0  # llr: shared wrong values with p-hat <= informative_p
    same_ip: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Clustering:
    clusters: tuple[tuple[str, ...], ...]  # disjoint, sorted members; singletons included
    links: tuple[Link, ...]

    def cluster_of(self, hk: str) -> tuple[str, ...] | None:
        return next((c for c in self.clusters if hk in c), None)

    def to_dict(self) -> dict[str, Any]:
        return {"clusters": [list(c) for c in self.clusters],
                "links": [lk.to_dict() for lk in self.links]}


def coldkey_links(coldkeys: Mapping[str, str], exempt: frozenset[str] = frozenset()
                  ) -> list[Link]:
    by_ck: dict[str, list[str]] = {}
    for hk in sorted(coldkeys):
        ck = coldkeys[hk]
        if ck and ck not in exempt:
            by_ck.setdefault(ck, []).append(hk)
    return [Link(a, b, "coldkey") for ck in sorted(by_ck) for a, b in combinations(by_ck[ck], 2)]


def identity_links(window: Sequence[DocObs], hotkeys: Sequence[str], min_docs: int,
                   share: float) -> list[Link]:
    """Pairs whose canonical fingerprints agree on >= share of their shared documents."""
    hks = sorted(set(hotkeys))
    shared = {p: 0 for p in combinations(hks, 2)}
    same = dict(shared)
    for o in window:
        present = [h for h in hks if h in o.fps]
        for a, b in combinations(present, 2):
            shared[(a, b)] += 1
            if o.fps[a] == o.fps[b]:
                same[(a, b)] += 1
    # a division, not same >= share * shared: 0.9 * 30 is 27.000000000000004 in floats
    return [Link(a, b, "identity", docs=shared[(a, b)], same=same[(a, b)])
            for a, b in sorted(shared)
            if shared[(a, b)] >= min_docs and same[(a, b)] / shared[(a, b)] >= share]


def components(hotkeys: Iterable[str], links: Iterable[Link]) -> tuple[tuple[str, ...], ...]:
    parent = {h: h for h in hotkeys}

    def root(h: str) -> str:
        while parent[h] != h:
            parent[h] = parent[parent[h]]
            h = parent[h]
        return h

    for lk in links:
        if lk.a in parent and lk.b in parent:
            ra, rb = root(lk.a), root(lk.b)
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)
    groups: dict[str, list[str]] = {}
    for h in sorted(parent):
        groups.setdefault(root(h), []).append(h)
    return tuple(sorted(tuple(g) for g in groups.values()))


def find_clusters(window: Sequence[DocObs], hotkeys: Iterable[str], coldkeys: Mapping[str, str],
                  mech: Mechanism, *, ips: Mapping[str, str | None] | None = None,
                  coldkey_exempt: frozenset[str] = frozenset()) -> Clustering:
    """Connected components over the eligible hotkeys. `ips` is used by statistical links only."""
    hks = sorted(set(hotkeys))
    links = coldkey_links({h: coldkeys.get(h, "") for h in hks}, coldkey_exempt)
    links += identity_links(window, hks, mech.identity_min_docs, mech.identity_share)
    if mech.llr_tau is not None:  # rarity counts each hard-linked group once
        evidence = llr_evidence(window, hks, mech, ips or {}, components(hks, links))
        links += [Link(a, b, "llr", docs=ev.docs, llr=ev.llr, informative=ev.informative,
                       same_ip=same_ip(ips or {}, a, b))
                  for (a, b), ev in sorted(evidence.items()) if is_linked(ev, mech)]
    return Clustering(components(hks, links), tuple(links))
