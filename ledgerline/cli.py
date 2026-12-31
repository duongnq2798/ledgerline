"""`ledgerline` command line. Wallets load here (and only here); secrets are never printed."""

from __future__ import annotations

import argparse
import contextlib
import functools
import logging
import math
import os
import re
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Mapping
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from .config import (
    ROUND_DELTA_ENV,
    ConfigError,
    chain_read_target,
    check_env_clean,
    gateway_dir,
    gateway_key_daily,
    gateway_settings,
    miner_settings,
    round_delta,
    selfcheck_settings,
    validator_settings,
)
from .miner.backends import BACKENDS, make_backend

log = logging.getLogger("ledgerline")

# Exit code for a permanent data problem (a corrupt round journal, a data dir or public/rounds
# that do not match the committed anchor, an exhausted hash chain). deploy/supervisord.conf.
# template lists it in the validator's `exitcodes`, so supervisord does not restart it (N2).
EXIT_JOURNAL = 3


def _wallet(ws):
    """The wallet, with its hotkey loaded now: a missing or misnamed hotkey (the env example's
    '<set-me>') is a config error (exit 2, left EXITED), never a crash loop (Minor 1)."""
    import bittensor as bt

    try:
        wallet = bt.Wallet(ws.name, ws.hotkey, path=ws.path)
        _ = wallet.hotkey.ss58_address
    except Exception as e:  # noqa: BLE001 - the SDK's keyfile errors vary; the class name is kept
        raise ConfigError(f"the wallet did not load ({type(e).__name__}): check "
                          "LEDGERLINE_WALLET_NAME, LEDGERLINE_WALLET_HOTKEY and "
                          "LEDGERLINE_WALLET_PATH") from None
    return wallet


def _exit_code_for(exc: BaseException | None) -> int:
    """The exit code `main` would return for `exc`; used if the renderer is wedged at exit."""
    from .validator.loop import DataError
    from .validator.randomness import ChainExhausted

    return EXIT_JOURNAL if isinstance(exc, (DataError, ChainExhausted)) else 1


def cmd_miner(args: argparse.Namespace) -> int:
    import uvicorn

    from .miner.auth import Authorizer
    from .miner.server import create_app
    from .protocol.auth import BtRequestSigner, BtRequestVerifier

    s = miner_settings(os.environ, args.backend)
    wallet = _wallet(s.wallet)
    me = wallet.hotkey.ss58_address
    authorizer = Authorizer(s.allowlist)
    backend = make_backend(args.backend, os.environ, BtRequestSigner(wallet))
    app = create_app(backend=backend, verifier=BtRequestVerifier(me, authorizer.trusted()),
                     authorizer=authorizer, signer=wallet.hotkey,
                     max_concurrency=s.max_concurrency)
    log.info("miner %s (%s) on %s:%d", args.backend, me, s.host, s.port)
    uvicorn.run(app, host=s.host, port=s.port, log_level="info", access_log=False,
                **miner_server_limits(s))
    return 0


