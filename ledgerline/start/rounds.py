"""What the published rounds say: the newest score of a miner, the baseline, the next round."""

from __future__ import annotations

import gzip
import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any

import httpx

from ..validator.logs import log_name
from ..verify import FetchError

DATA_URL = "https://ledgerlinesubnet.com/data"
# drand quicknet: one pulse every 3 s since this Unix time.
DRAND_GENESIS, DRAND_PERIOD = 1692803367, 3


def _get(client: httpx.Client, url: str) -> bytes:
    """One try: every caller can do without the answer, and somebody is waiting."""
    try:
        r = client.get(url)
    except httpx.HTTPError as e:
        raise FetchError(f"{url}: {type(e).__name__}") from None
    if r.status_code != 200:
        raise FetchError(f"{url}: HTTP {r.status_code}")
    return r.content


def fetch_log(client: httpx.Client, number: int | None = None, *, base: str = DATA_URL
              ) -> dict[str, Any]:
    """One published round log (the newest by default), checked against the index's sha256.
    Raises FetchError."""
    try:
        index = json.loads(_get(client, f"{base}/rounds/index.json"))
        i = max(map(int, index)) if number is None else number
        want = index[str(i)]["sha256"]
        raw = gzip.decompress(_get(client, f"{base}/rounds/{log_name(i)}"))
        if hashlib.sha256(raw).hexdigest() != want:
            raise FetchError(f"round {i}: sha256 does not match rounds/index.json")
        log = json.loads(raw)
    except (ValueError, KeyError, TypeError, OSError, EOFError) as e:
        raise FetchError(f"the published rounds could not be read ({type(e).__name__})") from e
    if not isinstance(log, dict):
        raise FetchError("the published round is not a round log")
    return log


@dataclass(frozen=True)
class NextRound:
    number: int
    unix: int  # when its drand pulse is due


def next_round(log: dict[str, Any], now: float | None = None) -> NextRound | None:
    """The first round after `now`, from the schedule the validator committed on chain."""
    try:
        start, delta = int(log["anchor"]["r_start"]), int(log["anchor"]["delta"])
    except (KeyError, TypeError, ValueError):
        return None
    if delta < 1:
        return None
    pulse = int(((time.time() if now is None else now) - DRAND_GENESIS) // DRAND_PERIOD) + 1
    i = max(1, (pulse - start) // delta + 1)
    return NextRound(i, DRAND_GENESIS + DRAND_PERIOD * (start + i * delta - 1))


def baseline_skill(log: dict[str, Any]) -> float | None:
    """The validator's own OCR baseline (moving average): only what is above it is paid."""
    try:
        return float(log["post_state"]["baseline"]["ema"]["syn"])
    except (KeyError, TypeError, ValueError):
        return None


@dataclass(frozen=True)
class Score:
    round: int
    mean: float
    valid: int
    documents: int
    reasons: tuple[str, ...]


def score_of(log: dict[str, Any], hotkey: str) -> Score | None:
    """This hotkey's mean score in one round, or None when the round did not ask it."""
    for m in log.get("miners") or ():
        if m.get("hotkey") == hotkey and m.get("results"):
            rs = m["results"]
            return Score(int(log["round"]), sum(r["score"] for r in rs) / len(rs),
                         sum(bool(r["valid"]) for r in rs), len(rs),
                         tuple(sorted({r["reason"] for r in rs if r.get("reason")})))
    return None
