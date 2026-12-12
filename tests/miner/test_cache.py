# tests/miner/test_cache.py: the single-flight result cache in front of the vlm backends
import asyncio
import logging

import pytest

from ledgerline.miner.backends import Job, make_backend
from ledgerline.miner.backends.cache import CachingBackend

GOOD = {"total": 5, "currency": "VND"}  # valid receipt.v1 output


def job(image=b"\x89PNG-a", schema="receipt.v1", mime="image/png", deadline=20.0, rid="ab"):
    return Job(rid * 16, schema, image, mime, deadline)


class Inner:
    name = "vlm"

    def __init__(self, *outs, delay=0.0):
        self.outs = list(outs) or [GOOD]
        self.delay = delay
        self.calls: list[Job] = []

    async def extract(self, j):
        self.calls.append(j)
        if self.delay:
            await asyncio.sleep(self.delay)
        out = self.outs.pop(0) if len(self.outs) > 1 else self.outs[0]
        if isinstance(out, BaseException):
            raise out
        return {k: v for k, v in out.items()} if isinstance(out, dict) else out


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_concurrent_identical_requests_make_one_inner_call():
    inner = Inner(delay=0.05)
    cb = CachingBackend(inner, ttl_s=60, max_entries=8)

    async def go():
        return await asyncio.gather(*(cb.extract(job(rid=r)) for r in ("aa", "bb", "cc", "dd")))

    outs = asyncio.run(go())
    assert len(inner.calls) == 1
    assert all(o == GOOD for o in outs)
    assert len({id(o) for o in outs}) == 4  # separate objects
    outs[0]["total"] = 999  # a caller mutating its copy cannot touch the others or the cache
    assert outs[1]["total"] == 5
    assert asyncio.run(cb.extract(job()))["total"] == 5
    assert cb.stats == {"requests": 5, "hits": 1, "misses": 1, "joins": 3}
    assert cb.name == "vlm"


def test_ttl_hit_and_expiry():
    clock = Clock()
    inner = Inner()
    cb = CachingBackend(inner, ttl_s=100, max_entries=8, clock=clock)
    asyncio.run(cb.extract(job()))
    clock.t += 99
    assert asyncio.run(cb.extract(job())) == GOOD and len(inner.calls) == 1
    clock.t += 2  # 101 s after the store
    assert asyncio.run(cb.extract(job())) == GOOD and len(inner.calls) == 2


def test_lru_eviction():
    inner = Inner()
    cb = CachingBackend(inner, ttl_s=100, max_entries=2)
    a, b, c = job(b"a"), job(b"b"), job(b"c")
    for j in (a, b, a, c):  # a is used again, so b is the least recently used when c arrives
        asyncio.run(cb.extract(j))
    assert len(inner.calls) == 3 and len(cb) == 2
    asyncio.run(cb.extract(a))
    assert len(inner.calls) == 3  # a kept
    asyncio.run(cb.extract(b))
    assert len(inner.calls) == 4  # b was evicted


def test_failure_not_cached_all_waiters_see_it_and_next_call_retries():
    class Boom(Exception):
        pass

    inner = Inner(Boom("provider down"), GOOD, delay=0.05)
    cb = CachingBackend(inner, ttl_s=100, max_entries=8)

    async def go():
        return await asyncio.gather(*(cb.extract(job(rid=r)) for r in ("aa", "bb", "cc")),
                                    return_exceptions=True)

    outs = asyncio.run(go())
    assert len(inner.calls) == 1 and all(isinstance(o, Boom) for o in outs)
    assert len(cb) == 0
    assert asyncio.run(cb.extract(job())) == GOOD and len(inner.calls) == 2
    assert asyncio.run(cb.extract(job())) == GOOD and len(inner.calls) == 2  # now cached


@pytest.mark.parametrize("bad", [{}, {"total": 12.5}, b"raw bytes"])
def test_empty_or_invalid_output_returned_but_not_cached(bad):
    inner = Inner(bad)
    cb = CachingBackend(inner, ttl_s=100, max_entries=8)
    assert asyncio.run(cb.extract(job())) == bad
    assert asyncio.run(cb.extract(job())) == bad
    assert len(inner.calls) == 2 and len(cb) == 0


def test_waiter_deadline_does_not_cancel_the_shared_call():
    inner = Inner(delay=0.3)
    cb = CachingBackend(inner, ttl_s=100, max_entries=8)

    async def go():
        first = asyncio.create_task(cb.extract(job(rid="aa", deadline=5.0)))
        await asyncio.sleep(0.01)
        impatient = asyncio.create_task(cb.extract(job(rid="bb", deadline=0.05)))
        cancelled = asyncio.create_task(cb.extract(job(rid="cc", deadline=5.0)))
        patient = asyncio.create_task(cb.extract(job(rid="dd", deadline=5.0)))
        await asyncio.sleep(0.02)
        cancelled.cancel()  # e.g. the server's wait_for gave up on this request
        res = await asyncio.gather(first, impatient, cancelled, patient, return_exceptions=True)
        return res

    first, impatient, cancelled, patient = asyncio.run(go())
    assert first == GOOD and patient == GOOD
    assert isinstance(impatient, TimeoutError)
    assert isinstance(cancelled, asyncio.CancelledError)
    assert len(inner.calls) == 1 and len(cb) == 1