def check_draw(args: argparse.Namespace) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The tiers and schemas miner-check draws from: the newest, or those of --formula."""
    from .gen.round import families_for, tiers_for
    from .score.mechanism import mechanism

    if args.formula is not None:
        try:
            mechanism(args.formula)
        except ValueError as e:
            raise ConfigError(str(e)) from None
    return (args.tier,) if args.tier else tiers_for(args.formula), families_for(args.formula)


def cmd_miner_check(args: argparse.Namespace) -> int:
    """Score a running miner on a fresh round of generated documents (docs/mining.md)."""
    from .config import wallet_settings
    from .gen.render import Renderer
    from .gen.round import render_round
    from .minercheck import check_miner, mean_score, new_seed, parse_seed, report
    from .protocol.auth import BtRequestSigner

    try:
        seed = parse_seed(args.seed) if args.seed else new_seed()
    except ValueError as e:
        raise ConfigError(str(e)) from None
    if not 1 <= args.docs <= 32:
        raise ConfigError("--docs must be in 1..32")
    if not re.fullmatch(r"5[1-9A-HJ-NP-Za-km-z]{47}", args.miner_hotkey):
        raise ConfigError("--miner-hotkey must be an ss58 address (5 + 47 base58 characters)")
    tiers, families = check_draw(args)
    signer = BtRequestSigner(_wallet(wallet_settings(os.environ)))
    print(f"signing as {signer.hotkey}; rendering {args.docs} documents ...", flush=True)
    with Renderer() as r:  # Playwright must be closed before run_queries starts its own loop
        docs = render_round(seed, r, k=args.docs, tiers=tiers, families=families)
    print(f"asking {args.url} ...", flush=True)
    js = check_miner(args.url, args.miner_hotkey, docs, seed, signer)
    print(report(docs, js, seed))
    return 0 if mean_score(js) > 0 else 1


def cmd_start(args: argparse.Namespace) -> int:
    """Set up, update or look at a miner on this machine (docs/mining.md)."""
    from .start.flow import Options
    from .start.flow import main as start

    logging.getLogger().setLevel(logging.WARNING)  # the steps speak for themselves
    return start(Options(yes=args.yes, register=args.register, check=args.check,
                         check_only=args.check_only, new_model=args.new_model,
                         sample_pages=args.sample_pages),
                 status=args.status, dry_run=args.dry_run)


def miner_server_limits(s) -> dict[str, int]:
    """uvicorn limits for a miner (reviews I7, N1): its port is public on chain. Excess
    connections get a 503 instead of growing memory; idle keep-alive connections close after
    keepalive_s. uvicorn has no header-read timeout (a socket that never sends a byte keeps its
    slot), so the limit is high (900) and the firewall is the real fix; see deploy/README.md."""
    return {"limit_concurrency": s.limit_concurrency, "timeout_keep_alive": s.keepalive_s}


def _validator_parts(s):
    from .validator.chain import BittensorChain
    from .validator.loop import ValidatorConfig

    wallet = _wallet(s.wallet)
    chain = BittensorChain(s.network, s.netuid, wallet)
    cfg = ValidatorConfig(data_dir=s.data_dir, public_dir=s.public_dir, allow_local=s.allow_local,
                          exclude_hotkeys=s.exclude_hotkeys, poll_s=s.poll_s,
                          max_failures=s.max_failures,
                          poll_deadline_s=float(s.poll_deadline_s), formula=s.formula,
                          coldkey_exempt=s.coldkey_exempt)
    return wallet, chain, cfg


def cmd_validator_init(args: argparse.Namespace) -> int:
    from .validator.lock import DataDirLock
    from .validator.loop import init_validator

    s = validator_settings(os.environ)
    # Only init reads Δ (run takes it from the anchor); None = unset, so no re-init warning.
    delta = round_delta(os.environ) if ROUND_DELTA_ENV in os.environ else None
    with DataDirLock(s.data_dir):  # held before any chain or data-dir access (review I4)
        _, chain, cfg = _validator_parts(s)
        try:
            out = init_validator(cfg, chain, delta=delta)
        finally:
            chain.close()
    print("anchor committed:", out["receipt"])
    return 0


_COMMIT = re.compile(r"[0-9a-f]{40}")


def code_sha(sha_file: Path | None) -> str:
    """The commit the validator runs, for the round logs (review I3).

    On the VPS, `scripts/deploy_push.sh` writes the deployed commit to app/DEPLOYED_SHA, named by
    LEDGERLINE_CODE_SHA_FILE. Without that setting, a source checkout reports its git HEAD
    (suffixed "-dirty" when tracked files differ). Otherwise "unknown".
    """
    if sha_file is not None:
        try:
            v = sha_file.read_text(encoding="ascii").strip()
        except (OSError, ValueError):
            v = ""
        if _COMMIT.fullmatch(v):
            return v
        log.warning("LEDGERLINE_CODE_SHA_FILE does not hold a commit id; logging 'unknown'")
        return "unknown"
    root = Path(__file__).resolve().parents[1]
    if not (root / ".git").exists():
        return "unknown"

    def git(*a: str) -> str:
        return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True,
                              timeout=10, check=True).stdout.strip()

    try:
        head = git("rev-parse", "HEAD")
        dirty = git("status", "--porcelain", "--untracked-files=no")
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return head + ("-dirty" if dirty else "") if _COMMIT.fullmatch(head) else "unknown"


@contextlib.contextmanager
def validator_session(cfg, chain, signer, *, baseline=None, verify=None, transport=None,
                      sha: str = "unknown"):
    """The production validator wiring (renderer, warm-up, baseline, doc metadata), yielding a
    ready `Validator`. `baseline`, `verify` and `transport` are injectable for tests only.

    The `Validator` (which reads and checks the data dir and public/rounds) is built first, so
    a permanent data problem exits 3 before Chromium and the 10-20 s OCR warm-up start
    (Minor 1); its documents and baseline are wired in once the renderer is up.

    The renderer lives on its own thread (`RenderThread`): sync Playwright would otherwise leave
    its event loop marked running in this thread, and `run_queries`' `asyncio.run` would fail
    on every round (review C1). This thread never makes a Playwright call.
    """
    from importlib.metadata import version

    from . import __version__
    from .gen.render import RenderThread, font_pack_hash
    from .gen.round import render_round
    from .validator.loop import Validator

    def not_ready(*_a):
        raise RuntimeError("validator_session: the renderer is not ready")

    kw = {} if verify is None else {"verify": verify}
    v = Validator(cfg, chain, signer, not_ready, not_ready, transport=transport, **kw)
    if baseline is None:
        from .miner.backends.baseline import BaselineBackend

        baseline = BaselineBackend().extract_sync
    with RenderThread(exit_code_for=_exit_code_for) as renderer:
        warm = render_round(bytes(32), renderer, 1)[0]
        baseline(warm.image, warm.plan.schema_id)  # first OCR call takes 10-20 s
        v.doc_meta = {"font_pack": font_pack_hash(), "ledgerline": __version__, "code_sha": sha,
                      "chromium": renderer.browser_version, "playwright": version("playwright")}
        v.make_docs = lambda seed, tiers, families: render_round(
            seed, renderer, tiers=tiers, families=families)
        v.baseline = baseline
        yield v


def cmd_validator_run(args: argparse.Namespace) -> int:
    from .protocol.auth import BtRequestSigner
    from .validator.lock import DataDirLock
    from .validator.loop import note_round_delta

    s = validator_settings(os.environ)
    with DataDirLock(s.data_dir):  # one process per data dir, for its lifetime (review I4)
        wallet, chain, cfg = _validator_parts(s)
        try:
            with validator_session(cfg, chain, BtRequestSigner(wallet),
                                   sha=code_sha(s.code_sha_file)) as v:
                note_round_delta(v.anchor, os.environ)
                if args.once:
                    rec = v.run_round()
                    print("ran round", rec["round"] if rec else "none (nothing due)")
                else:
                    v.run_forever()
        finally:
            chain.close()
    return 0


SERVED_SUFFIXES = frozenset({".json", ".gz", ".html"})  # what the validator publishes
SENSITIVE_NAMES = ("secret.bin", "anchor.json", "anchor_commit.json", "state.json", "wallets",
                   "secrets", "env")


class _StaticHandler(SimpleHTTPRequestHandler):
    timeout = 15  # close idle connections
    server_version = "ledgerline"
    sys_version = ""

    def version_string(self) -> str:
        return self.server_version

    def translate_path(self, path: str) -> str:
        """Map a URL to a file under the served directory only. Anything that resolves outside
        it (encoded `..`, absolute paths, symlinks), a dotfile or dot-directory, or a suffix
        outside SERVED_SUFFIXES maps to a path that does not exist (404)."""
        root = os.path.realpath(self.directory)
        missing = os.path.join(root, ".ledgerline-not-found")
        if "\x00" in path or "\x00" in unquote(path):
            return missing
        try:
            mapped = super().translate_path(path)
            real = os.path.realpath(mapped)
            if os.path.commonpath([root, real]) != root:
                return missing
            parts = Path(real).relative_to(root).parts
            if any(p.startswith(".") for p in parts):
                return missing
            if any(p.startswith(".") for p in unquote(path.split("?", 1)[0]).replace(
                    "\\", "/").split("/")):
                return missing
            if os.path.isfile(real) and Path(real).suffix.lower() not in SERVED_SUFFIXES:
                return missing
        except (ValueError, OSError):  # NUL byte, different drive, ...
            return missing
        return mapped

    def list_directory(self, path):  # no directory listings
        self.send_error(404)

    def log_message(self, fmt, *args):
        log.debug("public %s", fmt % args)


# serve-public limits (review I-2). The port is public after D4 on a host that runs other
# people's workloads, and every connection costs a thread.
PUBLIC_MAX_CONNECTIONS = 64  # served at once; one more is closed unread
PUBLIC_CONN_DEADLINE_S = 20.0  # per connection in total (request + response), not per read
PUBLIC_ERROR_LOG_S = 60.0  # at most one connection-error warning per interval (review minor C)


class PublicServer(ThreadingHTTPServer):
    """`ThreadingHTTPServer` with two bounds (review I-2):

    - At most `max_connections` connections are served at once, one thread each. A connection
      beyond that is closed at once without being read, so no client can grow the thread
      count (memory, PID limit) on the shared host.
    - Each connection gets `deadline_s` in total. The handler's 15 s socket timeout restarts
      with every byte, so a client sending one byte every 14 s would otherwise hold its
      thread (and now its slot) forever. Past the deadline the socket is shut down, which
      ends the handler's blocked read. Checked on every serve_forever poll (0.5 s).
    """

    daemon_threads = True

    def __init__(self, address: tuple[str, int], handler, *,
                 max_connections: int = PUBLIC_MAX_CONNECTIONS,
                 deadline_s: float = PUBLIC_CONN_DEADLINE_S,
                 error_log_s: float = PUBLIC_ERROR_LOG_S) -> None:
        self.max_connections, self.deadline_s = max_connections, deadline_s
        self.refused = 0
        self.error_log_s = error_log_s
        self._errors = 0  # connection errors not yet reported
        self._next_error_log = -math.inf
        self._slots = threading.BoundedSemaphore(max_connections)
        self._lock = threading.Lock()
        self._open: dict[socket.socket, float] = {}  # served connection -> its deadline
        super().__init__(address, handler)

    @property
    def active(self) -> int:
        with self._lock:
            return len(self._open)

    def process_request(self, request, client_address) -> None:
        if not self._slots.acquire(blocking=False):
            self.refused += 1
            self.shutdown_request(request)  # never registered: closes it, frees no slot
            return
        with self._lock:
            self._open[request] = time.monotonic() + self.deadline_s
        # If the thread cannot start, BaseServer calls shutdown_request, which frees the slot.
        super().process_request(request, client_address)

    def shutdown_request(self, request) -> None:
        with self._lock:  # unregistered before the close, so the reaper never touches it after
            served = self._open.pop(request, None) is not None
        super().shutdown_request(request)
        if served:
            self._slots.release()

    def service_actions(self) -> None:
        super().service_actions()
        now = time.monotonic()
        with self._lock:
            for sock, deadline in self._open.items():
                if deadline <= now:
                    self._open[sock] = math.inf  # cut once
                    with contextlib.suppress(OSError):
                        sock.shutdown(socket.SHUT_RDWR)

    def handle_error(self, request, client_address) -> None:
        # A client that resets, or is cut at its deadline, is routine on a public port, but a
        # handler bug or a flood must still be visible: WARNING, at most once per error_log_s,
        # with the count since the last report (review minor C). Never the client's address.
        now = time.monotonic()
        with self._lock:
            self._errors += 1
            if now < self._next_error_log:
                return
            n, self._errors = self._errors, 0
            self._next_error_log = now + self.error_log_s
        log.warning("public: %d connection(s) ended by an error since the last report; latest: "
                    "%s", n, type(sys.exception()).__name__)


def make_public_server(directory: Path, host: str, port: int, *,
                       max_connections: int = PUBLIC_MAX_CONNECTIONS,
                       deadline_s: float = PUBLIC_CONN_DEADLINE_S) -> PublicServer:
    handler = functools.partial(_StaticHandler, directory=str(directory))
    return PublicServer((host, port), handler, max_connections=max_connections,
                        deadline_s=deadline_s)


def check_public_dir(d: Path, env: Mapping[str, str]) -> None:
    """Refuse to publish a directory that holds (or contains) secrets or validator state."""
    d = d.resolve()
    found = [n for n in SENSITIVE_NAMES if (d / n).exists()]
    if d.is_dir():
        for child in d.iterdir():
            if child.is_dir() and not child.is_symlink():
                found += [f"{child.name}/{n}" for n in SENSITIVE_NAMES if (child / n).exists()]
    if found:
        raise ConfigError(f"refusing to serve {d}: it contains {', '.join(sorted(found))}")
    for key, default in (("LEDGERLINE_DATA_DIR", "~/ledgerline/data"),
                         ("LEDGERLINE_WALLET_PATH", "~/ledgerline/wallets")):
        p = Path(env.get(key, default)).expanduser().resolve()
        if d == p or d in p.parents or p in d.parents:
            raise ConfigError(f"refusing to serve {d}: it overlaps {key}")


def cmd_serve_public(args: argparse.Namespace) -> int:
    d = Path(args.dir or os.environ.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")).expanduser()
    d.mkdir(parents=True, exist_ok=True)
    check_public_dir(d, os.environ)
    srv = make_public_server(d, args.host, args.port)
    log.info("serving %s on %s:%d (at most %d connections, %g s each)", d, args.host, args.port,
             srv.max_connections, srv.deadline_s)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def cmd_gateway(args: argparse.Namespace) -> int:
    import uvicorn

    from .gateway.accuracy import BookCache
    from .gateway.app import Gateway, create_gateway_app, identity_problem
    from .gateway.conn import GuardedH11Protocol
    from .gateway.limits import IpLimiter, KeyStore, UsageLedger
    from .gateway.route import TrustedMiner
    from .protocol.auth import BtRequestSigner
    from .protocol.signing import verify_response

    s = gateway_settings(os.environ)
    wallet = _wallet(s.wallet)
    me = wallet.hotkey.ss58_address
    trusted = tuple(TrustedMiner(hk, url) for hk, url in s.trusted)
    book = BookCache(s.public_dir, [m.hotkey for m in trusted])
    latest = book.get()
    problem = identity_problem(me, [m.hotkey for m in trusted], latest)
    if problem:
        raise ConfigError(problem)
    if latest.validator is None and not latest.registered:
        log.warning("gateway: no readable published round names the validator or the "
                    "registered hotkeys, so the identity guard checked the trusted list only")
    s.gateway_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    gw = Gateway(trusted=trusted, book=book, keys=KeyStore(s.gateway_dir / "keys.json"),
                 usage=UsageLedger(s.gateway_dir / "usage.json", s.daily_calls,
                                   keyed_reserve=s.keyed_reserve),
                 ips=IpLimiter(s.ip_per_hour), signer=BtRequestSigner(wallet),
                 verify=verify_response, public_url=s.public_url, timeout_s=s.timeout_s,
                 max_inflight=s.max_inflight)
    log.info("gateway %s on %s:%d: %d trusted miners, %d miner calls a day (%d of them kept "
             "for API keys), %d uploads an hour per address", me, args.host, args.port,
             len(trusted), s.daily_calls, s.keyed_reserve, s.ip_per_hour)
    # No access log (it would hold client addresses); no proxy headers (X-Forwarded-For must
    # not choose the rate-limited address). limit_concurrency counts open connections, idle
    # ones included: while 256 are open, every new request gets a 503, and uvicorn alone never
    # times out a connection that sends no complete request head. GuardedH11Protocol closes
    # such a connection after 10 s and allows 16 open connections per address (final review
    # I1, gateway/conn.py). No websockets: the gateway serves none. One worker: the limiters
    # and the ledger live in this process.
    uvicorn.run(create_gateway_app(gw), host=args.host, port=args.port, log_level="info",
                access_log=False, proxy_headers=False, server_header=False,
                limit_concurrency=256, timeout_keep_alive=5, workers=1,
                http=GuardedH11Protocol, ws="none")
    return 0


def cmd_gateway_key(args: argparse.Namespace) -> int:
    """API keys for /v1/extract. A new key is printed once, on stdout; only its sha256 is kept."""
    from .gateway.limits import KeyStore, UsageLedger

    d = gateway_dir(os.environ)
    store = KeyStore(d / "keys.json")
    if args.key_cmd == "new":
        daily = args.daily or gateway_key_daily(os.environ)
        try:
            key, kid = store.add(args.label, daily)
        except ValueError as e:
            raise ConfigError(str(e)) from None
        print(f"created key {kid} ({args.label!r}, {daily} extractions a day); it is shown "
              "only now:", file=sys.stderr)
        print(key)
        return 0
    if args.key_cmd == "revoke":
        if not store.revoke(args.id):
            print(f"no key with id {args.id!r}", file=sys.stderr)
            return 1
        print(f"revoked {args.id}")
        return 0
    usage = UsageLedger(d / "usage.json", 1)  # read-only here: try_call is never called
    for e in store.entries():
        print(f"{e.id}  {e.label!r}  created {e.created}  {usage.key_used(e.id)}/{e.daily} today")
    return 0


def cmd_selfcheck(args: argparse.Namespace) -> int:
    """The validator's own recompute of each published round, and the round pages (G8)."""
    import datetime as dt

    from . import selfcheck as sc

    s = selfcheck_settings(os.environ)

    def sha() -> str:  # read for every check: a deploy does not restart this process
        return code_sha(s.code_sha_file)

    if args.once:
        todo = sc.due(s.public_dir, dt.datetime.now(dt.UTC))
        if todo:
            r = sc.run_check(s.public_dir, todo[0], sc.recompute_argv(
                s.public_dir, todo[0], s.network, s.netuid), code_sha=sha)
            print(f"round {todo[0]}: {r['verdict'] or 'no verdict'} (exit {r['exit_code']})")
        sc.write_pages(s.public_dir, s.public_url, s.network, s.netuid)
        return 0
    log.info("selfcheck of %s (%s, netuid %d) every %g s", s.public_dir, s.network, s.netuid,
             args.poll_s)
    sc.run_forever(s.public_dir, public_url=s.public_url, network=s.network, netuid=s.netuid,
                   code_sha=sha, poll_s=args.poll_s)
    return 0


