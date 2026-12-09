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
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from ..canon import canonical_json
from ..config import ROUND_DELTA_ENV
from ..gen.round import RenderedDoc
from ..protocol.auth import RequestSigner
from ..protocol.models import build_request, to_body
from ..protocol.signing import verify_response
from ..score.aggregate import forget, skills, state_hash, to_dict, update_round
from ..score.weights import U16_MAX, chain_u16, pool_weights
from .chain import Chain, Hyper, Neuron, Snapshot
from .judge import Judgement, Verify, judge, judge_result
from .logs import LOG_VERSION, publish_due, write_leaderboard, write_log
from .query import Reply, Target, axon_url, run_queries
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


class JournalError(ValueError):
    """A round journal is corrupt or does not continue the saved state. A restart cannot fix
    it, so the run loop exits at once and the operator must inspect the file."""


class ValidatorStuck(RuntimeError):
    """Too many consecutive failed polls: exit so the supervisor restarts the process."""


def _err(e: BaseException) -> str:
    return f"{type(e).__name__}: {str(e)[:200]}"


def _read_commit(path: Path) -> Any:
    try:
        return json.loads(path.read_bytes())
    except ValueError as e:  # JSONDecodeError and UnicodeDecodeError
        raise ValueError(f"{path} is not valid JSON ({type(e).__name__}); "
                         "restore or recreate it") from None


def _warn_existing_delta(anchor_delta: int, delta: int | None) -> None:
    if delta is not None and anchor_delta != delta:
        log.warning("%s=%d ignored: this data dir is already initialised with Δ=%d. Move "
                    "secret.bin, anchor.json and anchor_commit.json aside and run `validator "
                    "init` again to change it", ROUND_DELTA_ENV, delta, anchor_delta)


