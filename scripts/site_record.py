"""Write site/content/record.json, the self-check's whole record, for the home page's table and
the line in docs/JUDGING.md.

usage: uv run python scripts/site_record.py [--cache out/record]

Reads rounds/index.json, every published log and every check.json, and counts a round as MATCH
only under the site's own rule (site/lib/verdict.ts): the check says MATCH, it is for the log's
current gzip bytes, and the gunzipped bytes are the ones the index names. Any other verdict, any
gap and any unreadable file is an error, never a smaller number. The self-check is the
validator's own; this script does not recompute a round (`ledgerline verify` does).
"""

from __future__ import annotations

import argparse
import datetime
import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

LOGS = "https://ledgerline-subnet.vercel.app/data/rounds"  # the site's CDN copy
CHECKS = "http://77.216.230.5:8100/rounds"  # check files are only on the validator
# Rounds before this one ran before the self-check existed (docs/JUDGING.md).
CHECKED_FROM = 29
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "content" / "record.json"
JUDGING = ROOT / "docs" / "JUDGING.md"
START, END = "<!-- record:start (written by scripts/site_record.py) -->\n", "<!-- record:end -->"


def build_record(index: dict[str, dict], logs: dict[int, bytes], checks: dict[int, dict],
                 read_at: str, checked_from: int = CHECKED_FROM) -> dict:
    """The record, or ValueError naming the first round that does not fit the claim."""
    rounds = sorted(int(n) for n in index)
    if not rounds or rounds != list(range(rounds[0], rounds[-1] + 1)):
        raise ValueError("the index has a gap or is empty")
    # The newest logs are published before their check is written: end at the newest check.
    checked = [n for n in rounds if n >= checked_from and n in checks]
    if not checked or checked != list(range(checked_from, checked[-1] + 1)):
        raise ValueError("a check file is missing inside the checked range")
    for n in checked:
        verdict = checks[n].get("verdict")
        if verdict != "MATCH":
            raise ValueError(f"round {n}: the self-check says {verdict}")
        if hashlib.sha256(logs[n]).hexdigest() != checks[n]["log_sha256"]:
            raise ValueError(f"round {n}: the check is for other log bytes")
        if hashlib.sha256(gzip.decompress(logs[n])).hexdigest() != index[str(n)]["sha256"]:
            raise ValueError(f"round {n}: the log is not the one in the index")
    return {"read_at": read_at, "first_round": rounds[0], "checked_from": checked_from,
            "round": checked[-1]}


def judging_text(page: str, record: dict) -> str:
    """docs/JUDGING.md with the record written between its two markers."""
    head, rest = page.split(START)
    first, start, last = record["first_round"], record["checked_from"], record["round"]
    when = record["read_at"][:16].replace("T", " ")
    line = (f"**The record on {when} UTC:** {last - first + 1} rounds published ({first} to {last}) "
            f"with no gap.\nThe validator's own self-check recomputed {last - start + 1} of them "
            f"({start} to {last}): all `MATCH`.\nRounds {first} to {start - 1} ran before the "
            "self-check existed.\n")
    return head + START + line + END + rest.split(END)[1]


def _get(client: httpx.Client, url: str, cache: Path) -> bytes | None:
    path = cache / url.rsplit("/", 1)[1]
    if path.exists():
        return path.read_bytes()
    for attempt in range(4):  # an old round is slow on its first read through the CDN
        try:
            response = client.get(url)
            break
        except httpx.TimeoutException:
            if attempt == 3:
                raise
    if response.status_code == 404:
        return None
    response.raise_for_status()
    path.write_bytes(response.content)
    return response.content


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cache", type=Path, default=Path("out/record"))
    cache = parser.parse_args().cache
    cache.mkdir(parents=True, exist_ok=True)
    read_at = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    transport = httpx.HTTPTransport(retries=3)
    with httpx.Client(timeout=30, transport=transport) as client, ThreadPoolExecutor(6) as pool:
        index = client.get(f"{LOGS}/index.json").raise_for_status().json()
        rounds = sorted(n for n in map(int, index) if n >= CHECKED_FROM)
        logs = pool.map(lambda n: _get(client, f"{LOGS}/round-{n:06d}.json.gz", cache), rounds)
        logs = dict(zip(rounds, logs, strict=True))
        # One kept-alive connection: port 8100 limits new connections per address.
        checks = {n: _get(client, f"{CHECKS}/round-{n:06d}.check.json", cache) for n in rounds}
    if missing := [n for n, raw in logs.items() if raw is None]:
        raise SystemExit(f"logs in the index but not served: {missing[:5]}")
    record = build_record(index, logs, {n: json.loads(c) for n, c in checks.items() if c}, read_at)
    OUT.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    JUDGING.write_text(judging_text(JUDGING.read_text(encoding="utf-8"), record),
                       encoding="utf-8", newline="\n")
    print(json.dumps(record))


if __name__ == "__main__":
    main()
