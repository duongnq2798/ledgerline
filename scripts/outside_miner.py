"""What one miner earned and how it answered, round by round, from the published logs only.

usage: uv run python scripts/outside_miner.py --hotkey <ss58> [--logs out/record] [--out DIR]

Reads the round logs (`scripts/site_record.py` downloads them and checks each against its
self-check), writes `rounds.csv` and the summary that its README and the home page quote. A share
is the part of the round's miner weight, the owner's burn left out. The `vlm` and `vlm_b` columns
are the valid answers and mean score of our own two honest miners in the same round, so a round
this miner won because ours were down would show.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from itertools import pairwise
from pathlib import Path

from ledgerline.validator.logs import read_log

OURS = {"vlm": "honest VLM", "vlm_b": "honest VLM-b"}  # role names in site/content/roles.json


def mean_score(results: list[dict]) -> float:
    return round(sum(r["score"] for r in results) / len(results), 4) if results else 0.0


def row(number: int, log: dict, hotkey: str, ours: dict[str, str]) -> dict | None:
    by_key = {m["hotkey"]: m for m in log["miners"]}
    miner = by_key.get(hotkey)
    if miner is None:
        return None
    weights = log["payout"]["weights"]
    total = sum(weights.values())
    mine = weights.get(hotkey, 0.0)
    best_other = max((w for h, w in weights.items() if h != hotkey), default=0.0)
    results = miner["results"]
    reasons = Counter(r["reason"] or f"http_{r['status']}" for r in results if not r["valid"])
    return {"round": number, "uid": miner["uid"], "formula": log["formula"],
            "miners": len(log["miners"]),
            "share": round(mine / total, 4) if total else 0.0,
            "largest_share": bool(total) and mine > best_other,
            "valid": sum(r["valid"] for r in results), "documents": len(results),
            "mean_score": mean_score(results),
            "failures": " ".join(f"{k}:{v}" for k, v in sorted(reasons.items())),
            **{f"{name}_{what}": value for name, hk in ours.items()
               for what, value in (
                   ("valid", sum(r["valid"] for r in by_key[hk]["results"]) if hk in by_key else ""),
                   ("mean_score", mean_score(by_key[hk]["results"]) if hk in by_key else ""))}}


def longest_run(rounds: list[int]) -> tuple[int, int, int]:
    """(first, last, length) of the longest stretch of consecutive round numbers."""
    if not rounds:
        return 0, 0, 0
    start, best = rounds[0], (rounds[0], rounds[0], 1)
    for a, b in pairwise(rounds):
        if b != a + 1:
            start = b
        if b - start + 1 > best[2]:
            best = (start, b, b - start + 1)
    return best


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hotkey", required=True)
    ap.add_argument("--logs", type=Path, default=Path("out/record"))
    ap.add_argument("--out", type=Path, default=Path("docs/evidence/outside-miner"))
    ap.add_argument("--site", type=Path, default=Path("site/content/outside-miner.json"),
                    help="the summary the home page reads")
    a = ap.parse_args()
    roles = json.loads(Path("site/content/roles.json").read_text(encoding="utf-8"))
    ours = {name: next(h for h, r in roles.items() if r == role) for name, role in OURS.items()}
    rows = []
    for path in sorted(a.logs.glob("round-*.json.gz")):
        r = row(int(path.name[6:12]), read_log(path), a.hotkey, ours)
        if r is not None:
            rows.append(r)
    if not rows:
        print("this hotkey is in no log", file=sys.stderr)
        return 1
    a.out.mkdir(parents=True, exist_ok=True)
    with (a.out / "rounds.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    top = [r for r in rows if r["largest_share"]]
    first, last, n = longest_run([r["round"] for r in rows if r["share"] > 0.5])
    run = [r for r in rows if first <= r["round"] <= last]
    ok = [r["round"] for r in rows if r["valid"]]
    summary = {
        "hotkey": a.hotkey, "uid": rows[-1]["uid"], "rounds": len(rows),
        "first_round": rows[0]["round"], "newest_round": rows[-1]["round"],
        "rounds_with_largest_share": len(top),
        "longest_run_over_half": [first, last, n],
        "in_that_run": {k: [min(r[k] for r in run), max(r[k] for r in run)] for k in (
            "share", "mean_score", "valid", "vlm_valid", "vlm_mean_score", "vlm_b_valid",
            "vlm_b_mean_score")} if run else None,
        "highest_share": max((r["share"], r["round"]) for r in rows),
        "last_round_with_a_valid_answer": ok[-1] if ok else None}
    text = json.dumps(summary, indent=1) + "\n"
    a.site.write_text(text, encoding="utf-8", newline="\n")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
