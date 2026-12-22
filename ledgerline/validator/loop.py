# ledgerline/validator/loop.py
"""One validator round (spec §4.2) and the run loop. Chain access only via `Chain`.

The secret `x` is never logged. `chain_value` (s_i) is logged on purpose: round logs are public
only 2 tempos later, and s_i reveals only s_j for j < i.
"""

from __future__ import annotations

import base64
import copy
import dataclasses
import json
import logging
import os
import re
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from ..canon import canonical_json
from ..config import ROUND_DELTA_ENV
from ..gen.round import RenderedDoc, families_for, tiers_for
from ..protocol.auth import RequestSigner
from ..protocol.models import build_request, to_body
from ..protocol.signing import verify_response
from ..score.aggregate import forget, skills, state_hash, to_dict, update_round
from ..score.mechanism import MECHANISMS, mechanism
from ..score.payout import run_mechanism
from ..score.weights import U16_MAX, chain_u16
from ..score.window import obs_from_record
from .chain import Chain, Hyper, Neuron, Snapshot
from .history import History
from .judge import Judgement, Verify, judge, judge_result
from .logs import (
    LOG_VERSION,
    PublishConflict,
    check_public,
    load_index,
    log_name,
    publish_due,
    read_log,
    write_leaderboard,
    write_log,
)
from .query import Reply, Target, axon_ip, axon_url, is_miner, run_queries
from .randomness import (
    DELTA,
    ZERO32,
    Anchor,
    ChainExhausted,
    chain_value,
    commitment_fields,
    derive_request_id,
    derive_seed,
    make_anchor,
    new_secret,
)
from .state import (
    ValidatorState,
    anchor_ref,
    atomic_write,
    load_anchor,
    load_secret,
    load_state,
    save_anchor,
    save_secret,
    save_state,
    state_from_dict,
    state_to_dict,
)

log = logging.getLogger("ledgerline.validator")
STRATUM = "syn"
ANCHOR_COMMIT = "anchor_commit.json"
JOURNAL_VERSION = 1
_PENDING_RE = re.compile(r"pending-([1-9][0-9]*)\.json")
_PLAN_ONLY = frozenset({"call", "uids", "weights", "hotkeys", "block"})  # journal-only keys


@dataclass(frozen=True)
class ValidatorConfig:
    data_dir: Path
    public_dir: Path
    timeout_s: float = 20.0
    per_miner: int = 2
    allow_local: bool = False
    exclude_hotkeys: frozenset[str] = frozenset()
    poll_s: float = 12.0
    # run_forever exits non-zero after this many consecutive failed polls, so the supervisor
    # restarts the process (fresh renderer, chain client) instead of it staying stuck.
    max_failures: int = 10
    # One poll (a round, chain calls included) running longer than this exits the process 1
    # (PollWatchdog, review Minor 7). 15 min is five times a worst-case round (~3 min).
    poll_deadline_s: float = 900.0
    # Plan 3: the formula to switch to (None = keep the state's formula) and coldkeys whose
    # shared-coldkey hard link is waived. Both are logged in every round.
    formula: str | None = None
    coldkey_exempt: frozenset[str] = frozenset()

    @property
    def state_path(self) -> Path:
        return self.data_dir / "state.json"

    @property
    def secret_path(self) -> Path:
        return self.data_dir / "secret.bin"

    @property
    def anchor_path(self) -> Path:
        return self.data_dir / "anchor.json"

    @property
    def rounds_dir(self) -> Path:
        return self.data_dir / "rounds"

    @property
    def heartbeat_path(self) -> Path:
        return self.data_dir / "heartbeat.json"


class DataError(ValueError):
    """A permanent problem with the validator's files (data dir or public/rounds) that a
    restart cannot fix: `main` exits 3, which supervisord leaves EXITED for the operator."""


class JournalError(DataError):
    """A round journal is corrupt or does not continue the saved state. A restart cannot fix
    it, so the run loop exits at once and the operator must inspect the file."""


class DataDirMismatch(DataError):
    """state.json, rounds/ or public/rounds/ were not written under the committed anchor (or
    not by this data dir). Round indices restart at 1 under every anchor, so continuing would
    stall until the old last_round and skip rounds with no `missed` record (review I-1)."""


class ValidatorStuck(RuntimeError):
    """Too many consecutive failed polls: exit so the supervisor restarts the process."""


class PollWatchdog:
    """Calls `on_expire(elapsed_s)` once if a poll runs past `deadline_s` (review Minor 7).

    Every step of a round has its own bound except chain RPCs that never return (a dropped
    websocket can block a substrate call forever), so the validator could stay RUNNING in
    supervisorctl and silent forever. The main thread is then stuck in a call nothing can
    interrupt, so the expiry (on this daemon thread) ends the process; the round journal
    makes that safe, as for any crash. `begin()`/`end()` bracket each poll.
    """

    def __init__(self, deadline_s: float, on_expire: Callable[[float], None]) -> None:
        self.deadline_s = deadline_s
        self._on_expire = on_expire
        self._cond = threading.Condition()
        self._started: float | None = None
        self._closed = False
        self._thread = threading.Thread(target=self._watch, name="ledgerline-watchdog",
                                        daemon=True)
        self._thread.start()

    def begin(self) -> None:
        with self._cond:
            self._started = time.monotonic()
            self._cond.notify()

    def end(self) -> None:
        with self._cond:
            self._started = None
            self._cond.notify()

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._cond.notify()
        self._thread.join(timeout=5)

    def _watch(self) -> None:
        with self._cond:
            while True:
                if self._closed:
                    return
                if self._started is None:
                    self._cond.wait()
                    continue
                elapsed = time.monotonic() - self._started
                if elapsed < self.deadline_s:
                    self._cond.wait(self.deadline_s - elapsed)
                    continue
                self._started = None  # once per overrun
                break
        self._on_expire(elapsed)


