"""Cost and abuse control for the gateway (G6): per-IP rate limit, daily call cap, API keys.

Every gateway extraction spends real API money at the miner (README section 8: $0.00093 per
call on ll-vlm, $0.00104 at peak on ll-vlmb), so the limits are counted where the money goes:
- IpLimiter: extraction requests per client IP per hour, page and API alike. In memory only:
  IP addresses are never written to disk or logs (G7).
- UsageLedger: per UTC day, miner calls (the global cap; a fallback is a second call) and
  extraction requests per API key (the key's free quota). Anonymous requests (the upload
  page) may spend at most the cap less `keyed_reserve`, so the API keys of judges and testers
  always have that much left. Persisted in usage.json, so a restart does not reset the day.
- KeyStore: API keys, stored only as sha256 in keys.json (chmod 600). `new_key` makes a key that
  is shown once; the gateway logs only its id (the first 12 hex digits of its sha256).
"""

from __future__ import annotations

import datetime as dt
import hmac
import json
import logging
import re
import secrets
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..canon import canonical_json, sha256_hex
from ..validator.state import atomic_write

log = logging.getLogger(__name__)

KEY_PREFIX = "llk_"
KEY_RE = re.compile(r"llk_[A-Za-z0-9_-]{32}")
SHA_RE = re.compile(r"[0-9a-f]{64}")
LABEL_RE = re.compile(r"[A-Za-z0-9 ._-]{1,64}")


def utc_day() -> str:
    return dt.datetime.now(dt.UTC).date().isoformat()


def utc_now() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class IpLimiter:
    """At most `per_hour` requests per IP in any sliding `window_s`. Tracks at most `max_ips`
    addresses (the least recently seen is forgotten first), so memory stays bounded."""

    def __init__(self, per_hour: int, *, window_s: float = 3600.0, max_ips: int = 10_000,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.per_hour, self.window_s, self.max_ips = per_hour, window_s, max_ips
        self._clock = clock
        self._lock = threading.Lock()
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(self, ip: str) -> bool:
        """Count one request from `ip`; False (and nothing counted) when it is over its limit."""
        with self._lock:
            now = self._clock()
            q = self._hits.get(ip)
            if q is None:
                q = self._hits[ip] = deque()
                while len(self._hits) > self.max_ips:
                    self._hits.popitem(last=False)
            else:
                self._hits.move_to_end(ip)
            while q and q[0] <= now - self.window_s:
                q.popleft()
            if len(q) >= self.per_hour:
                return False
            q.append(now)
            return True

    def forgive(self, ip: str) -> None:
        """Take back the newest counted request: it was refused before anything was read."""
        with self._lock:
            if q := self._hits.get(ip):
                q.pop()


def _count(v: object) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise ValueError("not a count")
    return v


class KeyStoreError(Exception):
    """keys.json is unreadable or malformed. The message names the file, never a key."""


class UsageLedger:
    """Daily counters (UTC): miner calls against `daily_cap`, extraction requests per key.
    Calls for requests without a key stop at daily_cap - keyed_reserve."""

    def __init__(self, path: Path, daily_cap: int, *, keyed_reserve: int = 0,
                 today: Callable[[], str] = utc_day) -> None:
        if not 0 <= keyed_reserve <= daily_cap:
            raise ValueError("keyed_reserve must be in 0..daily_cap")
        self.path, self.daily_cap, self._today = Path(path), daily_cap, today
        self.keyed_reserve = keyed_reserve
        self._lock = threading.Lock()
        self.day, self.calls, self.keys = today(), 0, {}
        try:
            d = json.loads(self.path.read_bytes())
            if not isinstance(d, dict):
                raise TypeError("not an object")
            calls, keys = _count(d["calls"]), d["keys"]
            if not isinstance(keys, dict):
                raise TypeError("keys is not an object")
            keys = {str(k): _count(v) for k, v in keys.items()}
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError):
            # Fail closed: start today at the cap; the next UTC day rolls over normally.
            log.error("%s is unreadable or malformed; starting today at the daily cap",
                      self.path.name)
            self.calls = daily_cap
            return
        if d.get("day") == self.day:  # another day's counts are simply not loaded
            self.calls, self.keys = calls, keys

    def _roll(self) -> None:
        today = self._today()
        if today != self.day:
            self.day, self.calls, self.keys = today, 0, {}

    def _save(self) -> None:
        try:
            atomic_write(self.path, canonical_json(
                {"day": self.day, "calls": self.calls, "keys": self.keys}), 0o600)
        except OSError:
            # The in-memory count still binds this process; a restart may forget it.
            log.error("could not persist %s; counting in memory only", self.path.name)

    def remaining(self, *, keyed: bool = True) -> int:
        """Miner calls left today: all of them for a request with a key, the anonymous share
        (the cap less the keyed reserve) for one without."""
        with self._lock:
            self._roll()
            cap = self.daily_cap if keyed else self.daily_cap - self.keyed_reserve
            return max(0, cap - self.calls)

    def key_used(self, key_id: str) -> int:
        with self._lock:
            self._roll()
            return self.keys.get(key_id, 0)

    def try_call(self, *, first: bool, key_id: str | None = None,
                 key_quota: int | None = None) -> str:
        """Count one miner call. `first` marks a request's first call, which also counts one
        request against the key's quota; `key_id` None is an anonymous request. Returns "" when
        the call may go ahead, else why not: "daily_cap", "anon_share" (the anonymous share is
        spent; keyed calls may go on) or "key_quota". Then nothing is counted."""
        with self._lock:
            self._roll()
            if self.calls >= self.daily_cap:
                return "daily_cap"
            if key_id is None and self.calls >= self.daily_cap - self.keyed_reserve:
                return "anon_share"
            if first and key_id is not None:
                if key_quota is not None and self.keys.get(key_id, 0) >= key_quota:
                    return "key_quota"
                self.keys[key_id] = self.keys.get(key_id, 0) + 1
            self.calls += 1
            self._save()
            return ""


