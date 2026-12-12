"""Simulated rounds for the weight mechanism (spec §13). Pure Python, seeded, no I/O.

A world is a list of miners answering K documents per round, F fields per document. Every
(document, field) has a hardness h = 0.25 + 1.5 u^2 (u uniform, so h is in [0.25, 1.75]). An
honest miner with error rate e gets a field wrong with probability min(1, e h) and then picks a
wrong answer from a Zipf law over W candidates, so popular confusions are shared by chance, as
real OCR and VLM mistakes are. Candidate 0, the most popular, is an abstention (an empty field):
it is the production NULL_DIGEST, so the LLR treats it exactly as it treats a real empty field
(never a wrong value, final review I4). A document's score is its fraction of correct fields.
The observations are real `DocObs`, so the production clusters, LLR and payout code runs on
them unchanged.

Copy strategies (red-team Evasion 1 and 2), each relaying a `source` miner's answers:
- exact: the same answers (the live copy and perturb miners: canonically identical);
- perturb: each field independently replaced by a fresh wrong value with probability `noise`,
  so whole-document identity drops below 90% while the source's mistakes are still shared;
- partition: certain fields (h < 1) are relayed; uncertain fields (h >= 1) are answered by one
  of the k copies each, in turn, and the others abstain (NULL);
- blank: on a share `noise` of documents, exactly one field the source answered (not NULL) is
  set to NULL, the abstention (the live `noisy` miner's rule); every other value is relayed.
A miner whose kind starts with "hidden" answers but is not registered (a partition's source).

Only `random.Random.random()` is used: its stream is stable across Python versions for a seed.
Perturbing and blanking copies draw from a second stream, so every strategy and k sees the same
honest world (common random numbers): rows of a table differ only by the strategy.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass, field

from ..score.aggregate import ScoreState, skills, update_round
from ..score.fingerprint import NULL_DIGEST
from ..score.mechanism import Mechanism, mechanism
from ..score.payout import MechResult, run_mechanism
from ..score.window import DocObs

F, W, K = 8, 6, 8  # fields per document, wrong-value candidates, documents per round
TRUE = "t"
NULL = NULL_DIGEST  # an empty field: the abstention, as field_digests gives it
BASELINE_ERROR = 0.5
_ZIPF = [1.0 / (c + 1) for c in range(W)]
UNCERTAIN_H = 1.0


@dataclass(frozen=True)
class Miner:
    hotkey: str
    error: float = 0.0  # honest/hidden: own per-field error rate
    kind: str = "honest"  # honest | hidden | exact | perturb | partition | blank
    source: str | None = None  # copies: the miner whose answers they relay
    coldkey: str = ""
    ip: str | None = None
    index: int = 0  # partition: this copy's turn
    k: int = 1  # partition: number of copies
    noise: float = 0.03  # perturb: per-field replacement rate; blank: per-document blank rate

    @property
    def registered(self) -> bool:
        return self.kind != "hidden"


def wrong_value(r: random.Random) -> str:
    u = r.random() * sum(_ZIPF)
    for c, w in enumerate(_ZIPF):
        u -= w
        if u < 0:
            return NULL if c == 0 else f"w{c}"
    return f"w{W - 1}"


def _answers(r: random.Random, noise: random.Random, m: Miner, hard: list[float],
             ans: dict[str, tuple[str, ...]], doc: int) -> tuple[str, ...]:
    if m.kind in ("honest", "hidden"):
        return tuple(TRUE if r.random() >= min(1.0, m.error * h) else wrong_value(r)
                     for h in hard)
    src = ans[m.source or ""]
    if m.kind == "exact":
        return src
    if m.kind == "perturb":  # its own stream: adding copies leaves the honest world unchanged
        return tuple(v if noise.random() >= m.noise else wrong_value(noise) for v in src)
    if m.kind == "blank":  # its own stream too
        if noise.random() >= m.noise:
            return src
        present = [j for j, v in enumerate(src) if v != NULL]
        if not present:
            return src
        drop = present[min(len(present) - 1, int(noise.random() * len(present)))]
        return tuple(NULL if j == drop else v for j, v in enumerate(src))
    if m.kind == "partition":
        return tuple(v if h < UNCERTAIN_H or (doc * len(hard) + j) % m.k == m.index else NULL
                     for j, (v, h) in enumerate(zip(src, hard, strict=True)))
    raise ValueError(f"unknown miner kind {m.kind!r}")


def simulate_round(r: random.Random, i: int, miners: Sequence[Miner], k: int = K,
                   f: int = F, noise: random.Random | None = None
                   ) -> tuple[list[DocObs], list[float]]:
    """(observations of the registered miners, the baseline's document scores). Perturbing
    and blanking copies draw from `noise` (default: r)."""
    noise = noise if noise is not None else r
    fields = tuple(f"f{j}" for j in range(f))
    docs, base = [], []
    for d in range(k):
        hard = [0.25 + 1.5 * r.random() ** 2 for _ in range(f)]
        ans: dict[str, tuple[str, ...]] = {}
        for m in miners:  # sources come before their copies
            ans[m.hotkey] = _answers(r, noise, m, hard, ans, i * k + d)
        b = sum(r.random() >= min(1.0, BASELINE_ERROR * h) for h in hard)
        base.append(b / f)
        vals = {m.hotkey: ans[m.hotkey] for m in miners if m.registered}
        docs.append(DocObs(
            i, f"r{i}d{d}", fields,
            {hk: sum(v == TRUE for v in vs) / f for hk, vs in vals.items()},
            {hk: "|".join(vs) for hk, vs in vals.items()}, vals,
            {hk: tuple(v != TRUE for v in vs) for hk, vs in vals.items()}))
    return docs, base


@dataclass
class WorldRun:
    results: list[MechResult] = field(default_factory=list)  # one per evaluated round
    skills: list[dict[str, float]] = field(default_factory=list)


def run_world(miners: Sequence[Miner], formula: str, seed: str, *, rounds: int = 60,
              evaluate_from: int = 1, k: int = K, mech: Mechanism | None = None,
              incumbent: str | None = None) -> WorldRun:
    """Rounds 1..rounds through the production EMA and mechanism. The mechanism runs from round
    `evaluate_from` on (earlier rounds only feed the EMA and the window)."""
    mech = mech or mechanism(formula)
    r, noise = random.Random(seed), random.Random(f"{seed}/noise")
    state = ScoreState(formula=formula)
    reg = [m for m in miners if m.registered]
    coldkeys = {m.hotkey: m.coldkey or f"ck-{m.hotkey}" for m in reg}
    ips = {m.hotkey: m.ip for m in reg}
    window: list[list[DocObs]] = []
    out = WorldRun()
    for i in range(1, rounds + 1):
        docs, base = simulate_round(r, i, miners, k, noise=noise)
        update_round(state, {hk: {"syn": [o.scores[hk] for o in docs]} for hk in coldkeys},
                     {hk: [1.0] * len(docs) for hk in coldkeys}, {"syn": base})
        window = [*window, docs][-mech.window:]
        if i < evaluate_from:
            continue
        sk = skills(state)
        res = run_mechanism(formula, sk, coldkeys, [o for rnd in window for o in rnd],
                            incumbent, ips=ips, mech=mech)
        incumbent = res.incumbent
        out.results.append(res)
        out.skills.append(sk)
    return out