def _err(e: BaseException) -> str:
    return f"{type(e).__name__}: {str(e)[:200]}"


def reinit_advice(cfg: ValidatorConfig) -> str:
    """The one re-anchor procedure (a Δ change, ChainExhausted, a mixed-up data dir)."""
    return (f"Stop the validator, move the whole data dir ({cfg.data_dir}) and "
            f"{cfg.public_dir / 'rounds'} aside, run `ledgerline validator init`, then start it "
            "(deploy/README.md section 10)")


def _read_commit(path: Path) -> Any:
    try:
        return json.loads(path.read_bytes())
    except ValueError as e:  # JSONDecodeError and UnicodeDecodeError
        raise DataError(f"{path} is not valid JSON ({type(e).__name__}); "
                        "restore or recreate it") from None


def _warn_existing_delta(cfg: ValidatorConfig, anchor_delta: int, delta: int | None) -> None:
    if delta is not None and anchor_delta != delta:
        log.warning("%s=%d ignored: this data dir is already initialised with Δ=%d. To change "
                    "it: %s", ROUND_DELTA_ENV, delta, anchor_delta, reinit_advice(cfg))


def _round_data(cfg: ValidatorConfig) -> list[str]:
    """Files that only exist once rounds have run under some anchor."""
    found = [str(cfg.state_path)] if cfg.state_path.exists() else []
    found += [str(p) for p in sorted(cfg.data_dir.glob("pending-*.json"))]
    for d in (cfg.rounds_dir, cfg.public_dir / "rounds"):
        if load_index(d):
            found.append(str(d / "index.json"))
    return found


def init_validator(cfg: ValidatorConfig, chain: Chain,
                   delta: int | None = None) -> dict[str, Any]:
    """Create, save and commit the anchor (idempotent). `delta` (Δ, drand rounds per round;
    None = not configured, so DELTA) applies only to a new anchor. An existing anchor keeps its
    own, with a warning only when a different Δ was explicitly asked for. A new anchor is
    refused while the data dir or public/rounds still hold rounds of an earlier one."""
    receipt_path = cfg.data_dir / ANCHOR_COMMIT
    if receipt_path.exists():
        out = _read_commit(receipt_path)
        d = out.get("anchor", {}).get("delta") if isinstance(out, dict) else None
        if isinstance(d, int):
            _warn_existing_delta(cfg, d, delta)
        return out
    stale = _round_data(cfg)
    if stale:
        raise DataDirMismatch(f"cannot start a new anchor here: {', '.join(stale)} belong to "
                              f"rounds already run. {reinit_advice(cfg)}; move the whole "
                              "data dir, not just secret.bin, anchor.json and "
                              "anchor_commit.json.")
    if cfg.secret_path.exists() != cfg.anchor_path.exists():
        raise DataError("half-initialised data dir: secret.bin and anchor.json must both exist "
                        "or both be absent")
    if not cfg.secret_path.exists():
        cfg.data_dir.mkdir(parents=True, exist_ok=True)
        x = new_secret()
        save_secret(cfg.secret_path, x)
        save_anchor(cfg.anchor_path, make_anchor(x, r_start=chain.drand_last_round(),
                                                 delta=DELTA if delta is None else delta))
    anchor = load_anchor(cfg.anchor_path)
    _warn_existing_delta(cfg, anchor.delta, delta)
    if anchor.round_at(chain.drand_last_round()) > 0:
        raise DataError("too late: round 1's drand pulse is already public, so this anchor is no "
                        f"longer a pre-commitment. {reinit_advice(cfg)}.")
    receipt = chain.commit(commitment_fields(anchor, 0, ZERO32, ZERO32))
    out = {"anchor": anchor.to_dict(), "receipt": receipt.to_dict()}
    atomic_write(receipt_path, canonical_json(out))
    return out


def note_round_delta(anchor: Anchor, env: Mapping[str, str]) -> None:
    """`validator run` takes Δ only from the committed anchor. Warn (never fail) when the env
    asks for something else, since that setting only matters at `validator init`."""
    raw = env.get(ROUND_DELTA_ENV)
    if raw is None or raw.strip() == str(anchor.delta):
        return
    log.warning("%s is set but the committed anchor's Δ=%d drand rounds (%d s per round) wins; "
                "it is read only by `validator init` (re-init to change it)", ROUND_DELTA_ENV,
                anchor.delta, anchor.delta * 3)


_RECORD_KEYS = ("prev_log_hash", "state_hash", "end_block", "missed", "miners")
_CALL_KEYS = ("uids", "weights", "u16", "float", "hotkeys", "block")


