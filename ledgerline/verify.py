"""`ledgerline verify`: download a published round's window from the public site and recompute
it with the same code as `ledgerline recompute` (spec Plan 8 §5). Nothing is written outside
the temporary (or --keep) directory."""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .selfcheck import needed
from .validator.logs import log_name

DEFAULT_PUBLIC_URL = "https://ledgerline-subnet.vercel.app/data"
TIMEOUT_S = 30.0
RETRIES = 3


class FetchError(Exception):
    pass


def check_url(url: str) -> None:
    u = urlsplit(url)
    if u.scheme == "https" or (u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1")):
        return
    raise FetchError(f"refusing {url}: use https (http only for localhost)")


def signatures_available() -> bool:
    return sys.platform != "win32" and importlib.util.find_spec("bittensor") is not None


def _default_client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT_S, follow_redirects=True)


def _get(client: httpx.Client, url: str) -> bytes:
    last = ""
    for attempt in range(RETRIES):
        try:
            r = client.get(url)
        except httpx.TransportError as e:
            last = f"{type(e).__name__}"
        else:
            if r.status_code == 200:
                return r.content
            if r.status_code < 500:
                raise FetchError(f"{url}: HTTP {r.status_code}")
            last = f"HTTP {r.status_code}"
        time.sleep(0.5 * 2**attempt)
    raise FetchError(f"{url}: {last} after {RETRIES} attempts")


def fetch_window(public_url: str, dest: Path, round_: int | None, *,
                 client: httpx.Client | None = None) -> int:
    """Download rounds/index.json and the logs a recompute of `round_` reads into `dest`;
    return the round. Raises FetchError on any HTTP error or sha256 mismatch."""
    check_url(public_url)
    base = public_url.rstrip("/")
    c = client or _default_client()
    rounds_dir = Path(dest) / "rounds"
    rounds_dir.mkdir(parents=True, exist_ok=True)
    raw = _get(c, f"{base}/rounds/index.json")
    try:
        index = json.loads(raw)
        rounds = sorted(int(k) for k in index)
    except (ValueError, TypeError) as e:
        raise FetchError(f"rounds/index.json is not a round index: {type(e).__name__}") from e
    if not rounds:
        raise FetchError("no published round yet")
    i = rounds[-1] if round_ is None else round_
    if i not in rounds:
        raise FetchError(f"round {i} is not published (newest is {rounds[-1]})")
    (rounds_dir / "index.json").write_bytes(raw)
    for j in needed(i, rounds):
        body = _get(c, f"{base}/rounds/{log_name(j)}")
        want = (index.get(str(j)) or {}).get("sha256")
        if want is None:
            print(f"warning: no sha256 for round {j} in index.json; not checked", file=sys.stderr)
        else:  # the index hashes the canonical (gunzipped) bytes, not the file
            try:
                got = hashlib.sha256(gzip.decompress(body)).hexdigest()
            except (OSError, EOFError, ValueError) as e:
                raise FetchError(f"round {j}: not a gzip file ({type(e).__name__}); "
                                 "sha256 not checked") from e
            if got != want:
                raise FetchError(f"round {j}: sha256 does not match rounds/index.json")
        (rounds_dir / log_name(j)).write_bytes(body)
    return i


def describe(i: int, rounds: Sequence[int]) -> str:
    js = needed(i, rounds)
    return f"rounds {js[0]}..{js[-1]} ({len(js)} files)" if js else "no files"
