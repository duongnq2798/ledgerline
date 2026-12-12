"""What the gateway may say about a miner's accuracy (spec §10, G4), and who it asks first (G2).

Only the validator's *published* round logs are read (public/rounds), the same files the
leaderboard is built from: nothing newer than the 2-tempo publication delay is shown, so the
gateway cannot leak scores that commit-reveal still hides.

There is no ground truth for an upload. What this module reports is the serving miner's
measured accuracy on the generated documents of the same schema:
- from the latest published round: skill, EMA, rounds scored, median latency, cluster
  (`validator.logs.leaderboard_rows`, the leaderboard's own numbers);
- over the newest LAST_ROUNDS published rounds, per schema: documents, valid answers, mean
  doc_acc (failures count 0), mean line-item F1 and, per header field, the share of exact
  answers (v_f = +1) and the mean field value v_f (spec §5: +1 best, -3 a wrong critical field).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..validator.logs import leaderboard_rows, load_index, log_name, read_log

log = logging.getLogger("ledgerline.gateway")

LAST_ROUNDS = 20  # ~10 h of published rounds at 30-minute rounds
BASIS = ("There is no ground truth for your upload, so nobody can score this answer. The "
         "figures shown are this miner's measured accuracy on generated documents of the same "
         "schema, taken from the validator's published round logs.")


def _r(x: float) -> float:
    return round(x, 4)


def schema_stats(logs: Iterable[Mapping[str, Any]], hotkey: str) -> dict[str, dict[str, Any]]:
    """Per-schema accuracy of `hotkey` over `logs` (round-log dicts), see the module doc."""
    acc: dict[str, dict[str, Any]] = {}
    for lg in logs:
        try:
            schema_of = {d.get("doc_id"): d.get("schema_id") for d in lg.get("docs") or []}
            miners = [m for m in lg.get("miners") or [] if m.get("hotkey") == hotkey]
        except (AttributeError, TypeError, ValueError):
            log.warning("gateway: a published log has a malformed docs/miners section; skipped")
            continue
        for m in miners:
            try:
                results = list(m.get("results") or [])
            except (AttributeError, TypeError, ValueError):
                continue
            for r in results:
                try:
                    sid = schema_of.get(r.get("doc_id"))
                    if not isinstance(sid, str):
                        continue
                    score = float(r.get("score") or 0.0)
                    good = r.get("valid") is True and not r.get("reason")
                    f1 = float(r.get("f1_rows") or 0.0) if good else 0.0
                    values = ([(path, float(v)) for path, v in
                               (r.get("field_values") or {}).items()] if good else [])
                except (AttributeError, TypeError, ValueError):
                    continue  # one malformed result is skipped, never raised
                s = acc.setdefault(sid, {"docs": 0, "valid": 0, "score": 0.0, "f1": 0.0,
                                         "fields": {}})
                s["docs"] += 1
                s["score"] += score
                if good:
                    s["valid"] += 1
                    s["f1"] += f1
                    for path, v in values:
                        f = s["fields"].setdefault(path, [0, 0, 0.0])
                        f[0] += 1
                        f[1] += v == 1.0
                        f[2] += v
    return {sid: {"docs": s["docs"], "valid_docs": s["valid"],
                  "mean_doc_acc": _r(s["score"] / s["docs"]),
                  "line_items_f1": _r(s["f1"] / s["valid"]) if s["valid"] else None,
                  "fields": {p: {"n": n, "exact": _r(e / n), "mean_value": _r(t / n)}
                             for p, (n, e, t) in sorted(s["fields"].items())}}
            for sid, s in sorted(acc.items())}


@dataclass(frozen=True)
class Book:
    """A snapshot of the published logs, restricted to the trusted hotkeys."""

    latest_round: int | None = None
    rounds: tuple[int, ...] = ()  # the published rounds summarised, oldest first
    formula: str | None = None
    validator: str | None = None  # the validator hotkey of the latest published round
    registered: frozenset[str] = frozenset()  # its metagraph hotkeys
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)  # leaderboard row per hotkey
    stats: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)

    def skill(self, hotkey: str) -> float | None:
        row = self.rows.get(hotkey)
        return None if row is None else float(row["skill"])

    def order(self, trusted: Sequence[str]) -> list[str]:
        """The trusted hotkeys, best published skill first; ties and hotkeys with no published
        skill keep their configured order, the latter last. Nothing else is ever returned:
        a hotkey off the list is never routed to, however well it scores (G2)."""
        pos = {hk: k for k, hk in enumerate(trusted)}

        def key(hk: str) -> tuple[int, float, int]:
            s = self.skill(hk)
            return (1, 0.0, pos[hk]) if s is None else (0, -s, pos[hk])

        return sorted(dict.fromkeys(trusted), key=key)

    def context(self, hotkey: str, schema_id: str) -> dict[str, Any]:
        """The accuracy context returned with an answer served by `hotkey` (G4)."""
        row = self.rows.get(hotkey)
        miner = None if row is None else {
            "uid": row["uid"], "skill": _r(row["skill"]), "ema_syn": _r(row["ema_syn"]),
            "rounds_scored": row["rounds"],
            "median_latency_s": (None if row["median_latency_s"] is None
                                 else _r(row["median_latency_s"])),
            "cluster": row["cluster"], "cluster_size": row["cluster_size"],
            "latest_round_valid_docs": row["valid_docs"], "latest_round_docs": row["docs"]}
        schema = (self.stats.get(hotkey) or {}).get(schema_id)
        return {"basis": BASIS, "hotkey": hotkey, "published_round": self.latest_round,
                "formula": self.formula, "miner": miner,
                "schema": None if schema is None else {
                    "schema_id": schema_id,
                    "rounds": [self.rounds[0], self.rounds[-1]] if self.rounds else None,
                    **schema}}


def load_book(public_dir: Path, hotkeys: Sequence[str], last: int = LAST_ROUNDS) -> Book:
    """Read the newest `last` published logs. A log that cannot be read is skipped with a
    warning (the context then covers fewer rounds); nothing here raises for bad content."""
    rounds_dir = Path(public_dir) / "rounds"
    try:
        published = sorted(int(i) for i in load_index(rounds_dir))
    except (OSError, ValueError, TypeError) as e:
        log.warning("gateway: published index unreadable: %s", type(e).__name__)
        return Book()
    logs: list[tuple[int, dict[str, Any]]] = []
    for i in published[-last:]:
        try:
            lg = read_log(rounds_dir / log_name(i))
        except (OSError, ValueError, EOFError) as e:
            log.warning("gateway: round %d unreadable: %s", i, type(e).__name__)
            continue
        if isinstance(lg, dict):
            logs.append((i, lg))
        else:
            log.warning("gateway: round %d is not a JSON object; skipped", i)
    if not logs:
        return Book()
    latest_i, latest = logs[-1]
    want = set(hotkeys)
    try:
        rows = {r["hotkey"]: r for r in leaderboard_rows(latest) if r["hotkey"] in want}
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        log.warning("gateway: round %d has no usable miner rows: %s", latest_i, type(e).__name__)
        rows = {}
    v = latest.get("validator")
    validator = v.get("hotkey") if isinstance(v, dict) else None
    reg = latest.get("registered")
    return Book(latest_round=latest_i, rounds=tuple(i for i, _ in logs),
                formula=latest.get("formula"),
                validator=validator if isinstance(validator, str) else None,
                registered=frozenset(x for x in (reg if isinstance(reg, list) else [])
                                     if isinstance(x, str)),
                rows=rows,
                stats={hk: schema_stats((lg for _, lg in logs), hk) for hk in hotkeys})


class BookCache:
    """The current Book, reloaded when public/rounds/index.json changes (thread-safe)."""

    def __init__(self, public_dir: Path, hotkeys: Sequence[str], last: int = LAST_ROUNDS):
        self.public_dir, self.hotkeys, self.last = Path(public_dir), tuple(hotkeys), last
        self._lock = threading.Lock()
        self._sig: tuple[int, int] | None = None
        self._book = Book()

    def _signature(self) -> tuple[int, int] | None:
        try:
            st = (self.public_dir / "rounds" / "index.json").stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def get(self) -> Book:
        with self._lock:
            sig = self._signature()
            if sig != self._sig:
                self._book = load_book(self.public_dir, self.hotkeys, self.last)
                self._sig = sig
            return self._book