def _check_journal(d: dict[str, Any], p: Path) -> None:
    """Everything `_finish` reads from a journal, checked up front: a malformed journal is a
    JournalError here, never a KeyError/TypeError halfway through the side effects."""
    try:
        rec, plan = d["record"], d["weights_plan"]
        ok = (isinstance(rec, dict) and all(k in rec for k in _RECORD_KEYS)
              and isinstance(rec["prev_log_hash"], str) and isinstance(rec["state_hash"], str)
              and len(bytes.fromhex(rec["prev_log_hash"])) == 32
              and len(bytes.fromhex(rec["state_hash"])) == 32
              and isinstance(rec["end_block"], int) and isinstance(rec["missed"], list)
              and isinstance(rec["miners"], list)
              and isinstance(d["tempo"], int) and isinstance(d["weights_version"], int)
              and isinstance(plan, dict) and isinstance(plan.get("status"), str)
              and (not plan.get("call") or all(k in plan for k in _CALL_KEYS))
              # outcomes journaled by _finish (absent in journals from before Minor 2)
              and (d.get("commit_result") is None
                   or isinstance(d["commit_result"].get("ok"), bool))
              and isinstance(d.get("publish_error", ""), str))
        if ok:
            state_from_dict(d["state"])
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise JournalError(f"round journal {p} is malformed ({_err(e)}); inspect it by "
                           "hand") from e
    if not ok:
        raise JournalError(f"round journal {p} is malformed (missing or mistyped fields); "
                           "inspect it by hand")