def cmd_chain_info(args: argparse.Namespace) -> int:
    from .validator.chain import BittensorChain

    s = validator_settings(os.environ)
    chain = BittensorChain(s.network, s.netuid, None)  # read-only: the wallet is never touched
    try:
        h, snap = chain.hyperparameters(), chain.snapshot()
    finally:
        chain.close()
    # Public chain facts only: no wallet, no environment values.
    print(f"netuid {s.netuid} block {snap.block} {h}")
    for n in snap.neurons:
        print(f"uid {n.uid:3d} {n.hotkey} axon={n.axon} permit={n.validator_permit} "
              f"stake={n.stake:.4f}")
    return 0


def _read_chain(args: argparse.Namespace, logs, i: int, *, need_row: bool):
    """One read-only pass over the chain for `recompute --chain` (`recompute.read_chain`). No
    wallet and no validator settings: only the network and the netuid (final review I3)."""
    from .recompute import read_chain
    from .validator.chain import BittensorChain

    logged = logs.get(i).get("netuid")
    network, netuid = chain_read_target(
        os.environ, args.network, args.netuid,
        logged if isinstance(logged, int) and not isinstance(logged, bool)
        and 0 <= logged <= 65535 else None)
    chain = BittensorChain(network, netuid, None)  # read-only: no wallet
    try:
        return read_chain(chain, logs, i, need_row=need_row)
    finally:
        chain.close()


