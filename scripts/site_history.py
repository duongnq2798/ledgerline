"""Write site/content/history.json: every published round, for the home page's live desk.

usage: uv run python scripts/site_history.py [--cache out/record]

Reads rounds/index.json and every published log (checked against the index's sha256) and keeps,
per round: the validator's OCR baseline, and the mean score, skill and share of each miner that is
not one of our copies or floor miners. A miner and its copies count as one: a cluster's whole share
stands under one member, and a copy the rule had not linked yet still counts under our VLM miner, as
on the live rounds (site/lib/desk.ts). Run it before a site deploy when you can: the page itself
reads the newest 48 rounds live and this file covers the rounds before them.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

LOGS = "https://ledgerline-subnet.vercel.app/data/rounds"  # the site's CDN copy
ROOT = Path(__file__).resolve().parents[1]
ROLES = ROOT / "site" / "content" / "roles.json"
OUT = ROOT / "site" / "content" / "history.json"
# Our first two model miners, rounds 15 to 37, before they were registered again under the
# hotkeys in roles.json. They are ours, so they must not be drawn as outside miners.
RETIRED = frozenset({
    "5FRAKMocuC66E1BGnwRcQCmjm3X5GkAvvXkv9UrNvFDPPAy8",
    "5CkcW2mGcJwZco8MnZBbMJga2UqoDFnWkwLYLsPDcBjpjt2Z",
})


def stands_for(members: list[tuple[int, str]], roles: dict[str, str]) -> str:
    """The hotkey that stands for its cluster: an honest one, else an outside one, else ours."""
    def rank(member: tuple[int, str]) -> tuple[int, int]:
        role = roles.get(member[1])
        return (0 if role and role.startswith("honest") else 1 if role is None else 2, member[0])
    return min(members, key=rank)[1]


def round_row(log: dict, roles: dict[str, str]) -> dict:
    """One round: {"base", "formula", "asked", "answers", "miners"}, where "miners" is {hotkey:
    (uid, score, skill, share)} and is empty for the rounds our first two miners ran: they were
    paid in the place of the two that followed, which were only being set up."""
    uid = {m["hotkey"]: m["uid"] for m in log["miners"]}
    weights = (log.get("payout") or {}).get("weights") or {}
    share: dict[str, float] = {}
    grouped: set[str] = set()
    for group in (log.get("clusters") or {}).get("clusters") or []:
        members = [(uid[h], h) for h in group if h in uid]
        if members:
            grouped.update(h for _, h in members)
            share[stands_for(members, roles)] = sum(weights.get(h, 0.0) for _, h in members)
    for hotkey in uid.keys() - grouped:
        share[hotkey] = weights.get(hotkey, 0.0)
    original = next((h for h in uid if roles.get(h) == "honest VLM"), None)
    for hotkey in [h for h in share if roles.get(h, "").endswith("copy")]:
        if original:
            share[original] = share.get(original, 0.0) + share.pop(hotkey)
    miners = {}
    retired = not RETIRED.isdisjoint(uid)
    for m in log["miners"]:
        hotkey, role = m["hotkey"], roles.get(m["hotkey"])
        if retired or (role is not None and not role.startswith("honest")):
            continue
        scores = [r["score"] for r in m["results"]]
        miners[hotkey] = (m["uid"], round(1000 * sum(scores) / len(scores)),
                          round(10_000 * (log.get("skills") or {}).get(hotkey, 0.0)),
                          round(10_000 * share.get(hotkey, 0.0)))
    base = [b["score"] for b in log["baseline"]]
    return {"base": round(1000 * sum(base) / len(base)), "formula": log["formula"],
            "asked": sum(len(m["results"]) for m in log["miners"]),
            "answers": sum(r["reason"] == "" for m in log["miners"] for r in m["results"]),
            "miners": miners}


def build_history(rows: dict[int, dict], roles: dict[str, str]) -> dict:
    """The file: one value per round from the first to the last, null where there is none. A round
    that was never published (995, while the server restarted) is null for everyone."""
    if not rows:
        raise ValueError("there are no rounds")
    rounds = range(min(rows), max(rows) + 1)
    formulas: list[list] = []
    for n in sorted(rows):
        if not formulas or formulas[-1][1] != rows[n]["formula"]:
            formulas.append([n, rows[n]["formula"]])
    uid = {h: v[0] for n in sorted(rows) for h, v in rows[n]["miners"].items()}
    miners = []
    for hotkey in sorted(uid, key=lambda h: (uid[h], h)):
        seen = [rows[n]["miners"].get(hotkey) if n in rows else None for n in rounds]
        miners.append({"uid": uid[hotkey], "hotkey": hotkey, "role": roles.get(hotkey), **{
            key: [v and v[k] for v in seen] for k, key in ((1, "score"), (2, "skill"), (3, "share"))}})
    return {"from": rounds[0], "to": rounds[-1], "asked": sum(r["asked"] for r in rows.values()),
            "answers": sum(r["answers"] for r in rows.values()),
            "formulas": formulas, "base": [rows[n]["base"] if n in rows else None for n in rounds], "miners": miners}


def _log(client: httpx.Client, n: int, sha256: str, cache: Path) -> dict:
    path = cache / f"round-{n:06d}.json.gz"
    if not path.exists():
        path.write_bytes(client.get(f"{LOGS}/{path.name}").raise_for_status().content)
    raw = gzip.decompress(path.read_bytes())
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise ValueError(f"round {n}: the log is not the one in the index")
    return json.loads(raw)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cache", type=Path, default=Path("out/record"))
    cache = parser.parse_args().cache
    cache.mkdir(parents=True, exist_ok=True)
    roles = json.loads(ROLES.read_text(encoding="utf-8"))
    transport = httpx.HTTPTransport(retries=3)
    with httpx.Client(timeout=30, transport=transport) as client, ThreadPoolExecutor(4) as pool:
        index = client.get(f"{LOGS}/index.json").raise_for_status().json()
        rows = pool.map(lambda n: (n, round_row(_log(client, n, index[str(n)]["sha256"], cache),
                                                roles)), sorted(map(int, index)))
        history = build_history(dict(rows), roles)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(history, separators=(",", ":")) + "\n", encoding="utf-8",
                   newline="\n")
    print(f"rounds {history['from']} to {history['to']}, {history['answers']} valid answers")


if __name__ == "__main__":
    main()