class Validator:
    """Runs rounds. Crash safety (spec §4.2 steps run at most once per round index):

    - The round is computed on a deep copy of the state; `self.state` changes only after
      `save_state` succeeds, so an exception anywhere leaves it untouched.
    - Before the first external side effect (the commitment), the finished round is journaled to
      `data_dir/pending-<i>.json`: the prospective log record, the new score state and the
      weights plan. A rerun after a crash resumes from the journal: miners are not re-queried,
      `set_weights` is never sent twice (a `weights_attempt` is journaled before the call, its
      outcome after), and the commitment's outcome and the publish outcome are journaled too,
      so a log rewritten on resume is byte-identical to one already written. The commitment is
      re-sent (byte-identically) only when the crash came before its outcome was journaled.
    - A journal is always finished before any newer round starts, lowest index first, even if
      the due index has moved on meanwhile; that call returns the journaled round's record and
      the next call runs the due round (the gap is recorded as missed as usual).
    """

    # Replaced in tests. The poll watchdog's way out: the main thread is blocked in a call
    # nothing can interrupt, so the process leaves without unwinding it (exit 1, restarted).
    _hard_exit = staticmethod(os._exit)

    def __init__(self, cfg: ValidatorConfig, chain: Chain, signer: RequestSigner,
                 make_docs: Callable[[bytes, tuple[str, ...], tuple[str, ...]],
                                     list[RenderedDoc]],
                 baseline: Callable[[bytes, str], dict[str, Any]], *,
                 verify: Verify = verify_response,
                 transport: httpx.AsyncBaseTransport | None = None,
                 doc_meta: dict[str, Any] | None = None) -> None:
        """Reads and checks the whole data dir (and public/rounds) before anything else, so
        `validator run` reports a permanent problem (DataError, exit 3) before the expensive
        renderer/OCR start-up. Only a v1 state.json is written here (anchor adoption)."""
        if cfg.formula is not None:
            mechanism(cfg.formula)  # unknown formula: ValueError before the data dir is read
        self.cfg, self.chain, self.signer = cfg, chain, signer
        self.make_docs, self.baseline, self.verify = make_docs, baseline, verify
        self.transport = transport
        self.doc_meta = dict(doc_meta or {})
        receipt_path = cfg.data_dir / ANCHOR_COMMIT
        if not receipt_path.exists():
            raise DataError("no committed anchor: run `ledgerline validator init` first")
        try:
            self.anchor: Anchor = load_anchor(cfg.anchor_path)
            committed = _read_commit(receipt_path)
            if not isinstance(committed, dict) or committed.get("anchor") != self.anchor.to_dict():
                raise DataError(f"{cfg.anchor_path} does not match the anchor committed in "
                                f"{receipt_path}; refusing to run rounds under an uncommitted "
                                "anchor")
            self._x = load_secret(cfg.secret_path)
            self.state: ValidatorState = load_state(cfg.state_path)
            if cfg.formula is None:  # final review M7: no fallback every round instead
                self._check_stored_formula()
            self._anchor_ref = anchor_ref(self.anchor)
            self._bind_anchor()
            # The cluster window (spec §6.5) is rebuilt from this data dir's own round logs; an
            # unreadable log is left out and named in the error log, never fatal. An unusable
            # index.json is a DataError like any other (final review M3).
            self.history = History.load(cfg.rounds_dir, self.anchor.to_dict(),
                                        self.state.last_round)
        except DataError:
            raise
        except (ValueError, OSError, EOFError) as e:  # unreadable or corrupt: permanent
            raise DataError(_err(e)) from e

    def _check_stored_formula(self) -> None:
        """With LEDGERLINE_FORMULA unset the validator pays with state.json's formula. One that
        aggregates but has no weight mechanism (v2-syn-photo) would fail and fall back every
        round, so it is refused at start: a restart cannot fix it, the operator must."""
        f = self.state.score.formula
        try:
            mechanism(f)
        except ValueError:
            raise DataError(f"{self.cfg.state_path} pays with formula {f!r}, which has no weight "
                            f"mechanism here: set LEDGERLINE_FORMULA to one of "
                            f"{sorted(MECHANISMS)} (deploy/README.md section 13)") from None

    def _bind_anchor(self) -> None:
        """Refuse a data dir or public/rounds that were not written under the committed anchor
        (review I-1), and bind a state.json written before the binding existed."""
        cfg, st, ref = self.cfg, self.state, self._anchor_ref
        fix = reinit_advice(cfg)
        if st.anchor is not None and st.anchor != ref:
            raise DataDirMismatch(
                f"{cfg.state_path} belongs to another anchor (r_start {st.anchor['r_start']}, "
                f"Δ {st.anchor['delta']}) than the committed one (r_start {ref['r_start']}, "
                f"Δ {ref['delta']}). {fix}.")
        index = load_index(cfg.rounds_dir)
        journals = {int(m.group(1)) for p in cfg.data_dir.glob("pending-*.json")
                    if (m := _PENDING_RE.fullmatch(p.name))}
        # A logged round newer than the state is legitimate only while its journal exists
        # (the process died between write_log and save_state).
        orphans = sorted(int(i) for i in index if int(i) > st.last_round and int(i) not in journals)
        if orphans:
            what = (f"{cfg.state_path} is missing" if not cfg.state_path.exists() else
                    f"{cfg.state_path} ends at round {st.last_round}")
            raise DataDirMismatch(f"{what} but {cfg.rounds_dir / 'index.json'} lists round(s) "
                                  f"{', '.join(map(str, orphans[:5]))}: those rounds belong to "
                                  f"another anchor or another state. {fix}.")
        if st.anchor is None and st.last_round > 0:
            # A state.json from before the binding: its last round's log records the anchor.
            logged = (read_log(cfg.rounds_dir / log_name(st.last_round)).get("anchor")
                      if str(st.last_round) in index else None)
            if logged != self.anchor.to_dict():
                raise DataDirMismatch(
                    f"{cfg.state_path} (last_round {st.last_round}) was written under another "
                    f"anchor than the committed one: its round log "
                    f"{'is missing' if logged is None else 'names another anchor'}. {fix}.")
        try:
            check_public(cfg.rounds_dir, cfg.public_dir)
        except PublishConflict as e:
            raise DataDirMismatch(f"{e}. Move {cfg.public_dir / 'rounds'} aside and start the "
                                  f"validator again (a re-anchor moves it with the data dir: "
                                  "deploy/README.md section 10).") from None
        if st.anchor is None:
            st.anchor = ref
            if cfg.state_path.exists():  # persist the adoption; nothing else in the file changes
                save_state(cfg.state_path, st)
                log.warning("bound %s (last_round %d) to the committed anchor (r_start %d, Δ %d)",
                            cfg.state_path, st.last_round, ref["r_start"], ref["delta"])

    # -- round ------------------------------------------------------------------------------

    def due(self) -> int:
        i = self.anchor.round_at(self.chain.drand_last_round())
        return i if i > self.state.last_round else 0

    def run_round(self) -> dict[str, Any] | None:
        journal = self._pending()
        if journal is not None:
            log.warning("resuming round %d from its journal", journal["round"])
            return self._finish(journal)
        i = self.due()
        if not i:
            return None
        if i > self.anchor.n:
            raise ChainExhausted(f"round {i} is past the hash chain (n={self.anchor.n})")
        pulse = self.chain.drand_pulse(self.anchor.drand_round(i))
        if pulse is None:  # RPC glitch: the pulse is <= LastStoredRound, retry next poll
            log.warning("drand round %d not readable yet", self.anchor.drand_round(i))
            return None
        randomness = pulse.randomness
        # Every chain read happens before any side effect or state change.
        snap = self.chain.snapshot()
        hyper = self.chain.hyperparameters()
        block = self.chain.block()

        work = copy.deepcopy(self.state)
        missed = list(range(work.last_round + 1, i))
        s_i = chain_value(self._x, i, self.anchor.n)
        seed = derive_seed(s_i, randomness)
        # The round's documents come from the tiers and schemas of the formula it is logged
        # under: after a switch, the new one (recompute plans them from the logged formula the
        # same way).
        formula = self.cfg.formula or work.score.formula
        docs = self.make_docs(seed, tiers_for(formula), families_for(formula))
        judgements, evidence = self._query_and_judge(seed, docs, snap)
        base_runs = [self._baseline(d) for d in docs]
        base = [j for j, _ in base_runs]
        pre_hash = state_hash(work.score)  # before a formula switch: the previous post_state
        formula_change = None
        if self.cfg.formula is not None and self.cfg.formula != work.score.formula:
            formula_change = {"from": work.score.formula, "to": self.cfg.formula}
            log.warning("round %d: formula %s -> %s", i, work.score.formula, self.cfg.formula)
            work.score.formula = self.cfg.formula
            if not mechanism(self.cfg.formula).clusters:
                work.score.incumbent = None

        agg_error = ""
        try:
            update_round(work.score,
                         {hk: {STRATUM: [j.score for j in js]} for hk, js in judgements.items()},
                         {hk: [j.latency_s for j in js] for hk, js in judgements.items()},
                         {STRATUM: [b.score for b in base]})
        except (ValueError, TypeError) as e:
            agg_error = _err(e)
            log.error("aggregate failed: %s", agg_error)
        registered = snap.by_hotkey()
        for hk in list(work.score.miners):
            if hk not in registered:
                forget(work.score, hk)
        try:
            sk = skills(work.score)
        except (ValueError, TypeError) as e:
            sk = {}
            agg_error = agg_error or _err(e)
        miners_rec = [{"uid": registered[hk].uid, "hotkey": hk, "coldkey": registered[hk].coldkey,
                       "axon": registered[hk].axon,
                       "results": [{**j.to_dict(), **e} for j, e in zip(js, evidence[hk])]}
                      for hk, js in judgements.items()]
        docs_rec = [{"doc_id": d.doc_id, "stratum": d.stratum, "schema_id": d.plan.schema_id,
                     "tier": d.plan.tier, "variant": d.plan.variant,
                     "defective": d.plan.defective, "image_sha256": d.image_sha256,
                     "truth_sha256": d.truth_sha256} for d in docs]
        window_rounds, prior = self.history.window(i)
        mech_out, mech_error = None, ""
        if not agg_error:
            try:
                cur = obs_from_record(json.loads(canonical_json(
                    {"round": i, "docs": docs_rec, "miners": miners_rec})))
                mech_out = run_mechanism(
                    work.score.formula, {hk: s for hk, s in sk.items() if hk in judgements},
                    {n["hotkey"]: n["coldkey"] for n in miners_rec}, prior + cur,
                    work.score.incumbent,
                    ips={n["hotkey"]: axon_ip(n["axon"]) for n in miners_rec},
                    coldkey_exempt=self.cfg.coldkey_exempt)
                if mechanism(work.score.formula).clusters:
                    work.score.incumbent = mech_out.incumbent
            except (ValueError, TypeError) as e:
                mech_error = _err(e)
                log.error("weight mechanism failed: %s", mech_error)
        sh = state_hash(work.score)
        plan = self._plan_weights(work, snap, hyper, block, agg_error or mech_error,
                                  None if mech_out is None else mech_out.weights)
        try:
            params = mechanism(work.score.formula).to_dict()
        except ValueError:
            params = None

        me = self.signer.hotkey
        record = {
            "version": LOG_VERSION, "formula": work.score.formula, "round": i,
            "end_block": block, "snapshot_block": snap.block,
            "drand_round": self.anchor.drand_round(i), "drand_randomness": randomness.hex(),
            "drand_signature": pulse.signature.hex() if pulse.signature else None,
            "chain_value": s_i.hex(), "seed": seed.hex(),
            "anchor": self.anchor.to_dict(), "prev_log_hash": work.last_log_hash,
            "missed": missed, "generator": self.doc_meta,
            # Everything weights depend on besides skills: chain_u16 reads max_weights_limit,
            # the skip rule min_allowed_weights, eligibility the validator's own hotkey/uid and
            # exclusions; which axons are refused depends on allow_local.
            "hyper": dataclasses.asdict(hyper),
            "validator": {"hotkey": me,
                          "uid": registered[me].uid if me in registered else None},
            "exclude_hotkeys": sorted(self.cfg.exclude_hotkeys),
            "query": {"timeout_s": self.cfg.timeout_s, "per_miner": self.cfg.per_miner,
                      "allow_local": self.cfg.allow_local},
            # ll-round/3: the metagraph's hotkeys (which state entries are forgotten), the
            # formula switch, the mechanism's constants and inputs, and its outputs.
            "registered": sorted(registered),
            "formula_change": formula_change, "mechanism": params,
            "coldkey_exempt": sorted(self.cfg.coldkey_exempt),
            "window_rounds": [*window_rounds, i],
            "docs": docs_rec,
            # The baseline's raw output per doc, so A_ref is checkable without re-running OCR.
            "baseline": [{**j.to_dict(), "result": r} for j, r in base_runs],
            "miners": miners_rec,
            "aggregate_error": agg_error, "mechanism_error": mech_error, "skills": sk,
            **(mech_out.log_fields() if mech_out is not None
               else {"clusters": None, "payout": None}),
            "pre_state_hash": pre_hash, "post_state": to_dict(work.score), "state_hash": sh,
        }
        journal = {"journal": JOURNAL_VERSION, "round": i, "base_last_round": self.state.last_round,
                   "tempo": hyper.tempo, "weights_version": hyper.weights_version,
                   "record": record, "state": state_to_dict(work), "weights_plan": plan}
        # Round-trip through JSON so a fresh run and a resumed run finish from identical data.
        journal = json.loads(canonical_json(journal))
        self._write_journal(journal)
        return self._finish(journal)

    # -- journal ----------------------------------------------------------------------------

    def _journal_path(self, i: int) -> Path:
        return self.cfg.data_dir / f"pending-{i}.json"

    def _write_journal(self, journal: dict[str, Any]) -> None:
        atomic_write(self._journal_path(journal["round"]), canonical_json(journal), 0o600)

    def _pending(self) -> dict[str, Any] | None:
        """The lowest unfinished round journal, or None. Stale journals are removed."""
        found = sorted((int(m.group(1)), p) for p in self.cfg.data_dir.glob("pending-*.json")
                       if (m := _PENDING_RE.fullmatch(p.name)))
        for j, p in found:
            if j <= self.state.last_round:  # state was saved, only the unlink was lost
                p.unlink(missing_ok=True)
                continue
            try:
                d = json.loads(p.read_bytes())
            except ValueError as e:
                raise JournalError(f"round journal {p} is corrupt: {e}") from e
            if not isinstance(d, dict) or d.get("journal") != JOURNAL_VERSION \
                    or d.get("round") != j or d.get("base_last_round") != self.state.last_round:
                raise JournalError(f"round journal {p} does not continue the saved state "
                                   f"(last_round {self.state.last_round}); inspect it by hand")
            _check_journal(d, p)
            if d["record"].get("anchor") != self.anchor.to_dict():
                raise JournalError(f"round journal {p} was written under another anchor than "
                                   "the committed one; inspect it by hand")
            return d
        return None

    def _finish(self, journal: dict[str, Any]) -> dict[str, Any]:
        """Side effects of a journaled round, then its log and state. Safe to repeat."""
        i = journal["round"]
        record = dict(journal["record"])
        work = state_from_dict(journal["state"])
        work.anchor = self._anchor_ref  # journals from before the binding have none
        if journal.get("commit_result") is None:  # Minor 2: never re-sent once journaled
            journal["commit_result"] = self._commit(i, record["prev_log_hash"],
                                                    record["state_hash"])
            self._write_journal(journal)
        commit = journal["commit_result"]
        weights = self._set_weights(journal, work)
        if "publish_error" not in journal:  # fixed once journaled, so the log never changes
            journal["publish_error"] = self._publish(record["end_block"], journal["tempo"])
            self._write_journal(journal)
        publish_error = journal["publish_error"]
        record.update(commit=commit, weights=weights, publish_error=publish_error)
        h = write_log(self.cfg.rounds_dir, record)
        work.last_log_hash = h
        work.last_round = i
        work.missed.extend(record["missed"])
        save_state(self.cfg.state_path, work)
        self.state = work
        # Before anything else can fail (final review M2): state.json now holds round i, so the
        # next round's window must hold it too, as History.load would after a restart.
        try:
            self.history.add(i, obs_from_record(record))
        except ValueError as e:  # the log is written: later windows just lack this round
            log.error("round %d left out of the cluster window: %s", i, _err(e))
        self._journal_path(i).unlink(missing_ok=True)
        log.info("round %d done: %d miners, commit=%s, weights=%s", i, len(record["miners"]),
                 commit.get("ok"), weights["status"])
        return record

    # -- steps ------------------------------------------------------------------------------

    def _miners(self, snap: Snapshot) -> list[Neuron]:
        return [n for n in snap.neurons
                if is_miner(n.uid, n.hotkey, self.signer.hotkey, self.cfg.exclude_hotkeys)]

    def _query_and_judge(self, seed: bytes, docs: list[RenderedDoc], snap: Snapshot
                         ) -> tuple[dict[str, list[Judgement]], dict[str, list[dict[str, Any]]]]:
        """Judgements per miner, plus the evidence recompute needs: the signed body and sig."""
        miners = self._miners(snap)
        deadline_ms = int(self.cfg.timeout_s * 1000)
        plan: dict[str, tuple[Target, list[tuple[str, bytes]]]] = {}
        unreachable: dict[str, str] = {}
        for n in miners:
            url, why = axon_url(n.axon, self.cfg.allow_local)
            if url is None:
                unreachable[n.hotkey] = why
                continue
            reqs = [(d.doc_id, to_body(build_request(
                d.plan.schema_id, d.image, d.mime,
                derive_request_id(seed, d.doc_id, n.hotkey), deadline_ms))) for d in docs]
            plan[n.hotkey] = (Target(n.uid, n.hotkey, n.coldkey, url), reqs)
        replies = run_queries(plan, self.signer, per_miner=self.cfg.per_miner,
                              timeout=self.cfg.timeout_s, transport=self.transport) if plan else {}
        out: dict[str, list[Judgement]] = {}
        evidence: dict[str, list[dict[str, Any]]] = {}
        for n in miners:
            js, ev = [], []
            for d in docs:
                rid = derive_request_id(seed, d.doc_id, n.hotkey)
                if n.hotkey in unreachable:
                    reply = Reply(None, None, None, self.cfg.timeout_s, unreachable[n.hotkey])
                else:
                    reply = replies[n.hotkey][d.doc_id]
                js.append(judge(d, n.hotkey, rid, reply, verify=self.verify,
                                timeout_s=self.cfg.timeout_s))
                ev.append({"sig": reply.sig, "status": reply.status,
                           "body_b64": base64.b64encode(reply.body).decode()
                           if reply.body is not None else None})
            out[n.hotkey] = js
            evidence[n.hotkey] = ev
        return out, evidence

    def _baseline(self, d: RenderedDoc) -> tuple[Judgement, Any]:
        """The baseline's judgement and its raw result (logged; None on failure)."""
        try:
            result = self.baseline(d.image, d.plan.schema_id)
            canonical_json(result)  # must be loggable, or A_ref could not be recomputed
        except Exception:  # scored 0 as `baseline_error`, distinct from a schema failure
            log.exception("baseline failed on %s", d.doc_id)
            return dataclasses.replace(judge_result(d, "baseline", "", None),
                                       reason="baseline_error"), None
        return judge_result(d, "baseline", "", result), result

    def _commit(self, i: int, prev_log_hash: str, sh: str) -> dict[str, Any]:
        try:
            r = self.chain.commit(commitment_fields(
                self.anchor, i, bytes.fromhex(prev_log_hash), bytes.fromhex(sh)))
        except Exception as e:  # noqa: BLE001 - RPC drop or rejection: the round still completes
            log.error("commit failed: %s", _err(e))
            return {"ok": False, "error": _err(e)}
        return {"ok": True, **r.to_dict()}

    def _publish(self, block: int, tempo: int) -> str:
        """Publish logs that are >= 2 tempos old. A failure is returned, never raised, except
        a published round that is not ours (DataDirMismatch, exit 3: a restart cannot fix it,
        and skipping it would hide our round behind another anchor's).

        Only earlier rounds can be due (this round's end_block is `block` and tempo > 0), so this
        runs before the round's own log is written, which can then record a failure.
        """
        try:
            published = publish_due(self.cfg.rounds_dir, self.cfg.public_dir, block, tempo)
            if published:
                write_leaderboard(self.cfg.public_dir)
                log.info("published rounds %s", published)
        except PublishConflict as e:
            raise DataDirMismatch(f"{e}. Move {self.cfg.public_dir / 'rounds'} aside and start "
                                  "the validator again (deploy/README.md section 10).") from None
        except Exception as e:  # noqa: BLE001 - publishing must not stop scoring or weights
            log.error("publish failed: %s", _err(e))
            return _err(e)
        return ""

    def _plan_weights(self, work: ValidatorState, snap: Snapshot, hyper: Hyper, block: int,
                      error: str, weights: dict[str, float] | None) -> dict[str, Any]:
        """Decide this round's weights without touching the chain (journaled before any call)."""
        if work.last_weights_block >= 0 and block - work.last_weights_block < hyper.tempo:
            plan = {"status": "not_due", "u16": {},
                    "last_set_u16": {str(u): w for u, w in sorted(work.last_weights.items())}}
            if work.last_weights_unconfirmed:  # sent before a restart: outcome unknown (M6)
                plan["last_set_unconfirmed"] = True
            return plan
        by_hk = snap.by_hotkey()
        by_uid = {n.uid: n for n in snap.neurons}
        me = self.signer.hotkey
        self_uid = by_hk[me].uid if me in by_hk else None

        def eligible(hk: str) -> bool:
            return hk in by_hk and is_miner(by_hk[hk].uid, hk, me, self.cfg.exclude_hotkeys)

        try:
            if error or weights is None:
                raise ValueError(error or "no weights computed")
            pairs = sorted((by_hk[hk].uid, w, hk) for hk, w in weights.items()
                           if w > 0 and eligible(hk))
            return self._vector("set", pairs, hyper, self_uid, block)
        except (ValueError, TypeError) as e:
            # Re-submit the previous vector, but only to uids that still belong to the hotkey
            # that earned it and are still eligible: a recycled uid earns nothing (spec §4.2).
            kept = sorted((uid, w / U16_MAX, hk) for uid, w in work.last_weights.items()
                          if (hk := work.last_weights_hotkeys.get(uid)) is not None
                          and uid in by_uid and by_uid[uid].hotkey == hk and eligible(hk))
            if not kept:
                return {"status": "skip:error", "error": _err(e), "u16": {}}
            try:
                return self._vector("fallback", kept, hyper, self_uid, block)
            except (ValueError, TypeError) as e2:
                return {"status": "skip:error", "error": _err(e2), "u16": {}}

    @staticmethod
    def _vector(status: str, pairs: list[tuple[int, float, str]], hyper: Hyper,
                self_uid: int | None, block: int) -> dict[str, Any]:
        uids, ws = [u for u, _, _ in pairs], [w for _, w, _ in pairs]
        q_uids, q_w = chain_u16(uids, ws, hyper.max_weights_limit, self_uid) if pairs else ([], [])
        u16 = {str(u): w for u, w in zip(q_uids, q_w)}
        floats = {str(u): w for u, w in zip(uids, ws)}
        if not q_uids:
            return {"status": "skip:no_positive_skill", "u16": {}}
        if len(q_uids) < hyper.min_allowed_weights:
            return {"status": "skip:below_min_allowed_weights", "u16": u16, "float": floats}
        return {"status": status, "u16": u16, "float": floats, "call": True, "uids": uids,
                "weights": ws, "hotkeys": {str(u): hk for u, _, hk in pairs if str(u) in u16},
                "block": block}

    def _set_weights(self, journal: dict[str, Any], work: ValidatorState) -> dict[str, Any]:
        """Send the planned weights at most once per round, across crashes (via the journal)."""
        plan = journal["weights_plan"]
        if not plan.get("call"):
            return {k: v for k, v in plan.items() if k not in _PLAN_ONLY}
        public = {"status": plan["status"], "u16": plan["u16"], "float": plan["float"]}
        if journal.get("weights_result") is not None:
            out = journal["weights_result"]
        elif journal.get("weights_attempt") is not None:
            # Crashed during or right after the call: the outcome is unknown, so assume it
            # landed rather than risk a second submission.
            log.warning("round %d: set_weights was attempted before a restart; not resending",
                        journal["round"])
            out = {**public, "resumed": True}
        else:
            journal["weights_attempt"] = {"block": plan["block"], "u16": plan["u16"],
                                          "float": plan["float"]}
            self._write_journal(journal)
            try:
                receipt = self.chain.set_weights(plan["uids"], plan["weights"],
                                                 journal["weights_version"])
                out = {**public, "receipt": receipt.to_dict()}
            except Exception as e:  # noqa: BLE001 - retried next round: last_weights_block kept
                log.error("set_weights failed: %s", _err(e))
                out = {**public, "status": "error", "error": _err(e)}
            journal["weights_result"] = out
            self._write_journal(journal)
        if out["status"] != "error":
            work.last_weights_block = plan["block"]
            work.last_weights = {int(u): w for u, w in plan["u16"].items()}
            work.last_weights_hotkeys = {int(u): hk for u, hk in plan["hotkeys"].items()}
            work.last_weights_unconfirmed = bool(out.get("resumed"))
        return out

    # -- loop -------------------------------------------------------------------------------

    def run_forever(self, stop: Callable[[], bool] = lambda: False,
                    sleep: Callable[[float], None] = time.sleep) -> None:
        """Poll every `poll_s`. A transient failure is retried at the next poll, but after
        `max_failures` consecutive failures this raises ValidatorStuck (exit non-zero) so the
        supervisor restarts the process; a permanent data problem (DataError: a corrupt journal,
        a public/rounds conflict) or an exhausted hash chain raises at once. `heartbeat.json` in
        the data dir is rewritten on every poll, so a process that is running but not completing
        rounds is visible from outside."""
        failures, last_error, last_ok = 0, "", None
        self._beat = (failures, last_error, last_ok)
        dog = PollWatchdog(self.cfg.poll_deadline_s, self._poll_overrun)
        try:
            while not stop():
                failures, last_error, last_ok = self._poll(dog, failures, last_error, last_ok)
                self._heartbeat(failures, last_error, last_ok)
                sleep(self.cfg.poll_s)
        finally:
            dog.close()

    def _poll(self, dog: PollWatchdog, failures: int, last_error: str,
              last_ok: int | None) -> tuple[int, str, int | None]:
        """One poll under the watchdog; the new (failures, last_error, last_ok)."""
        dog.begin()
        try:
            self.run_round()
        except (ChainExhausted, DataError) as e:
            self._heartbeat(failures + 1, _err(e), last_ok)
            log.critical("cannot continue: %s", _err(e))
            raise
        except Exception as e:  # one bad round (RPC drop, ...) must not kill the validator
            failures, last_error = failures + 1, _err(e)
            log.exception("round failed (%d/%d consecutive); retrying at the next poll",
                          failures, self.cfg.max_failures)
            if failures >= self.cfg.max_failures:
                self._heartbeat(failures, last_error, last_ok)
                log.critical("%d consecutive failed polls; exiting so the supervisor "
                             "restarts the validator", failures)
                raise ValidatorStuck(f"{failures} consecutive failed polls; last error: "
                                     f"{last_error}") from e
            return failures, last_error, last_ok
        finally:
            dog.end()
        return 0, "", int(time.time())

    def _poll_overrun(self, elapsed: float) -> None:
        """PollWatchdog expiry, on its thread: record why, then exit 1 at once."""
        msg = (f"poll deadline exceeded: one poll ran {elapsed:.0f}s (limit "
               f"{self.cfg.poll_deadline_s:g}s, LEDGERLINE_POLL_DEADLINE_S)")
        try:
            log.critical("%s; exiting 1 so the supervisor restarts the validator (the round "
                         "journal resumes any round in progress)", msg)
            failures, _, last_ok = getattr(self, "_beat", (0, "", None))
            self._heartbeat(failures + 1, msg, last_ok)
        finally:
            self._hard_exit(1)  # never returns in production

    def _heartbeat(self, failures: int, last_error: str, last_ok: int | None) -> None:
        self._beat = (failures, last_error, last_ok)
        beat = {"time": int(time.time()), "pid": os.getpid(), "last_round": self.state.last_round,
                "last_ok_poll": last_ok, "consecutive_failures": failures,
                "last_error": last_error}
        try:
            atomic_write(self.cfg.heartbeat_path, canonical_json(beat))
        except OSError as e:  # never let the heartbeat itself fail a poll
            log.warning("heartbeat not written: %s", _err(e))
