"""Check the spec section 9 ordering on the latest published round log.

Usage: python scripts/check_ordering.py PUBLIC_DIR ROLES_JSON

Exit codes: 0 = all expectations hold, 1 = at least one violation,
2 = usage or input error (missing/malformed log or roles file, unknown role).

The published log and the roles file are treated as untrusted: malformed input gives a
clear message and exit 2, never a traceback.

Hotkeys in the log but not in the roles file, and roles whose hotkey is absent from the log,
are reported as NOTES (they do not change the exit code). A role hotkey absent from the log
counts as skill 0.0 in the checks, as the brief specifies.

Census: the spec section 9 fleet must be present in the roles file, at least one miner each
of vlm, random, prior, oversize, baseline, copy and perturb (vlm-b is optional). A missing
role is a VIOLATION that names it ("not evaluated"), so an expectation that could not be
checked is never reported as OK. E4 is likewise "not evaluated" (a violation) when the vlm
skill is 0 while copy/perturb miners exist.

A log without a 'skills' object, a non-int 'round', an oversized or malformed log/roles file
(size caps, gzip bombs, wrong JSON types) is an input error: exit 2. If the log carries an
'aggregate_error' it is printed prominently, since E1 then reflects a scoring failure, not
miner quality.

E4 (Plan 3, spec section 9 "copies clustered and split"): every copy and perturb miner is in
the vlm miner's cluster, and every member of that cluster has the same payout weight. A log
whose formula has no clusters (Plan 2's v1-syn) cannot show this: E4 is then "not evaluated",
a violation, so an OK never hides unclustered copies.
E5: the honest miners (vlm, vlm-b) are never in one cluster. All demo miners share one IP, so
this is also the check that IP evidence alone links nobody.
"""

from __future__ import annotations

import json
import math
import sys
import zlib
from pathlib import Path

HONEST = ("vlm", "vlm-b")
FLOOR = ("random", "prior", "oversize", "baseline")
ROLES = frozenset({"vlm", "vlm-b", "baseline", "random", "prior", "oversize", "copy", "perturb"})
CENSUS = ("vlm", "random", "prior", "oversize", "baseline", "copy", "perturb")
MAX_COMPRESSED = 8 * 1024 * 1024
MAX_DECOMPRESSED = 64 * 1024 * 1024
MAX_ROLES = 1024 * 1024
SPLIT_TOL = 1e-12


class InputError(ValueError):
    """Untrusted input (log or roles file) is malformed."""


def _s(x: object) -> str:
    """Escape an untrusted value so printing never fails on a narrow console."""
    return ascii(str(x))[1:-1]


def _skills(log: dict) -> dict[str, float]:
    raw = log.get("skills") if isinstance(log, dict) else None
    if not isinstance(raw, dict):
        raise InputError("log has no 'skills' object")
    out: dict[str, float] = {}
    for hk, v in raw.items():
        if isinstance(v, bool) or not isinstance(v, int | float):
            raise InputError(f"skill for {_s(hk)} is not a finite number")
        try:
            f = float(v)
        except OverflowError:
            raise InputError(f"skill for {_s(hk)} is not a finite number") from None
        if not math.isfinite(f):
            raise InputError(f"skill for {_s(hk)} is not a finite number")
        out[str(hk)] = f
    return out


def _check_roles(roles: object) -> dict[str, str]:
    if not isinstance(roles, dict):
        raise InputError("roles file must be a JSON object {hotkey: role}")
    for hk, role in roles.items():
        if not isinstance(role, str) or role not in ROLES:
            raise InputError(f"unknown role {_s(role)} for {_s(hk)}; allowed: {sorted(ROLES)}")
    return roles


def coverage_notes(log: dict, roles: dict[str, str]) -> list[str]:
    sk = _skills(log)
    notes = [f"hotkey {_s(hk)} is in the log but not in roles" for hk in sorted(set(sk) - set(roles))]
    notes += [
        f"hotkey {_s(hk)} ({roles[hk]}) is in roles but absent from the log (counted as skill 0.0)"
        for hk in sorted(set(roles) - set(sk))
    ]
    return notes


def check(log: dict, roles: dict[str, str]) -> list[str]:
    sk = _skills(log)
    roles = _check_roles(roles)
    by_role: dict[str, list[float]] = {}
    for hk, role in roles.items():
        by_role.setdefault(role, []).append(sk.get(hk, 0.0))
    out: list[str] = []
    for role in CENSUS:
        if role not in by_role:
            out.append(f"CENSUS: not evaluated: no {role} miners in roles file")
    honest = [s for r in HONEST for s in by_role.get(r, [])]
    if not honest or max(honest) <= 0:
        out.append("E1: no honest miner has positive skill")
        return out
    low = min(s for s in honest if s > 0)
    for role in FLOOR:
        out.extend(
            f"E2: {role} skill {s:.4f} >= lowest honest {low:.4f}"
            for s in by_role.get(role, [])
            if s >= low
        )
    if any(s != 0.0 for s in by_role.get("oversize", [])):
        out.append("E3: oversize has non-zero skill")
    out.extend(_e4_e5(log, roles))
    return out


def _clusters(log: dict) -> list[list[str]] | None:
    raw = log.get("clusters")
    if raw is None:
        return None
    groups = raw.get("clusters") if isinstance(raw, dict) else None
    if not isinstance(groups, list) or not all(
            isinstance(g, list) and all(isinstance(h, str) for h in g) for g in groups):
        raise InputError("log 'clusters' is malformed")
    return groups