def new_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(24)  # 32 characters after the prefix


def key_id(key: str) -> str:
    return sha256_hex(key.encode())[:12]


@dataclass(frozen=True)
class KeyEntry:
    id: str
    label: str
    created: str
    daily: int
    site: bool = False  # the public site's own key: see app.site_visitor


class KeyStore:
    """keys.json: {"keys": {id: {"sha256", "label", "created", "daily"[, "site"]}}}. Re-read whenever the
    file changes, so `ledgerline gateway-key new|revoke` takes effect without a restart."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._sig: tuple[int, int] | None = None
        self._keys: dict[str, dict] = {}
        self._lock = threading.Lock()

    def _load(self) -> dict[str, dict]:
        with self._lock:
            try:
                st = self.path.stat()
            except FileNotFoundError:
                self._sig, self._keys = None, {}
                return self._keys
            except OSError as e:
                raise KeyStoreError(f"{self.path.name} is unreadable or malformed") from e
            sig = (st.st_mtime_ns, st.st_size)
            if sig != self._sig:
                try:
                    keys = json.loads(self.path.read_bytes())["keys"]
                    if not isinstance(keys, dict):
                        raise TypeError("keys is not an object")
                    for kid, v in keys.items():
                        if not (isinstance(kid, str) and isinstance(v["sha256"], str) and SHA_RE.fullmatch(v["sha256"])
                                and isinstance(v["label"], str) and isinstance(v["created"], str)
                                and isinstance(v["daily"], int) and not isinstance(v["daily"], bool)
                                and isinstance(v.get("site", False), bool)):
                            raise TypeError("bad entry")
                except (OSError, ValueError, KeyError, TypeError) as e:
                    raise KeyStoreError(f"{self.path.name} is unreadable or malformed") from e
                self._keys, self._sig = dict(keys), sig
            return self._keys

    def _write(self, keys: dict[str, dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        atomic_write(self.path, canonical_json({"keys": keys}), 0o600)

    def add(self, label: str, daily: int, *, site: bool = False) -> tuple[str, str]:
        """Create a key: returns (key, id). The key itself is never stored."""
        if not LABEL_RE.fullmatch(label):
            raise ValueError("a label is 1-64 letters, digits, spaces, '.', '_' or '-'")
        if daily < 1:
            raise ValueError("the daily quota must be at least 1")
        keys = dict(self._load())
        key = new_key()
        kid = key_id(key)
        keys[kid] = {"sha256": sha256_hex(key.encode()), "label": label, "created": utc_now(),
                     "daily": daily, **({"site": True} if site else {})}
        self._write(keys)
        return key, kid

    def revoke(self, kid: str) -> bool:
        keys = dict(self._load())
        if keys.pop(kid, None) is None:
            return False
        self._write(keys)
        return True

    def entries(self) -> list[KeyEntry]:
        return [KeyEntry(k, v["label"], v["created"], int(v["daily"]), v.get("site", False))
                for k, v in sorted(self._load().items())]

    def lookup(self, key: str) -> KeyEntry | None:
        if not KEY_RE.fullmatch(key):
            return None
        h = sha256_hex(key.encode())
        v = self._load().get(h[:12])
        if v is None or not hmac.compare_digest(v["sha256"], h):
            return None
        return KeyEntry(h[:12], v["label"], v["created"], int(v["daily"]), v.get("site", False))
