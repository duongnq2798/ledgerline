"""Time whole validator rounds against N miners, all on one machine.

What is real: the documents (Chromium), the OCR baseline, one HTTP server per miner on its own
loopback address, the signed requests and answers, judging, the full 50-round cluster window,
the weights and the round log. The validator code is the production code, only timed.

What is not: the chain (in memory), the network (loopback: no distance, no bandwidth limit),
the miners' model (each answer is the truth with a few mistakes, after a wait of 2 to 8 s) and
the first 49 rounds of the window (made by the same scorer, without HTTP).

The miners share the machine with the validator, which makes the query phase look worse than it
would be; loopback makes it look better. Every number is for the machine named in the output.

usage: uv run python scripts/scale_bench.py --miners 64 --out scale-64.json
       (--fake-keys: hashes in place of sr25519, where bittensor has no wheel)
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import copy
import json
import multiprocessing
import os
import pathlib
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections import Counter

from ledgerline.canon import sha256_hex
from ledgerline.gen.round import build_truth, doc_id, families_for, plan_round, tiers_for
from ledgerline.schemas import get_path, get_schema
from ledgerline.score.document import score_document
from ledgerline.score.fingerprint import field_digests, field_names, fingerprint
from ledgerline.score.window import DocObs

FORMULA = "v5-hard-docs"
VALIDATOR = "//bench/validator"
PORT = 9000
WAIT_S = (2.0, 8.0)
ROUND_S = 1800  # a live round: 600 drand pulses
WRONG = 4  # wrong readings per field, the first the most likely, so miners share some mistakes


def address(i: int) -> str:
    """Every miner on an IP of its own: equal IPs would count as evidence of one operator."""
    return f"127.1.{i // 250}.{i % 250 + 1}"


def error_rate(i: int, n: int) -> float:
    return 0.01 + 0.19 * i / max(1, n - 1)


def wait_s(request_id: str) -> float:
    """The miner's model time. A function of the request, so the validator side knows it too."""
    lo, hi = WAIT_S
    return lo + (hi - lo) * int(request_id[:8], 16) / 2**32


def _misread(kind: str, value, c: int):
    if kind == "amount":
        return value + 10 ** (c % 4) * (c + 1)
    if kind == "date":
        return f"{value[:8]}{c + 1:02d}"
    return f"{value}{'78OI'[c]}"


def answer(schema_id: str, truth: dict, rate: float, r: random.Random) -> dict:
    """The truth with each header field, and the rows, misread at `rate`."""
    out = copy.deepcopy(truth)

    def pick() -> int:
        return min(WRONG - 1, int(r.expovariate(1.0)))

    for f in get_schema(schema_id).header:
        value = get_path(out, f.path)
        if value is None or f.type not in ("text", "id", "date", "amount") or r.random() >= rate:
            continue
        *parents, leaf = f.path.split(".")
        node = out
        for p in parents:
            node = node[p]
        node[leaf] = _misread(f.type, value, pick())
    rows = out.get("line_items") or []
    if rows and r.random() < rate:
        rows[0]["amount"] = (rows[0].get("amount") or 0) + pick() + 1
    return out


def window_round(job: tuple[int, int, list[str]]) -> tuple[int, list[DocObs]]:
    """The observations of one earlier round, scored by the production scorer."""
    i, seed, hotkeys = job
    key = sha256_hex(f"scale-bench/{seed}/{i}".encode())
    obs = []
    for plan in plan_round(bytes.fromhex(key), 8, tiers_for(FORMULA), families_for(FORMULA)):
        sid, truth, names = plan.schema_id, build_truth(plan).truth, field_names(plan.schema_id)
        scores, fps, values, errors = {}, {}, {}, {}
        for n, hk in enumerate(hotkeys):
            r = random.Random(f"{key}/{plan.doc_idx}/{n}")
            result = answer(sid, truth, error_rate(n, len(hotkeys)), r)
            ds = score_document(sid, truth, result)
            if not ds.valid:
                raise ValueError(f"the bench made an invalid answer: {ds.reason}")
            scores[hk], fps[hk] = ds.doc_acc, fingerprint(sid, result)
            values[hk] = field_digests(sid, result)
            errors[hk] = (*(ds.field_values.get(p, 0.0) < 1.0 for p in names[:-1]), ds.f1_rows < 1.0)
        obs.append(DocObs(i, doc_id(plan.seed, plan.doc_idx), names, scores, fps, values, errors))
    return i, obs