def cmd_recompute(args: argparse.Namespace) -> int:
    """Replay published round logs into the same weights (spec §7). Exit 0 match, 1 mismatch,
    2 input or config error, 3 inconclusive (--chain: the chain's vector is not published yet).
    `--chain` (read-only, no wallet) also checks step 1 against the validator's on-chain
    commitment and the drand pulse the chain stores; with `--round` it recomputes that round
    instead of searching for the on-chain weights row."""
    import importlib.util

    from .protocol.signing import VerifierUnavailable
    from .recompute import (
        EXIT_INPUT,
        EXIT_MISMATCH,
        EXIT_OK,
        InputError,
        PublishedLogs,
        match_chain,
        recompute_round,
    )
    from .validator.chain import ChainFailure

    if args.what_if and args.chain and args.round is None:
        print("error: --what-if with --chain needs --round: without it --chain matches the "
              "on-chain weights row to a published round, and no round submitted a what-if",
              file=sys.stderr)
        return EXIT_INPUT
    public = Path(args.public or os.environ.get("LEDGERLINE_PUBLIC_DIR", "~/ledgerline/public")
                  ).expanduser()
    verify = None
    if not args.skip_signatures:
        if sys.platform == "win32" or importlib.util.find_spec("bittensor") is None:
            print("error: verifying sr25519 signatures needs bittensor (extra 'chain', "
                  "Linux/macOS); pass --skip-signatures to take them from the log",
                  file=sys.stderr)
            return EXIT_INPUT
        from .protocol.signing import verify_response

        verify = verify_response
    try:
        logs = PublishedLogs(public)
        if not logs.rounds():
            raise InputError("no published round yet")
        i = args.round if args.round is not None else logs.rounds()[-1]
        onchain = None
        if args.chain:
            try:
                onchain, row = _read_chain(args, logs, i, need_row=args.round is None)
            except (InputError, ConfigError):  # ConfigError: main's own exit-2 message
                raise
            except ImportError as e:  # --chain needs the SDK to build the chain client
                raise InputError(f"--chain needs bittensor (extra 'chain': uv sync --extra "
                                 f"chain, Linux/macOS): {type(e).__name__}") from e
            except (ChainFailure, LookupError, ValueError, OSError) as e:
                # No chain read is no verdict: an input error, never a mismatch (exit 1).
                raise InputError(f"the chain read failed: {type(e).__name__}: {e}") from e
            if row is not None:
                code, lines = match_chain(logs, row, verify=verify, onchain=onchain)
                print("\n".join(lines))
                return code
        rep = recompute_round(logs, i, verify=verify, what_if=args.what_if, onchain=onchain)
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return EXIT_INPUT
    except VerifierUnavailable as e:  # the SDK is missing or changed: no verdict (D22)
        print(f"error: {e}; pass --skip-signatures, or install the 'chain' extra "
              "(uv sync --extra chain, Linux/macOS)", file=sys.stderr)
        return EXIT_INPUT
    print("\n".join(rep.lines()))  # --what-if: a WHAT-IF verdict, exit 1 on the log's own FAILs
    return EXIT_OK if rep.ok else EXIT_MISMATCH