def init_validator(cfg: ValidatorConfig, chain: Chain,
                   delta: int | None = None) -> dict[str, Any]:
    """Create, save and commit the anchor (idempotent). `delta` (Δ, drand rounds per round;
    None = not configured, so DELTA) applies only to a new anchor. An existing anchor keeps its
    own, with a warning only when a different Δ was explicitly asked for."""
    receipt_path = cfg.data_dir / ANCHOR_COMMIT
    if receipt_path.exists():
        out = _read_commit(receipt_path)
        d = out.get("anchor", {}).get("delta") if isinstance(out, dict) else None
        if isinstance(d, int):
            _warn_existing_delta(d, delta)
        return out
    if cfg.secret_path.exists() != cfg.anchor_path.exists():
        raise ValueError("half-initialised data dir: secret.bin and anchor.json must both exist "
                         "or both be absent")
    if not cfg.secret_path.exists():
        cfg.data_dir.mkdir(parents=True, exist_ok=True)
        x = new_secret()
        save_secret(cfg.secret_path, x)
        save_anchor(cfg.anchor_path, make_anchor(x, r_start=chain.drand_last_round(),
                                                 delta=DELTA if delta is None else delta))
    anchor = load_anchor(cfg.anchor_path)
    _warn_existing_delta(anchor.delta, delta)
    if anchor.round_at(chain.drand_last_round()) > 0:
        raise ValueError("too late: round 1's drand pulse is already public, so this anchor is no "
                         "longer a pre-commitment. Move secret.bin and anchor.json aside, then "
                         "run `ledgerline validator init` again.")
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
              and (not plan.get("call") or all(k in plan for k in _CALL_KEYS)))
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
      the commitment is re-sent byte-identically, and `set_weights` is never sent twice (a
      `weights_attempt` is journaled before the call, its outcome after).
    - A journal is always finished before any newer round starts, lowest index first, even if
      the due index has moved on meanwhile; that call returns the journaled round's record and
      the next call runs the due round (the gap is recorded as missed as usual).
    """

    def __init__(self, cfg: ValidatorConfig, chain: Chain, signer: RequestSigner,
                 make_docs: Callable[[bytes], list[RenderedDoc]],
                 baseline: Callable[[bytes, str], dict[str, Any]], *,
                 verify: Verify = verify_response,
                 transport: httpx.AsyncBaseTransport | None = None,
                 doc_meta: dict[str, Any] | None = None) -> None:
        receipt_path = cfg.data_dir / ANCHOR_COMMIT
        if not receipt_path.exists():
            raise ValueError("no committed anchor: run `ledgerline validator init` first")
        self.cfg, self.chain, self.signer = cfg, chain, signer
        self.make_docs, self.baseline, self.verify = make_docs, baseline, verify
        self.transport = transport
        self.doc_meta = dict(doc_meta or {})
        self.anchor: Anchor = load_anchor(cfg.anchor_path)
        committed = _read_commit(receipt_path)
        if not isinstance(committed, dict) or committed.get("anchor") != self.anchor.to_dict():
            raise ValueError(f"{cfg.anchor_path} does not match the anchor committed in "
                             f"{receipt_path}; refusing to run rounds under an uncommitted anchor")
        self._x = load_secret(cfg.secret_path)
        self.state: ValidatorState = load_state(cfg.state_path)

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
        docs = self.make_docs(seed)
        judgements, evidence = self._query_and_judge(seed, docs, snap)
        base_runs = [self._baseline(d) for d in docs]
        base = [j for j, _ in base_runs]
        pre_hash = state_hash(work.score)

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
        sh = state_hash(work.score)
        try:
            sk = skills(work.score)
        except (ValueError, TypeError) as e:
            sk = {}
            agg_error = agg_error or _err(e)
        plan = self._plan_weights(work, snap, hyper, block, agg_error)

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
            "docs": [{"doc_id": d.doc_id, "stratum": d.stratum, "schema_id": d.plan.schema_id,
                      "tier": d.plan.tier, "variant": d.plan.variant,
                      "defective": d.plan.defective, "image_sha256": d.image_sha256,
                      "truth_sha256": d.truth_sha256} for d in docs],
            # The baseline's raw output per doc, so A_ref is checkable without re-running OCR.
            "baseline": [{**j.to_dict(), "result": r} for j, r in base_runs],
            "miners": [{"uid": registered[hk].uid, "hotkey": hk, "coldkey": registered[hk].coldkey,
                        "results": [{**j.to_dict(), **e} for j, e in zip(js, evidence[hk])]}
                       for hk, js in judgements.items()],
            "aggregate_error": agg_error, "skills": sk, "pre_state_hash": pre_hash,
            "post_state": to_dict(work.score), "state_hash": sh,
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
            return d
        return None

    def _finish(self, journal: dict[str, Any]) -> dict[str, Any]:
        """Side effects of a journaled round, then its log and state. Safe to repeat."""
        i = journal["round"]
        record = dict(journal["record"])
        work = state_from_dict(journal["state"])
        commit = self._commit(i, record["prev_log_hash"], record["state_hash"])
        weights = self._set_weights(journal, work)
        publish_error = self._publish(record["end_block"], journal["tempo"])
        record.update(commit=commit, weights=weights, publish_error=publish_error)
        h = write_log(self.cfg.rounds_dir, record)
        work.last_log_hash = h
        work.last_round = i
        work.missed.extend(record["missed"])
        save_state(self.cfg.state_path, work)
        self.state = work
        self._journal_path(i).unlink(missing_ok=True)
        log.info("round %d done: %d miners, commit=%s, weights=%s", i, len(record["miners"]),
                 commit.get("ok"), weights["status"])
        return record

    # -- steps ------------------------------------------------------------------------------

    def _miners(self, snap: Snapshot) -> list[Neuron]:
        me = self.signer.hotkey
        return [n for n in snap.neurons
                if n.uid != 0 and n.hotkey != me and n.hotkey not in self.cfg.exclude_hotkeys]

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
        """Publish logs that are >= 2 tempos old. A failure is returned, never raised.

        Only earlier rounds can be due (this round's end_block is `block` and tempo > 0), so this
        runs before the round's own log is written, which can then record a failure.
        """
        try:
            published = publish_due(self.cfg.rounds_dir, self.cfg.public_dir, block, tempo)
            if published:
                write_leaderboard(self.cfg.public_dir)
                log.info("published rounds %s", published)
        except Exception as e:  # noqa: BLE001 - publishing must not stop scoring or weights
            log.error("publish failed: %s", _err(e))
            return _err(e)
        return ""

    def _plan_weights(self, work: ValidatorState, snap: Snapshot, hyper: Hyper, block: int,
                      agg_error: str) -> dict[str, Any]:
        """Decide this round's weights without touching the chain (journaled before any call)."""
        if work.last_weights_block >= 0 and block - work.last_weights_block < hyper.tempo:
            return {"status": "not_due", "u16": {},
                    "last_set_u16": {str(u): w for u, w in sorted(work.last_weights.items())}}
        by_hk = snap.by_hotkey()
        by_uid = {n.uid: n for n in snap.neurons}
        me = self.signer.hotkey
        self_uid = by_hk[me].uid if me in by_hk else None

        def eligible(hk: str) -> bool:
            return (hk in by_hk and by_hk[hk].uid != 0 and hk != me
                    and hk not in self.cfg.exclude_hotkeys)

        try:
            if agg_error:
                raise ValueError(agg_error)
            pool = pool_weights({hk: s for hk, s in skills(work.score).items() if eligible(hk)})
            pairs = sorted((by_hk[hk].uid, w, hk) for hk, w in pool.items() if w > 0)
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
        return out

    # -- loop -------------------------------------------------------------------------------

    def run_forever(self, stop: Callable[[], bool] = lambda: False,
                    sleep: Callable[[float], None] = time.sleep) -> None:
        """Poll every `poll_s`. A transient failure is retried at the next poll, but after
        `max_failures` consecutive failures this raises ValidatorStuck (exit non-zero) so the
        supervisor restarts the process; a corrupt journal (JournalError) or an exhausted hash
        chain raises at once. `heartbeat.json` in the data dir is rewritten on every poll, so a
        process that is running but not completing rounds is visible from outside."""
        failures, last_error, last_ok = 0, "", None
        while not stop():
            try:
                self.run_round()
            except (ChainExhausted, JournalError) as e:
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
            else:
                failures, last_error, last_ok = 0, "", int(time.time())
            self._heartbeat(failures, last_error, last_ok)
            sleep(self.cfg.poll_s)

    def _heartbeat(self, failures: int, last_error: str, last_ok: int | None) -> None:
        beat = {"time": int(time.time()), "pid": os.getpid(), "last_round": self.state.last_round,
                "last_ok_poll": last_ok, "consecutive_failures": failures,
                "last_error": last_error}
        try:
            atomic_write(self.cfg.heartbeat_path, canonical_json(beat))
        except OSError as e:  # never let the heartbeat itself fail a poll
            log.warning("heartbeat not written: %s", _err(e))