def test_first_caller_cancelled_others_still_get_the_result():
    inner = Inner(delay=0.2)
    cb = CachingBackend(inner, ttl_s=100, max_entries=8)

    async def go():
        first = asyncio.create_task(cb.extract(job(rid="aa")))
        await asyncio.sleep(0.01)
        second = asyncio.create_task(cb.extract(job(rid="bb")))
        await asyncio.sleep(0.01)
        first.cancel()
        return await asyncio.gather(first, second, return_exceptions=True)

    first, second = asyncio.run(go())
    assert isinstance(first, asyncio.CancelledError) and second == GOOD
    assert len(inner.calls) == 1


def test_key_is_schema_image_and_mime_not_request_id():
    inner = Inner()
    cb = CachingBackend(inner, ttl_s=100, max_entries=8)
    for j in (job(), job(rid="cd"), job(schema="vn_einvoice.v1"), job(image=b"other"),
              job(mime="image/jpeg")):
        asyncio.run(cb.extract(j))
    assert len(inner.calls) == 4  # the request_id variant was a hit
    assert all(isinstance(k[1], bytes) and len(k[1]) == 32 for k in cb._entries)  # sha256 only


def test_stats_logged_every_n_requests_without_outputs(caplog):
    inner = Inner()
    cb = CachingBackend(inner, ttl_s=100, max_entries=8, log_every=3)
    with caplog.at_level(logging.INFO, logger="ledgerline.miner.cache"):
        for _ in range(7):
            asyncio.run(cb.extract(job()))
    lines = [r.getMessage() for r in caplog.records if r.name == "ledgerline.miner.cache"]
    assert len(lines) == 2
    assert "requests=6" in lines[1] and "hits=5" in lines[1] and "misses=1" in lines[1]
    assert all("VND" not in s and "PNG" not in s for s in lines)


VLM_ENV = {"LEDGERLINE_VLM_BASE_URL": "https://x/v1", "LEDGERLINE_VLM_MODEL": "m",
           "LEDGERLINE_VLM_API_KEY": "sk-secret"}


def test_make_backend_wraps_only_vlm_with_the_flag_on():
    on = {**VLM_ENV, "LEDGERLINE_RESULT_CACHE": "1", "LEDGERLINE_RESULT_CACHE_TTL_S": "60",
          "LEDGERLINE_RESULT_CACHE_MAX": "7"}
    for name in ("vlm", "vlm-b"):
        b = make_backend(name, on)
        assert isinstance(b, CachingBackend) and b.name == name
        assert type(b.inner).__name__ == "VlmBackend" and b.inner.name == name
        assert b.ttl_s == 60 and b.max_entries == 7
        assert type(make_backend(name, VLM_ENV)).__name__ == "VlmBackend"  # flag off: unchanged
        assert type(make_backend(name, {**VLM_ENV, "LEDGERLINE_RESULT_CACHE": "0"})
                    ).__name__ == "VlmBackend"
    for name in ("random", "prior", "oversize"):
        assert not isinstance(make_backend(name, on), CachingBackend)

    class S:
        hotkey = "me"

        def headers(self, **k):
            return {}

    up = {"LEDGERLINE_UPSTREAM_URL": "http://1.2.3.4:8091",
          "LEDGERLINE_UPSTREAM_HOTKEY": "5" + "U" * 47}
    for name in ("copy", "perturb", "noisy"):
        assert not isinstance(make_backend(name, {**on, **up}, S()), CachingBackend)


def test_make_backend_wraps_claude_too():
    env = {"LEDGERLINE_VLM_PROVIDER": "anthropic", "LEDGERLINE_VLM_MODEL": "claude-haiku-5-5",
           "LEDGERLINE_VLM_API_KEY": "k", "LEDGERLINE_RESULT_CACHE": "yes"}
    b = make_backend("vlm-b", env)
    assert isinstance(b, CachingBackend) and type(b.inner).__name__ == "ClaudeBackend"
    assert b.ttl_s == 1800 and b.max_entries == 512


def test_never_joins_a_finished_task_still_listed_in_flight():
    # A task's done-callback (which unlists it) runs a loop iteration after it finishes; a
    # request in that window must start a fresh call, not join the finished one.
    import hashlib

    inner = Inner(GOOD)
    cb = CachingBackend(inner, ttl_s=100, max_entries=8)
    j = job()
    key = (j.schema_id, hashlib.sha256(j.image).digest(), j.mime)

    async def stale():
        raise RuntimeError("an old failure")

    async def go():
        t = asyncio.get_running_loop().create_task(stale())
        await asyncio.wait([t])
        t.exception()
        cb._inflight[key] = t  # finished, but not yet removed
        return await cb.extract(j)

    assert asyncio.run(go()) == GOOD
    assert len(inner.calls) == 1 and cb.stats["misses"] == 1 and cb.stats["joins"] == 0