def cmd_sim(args: argparse.Namespace) -> int:
    """Spec §13 simulations. `calibrate` writes the v4-syn-llr tau file; `experiments` writes
    results.json and results.md (the tables in docs/sim)."""
    from .canon import canonical_json
    from .validator.state import atomic_write

    out = Path(args.out)
    if args.sim_cmd == "calibrate":
        from .sim.experiments import null_llr

        res = null_llr(worlds=args.worlds, seed=args.seed)
        atomic_write(out, canonical_json(res) + b"\n")
        print(f"tau {res['tau']} (99.9th percentile {res['q']:.3f}, floor {res['floor']}) "
              f"over {res['pairs']} honest pairs -> {out}")
        return 0
    from .sim.experiments import experiments, markdown

    res = experiments(quick=args.quick)
    out.mkdir(parents=True, exist_ok=True)
    atomic_write(out / "results.json", canonical_json(res) + b"\n")
    atomic_write(out / "results.md", markdown(res).encode())
    print(markdown(res))
    return 0


def _repo_safe_dir(path: str) -> Path:
    """A private operator directory: outside this source checkout, or under its gitignored ops/
    (a pool's seeds and ground truth must never be committed)."""
    root = Path(__file__).resolve().parents[1]
    out = Path(path).expanduser().resolve()
    ops = root / "ops"
    if (out == root or root in out.parents) and not (out == ops or ops in out.parents):
        raise ConfigError(f"{out} is inside the source checkout but not under ops/ (gitignored); "
                          "a photo-anchor pool must never be committed")
    return out


