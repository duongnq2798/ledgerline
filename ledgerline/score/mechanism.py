"""Formula registry: every constant of the scores -> weights rule, keyed by formula id (spec §6).

A round log names its formula and logs these parameters, and recompute replays a round with the
parameters of the formula that round used. Changing any value needs a new formula id.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

CALIBRATION = Path(__file__).with_name("calibration.json")


@dataclass(frozen=True)
class Mechanism:
    formula: str
    clusters: bool  # False: the Plan 2 skill^3 pool, no clusters, no winner pool
    window: int = 50  # rounds (spec §6.5, §6.6)
    identity_share: float = 0.9  # hard link: identical on >= 90% of shared documents...
    identity_min_docs: int = 20  # ...with at least 20 shared documents
    llr_tau: float | None = None  # None: no statistical links
    llr_min_informative: int = 10
    informative_p: float = 0.5  # a shared wrong value is informative when p-hat <= this
    llr_fidelity: float = 0.5  # H1: a copy repeats its source's wrong value with this prob.
    ip_bonus: float = math.log(10)  # exact-IP equality adds log 10 to the LLR (evidence only)
    winner_share: float = 0.4
    delta_floor: float = 0.01
    se_mult: float = 2.0
    power: int = 3

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def calibrated_tau(path: Path = CALIBRATION) -> float:
    """tau for v4-syn-llr, written by `ledgerline sim calibrate` (the honest-pair null's 99.9th
    percentile, floored at log 1000). A new tau needs a new formula id, never an edit."""
    try:
        cal = json.loads(path.read_bytes())
        ok = (isinstance(cal, dict) and cal.get("formula") == "v4-syn-llr"
              and isinstance(cal["tau"], float) and math.isfinite(cal["tau"]))
    except (OSError, ValueError, KeyError, TypeError):
        ok = False
    if not ok:
        raise ValueError(f"{path} is not a v4-syn-llr calibration; restore it with: "
                         "git checkout ledgerline/score/calibration.json")
    return cal["tau"]


MECHANISMS: dict[str, Mechanism] = {
    "v1-syn": Mechanism("v1-syn", clusters=False),
    "v3-syn-hard": Mechanism("v3-syn-hard", clusters=True),
    "v4-syn-llr": Mechanism("v4-syn-llr", clusters=True, llr_tau=calibrated_tau()),
    # v4's weight rule unchanged, over harder rounds: a fourth document tier, hard
    # (gen/round.py HARD_TIER_FORMULAS). tau is v4's: its honest-pair null already spans
    # per-field error rates up to 0.40, more than the hard tier adds (docs/mechanism.md).
    "v5-hard-docs": Mechanism("v5-hard-docs", clusters=True, llr_tau=calibrated_tau()),
    # v5's rule and tiers; receipts are receipt.v2 (gen/round.py RECEIPT_V2_FORMULAS).
    "v6-service-charge": Mechanism("v6-service-charge", clusters=True, llr_tau=calibrated_tau()),
}


def mechanism(formula: str) -> Mechanism:
    try:
        return MECHANISMS[formula]
    except KeyError:
        raise ValueError(f"no weight mechanism for formula {formula!r}; known: "
                         f"{sorted(MECHANISMS)}") from None