class Keys:
    """sr25519 through bittensor, as in production, or the tests' hashes."""

    def __init__(self, fake: bool) -> None:
        self.fake = fake

    def hotkey(self, uri: str) -> str:
        return uri.replace("/", "_") if self.fake else self.pair(uri).ss58_address

    def pair(self, uri: str):
        if self.fake:
            from tests.fakes import KeyedSigner

            return KeyedSigner(self.hotkey(uri))
        import bittensor as bt

        return bt.sp_core.Keypair.create_from_uri(uri)

    def request_signer(self, uri: str):
        if self.fake:
            return self.pair(uri)
        from ledgerline.protocol.auth import BtRequestSigner

        return BtRequestSigner(self.pair(uri))

    def request_verifier(self, me: str, trusted: list[str]):
        if self.fake:
            from tests.fakes import HeaderVerifier

            return HeaderVerifier(me)
        from ledgerline.protocol.auth import BtRequestVerifier

        return BtRequestVerifier(me, trusted)

    def verify(self):
        if self.fake:
            from tests.fakes import verify

            return verify
        from ledgerline.protocol.signing import verify_response

        return verify_response


class BenchBackend:
    """Waits as a model call would, then answers from the truth the validator side wrote."""

    name = "bench"

    def __init__(self, truths: pathlib.Path, rate: float, me: str) -> None:
        self.truths, self.rate, self.me = truths, rate, me

    async def extract(self, job) -> dict:
        t0 = time.monotonic()
        truth = json.loads((self.truths / sha256_hex(job.image)).read_text(encoding="utf-8"))
        out = answer(job.schema_id, truth, self.rate, random.Random(f"{job.request_id}/{self.me}"))
        await asyncio.sleep(max(0.0, wait_s(job.request_id) - (time.monotonic() - t0)))
        return out


def serve(which: range, n: int, truths: pathlib.Path, keys: Keys) -> None:
    """Miner servers `which` of `n`, in this process."""
    import uvicorn

    from ledgerline.miner.auth import Authorizer
    from ledgerline.miner.server import create_app

    validator = keys.hotkey(VALIDATOR)

    async def run() -> None:
        servers = []
        for i in which:
            pair = keys.pair(f"//bench/{i}")
            me = keys.hotkey(f"//bench/{i}")
            app = create_app(backend=BenchBackend(truths, error_rate(i, n), me),
                             verifier=keys.request_verifier(me, [validator]),
                             authorizer=Authorizer([validator]), signer=pair)
            servers.append(uvicorn.Server(uvicorn.Config(
                app, host=address(i), port=PORT, log_level="error", access_log=False)))
        await asyncio.gather(*(s.serve() for s in servers))

    asyncio.run(run())


@contextlib.contextmanager
def miners(n: int, workers: int, truths: pathlib.Path, fake: bool):
    cmd = [sys.executable, __file__, "--miners", str(n), "--serve"]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [
        str(pathlib.Path(__file__).resolve().parents[1]), os.environ.get("PYTHONPATH")]))}
    procs = [subprocess.Popen([*cmd, f"{w}/{workers}", "--truths", str(truths),
                               *(["--fake-keys"] if fake else [])], env=env)
             for w in range(workers)]
    try:
        deadline = time.monotonic() + 120
        for i in range(n):
            while True:
                if any(p.poll() is not None for p in procs):
                    raise RuntimeError("a miner process stopped while starting")
                try:
                    urllib.request.urlopen(f"http://{address(i)}:{PORT}/health", timeout=5).close()
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise
                    time.sleep(0.2)
        yield
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            p.wait(timeout=30)


