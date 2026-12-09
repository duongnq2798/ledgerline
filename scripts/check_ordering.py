"""Check the spec section 9 ordering on the latest published round log.

Usage: python scripts/check_ordering.py PUBLIC_DIR ROLES_JSON

Exit codes: 0 = all expectations hold, 1 = at least one violation,
2 = usage or input error (missing/malformed log or roles file, unknown role).

The published log and the roles file are treated as untrusted: malformed input gives a
clear message and exit 2, never a traceback.

Hotkeys in the log but not in the roles file, and roles whose hotkey is absent from the log,
are reported as NOTES (they do not change the exit code). A role hotkey absent from the log
counts as skill 0.0 in the checks, as the brief specifies.

E4 is expected to fail in Plan 2: copies are paid like the original until Plan 3 adds
clustering. An E4 violation is that known, documented gap, not a bug; it is labelled as such
but still counts as a violation (exit 1) so the problem is never hidden.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HONEST = ("vlm", "vlm-b")
FLOOR = ("random", "prior", "oversize", "baseline")
ROLES = frozenset({"vlm", "vlm-b", "baseline", "random", "prior", "oversize", "copy", "perturb"})
E4_GAP = "known Plan 2 gap, closed by Plan 3 clustering; not a bug"


class InputError(ValueError):
    """Untrusted input (log or roles file) is malformed."""


def _skills(log: dict) -> dict[str, float]:
    raw = log.get("skills", {}) if isinstance(log, dict) else None
    if not isinstance(raw, dict):
        raise InputError("log has no 'skills' object")
    out: dict[str, float] = {}
    for hk, v in raw.items():
        if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
            raise InputError(f"skill for {hk!r} is not a finite number")
        out[str(hk)] = float(v)
    return out


def _check_roles(roles: object) -> dict[str, str]:
    if not isinstance(roles, dict):
        raise InputError("roles file must be a JSON object {hotkey: role}")
    for hk, role in roles.items():
        if role not in ROLES:
            raise InputError(f"unknown role {role!r} for {hk!r}; allowed: {sorted(ROLES)}")
    return roles


def coverage_notes(log: dict, roles: dict[str, str]) -> list[str]:
    sk = _skills(log)
    notes = [f"hotkey {hk} is in the log but not in roles" for hk in sorted(set(sk) - set(roles))]
    notes += [
        f"hotkey {hk} ({roles[hk]}) is in roles but absent from the log (counted as skill 0.0)"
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
    ref = max(by_role.get("vlm", [0.0]))
    for role in ("copy", "perturb"):
        out.extend(
            f"E4: {role} skill {s:.4f} differs from vlm {ref:.4f} by > 5% ({E4_GAP})"
            for s in by_role.get(role, [])
            if ref > 0 and abs(s - ref) > 0.05 * ref
        )
    return out


def _load_roles(path: Path) -> dict[str, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise InputError(f"cannot read roles file {path}: {e}") from e
    return _check_roles(data)


def _load_log(public: Path) -> dict:
    from ledgerline.validator.logs import latest_published

    try:
        log = latest_published(public)
    except (OSError, ValueError, EOFError, KeyError) as e:
        raise InputError(f"cannot read published log under {public}: {e}") from e
    if log is None:
        raise InputError("no published round yet")
    if not isinstance(log, dict) or "round" not in log:
        raise InputError("published log is not a round log")
    return log


def main(argv: list[str]) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    if len(argv) != 3:
        print("usage: check_ordering.py PUBLIC_DIR ROLES_JSON", file=sys.stderr)
        return 2
    try:
        roles = _load_roles(Path(argv[2]))
        log = _load_log(Path(argv[1]))
        sk = _skills(log)
        problems = check(log, roles)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"round {log['round']} (end block {log.get('end_block', '?')})")
    for hk, role in sorted(roles.items(), key=lambda kv: kv[1]):
        print(f"  {role:9s} {hk}  skill={sk.get(hk, 0.0):.4f}")
    for n in coverage_notes(log, roles):
        print("NOTE", n)
    for p in problems:
        print("VIOLATION", p)
    print("OK" if not problems else f"{len(problems)} violation(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
