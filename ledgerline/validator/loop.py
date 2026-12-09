# ledgerline/validator/loop.py
"""One validator round (spec §4.2) and the run loop. Chain access only via `Chain`.

The secret `x` is never logged. `chain_value` (s_i) is logged on purpose: round logs are public
only 2 tempos later, and s_i reveals only s_j for j < i.
"""

from __future__ import annotations

import base64
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from ..canon import canonical_json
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
)

log = logging.getLogger("ledgerline.validator")
STRATUM = "syn"
ANCHOR_COMMIT = "anchor_commit.json"


@dataclass(frozen=True)
class ValidatorConfig:
    data_dir: Path
    public_dir: Path
    timeout_s: float = 20.0
    per_miner: int = 2
    allow_local: bool = False
    exclude_hotkeys: frozenset[str] = frozenset()
    poll_s: float = 12.0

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


def _err(e: BaseException) -> str:
    return f"{type(e).__name__}: {str(e)[:200]}"


def init_validator(cfg: ValidatorConfig, chain: Chain) -> dict[str, Any]:
    receipt_path = cfg.data_dir / ANCHOR_COMMIT
    if receipt_path.exists():
        return json.loads(receipt_path.read_text())
    if cfg.secret_path.exists() != cfg.anchor_path.exists():
        raise ValueError("half-initialised data dir: secret.bin and anchor.json must both exist "
                         "or both be absent")
    if not cfg.secret_path.exists():
        cfg.data_dir.mkdir(parents=True, exist_ok=True)
        x = new_secret()
        save_secret(cfg.secret_path, x)
        save_anchor(cfg.anchor_path, make_anchor(x, r_start=chain.drand_last_round()))
    anchor = load_anchor(cfg.anchor_path)
    if anchor.round_at(chain.drand_last_round()) > 0:
        raise ValueError("too late: round 1's drand pulse is already public, so this anchor is no "
                         "longer a pre-commitment. Move secret.bin and anchor.json aside, then "
                         "run `ledgerline validator init` again.")
    receipt = chain.commit(commitment_fields(anchor, 0, ZERO32, ZERO32))
    out = {"anchor": anchor.to_dict(), "receipt": receipt.to_dict()}
    atomic_write(receipt_path, canonical_json(out))
    return out


