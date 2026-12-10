"""The observation window for clusters and the challenger rule (spec §6.5-6.6).

The window is a pure function of round logs: the validator rebuilds it from its private logs at
start and appends each finished round; `ledgerline recompute` rebuilds the same window from the
published copies of the same logs. Nothing about it is stored in state.json, so the crash
journal, the state file and the published post_state stay small, and the live v1-syn logs
already provide a full window when a clustered formula is switched on.

Window of round i: completed rounds j with i - size < j < i (round indices, so missed rounds
contribute nothing). A log that is unreadable, does not match its index.json sha256, or belongs
to another anchor is skipped with an error; each round log lists the rounds it actually used
(`window_rounds`), so recompute uses exactly the same set.
"""

from __future__ import annotations

import logging
import zlib
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ..score.window import DocObs, obs_from_record
from .logs import load_index, log_hash, log_name, read_log

log = logging.getLogger("ledgerline.validator")
WINDOW_ROUNDS = 50


def _index(rounds_dir: Path) -> dict[str, Any]:
    """The private index, fail-closed: a corrupt or non-object index.json raises, as
    `load_index` does everywhere else. Only individual logs are left out of a window."""
    d = load_index(Path(rounds_dir))
    if not isinstance(d, dict):
        raise ValueError(f"{Path(rounds_dir) / 'index.json'} is not an object")  # noqa: TRY004
    return d


def load_round_obs(rounds_dir: Path, anchor: dict[str, Any], rounds: Iterable[int]
                   ) -> tuple[dict[int, list[DocObs]], dict[int, str]]:
    """(observations by round, problem by round) for the requested rounds in `rounds_dir`.

    Every log is checked against index.json's sha256, its own round number and `anchor` (the
    Anchor.to_dict() of the chain the window belongs to). Per-log failures (not indexed, missing
    or unreadable file, non-object record, sha256 mismatch, wrong round, foreign anchor) are
    returned as problems, never raised. An unreadable or non-object index.json raises.
    """
    index = _index(rounds_dir)
    obs: dict[int, list[DocObs]] = {}
    problems: dict[int, str] = {}
    for j in sorted(set(rounds)):
        meta = index.get(str(j))
        if not isinstance(meta, dict):
            problems[j] = "not in index.json"
            continue
        try:
            rec = read_log(Path(rounds_dir) / log_name(j))
            if log_hash(rec) != meta.get("sha256"):
                problems[j] = "sha256 differs from index.json"
            elif rec.get("round") != j:
                problems[j] = f"file holds round {rec.get('round')!r}"
            elif rec.get("anchor") != anchor:
                problems[j] = "different anchor"
            else:
                obs[j] = obs_from_record(rec)
        except (OSError, EOFError, ValueError, TypeError, AttributeError, zlib.error) as e:
            problems[j] = f"{type(e).__name__}: {str(e)[:120]}"
    return obs, problems


class History:
    def __init__(self, anchor: dict[str, Any], size: int = WINDOW_ROUNDS) -> None:
        self.anchor = anchor
        self.size = size
        self._rounds: dict[int, list[DocObs]] = {}

    @classmethod
    def load(cls, rounds_dir: Path, anchor: dict[str, Any], last_round: int,
             size: int = WINDOW_ROUNDS) -> History:
        h = cls(anchor, size)
        wanted = [int(j) for j in _index(rounds_dir) if last_round - size < int(j) <= last_round]
        obs, problems = load_round_obs(rounds_dir, anchor, wanted)
        for j, why in sorted(problems.items()):
            log.error("round %d left out of the cluster window: %s", j, why)
        h._rounds = obs
        return h

    def add(self, i: int, obs: list[DocObs]) -> None:
        self._rounds[i] = obs
        for j in [j for j in self._rounds if j <= i - self.size]:
            del self._rounds[j]

    def window(self, i: int) -> tuple[list[int], list[DocObs]]:
        """(rounds used, observations) of completed rounds before i inside i's window."""
        used = sorted(j for j in self._rounds if i - self.size < j < i)
        return used, [o for j in used for o in self._rounds[j]]