def cmd_anchors_build(args: argparse.Namespace) -> int:
    """Generate a private photo-anchor pool: rendered pages, ground truth, print.pdf and the
    photo guide (Plan 5 Task 1). Nothing is published or committed; the seed is never printed."""
    import secrets
    from importlib.metadata import version

    from . import __version__
    from .anchors.pool import PRINT_SCALE, build_pool
    from .gen.render import Renderer, RenderThread, font_pack_hash

    root = _repo_safe_dir(args.out)
    with RenderThread(factory=lambda: Renderer(scale=PRINT_SCALE)) as r:
        generator = {"code_sha": code_sha(None), "ledgerline": __version__,
                     "font_pack": font_pack_hash(), "chromium": r.browser_version,
                     "playwright": version("playwright")}
        out, manifest = build_pool(root, secrets.token_bytes(32), r, generator, n=args.docs)
    print(f"pool {manifest['pool_id']}: {len(manifest['docs'])} documents in {out}")
    print(f"print {out / 'print.pdf'}, then follow {out / 'PHOTO_GUIDE.md'}")
    print("This directory is private: never commit, upload or share it.")
    if generator["code_sha"] == "unknown" or generator["code_sha"].endswith("-dirty"):
        print(f"warning: generator {generator['code_sha']}: commit the code before building the "
              "pool you print, so the manifest pins a commit", file=sys.stderr)
    return 0


def _docs_arg(v: str) -> int:
    if not v.isascii() or not v.isdigit() or not 1 <= int(v) <= 1000:
        raise argparse.ArgumentTypeError("--docs must be an integer in 1..1000")
    return int(v)


def _formula_arg(v: str) -> str:
    from .score.mechanism import MECHANISMS

    if v not in MECHANISMS:
        raise argparse.ArgumentTypeError(f"formula must be one of {sorted(MECHANISMS)}")
    return v


def cmd_verify(args: argparse.Namespace) -> int:
    """Download the window for one published round and run `cmd_recompute` on it."""
    import shutil
    import tempfile

    from . import verify as v

    url = args.public_url or v.DEFAULT_PUBLIC_URL
    skip = args.skip_signatures
    if not skip and not v.signatures_available():
        skip = True
        print("note: sr25519 verification needs bittensor, which comes with the 'chain' extra "
              "on Linux/macOS; signatures taken from the log (--skip-signatures). For signature "
              "checks, install with the extra on Linux/macOS:\n"
              '  uvx --python 3.12 --from "ledgerline[chain] @ git+https://github.com/duongnq2798/'
              'ledgerline" ledgerline verify', flush=True)
    tmp = None
    dest = Path(args.keep) if args.keep else Path(tmp := tempfile.mkdtemp(prefix="ledgerline-"))
    try:
        try:
            i = v.fetch_window(url, dest, args.round, client=v._default_client())
        except v.FetchError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        print(f"downloaded round {i} and its window from {url}", flush=True)
        # The default URL is the public site, whose subnet is testnet 697; an explicit flag or
        # LEDGERLINE_NETWORK / LEDGERLINE_NETUID wins.
        network = args.network or os.environ.get("LEDGERLINE_NETWORK", "").strip() or "test"
        netuid = args.netuid
        if netuid is None and not os.environ.get("LEDGERLINE_NETUID", "").strip():
            netuid = 697
        ns = argparse.Namespace(public=str(dest), round=i, chain=args.chain, what_if=None,
                                skip_signatures=skip, network=network, netuid=netuid)
        return cmd_recompute(ns)
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