class Validator:
    def __init__(self, cfg: ValidatorConfig, chain: Chain, signer: RequestSigner,
                 make_docs: Callable[[bytes], list[RenderedDoc]],
                 baseline: Callable[[bytes, str], dict[str, Any]], *,
                 verify: Verify = verify_response,
                 transport: httpx.AsyncBaseTransport | None = None,
                 doc_meta: dict[str, Any] | None = None) -> None:
        if not (cfg.data_dir / ANCHOR_COMMIT).exists():
            raise ValueError("no committed anchor: run `ledgerline validator init` first")
        self.cfg, self.chain, self.signer = cfg, chain, signer
        self.make_docs, self.baseline, self.verify = make_docs, baseline, verify
        self.transport = transport
        self.doc_meta = dict(doc_meta or {})
        self.anchor: Anchor = load_anchor(cfg.anchor_path)
        self._x = load_secret(cfg.secret_path)
        self.state: ValidatorState = load_state(cfg.state_path)

    # -- round ------------------------------------------------------------------------------

    def due(self) -> int:
        i = self.anchor.round_at(self.chain.drand_last_round())
        return i if i > self.state.last_round else 0

    def run_round(self) -> dict[str, Any] | None:
        i = self.due()
        if not i:
            return None
        if i > self.anchor.n:
            raise ChainExhausted(f"round {i} is past the hash chain (n={self.anchor.n})")
        randomness = self.chain.drand_randomness(self.anchor.drand_round(i))
        if randomness is None:  # RPC glitch: the pulse is <= LastStoredRound, retry next poll
            log.warning("drand round %d not readable yet", self.anchor.drand_round(i))
            return None
        missed = list(range(self.state.last_round + 1, i))
        s_i = chain_value(self._x, i, self.anchor.n)
        seed = derive_seed(s_i, randomness)
        docs = self.make_docs(seed)
        snap = self.chain.snapshot()
        hyper = self.chain.hyperparameters()

        judgements, evidence = self._query_and_judge(seed, docs, snap)
        base = [self._baseline(d) for d in docs]
        pre_hash = state_hash(self.state.score)

        agg_error = ""
        try:
            update_round(self.state.score,
                         {hk: {STRATUM: [j.score for j in js]} for hk, js in judgements.items()},
                         {hk: [j.latency_s for j in js] for hk, js in judgements.items()},
                         {STRATUM: [b.score for b in base]})
        except (ValueError, TypeError) as e:
            agg_error = _err(e)
            log.error("aggregate failed: %s", agg_error)
        registered = snap.by_hotkey()
        for hk in list(self.state.score.miners):
            if hk not in registered:
                forget(self.state.score, hk)

        sh = state_hash(self.state.score)
        commit = self._commit(i, sh)
        block = self.chain.block()
        weights = self._weights(snap, hyper, block, agg_error)
        try:
            sk = skills(self.state.score)
        except (ValueError, TypeError) as e:
            sk = {}
            agg_error = agg_error or _err(e)
        # Publishes earlier rounds only (this round's end_block is `block`, and tempo > 0), so
        # running it before this round's log is written lets the log record a failure.
        publish_error = self._publish(block, hyper.tempo)

        record = {
            "version": LOG_VERSION, "formula": self.state.score.formula, "round": i,
            "end_block": block, "drand_round": self.anchor.drand_round(i),
            "drand_randomness": randomness.hex(), "chain_value": s_i.hex(), "seed": seed.hex(),
            "anchor": self.anchor.to_dict(), "prev_log_hash": self.state.last_log_hash,
            "missed": missed, "generator": self.doc_meta,
            "docs": [{"doc_id": d.doc_id, "stratum": d.stratum, "schema_id": d.plan.schema_id,
                      "tier": d.plan.tier, "variant": d.plan.variant,
                      "defective": d.plan.defective, "image_sha256": d.image_sha256,
                      "truth_sha256": d.truth_sha256} for d in docs],
            "baseline": [b.to_dict() for b in base],
            "miners": [{"uid": registered[hk].uid, "hotkey": hk, "coldkey": registered[hk].coldkey,
                        "results": [{**j.to_dict(), **e} for j, e in zip(js, evidence[hk])]}
                       for hk, js in judgements.items()],
            "aggregate_error": agg_error, "skills": sk, "pre_state_hash": pre_hash,
            "post_state": to_dict(self.state.score), "state_hash": sh,
            "commit": commit, "weights": weights, "publish_error": publish_error,
        }
        h = write_log(self.cfg.rounds_dir, record)
        self.state.last_log_hash = h
        self.state.last_round = i
        self.state.missed.extend(missed)
        save_state(self.cfg.state_path, self.state)
        log.info("round %d done: %d miners, commit=%s, weights=%s", i, len(judgements),
                 commit.get("ok"), weights["status"])
        return record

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

    def _baseline(self, d: RenderedDoc) -> Judgement:
        try:
            result = self.baseline(d.image, d.plan.schema_id)
        except Exception:  # a baseline crash scores that doc as no_result; the round goes on
            log.exception("baseline failed on %s", d.doc_id)
            result = {}
        return judge_result(d, "baseline", "", result)

    def _commit(self, i: int, sh: str) -> dict[str, Any]:
        try:
            r = self.chain.commit(commitment_fields(
                self.anchor, i, bytes.fromhex(self.state.last_log_hash), bytes.fromhex(sh)))
        except Exception as e:  # noqa: BLE001 - RPC drop or rejection: the round still completes
            log.error("commit failed: %s", _err(e))
            return {"ok": False, "error": _err(e)}
        return {"ok": True, **r.to_dict()}

    def _publish(self, block: int, tempo: int) -> str:
        """Publish logs that are >= 2 tempos old. A failure is returned, never raised."""
        try:
            published = publish_due(self.cfg.rounds_dir, self.cfg.public_dir, block, tempo)
            if published:
                write_leaderboard(self.cfg.public_dir)
                log.info("published rounds %s", published)
        except Exception as e:  # noqa: BLE001 - publishing must not stop scoring or weights
            log.error("publish failed: %s", _err(e))
            return _err(e)
        return ""

    def _weights(self, snap: Snapshot, hyper: Hyper, block: int, agg_error: str) -> dict[str, Any]:
        st = self.state
        if st.last_weights_block >= 0 and block - st.last_weights_block < hyper.tempo:
            return {"status": "not_due", "u16": {}}
        by_hk = snap.by_hotkey()
        me = self.signer.hotkey
        self_uid = by_hk[me].uid if me in by_hk else None
        status = "set"
        try:
            if agg_error:
                raise ValueError(agg_error)
            eligible = {hk: s for hk, s in skills(st.score).items()
                        if hk in by_hk and by_hk[hk].uid != 0 and hk != me
                        and hk not in self.cfg.exclude_hotkeys}
            pairs = sorted((by_hk[hk].uid, w) for hk, w in pool_weights(eligible).items() if w > 0)
        except (ValueError, TypeError) as e:
            if not st.last_weights:
                return {"status": "skip:error", "error": _err(e), "u16": {}}
            pairs = sorted((uid, w / U16_MAX) for uid, w in st.last_weights.items())
            status = "fallback"
        uids, ws = [u for u, _ in pairs], [w for _, w in pairs]
        q_uids, q_w = chain_u16(uids, ws, hyper.max_weights_limit, self_uid) if pairs else ([], [])
        u16 = {str(u): w for u, w in zip(q_uids, q_w)}
        floats = {str(u): w for u, w in zip(uids, ws)}
        if not q_uids:
            return {"status": "skip:no_positive_skill", "u16": {}}
        if len(q_uids) < hyper.min_allowed_weights:
            return {"status": "skip:below_min_allowed_weights", "u16": u16, "float": floats}
        try:
            receipt = self.chain.set_weights(uids, ws, hyper.weights_version)
        except Exception as e:  # noqa: BLE001 - retried next round: last_weights_block not advanced
            log.error("set_weights failed: %s", _err(e))
            return {"status": "error", "error": _err(e), "u16": u16, "float": floats}
        st.last_weights_block = block
        st.last_weights = dict(zip(q_uids, q_w))
        return {"status": status, "u16": u16, "float": floats, "receipt": receipt.to_dict()}

    # -- loop -------------------------------------------------------------------------------

    def run_forever(self, stop: Callable[[], bool] = lambda: False,
                    sleep: Callable[[float], None] = time.sleep) -> None:
        while not stop():
            try:
                self.run_round()
            except ChainExhausted:
                raise
            except Exception:  # one bad round (RPC drop, ...) must not kill the validator
                log.exception("round failed; retrying at the next poll")
            sleep(self.cfg.poll_s)