class Clock:
    """Wall and CPU seconds of this process, by phase. Wraps functions without changing them."""

    def __init__(self) -> None:
        self.wall: Counter[str] = Counter()
        self.cpu: Counter[str] = Counter()

    def wrap(self, name: str, fn):
        def timed(*a, **kw):
            w, c = time.perf_counter(), time.process_time()
            try:
                return fn(*a, **kw)
            finally:
                self.wall[name] += time.perf_counter() - w
                self.cpu[name] += time.process_time() - c
        return timed


def peak_rss_mb() -> int | None:
    try:
        import resource
    except ImportError:  # Windows
        return None
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024


def quantiles(xs: list[float]) -> dict[str, float]:
    q = statistics.quantiles(xs, n=100, method="inclusive") if len(xs) > 1 else xs * 99
    return {"p50": round(q[49], 3), "p99": round(q[98], 3), "max": round(max(xs), 3)}


def bench(n: int, rounds: int, workers: int, seed: int, fake: bool) -> dict:
    from ledgerline.cli import validator_session
    from ledgerline.validator import loop
    from ledgerline.validator.chain import Neuron
    from ledgerline.validator.fakechain import FakeChain
    from ledgerline.validator.logs import log_name
    from ledgerline.validator.randomness import DELTA

    keys = Keys(fake)
    me = keys.hotkey(VALIDATOR)
    hotkeys = [keys.hotkey(f"//bench/{i}") for i in range(n)]
    neurons = [Neuron(0, "owner", "ck-owner", None, True, 1e3), Neuron(1, me, "ck-v", None, True, 1e3)]
    neurons += [Neuron(i + 2, hk, f"ck-{i}", f"{address(i)}:{PORT}", False, 0.0)
                for i, hk in enumerate(hotkeys)]

    t0 = time.perf_counter()
    size = loop.mechanism(FORMULA).window
    with multiprocessing.get_context("spawn").Pool(workers) as pool:
        window = dict(pool.imap_unordered(window_round,
                                          [(j, seed, hotkeys) for j in range(1, size)]))
    print(f"window of {len(window)} rounds made in {time.perf_counter() - t0:.0f} s", flush=True)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = pathlib.Path(tmp)
        truths = root / "truths"
        truths.mkdir()
        chain = FakeChain(neurons)
        cfg = loop.ValidatorConfig(data_dir=root / "data", public_dir=root / "public",
                                   allow_local=True, formula=FORMULA)
        loop.init_validator(cfg, chain)
        chain.advance(DELTA * size)  # the first round run is number `size`: its window is full
        out = []
        with miners(n, workers, truths, fake), \
                validator_session(cfg, chain, keys.request_signer(VALIDATOR),
                                  verify=keys.verify()) as v:
            v.history._rounds = window
            clock, sent = Clock(), []
            render, query = v.make_docs, loop.run_queries

            def make_docs(*a):
                docs = render(*a)
                for d in docs:
                    (truths / d.image_sha256).write_text(json.dumps(d.truth), encoding="utf-8")
                return docs

            def run_queries(plan, *a, **kw):
                sent[:] = [len(body) for _, jobs in plan.values() for _, body in jobs]
                return query(plan, *a, **kw)

            v.make_docs = clock.wrap("documents", make_docs)
            v.baseline = clock.wrap("baseline", v.baseline)
            v._query_and_judge = clock.wrap("query_and_judge", v._query_and_judge)
            v._finish = clock.wrap("write", v._finish)
            patched = {"run_queries": clock.wrap("query", run_queries),
                       "run_mechanism": clock.wrap("clusters_and_weights", loop.run_mechanism)}
            before = {k: getattr(loop, k) for k in patched}
            try:
                for k, fn in patched.items():
                    setattr(loop, k, fn)
                for _ in range(rounds):
                    clock.wall.clear()
                    clock.cpu.clear()
                    w, c = time.perf_counter(), time.process_time()
                    rec = v.run_round()
                    wall, cpu = time.perf_counter() - w, time.process_time() - c
                    out.append(summary(rec, clock, wall, cpu, sent,
                                       cfg.rounds_dir / log_name(rec["round"]), n))
                    print(json.dumps(out[-1]), flush=True)
                    chain.advance(DELTA)
            finally:
                for k, fn in before.items():
                    setattr(loop, k, fn)
    return {"miners": n, "documents": 8, "formula": FORMULA, "window_rounds": size,
            "miner_wait_s": list(WAIT_S), "keys": "hashes" if fake else "sr25519",
            "poll_deadline_s": cfg.poll_deadline_s, "round_period_s": ROUND_S,
            "peak_rss_mb": peak_rss_mb(),
            "machine": {"cpus": os.cpu_count(), "cpu": cpu_name(), "system": platform.system(),
                        "python": platform.python_version()},
            "rounds": out}