def _netuid_arg(v: str) -> int:
    if not v.isascii() or not v.isdigit() or int(v) > 65535:
        raise argparse.ArgumentTypeError("netuid must be an integer in 0..65535")
    return int(v)


def _port(v: str) -> int:
    try:
        n = int(v)
    except ValueError:
        raise argparse.ArgumentTypeError("port must be an integer") from None
    if not 1 <= n <= 65535:
        raise argparse.ArgumentTypeError("port must be in 1..65535")
    return n


MINER_CHECK_TIERS = ("clean", "scan", "camera", "hard")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ledgerline", description="Ledgerline subnet node")
    sub = p.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("start", help="set up a miner on this machine, one step at a time; run it "
                                      "again to go on, update or check")
    st.add_argument("--status", action="store_true", help="show the service, the port, the chain and "
                                                          "the newest score; change nothing")
    st.add_argument("--dry-run", action="store_true", help="print what a run would do")
    st.add_argument("--yes", action="store_true", help="ask nothing: take the defaults and the "
                    "LEDGERLINE_* variables in the environment. Never registers by itself")
    st.add_argument("--register", action="store_true", help="allow the transactions that register "
                    "the hotkey and publish its address (they spend test TAO)")
    st.add_argument("--check-only", action="store_true", help="stop after the local score: no "
                                                              "service, nothing registered")
    st.add_argument("--check", action="store_true", help="score the miner again")
    st.add_argument("--new-model", action="store_true", help="choose the model and key again")
    st.add_argument("--sample-pages", action="store_true", help="score on the sample pages in the "
                                                                "repository: no Chromium needed")
    st.set_defaults(fn=cmd_start)
    m = sub.add_parser("miner", help="run a miner (POST /extract)")
    m.add_argument("--backend", required=True, choices=BACKENDS)
    m.set_defaults(fn=cmd_miner)
    mc = sub.add_parser("miner-check", help="score your running miner on generated documents, "
                                            "as the validator would (nothing goes on chain)")
    mc.add_argument("--url", required=True, help="the miner, e.g. http://127.0.0.1:8091")
    mc.add_argument("--miner-hotkey", required=True, help="the miner's hotkey (ss58)")
    mc.add_argument("--docs", type=int, default=8, help="documents to send (default 8, as a "
                                                        "round)")
    mc.add_argument("--seed", help="64 hex characters, to repeat a check (default: random)")
    # gen.augment.ALL_TIERS, spelled out so the parser does not import numpy and Pillow.
    mc.add_argument("--tier", choices=MINER_CHECK_TIERS, help="only documents of this tier (default: "
                    "all four, hard included)")
    mc.add_argument("--formula", help="draw the documents of this formula's rounds, e.g. the live "
                                      "one (default: the newest schemas and tiers)")
    mc.set_defaults(fn=cmd_miner_check)
    v = sub.add_parser("validator", help="validator commands")
    vs = v.add_subparsers(dest="vcmd", required=True)
    vs.add_parser("init", help="create + commit the hash-chain anchor").set_defaults(
        fn=cmd_validator_init)
    r = vs.add_parser("run", help="run rounds")
    r.add_argument("--once", action="store_true")
    r.set_defaults(fn=cmd_validator_run)
    sp = sub.add_parser("serve-public", help="serve published logs + leaderboard (static)")
    sp.add_argument("--dir")
    sp.add_argument("--host", default="0.0.0.0")
    sp.add_argument("--port", type=_port, default=8100)  # 8091-8099 are the miners
    sp.set_defaults(fn=cmd_serve_public)
    gw = sub.add_parser("gateway", help="public gateway: upload page and /v1/extract")
    gw.add_argument("--host", default="127.0.0.1")
    gw.add_argument("--port", type=_port, default=8101)
    gw.set_defaults(fn=cmd_gateway)
    gk = sub.add_parser("gateway-key", help="API keys for the gateway's /v1/extract")
    gks = gk.add_subparsers(dest="key_cmd", required=True)
    new = gks.add_parser("new", help="create a key (printed once)")
    new.add_argument("--label", required=True)
    new.add_argument("--daily", type=int, help="extractions a day (default "
                                               "$LEDGERLINE_GATEWAY_KEY_DAILY, else 20)")
    gks.add_parser("list", help="key ids, labels and today's use")
    rv = gks.add_parser("revoke", help="delete a key")
    rv.add_argument("id")
    gk.set_defaults(fn=cmd_gateway_key)
    sc = sub.add_parser("selfcheck", help="recompute each published round; write round pages")
    sc.add_argument("--once", action="store_true", help="check one due round, write the pages")
    sc.add_argument("--poll-s", type=float, default=60.0)
    sc.set_defaults(fn=cmd_selfcheck)
    sub.add_parser("chain-info", help="print hyperparameters and neurons").set_defaults(
        fn=cmd_chain_info)
    rc = sub.add_parser("recompute", help="replay published round logs into the same weights")
    rc.add_argument("--public", help="public dir (default $LEDGERLINE_PUBLIC_DIR)")
    rc.add_argument("--round", type=int, help="round index (default: latest published)")
    rc.add_argument("--chain", action="store_true",
                    help="check against the validator's on-chain commitment; without --round, "
                         "also match the on-chain weights to a published round")
    rc.add_argument("--what-if", type=_formula_arg, metavar="FORMULA",
                    help="compute this formula's clusters and weights from the logged inputs "
                         "(not compared; verdict WHAT-IF, exit 1 only when a check of the log "
                         "itself fails); with --chain it needs --round")
    rc.add_argument("--skip-signatures", action="store_true",
                    help="take signature outcomes from the log (no bittensor needed)")
    rc.add_argument("--network", help="--chain: the network to read (default "
                                      "$LEDGERLINE_NETWORK, else test)")
    rc.add_argument("--netuid", type=_netuid_arg, help="--chain: the subnet to read (default "
                                                       "$LEDGERLINE_NETUID; 697 on testnet)")
    rc.set_defaults(fn=cmd_recompute)
    vf = sub.add_parser("verify", help="download a published round from the public site and "
                                       "recompute it (one command, no checkout needed)")
    vf.add_argument("--round", type=int, help="round index (default: newest published)")
    vf.add_argument("--public-url", default=None,
                    help="where the published rounds are (default "
                         "https://ledgerline-subnet.vercel.app/data)")
    vf.add_argument("--chain", action="store_true", help="also check against the chain "
                                                         "(read-only, no wallet)")
    vf.add_argument("--network", help="--chain: network (default test, the public site's subnet)")
    vf.add_argument("--netuid", type=_netuid_arg,
                    help="--chain: subnet (default 697, the public site's subnet)")
    vf.add_argument("--skip-signatures", action="store_true",
                    help="take signature outcomes from the log (automatic on Windows)")
    vf.add_argument("--keep", help="download into this directory and keep it")
    vf.set_defaults(fn=cmd_verify)
    sim = sub.add_parser("sim", help="mechanism simulations (spec section 13)")
    ss = sim.add_subparsers(dest="sim_cmd", required=True)
    cal = ss.add_parser("calibrate", help="honest-pair LLR null -> tau for v4-syn-llr")
    cal.add_argument("--worlds", type=int, default=200)
    cal.add_argument("--seed", type=int, default=0)
    cal.add_argument("--out", default="ledgerline/score/calibration.json")
    ex = ss.add_parser("experiments", help="operator share vs k, rank swaps, identity links")
    ex.add_argument("--out", default="docs/sim")
    ex.add_argument("--quick", action="store_true", help="fewer seeds and k values (tests)")
    sim.set_defaults(fn=cmd_sim)
    an = sub.add_parser("anchors", help="photo anchors: operator tools (spec section 8)")
    ans = an.add_subparsers(dest="anchors_cmd", required=True)
    ab = ans.add_parser("build", help="generate a private pool: pages, print.pdf, photo guide")
    ab.add_argument("--out", default="ops/anchors",
                    help="parent directory (default ops/anchors, gitignored); the pool goes "
                         "into <out>/<pool id>/")
    ab.add_argument("--docs", type=_docs_arg, default=40, help="documents (default 40)")
    ab.set_defaults(fn=cmd_anchors_build)
    return p


