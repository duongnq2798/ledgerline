"""Single-flight result cache in front of an honest VLM backend (vlm / vlm-b only).

In a round the validator's request and the copies' relays of it (copy-1, copy-2, perturb) carry
the same image under different request ids, so each costs a paid VLM call. Keyed on
(schema_id, sha256(image), mime), never on request_id or the requester:

- a hit (a stored output younger than `ttl_s`) returns a deep copy without calling the inner
  backend;
- a request whose key is already in flight joins that call (one `asyncio.Task`); every waiter
  awaits it through `asyncio.shield` under its own job deadline, so one waiter timing out or
  being cancelled never cancels the shared call or the other waiters;
- an exception reaches every current waiter and is not stored; neither is `{}`, a non-dict
  output or one that fails `validate`. The next request calls the inner backend again.

Bounded by LRU at `max_entries` and by TTL. Only hashes and outputs are kept, never images.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import logging
import time
from collections import OrderedDict
from collections.abc import Callable

from ...schemas import validate
from . import Backend, Job, MinerOutput

log = logging.getLogger("ledgerline.miner.cache")

Key = tuple[str, bytes, str]


def _cacheable(schema_id: str, out: MinerOutput) -> bool:
    if not isinstance(out, dict) or not out:
        return False
    try:
        return not validate(schema_id, out)
    except Exception:  # noqa: BLE001 - an output we cannot check is simply not stored
        return False


class CachingBackend:
    def __init__(self, inner: Backend, ttl_s: float = 1800, max_entries: int = 512, *,
                 clock: Callable[[], float] = time.monotonic, log_every: int = 100) -> None:
        if ttl_s <= 0 or max_entries < 1 or log_every < 1:
            raise ValueError("ttl_s, max_entries and log_every must be positive")
        self.inner = inner
        self.name = inner.name
        self.ttl_s = ttl_s
        self.max_entries = max_entries
        self._clock = clock
        self._log_every = log_every
        self._entries: OrderedDict[Key, tuple[float, MinerOutput]] = OrderedDict()
        self._inflight: dict[Key, asyncio.Task[MinerOutput]] = {}
        self.stats = {"requests": 0, "hits": 0, "misses": 0, "joins": 0}

    def __len__(self) -> int:
        return len(self._entries)

    def _lookup(self, key: Key) -> MinerOutput | None:
        hit = self._entries.get(key)
        if hit is None:
            return None
        stored, out = hit
        if self._clock() - stored >= self.ttl_s:
            del self._entries[key]
            return None
        self._entries.move_to_end(key)
        return out

    def _store(self, key: Key, out: MinerOutput) -> None:
        self._entries[key] = (self._clock(), copy.deepcopy(out))
        self._entries.move_to_end(key)
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)

    async def _fill(self, key: Key, job: Job) -> MinerOutput:
        out = await self.inner.extract(job)
        if _cacheable(job.schema_id, out):
            self._store(key, out)
        return out

    def _done(self, key: Key, task: asyncio.Task[MinerOutput]) -> None:
        if self._inflight.get(key) is task:
            del self._inflight[key]
        if not task.cancelled():
            task.exception()  # retrieved: no "never retrieved" warning if every waiter left

    def _count(self, kind: str) -> None:
        self.stats["requests"] += 1
        self.stats[kind] += 1
        if self.stats["requests"] % self._log_every == 0:
            s = self.stats
            log.info("result cache %s: requests=%d hits=%d misses=%d joins=%d entries=%d",
                     self.name, s["requests"], s["hits"], s["misses"], s["joins"],
                     len(self._entries))

    async def extract(self, job: Job) -> MinerOutput:
        key: Key = (job.schema_id, hashlib.sha256(job.image).digest(), job.mime)
        out = self._lookup(key)
        if out is not None:
            self._count("hits")
            return copy.deepcopy(out)
        task = self._inflight.get(key)
        if task is None or task.done():  # finished but its done-callback has not run yet
            self._count("misses")
            task = asyncio.get_running_loop().create_task(self._fill(key, job))
            self._inflight[key] = task
            task.add_done_callback(lambda t, k=key: self._done(k, t))
        else:
            self._count("joins")
        async with asyncio.timeout(job.deadline_s):
            out = await asyncio.shield(task)
        return copy.deepcopy(out)