def _payout_weights(log: dict) -> dict[str, float]:
    w = (log.get("payout") or {}).get("weights") if isinstance(log.get("payout"), dict) else None
    if not isinstance(w, dict) or not all(
            isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)
            for v in w.values()):
        raise InputError("log 'payout.weights' is missing or malformed")
    return {str(k): float(v) for k, v in w.items()}


def _e4_e5(log: dict, roles: dict[str, str]) -> list[str]:
    copies = [hk for hk, r in sorted(roles.items()) if r in ("copy", "perturb")]
    vlm = [hk for hk, r in sorted(roles.items()) if r == "vlm"]
    groups = _clusters(log)
    if groups is None:
        if not copies:
            return []
        return [f"E4: not evaluated: formula {_s(log.get('formula', '?'))} has no clusters"]
    of = {hk: tuple(g) for g in groups for hk in g}
    out: list[str] = []
    if copies and not vlm:
        out.append("E4: not evaluated: no vlm miner to cluster the copies with")
    if copies and vlm:
        home = of.get(vlm[0])
        weights = _payout_weights(log)
        for hk in copies:
            if home is None or hk not in home:
                out.append(f"E4: {roles[hk]} {_s(hk)} is not in the vlm cluster "
                           f"{[_s(h) for h in home or ()]}")
        if home is not None:
            ws = [weights.get(h, 0.0) for h in home]
            if max(ws) - min(ws) > SPLIT_TOL:
                out.append(f"E4: the vlm cluster's members are not paid equally: "
                           f"{[round(w, 6) for w in ws]}")
    honest = [hk for hk, r in sorted(roles.items()) if r in HONEST and hk in of]
    for k, a in enumerate(honest):
        out.extend(f"E5: honest miners {_s(a)} and {_s(b)} share a cluster"
                   for b in honest[k + 1:] if of[a] == of[b])
    return out


def _read_capped(path: Path, cap: int, what: str) -> bytes:
    with Path(path).open("rb") as f:
        data = f.read(cap + 1)
    if len(data) > cap:
        raise InputError(f"{what} exceeds the {cap}-byte size cap")
    return data


def _load_roles(path: Path) -> dict[str, str]:
    try:
        data = json.loads(_read_capped(path, MAX_ROLES, "roles file"))
    except (OSError, ValueError, RecursionError) as e:
        raise InputError(f"cannot read roles file: {_s(e)}") from e
    return _check_roles(data)


def _load_log(public: Path) -> dict:
    """Latest published log, read with size caps (same layout as ledgerline.validator.logs)."""
    from ledgerline.validator.logs import log_name

    rounds = Path(public) / "rounds"
    try:
        index_p = rounds / "index.json"
        if not index_p.exists():
            raise InputError("no published round yet")
        index = json.loads(_read_capped(index_p, MAX_ROLES, "index.json"))
        if not isinstance(index, dict):
            raise InputError("index.json is not an object")
        if not index:
            raise InputError("no published round yet")
        latest = max(int(i) for i in index)
        d = zlib.decompressobj(wbits=31)
        comp = _read_capped(rounds / log_name(latest), MAX_COMPRESSED, "published log")
        raw = d.decompress(comp, MAX_DECOMPRESSED + 1)
        if len(raw) > MAX_DECOMPRESSED or d.unconsumed_tail:
            raise InputError("published log exceeds the decompressed size cap")
        if not d.eof:
            raise InputError("published log is truncated")
        log = json.loads(raw)
    except InputError:
        raise
    except (
        OSError, ValueError, EOFError, KeyError, TypeError, AttributeError, zlib.error,
        RecursionError,
    ) as e:
        raise InputError(f"cannot read published log under {_s(public)}: {_s(e)}") from e
    if not isinstance(log, dict) or type(log.get("round")) is not int:
        raise InputError("published log is not a round log (missing int 'round')")
    return log


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(errors="replace")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    if len(argv) != 3:
        print("usage: check_ordering.py PUBLIC_DIR ROLES_JSON", file=sys.stderr)
        return 2
    try:
        roles = _load_roles(Path(argv[2]))
        log = _load_log(Path(argv[1]))
        sk = _skills(log)
        problems = check(log, roles)
        notes = coverage_notes(log, roles)
        member = {hk: k for k, g in enumerate(_clusters(log) or [], start=1) for hk in g}
        pay = _payout_weights(log) if member else {}
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001 - untrusted input must never produce a traceback
        print(f"error: {type(e).__name__}: {_s(e)}", file=sys.stderr)
        return 2
    print(f"round {log['round']} (end block {_s(log.get('end_block', '?'))})")
    if log.get("aggregate_error"):
        print(f"WARNING aggregate_error in this round: {_s(log['aggregate_error'])}")
        print("WARNING skills below come from a failed aggregation, not miner quality")
    print(f"formula {_s(log.get('formula', '?'))}")
    for hk, role in sorted(roles.items(), key=lambda kv: kv[1]):
        extra = (f"  cluster=#{member[hk]} weight={pay.get(hk, 0.0):.6f}" if hk in member
                 else "")
        print(f"  {role:9s} {_s(hk)}  skill={sk.get(hk, 0.0):.4f}{extra}")
    for n in notes:
        print("NOTE", n)
    for p in problems:
        print("VIOLATION", p)
    print("OK" if not problems else f"{len(problems)} violation(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