def cpu_name() -> str:
    try:
        for line in pathlib.Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.partition(":")[2].strip()
    except OSError:
        pass
    return platform.processor()


def summary(rec: dict, clock: Clock, wall: float, cpu: float, sent: list[int],
            log_file: pathlib.Path, n: int) -> dict:
    results = [r for m in rec["miners"] for r in m["results"]]
    good = [r for r in results if r["valid"]]
    phases = dict(clock.wall)
    phases["build_and_judge"] = phases.pop("query_and_judge") - phases["query"]
    phases["rest"] = wall - sum(phases.values())
    if len(rec["miners"]) != n or len(rec["window_rounds"]) != 50:
        raise RuntimeError("the round did not cover every miner and a full window")
    if rec["mechanism_error"] or rec["aggregate_error"]:
        raise RuntimeError(f"the round failed: {rec['mechanism_error'] or rec['aggregate_error']}")
    return {
        "round": rec["round"], "wall_s": round(wall, 2), "cpu_s": round(cpu, 2),
        "phases_s": {k: round(s, 2) for k, s in phases.items()},
        "requests": len(results), "valid": len(good),
        "failures": dict(Counter(r["reason"].split(":")[0] for r in results if not r["valid"])),
        # The answer's latency less the miner's wait: signing, sending, queues, both ends' CPU.
        "added_latency_s": quantiles([r["latency_s"] - wait_s(r["request_id"]) for r in good])
        if good else None,
        "sent_mb": round(sum(sent) / 1e6, 1),
        "mean_upload_mbit_s": round(sum(sent) * 8 / 1e6 / phases["query"], 1),
        "log_mb": round(log_file.stat().st_size / 1e6, 2),
        "clusters": len(rec["clusters"]["clusters"] if isinstance(rec["clusters"], dict)
                        else rec["clusters"]),
        "weights": rec["weights"]["status"],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--miners", type=int, required=True)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1),
                    help="processes that run the miners")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--fake-keys", action="store_true")
    ap.add_argument("--out", type=pathlib.Path)
    ap.add_argument("--serve", help=argparse.SUPPRESS)
    ap.add_argument("--truths", type=pathlib.Path, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if not 1 <= a.miners <= 1000:
        ap.error("--miners must be in 1..1000")
    if a.serve:
        w, of = map(int, a.serve.split("/"))
        serve(range(w, a.miners, of), a.miners, a.truths, Keys(a.fake_keys))
        return 0
    res = bench(a.miners, a.rounds, min(a.workers, a.miners), a.seed, a.fake_keys)
    text = json.dumps(res, indent=2) + "\n"
    if a.out:
        a.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
