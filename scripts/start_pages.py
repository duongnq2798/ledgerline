"""Write ledgerline/start/pages.json: the sample pages `ledgerline start` can score without a
browser.

usage: uv run python scripts/start_pages.py

The images are the ones the site shows, each a document of a published round. The truth is built
again from the seed in that round's log (sha256-checked) and must have the logged truth_sha256.
Nothing is sent to a miner.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from ledgerline.gen.round import build_truth, families_for, plan_round, tiers_for, truth_sha256
from ledgerline.start.rounds import fetch_log

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ledgerline" / "start" / "pages.json"
PAGES = ((135, 0, "specimen"), (691, 1, "samples"), (691, 3, "samples"), (691, 4, "samples"),
         (721, 7, "miner-desk"), (730, 2, "miner-desk"))


def page(log: dict, number: int, k: int, folder: str) -> dict:
    plan = plan_round(bytes.fromhex(log["seed"]), len(log["docs"]), tiers_for(log["formula"]),
                      families_for(log["formula"]))[k]
    truth = build_truth(plan).truth
    if truth_sha256(truth) != log["docs"][k]["truth_sha256"]:
        raise SystemExit(f"round {number} document {k}: the truth differs from the log")
    return {"image": f"site/public/{folder}/round-{number:06d}-doc-{k}.webp", "round": number,
            "doc_index": k, "formula": log["formula"], "seed": log["seed"], "truth": truth}


def main() -> None:
    with httpx.Client(timeout=30) as client:
        logs = {n: fetch_log(client, n) for n in sorted({n for n, _, _ in PAGES})}
    out = [page(logs[n], n, k, folder) for n, k, folder in PAGES]
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                   newline="\n")
    print(f"{len(out)} pages -> {OUT}")


if __name__ == "__main__":
    main()