def main(argv: list[str] | None = None) -> int:
    from .gateway.limits import KeyStoreError
    from .validator.chain import ChainFailure
    from .validator.lock import DataDirLocked
    from .validator.loop import DataError, ValidatorStuck
    from .validator.randomness import ChainExhausted

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    for noisy in ("httpx", "httpcore", "bittensor"):  # they log request URLs and chain details
        logging.getLogger(noisy).setLevel(logging.WARNING)
    args = build_parser().parse_args(argv)
    try:
        check_env_clean(os.environ)  # every subcommand, incl. those reading os.environ directly
        return args.fn(args)
    except ConfigError as e:
        print(f"config error: {e}", file=sys.stderr)
        return 2
    except KeyStoreError as e:  # the message names the file, never a key or a hash
        print(f"error: {e}", file=sys.stderr)
        return 2
    except DataDirLocked as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except ChainExhausted as e:
        # Permanent: the hash chain has no values left, so a restart would loop forever.
        if os.environ.get("LEDGERLINE_TRACEBACK") == "1":
            raise
        print(f"error: {type(e).__name__}: {e}\n"
              "The hash chain is exhausted and a restart cannot fix it: re-initialise the "
              "validator under a new anchor. Stop it, move the whole data dir and "
              "public/rounds aside, run `ledgerline validator init`, then `supervisorctl start "
              "validator` (deploy/README.md section 10).", file=sys.stderr)
        return EXIT_JOURNAL
    except DataError as e:
        # A corrupt journal, a data dir or public/rounds from another anchor, a missing or
        # corrupt anchor/state/secret: a restart cannot fix it, so a distinct code that
        # supervisord does not restart (autorestart=unexpected, exitcodes=0,2,3).
        if os.environ.get("LEDGERLINE_TRACEBACK") == "1":
            raise
        print(f"error: {type(e).__name__}: {e}", file=sys.stderr)
        return EXIT_JOURNAL
    except (ValueError, LookupError, ChainFailure, ValidatorStuck) as e:
        if os.environ.get("LEDGERLINE_TRACEBACK") == "1":
            raise
        # Chain RPC failure, too many failed polls, anything else transient: show the cause
        # plainly instead of a traceback, exit 1 (the supervisor restarts). Never include
        # environment values.
        print(f"error: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
