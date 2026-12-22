"""`ledgerline recompute`: replay a published round log into the same weights (spec §7).

Inputs are the published logs only (public/rounds/*.json.gz + index.json). For round i:
1. the hash chain (H^i(s_i) = s_0), the drand round, randomness = sha256(signature) (quicknet)
   and the seed; the link to the previous published log (prev_log_hash) and the missed list;
2. the synthetic ground truth, regenerated from the seed (images are not re-rendered: that
   needs the logged Chromium build);
3. every response: request id, signature (unless skipped) and score, re-judged from the logged
   signed body; and that the log holds every response it had to (`completeness`: each miner
   and the baseline cover each document once; on ll-round/3 logs the queried miners are the
   registered hotkeys the validator's own rule, `query.is_miner`, selects);
4. the state transition from the previous log's post_state: the formula switch, the EMAs, the
   forgotten hotkeys, the skills;
5. the weight mechanism over the logged window_rounds (clusters, challenger, payout);
6. the u16 vector the validator submitted, through the SDK quantization mirror.

Each step is a named check; any mismatch exits 1. `--chain` adds what only the chain can say.
Step 1 is checked against the validator's on-chain commitment, not only against the log's own
anchor: a forged directory can be self-consistent, but its chain values cannot hash to the
committed s_0; and the logged drand signature and randomness against the pulse the chain
stores, since sha256(signature) = randomness holds for any signature a validator grinds
(`chain_*` checks; skipped, never passed, without a chain read). Without
`--round`, it also finds the published round whose submitted vector the chain holds now (the
chain keeps only the latest revealed vector, so no match among published rounds is
"inconclusive", exit 3, never a pass).

The validator's logged failures are outcomes like any other (D11): `aggregate_error` and
`mechanism_error` must be reproduced with the same text, so a round whose mechanism failed
recomputes as MATCH only when the recomputed mechanism fails the same way (PF-1).
"""

from __future__ import annotations

import base64
import dataclasses
import hashlib
import json
import math
import zlib
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .gen.round import (
    RenderedDoc,
    build_truth,
    doc_id,
    families_for,
    plan_round,
    tiers_for,
    truth_sha256,
)
from .score.aggregate import (
    ScoreState,
    forget,
    from_dict,
    skills,
    state_hash,
    to_dict,
    update_round,
)
from .score.mechanism import mechanism
from .score.payout import MechResult, run_mechanism
from .score.weights import chain_u16
from .score.window import DocObs, obs_from_record
from .validator.chain import Chain, Commitment, Pulse
from .validator.history import load_round_obs
from .validator.judge import Judgement, Verify, judge, judge_result
from .validator.logs import ON_CHAIN, chain_weights, log_hash, log_name, read_log
from .validator.query import OWNER_UID, Reply, axon_ip, is_miner
from .validator.randomness import (
    CHAIN_N,
    Anchor,
    derive_request_id,
    derive_seed,
    parse_schedule,
    verify_chain_value,
)

EXIT_OK, EXIT_MISMATCH, EXIT_INPUT, EXIT_INCONCLUSIVE = 0, 1, 2, 3
_COMPARED = ("score", "valid", "reason", "field_values", "header", "f1_rows")
# What an ll-round/3 validator (loop.Validator.run_round) writes in every log, besides the
# ll-round/2 fields. Keyed on `version`: in an ll-round/3 log a missing one is an InputError.
PLAN3_KEYS = ("registered", "formula_change", "mechanism", "coldkey_exempt", "window_rounds",
              "mechanism_error", "clusters", "payout")
COMMITMENT_CHECKS = ("chain_validator", "chain_anchor", "chain_round", "chain_link",
                     "chain_log_hash")
# What only the chain can say (`--chain`); without a chain read each is a printed skip.
CHAIN_CHECKS = (*COMMITMENT_CHECKS, "chain_drand")
NEWEST = 12  # published rounds searched for the on-chain weights row


class InputError(ValueError):
    """A published log is missing, unreadable, tampered with, or too old to recompute."""


@dataclass
class Check:
    name: str
    ok: bool | None  # None: skipped (the detail says why)
    detail: str = ""


@dataclass
class Report:
    """The checks of one round. Its verdict is MATCH/MISMATCH, or for `--what-if` WHAT-IF:
    a what-if makes no comparison that depends on the formula (formula, skills, clusters,
    payout, post_state, u16, ...), so every check it prints is a check of the log itself
    (hash chain, drand, seed, completeness, rescore, ...), and a FAIL among them is exit 1 as
    for any recompute (final review M1). The hypothetical's own outcome (its mechanism failing
    under the other formula) is a note, never a FAIL."""

    round: int
    formula: str
    checks: list[Check] = field(default_factory=list)
    result: MechResult | None = None
    u16: dict[str, int] | None = None
    what_if: str | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.ok is not False for c in self.checks)

    def add(self, name: str, ok: bool | None, detail: str = "") -> None:
        self.checks.append(Check(name, ok, detail))

    def lines(self) -> list[str]:
        mark = {True: "ok  ", False: "FAIL", None: "skip"}
        out = [f"round {self.round} formula {self.formula}"]
        out += [f"  {mark[c.ok]} {c.name}{': ' + c.detail if c.detail else ''}"
                for c in self.checks]
        if self.result is not None and self.result.clustering is not None:
            for c in self.result.clustering.clusters:
                pool = "  <- winner pool" if c == self.result.top else ""
                out.append(f"  cluster {list(c)}{pool}")
        if self.u16 is not None:
            out.append(f"  u16 {json.dumps(self.u16, sort_keys=True)}")
        out += [f"  {n}" for n in self.notes]
        if self.what_if is None:
            out.append("MATCH" if self.ok else "MISMATCH")
        elif self.ok:
            out.append(f"WHAT-IF {self.what_if}: computed from the logged inputs, not compared")
        else:
            out.append(f"WHAT-IF {self.what_if}: computed, not compared; a check of the log "
                       "itself FAILs above")
        return out


@dataclass(frozen=True)
class OnChain:
    """What `recompute --chain` read, once: the latest commitment of `hotkey` (None: it has
    none), the hotkey that holds the logged validator uid now (None: nobody) and the drand
    pulses of the rounds it may recompute, by drand round (None: the chain no longer holds
    that pulse)."""

    hotkey: str
    commitment: Commitment | None
    uid_hotkey: str | None
    pulses: Mapping[int, Pulse | None] = field(default_factory=dict)


class PublishedLogs:
    def __init__(self, public_dir: Path) -> None:
        self.rounds_dir = Path(public_dir) / "rounds"
        p = self.rounds_dir / "index.json"
        try:
            index = json.loads(p.read_bytes())
        except (OSError, ValueError) as e:
            raise InputError(f"no readable published index at {p}: {type(e).__name__}") from e
        if not isinstance(index, dict):
            raise InputError(f"{p} is not an object")
        if not all(k.isdecimal() for k in index):
            raise InputError(f"{p} has a key that is not a round index")
        self.index = index
        self._cache: dict[int, dict[str, Any]] = {}

    def rounds(self) -> list[int]:
        return sorted(int(i) for i in self.index)

    def get(self, i: int) -> dict[str, Any]:
        if i not in self._cache:
            meta = self.index.get(str(i))
            if not isinstance(meta, dict):
                raise InputError(f"round {i} is not published")
            try:
                lg = read_log(self.rounds_dir / log_name(i))
            except (OSError, EOFError, ValueError, zlib.error) as e:
                raise InputError(f"round {i}: unreadable log ({type(e).__name__})") from e
            if not isinstance(lg, dict) or log_hash(lg) != meta.get("sha256"):
                raise InputError(f"round {i}: log does not match its published sha256")
            if type(lg.get("round")) is not int or lg["round"] != i:  # review T6 L67
                raise InputError(f"round {i}: the published file holds round {lg.get('round')!r}")
            self._cache[i] = lg
        return self._cache[i]

    def previous(self, i: int, anchor: dict[str, Any]) -> int | None:
        """The last published round before i under the same anchor."""
        for j in reversed([j for j in self.rounds() if j < i]):
            if self.get(j).get("anchor") == anchor:
                return j
        return None


def _logged_error(e: BaseException) -> str:
    """The text the validator logs for a failed step (`loop._err`): recompute reproduces the
    logged `aggregate_error` / `mechanism_error` exactly, so it formats them the same way."""
    return f"{type(e).__name__}: {str(e)[:200]}"


def _same_error(recomputed: str, logged: Any) -> tuple[bool, str]:
    """A logged failure is an outcome: both sides failed with the same text, or neither did."""
    if recomputed == logged:
        return True, recomputed
    return False, f"recomputed {recomputed or 'no error'!r}, logged {logged or 'no error'!r}"


def _str_list(v: Any) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _uint(v: Any, hi: int | None = None) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0 and (hi is None or v <= hi)


def _b64(v: Any) -> bool:
    try:
        base64.b64decode(v, validate=True)
    except (TypeError, ValueError):
        return False
    return True


def _check_inputs(lg: dict[str, Any], i: int) -> None:
    """The logged inputs of the aggregate, the mechanism and the weights mirror must have the
    shapes the record builder (loop.Validator.run_round) writes. Anything else is an InputError
    (exit 2): fed to the mechanism, it would be a TypeError that recompute "reproduces", so a log
    could manufacture a mechanism_error, and with it a fallback (review I-1 (c))."""
    v, hyper = lg.get("validator"), lg.get("hyper")
    miners, docs = lg.get("miners"), lg.get("docs")
    wr = lg.get("window_rounds")
    change = lg.get("formula_change")
    if lg.get("version") == "ll-round/3":  # final review I1: never a check that vanishes
        missing = [k for k in PLAN3_KEYS if k not in lg]
        if isinstance(miners, list) and any(isinstance(m, dict) and "axon" not in m
                                            for m in miners):
            missing.append("miners' axon")
        if missing:
            raise InputError(f"round {i}: an ll-round/3 log without {', '.join(missing)} "
                             "(the validator writes them in every round)")
    bad = [k for k in ("coldkey_exempt", "registered") if k in lg and not _str_list(lg[k])]
    if lg.get("version") == "ll-round/3" and mechanism(lg["formula"]).clusters \
            and not isinstance(lg["mechanism"], dict):
        bad.append("mechanism")
    if not _str_list(lg.get("exclude_hotkeys")):
        bad.append("exclude_hotkeys")
    if wr is not None and not (isinstance(wr, list) and all(_uint(j) for j in wr)):
        bad.append("window_rounds")
    if change is not None and not (isinstance(change, dict) and isinstance(change.get("from"), str)
                                   and isinstance(change.get("to"), str)):
        bad.append("formula_change")
    q = lg.get("query")
    if q is not None and not (isinstance(q, dict) and (
            "timeout_s" not in q or (isinstance(q["timeout_s"], (int, float))
                                     and not isinstance(q["timeout_s"], bool)
                                     and math.isfinite(q["timeout_s"]) and q["timeout_s"] > 0))):
        bad.append("query.timeout_s")
    if not (isinstance(v, dict) and isinstance(v.get("hotkey"), str)
            and (v.get("uid") is None or _uint(v["uid"], 65535))):
        bad.append("validator")
    if not (isinstance(hyper, dict) and _uint(hyper.get("max_weights_limit"), 65535)
            and _uint(hyper.get("min_allowed_weights"), 65535)):
        bad.append("hyper")
    if not (isinstance(docs, list) and all(
            isinstance(d, dict) and isinstance(d.get("doc_id"), str)
            and isinstance(d.get("stratum", "syn"), str) for d in docs)):
        bad.append("docs")
    if not (isinstance(miners, list) and all(
            isinstance(m, dict) and isinstance(m.get("hotkey"), str)
            and isinstance(m.get("coldkey"), str) and _uint(m.get("uid"), 65535)
            and (m.get("axon") is None or isinstance(m["axon"], str))
            and isinstance(m.get("results"), list)
            and all(isinstance(r, dict) and (r.get("body_b64") is None or _b64(r["body_b64"]))
                    for r in m["results"]) for m in miners)
            and len({m["hotkey"] for m in miners}) == len(miners)):
        bad.append("miners")
    if bad:
        raise InputError(f"round {i}: malformed log: {', '.join(bad)} not in the shape the "
                         "validator writes")


def completeness(lg: dict[str, Any]) -> tuple[bool | None, str]:
    """Final review I1: the log holds every response the validator had to record.

    - Every miner's results, and the baseline's, cover exactly the logged documents, once each.
    - ll-round/3: the queried miners are exactly the registered hotkeys that `is_miner` (the
      validator's own rule) selects, given the logged validator hotkey/uid and exclusions.

    Any violation is a FAIL. The queried set cannot always be decided: ll-round/2 logs do not
    list the registered hotkeys, and no log records the uid of a registered hotkey that was not
    queried. `is_miner` depends on that uid only through OWNER_UID, which one hotkey at most
    holds, so one such hotkey is the owner or a dropped miner: a skip naming it, never ok.
    Two or more, or one while the owner uid is known to be someone else's, are a FAIL."""
    docs = [d["doc_id"] for d in lg["docs"]]
    want = set(docs)
    bad: list[str] = []
    who = [(m["hotkey"], m["results"]) for m in lg["miners"]]
    for name, results in [*who, ("the baseline", lg["baseline"])]:
        got = Counter(r["doc_id"] for r in results)
        for what, ids in (("missing", [d for d in docs if not got[d]]),
                          ("twice", sorted(d for d, n in got.items() if n > 1 and d in want)),
                          ("unknown", sorted(map(str, set(got) - want)))):
            if ids:
                bad.append(f"{name}: {what} {[d[:8] for d in ids]}")
    covered = f"{len(who)} miners x {len(docs)} documents"
    undecided = ""
    if lg.get("version") != "ll-round/3":
        undecided = f"{lg.get('version')} logs do not list the registered hotkeys"
    else:
        me, excluded = lg["validator"]["hotkey"], frozenset(lg["exclude_hotkeys"])
        registered = set(lg["registered"])
        queried = {m["hotkey"]: m["uid"] for m in lg["miners"]}
        for what, hks in (("queried but not registered", [h for h in queried
                                                          if h not in registered]),
                          ("queried but never a miner", [h for h, u in queried.items()
                                                         if not is_miner(u, h, me, excluded)])):
            if hks:
                bad.append(f"{what}: {sorted(hks)}")
        # A registered hotkey that was not queried: a miner at every uid but OWNER_UID.
        dropped = sorted(h for h in registered - queried.keys()
                         if is_miner(OWNER_UID + 1, h, me, excluded))
        owner = me if lg["validator"]["uid"] == OWNER_UID else next(
            (h for h, u in queried.items() if u == OWNER_UID), None)
        if dropped and (owner is not None or len(dropped) > 1):
            bad.append(f"registered but not queried: {dropped} (uid {OWNER_UID} is "
                       + (f"{owner}'s)" if owner is not None else "held by one hotkey at most)"))
        elif dropped:
            undecided = (f"{dropped[0]!r} is registered and was not queried: the validator "
                         f"skips uid {OWNER_UID} only, and the log does not record its uid")
    if bad:
        return False, "; ".join(bad)
    if undecided:
        return None, f"{covered}, each once; queried set not checked: {undecided}"
    return True, (f"{covered}, each once; queried = the registered hotkeys but uid {OWNER_UID}, "
                  "the validator and the excluded")


def _trust_logged_signature(reason: str) -> Verify:
    return lambda _hk, _rid, _body, _sig: reason != "bad_signature"


def _docs(lg: dict[str, Any], seed: bytes, rep: Report) -> dict[str, RenderedDoc]:
    docs, bad = {}, []
    # The tiers and schemas of the formula the round is logged under (never a what-if's): the documents
    # the miners were sent.
    plans = plan_round(seed, len(lg["docs"]), tiers_for(lg["formula"]),
                       families_for(lg["formula"]))
    for p, d in zip(plans, lg["docs"], strict=True):
        truth = build_truth(p).truth
        did = doc_id(seed, p.doc_idx)
        if (did, p.schema_id, p.tier, truth_sha256(truth)) != (
                d["doc_id"], d["schema_id"], d["tier"], d["truth_sha256"]):
            bad.append(d["doc_id"])
        docs[d["doc_id"]] = RenderedDoc(d["doc_id"], p, truth, b"", "image/png",
                                        d["image_sha256"], truth_sha256(truth),
                                        d.get("stratum", "syn"))
    rep.add("ground_truth", not bad, f"differs for {bad}" if bad else f"{len(docs)} documents")
    rep.add("images", None, "not re-rendered (needs the logged Chromium build)")
    return docs


def _rejudge(lg: dict[str, Any], seed: bytes, docs: dict[str, RenderedDoc],
             verify: Verify | None, rep: Report) -> dict[str, list[Judgement]]:
    timeout = float((lg.get("query") or {}).get("timeout_s", 20.0))
    out: dict[str, list[Judgement]] = {}
    bad: list[str] = []
    sig_bad: list[str] = []  # the signature outcome differs from the logged one
    for m in lg["miners"]:
        hk, js = m["hotkey"], []
        for r in m["results"]:
            if r["doc_id"] not in docs:  # an unknown document: a `completeness` FAIL
                continue
            d = docs[r["doc_id"]]
            rid = derive_request_id(seed, d.doc_id, hk)
            body = (None if r.get("body_b64") is None
                    else base64.b64decode(r["body_b64"], validate=True))
            reply = Reply(body, r.get("sig"), r.get("status"), float(r["latency_s"]),
                          "" if body is not None else r["reason"])
            j = judge(d, hk, rid, reply, timeout_s=timeout,
                      verify=verify or _trust_logged_signature(r["reason"]))
            if rid != r["request_id"] or any(getattr(j, k) != r[k] for k in _COMPARED):
                bad.append(f"{hk}/{d.doc_id[:8]}")
            if (j.reason == "bad_signature") != (r["reason"] == "bad_signature"):
                sig_bad.append(f"{hk}/{d.doc_id[:8]}")
            js.append(j)
        out[hk] = js
    n = sum(len(v) for v in out.values())
    if verify is None:
        rep.add("signatures", None, "not verified: outcome taken from the log (--skip-signatures)")
    else:
        rep.add("signatures", not sig_bad,
                f"outcome differs for {sig_bad[:5]}" if sig_bad else f"verified, {n} responses")
    rep.add("rescore", not bad, f"differs for {bad[:5]}" if bad else f"{n} responses")
    return out


def _baseline(lg: dict[str, Any], docs: dict[str, RenderedDoc], rep: Report) -> list[Judgement]:
    out, bad = [], []
    for b in lg["baseline"]:
        if b["doc_id"] not in docs:  # an unknown document: a `completeness` FAIL
            continue
        d = docs[b["doc_id"]]
        if b["reason"] == "baseline_error":
            j = dataclasses.replace(judge_result(d, "baseline", "", None), reason="baseline_error")
        else:
            j = judge_result(d, "baseline", "", b["result"])
        if (j.score, j.valid, j.reason) != (b["score"], b["valid"], b["reason"]):
            bad.append(d.doc_id[:8])
        out.append(j)
    rep.add("baseline", not bad, f"differs for {bad}" if bad else "")
    return out


def _window(logs: PublishedLogs, lg: dict[str, Any], i: int, size: int,
            rep: Report) -> list[DocObs]:
    """The observations of the earlier rounds the validator logged as used (`window_rounds`),
    rebuilt from the published logs (D2, D3). This round's own are added by the caller."""
    wr = lg.get("window_rounds")
    published = [j for j in logs.rounds() if i - size < j < i]
    if wr is None:  # ll-round/2 (what-if only): every published round in range
        wr = [*published, i]
    prior = [j for j in wr if j != i]
    ok = (wr == [*prior, i] and prior == sorted(set(prior))
          and all(i - size < j < i for j in prior))
    obs, problems = load_round_obs(logs.rounds_dir, lg["anchor"], prior)
    # Review I-2: the validator may leave out only a log it could not use (D3). A published
    # round of the window that loads cleanly under this anchor and is not in window_rounds was
    # omitted by choice (`window_rounds = [i]` would never link a copy).
    unused = sorted(set(published) - set(prior))
    omitted = sorted(load_round_obs(logs.rounds_dir, lg["anchor"], unused)[0])
    if not ok:
        detail = f"window_rounds {wr} is not a window of round {i} ({size} rounds)"
    elif problems:
        detail = f"unreadable {problems}"
    elif omitted:
        detail = (f"omits published round(s) {omitted} that load cleanly under this anchor "
                  f"(window_rounds {wr})")
    else:
        detail = (f"{len(prior)} earlier round(s)"
                  + (f" {prior[0]}..{prior[-1]}" if prior else "")
                  + (f"; published but not loadable here: {unused}" if unused else ""))
    rep.add("window", ok and not problems and not omitted, detail)
    return [o for j in sorted(obs) for o in obs[j]]


def recompute_round(logs: PublishedLogs, i: int, *, verify: Verify | None = None,
                    what_if: str | None = None, onchain: OnChain | None = None) -> Report:
    lg = logs.get(i)
    if "hyper" not in lg or "validator" not in lg:
        raise InputError(f"round {i}: {lg.get('version')} logs lack the recompute inputs")
    try:
        return _recompute(logs, i, lg, verify, what_if, onchain)
    except InputError:
        raise
    except (KeyError, TypeError, AttributeError, ValueError) as e:
        raise InputError(f"round {i}: malformed log ({type(e).__name__}: {e})") from e


def _recompute(logs: PublishedLogs, i: int, lg: dict[str, Any], verify: Verify | None,
               what_if: str | None, onchain: OnChain | None) -> Report:
    rep = Report(i, what_if or lg["formula"], what_if=what_if)
    _check_inputs(lg, i)
    anchor = Anchor.from_dict(lg["anchor"])
    if anchor.n > CHAIN_N or not 0 < i <= anchor.n:  # review T6 L67: bounded hashing work
        raise InputError(f"round {i} is outside the logged anchor's chain (n = {anchor.n}; "
                         f"ledgerline anchors have at most {CHAIN_N})")
    s_i, rnd = bytes.fromhex(lg["chain_value"]), bytes.fromhex(lg["drand_randomness"])
    rep.add("hash_chain", verify_chain_value(s_i, i, anchor.s0, anchor.n))
    _chain_checks(logs, i, lg, anchor, s_i, onchain, rep)
    rep.add("drand_round", lg["drand_round"] == anchor.drand_round(i))
    sig = lg.get("drand_signature")
    rep.add("drand_randomness", None if sig is None else
            hashlib.sha256(bytes.fromhex(sig)).digest() == rnd,
            "no signature logged" if sig is None else
            "sha256(signature) (self-consistency only; the pulse itself: chain_drand)")
    rep.add("chain_drand", *_chain_drand(lg, onchain))
    seed = derive_seed(s_i, rnd)
    rep.add("seed", seed.hex() == lg["seed"])
    prev = logs.previous(i, lg["anchor"])
    rep.add("prev_log_hash", lg["prev_log_hash"] == ("00" * 32 if prev is None else
                                                     logs.index[str(prev)]["sha256"]))
    rep.add("missed", lg["missed"] == list(range((prev or 0) + 1, i)))

    docs = _docs(lg, seed, rep)
    rep.add("completeness", *completeness(lg))
    judged = _rejudge(lg, seed, docs, verify, rep)
    base = _baseline(lg, docs, rep)

    # Step 4, in the validator's order (loop.Validator.run_round).
    state = ScoreState() if prev is None else from_dict(logs.get(prev)["post_state"])
    rep.add("pre_state_hash", state_hash(state) == lg["pre_state_hash"])
    change = lg.get("formula_change")
    if change:
        rep.add("formula_change", change["from"] == state.formula, f"{change}")
        state.formula = change["to"]
    if what_if:
        state.formula = what_if
    if (change or what_if) and not mechanism(state.formula).clusters:
        state.incumbent = None
    if not what_if:
        rep.add("formula", state.formula == lg["formula"])

    strata = {d: docs[d].stratum for d in docs}
    # Built outside the try: only update_round's own failure is an aggregate_error.
    miner_scores = {hk: _by_stratum(js, strata, lambda j: j.score) for hk, js in judged.items()}
    latencies = {hk: [j.latency_s for j in js] for hk, js in judged.items()}
    base_scores = _by_stratum(base, strata, lambda j: j.score)
    agg_error = ""
    try:
        update_round(state, miner_scores, latencies, base_scores)
    except (ValueError, TypeError) as e:
        agg_error = _logged_error(e)
    if "registered" in lg:
        gone = [hk for hk in state.miners if hk not in set(lg["registered"])]
    else:
        gone = [hk for hk in state.miners if hk not in lg["post_state"]["miners"]]
        rep.add("registered", None, f"{lg.get('version')}: forget set taken from post_state")
    for hk in gone:
        forget(state, hk)
    try:
        sk = skills(state)
    except (ValueError, TypeError) as e:
        sk, agg_error = {}, agg_error or _logged_error(e)
    rep.add("aggregate_error", *_same_error(agg_error, lg["aggregate_error"]))
    if not what_if:
        rep.add("skills", sk == lg["skills"])

    # Step 5: the mechanism, over the same inputs the validator gave it.
    mech = mechanism(state.formula)
    if not what_if and lg.get("mechanism") is not None:
        rep.add("mechanism_params", mech.to_dict() == lg["mechanism"])
    eligible = {m["hotkey"]: m for m in lg["miners"]}
    prior = _window(logs, lg, i, mech.window, rep) if mech.clusters else []
    mech_error = ""
    if not agg_error:
        try:
            # Inside the try, as in the ll-round/3 validator (it parses this round's
            # observations for every formula): a malformed record is a mechanism_error. An
            # ll-round/2 validator never parsed them, so only a clustered what-if needs them.
            cur = obs_from_record(lg) if mech.clusters or "mechanism_error" in lg else []
            window = prior + cur
            rep.result = run_mechanism(
                state.formula, {hk: s for hk, s in sk.items() if hk in eligible},
                {hk: m["coldkey"] for hk, m in eligible.items()}, window, state.incumbent,
                ips={hk: axon_ip(m.get("axon")) for hk, m in eligible.items()},
                coldkey_exempt=frozenset(lg.get("coldkey_exempt") or ()))
            if mech.clusters:
                state.incumbent = rep.result.incumbent
        except (ValueError, TypeError) as e:
            mech_error = _logged_error(e)
    if what_if:
        if mech_error:  # the hypothetical's own outcome: no weights, and no FAIL of the log
            rep.notes.append(f"what-if: the mechanism fails under {what_if}: {mech_error}")
        rep.u16 = _u16(lg, rep.result)
        return rep
    # PF-1: a logged mechanism_error is an outcome, compared like aggregate_error. ll-round/2
    # logs had no mechanism step, so their mechanism must not fail.
    logged_mech = lg.get("mechanism_error", "")
    rep.add("mechanism_error", *_same_error(mech_error, logged_mech))
    # What may force a fallback (loop._plan_weights): an error both sides agree on.
    causes = [f"{name}: {text}" for name, text, logged in (
        ("aggregate_error", agg_error, lg["aggregate_error"]),
        ("mechanism_error", mech_error, logged_mech)) if text and text == logged]
    if "payout" in lg:
        got = rep.result.log_fields() if rep.result is not None else {"clusters": None,
                                                                       "payout": None}
        rep.add("clusters", got["clusters"] == lg["clusters"])
        rep.add("payout", got["payout"] == lg["payout"])
    rep.add("post_state", to_dict(state) == lg["post_state"])
    rep.add("state_hash", state_hash(state) == lg["state_hash"])
    _weights_check(lg, rep, causes)
    return rep


def _chain_checks(logs: PublishedLogs, i: int, lg: dict[str, Any], anchor: Anchor, s_i: bytes,
                  onchain: OnChain | None, rep: Report) -> None:
    """Spec §7 step 1 against the chain (review T20 L152), as named checks:
    - chain_validator: the read was for the log's validator, and its uid holds that hotkey;
    - chain_anchor: the committed s_0 and schedule (r_start, Δ, n) are the log's anchor;
    - chain_round: round i is not after the latest committed round j;
    - chain_link: H^i(s_i) = the committed s_0, which needs the validator's secret to forge;
    - chain_log_hash: commitment field 3, when the latest commitment still speaks about round i.
    Without a chain read every check is skipped, never passed."""
    if onchain is None:
        for name in COMMITMENT_CHECKS:
            rep.add(name, None, "no chain read (ledgerline recompute --chain)")
        return
    me, uid = lg["validator"]["hotkey"], lg["validator"]["uid"]
    rep.add("chain_validator", me == onchain.hotkey == onchain.uid_hotkey,
            f"log: uid {uid} = {me}; chain: uid {uid} = {onchain.uid_hotkey}")
    if me != onchain.hotkey:
        for name in COMMITMENT_CHECKS[1:]:
            rep.add(name, None, f"the commitment read is {onchain.hotkey}'s")
        return
    c = onchain.commitment
    fields = list(c.fields) if c is not None else []
    try:
        if [k for k, _ in fields] != ["Sha256", "Raw", "Sha256"]:
            raise ValueError("not a ledgerline commitment")
        r_start, delta, n, j = parse_schedule(fields[1][1])
    except ValueError as e:
        rep.add("chain_anchor", False, f"{me}: {'no commitment on chain' if c is None else e}")
        for name in COMMITMENT_CHECKS[2:]:
            rep.add(name, None, "nothing committed to compare with")
        return
    s0, field3 = fields[0][1], fields[2][1]
    at = f"latest commitment: round {j}, block {c.block}"
    rep.add("chain_anchor", (s0, r_start, delta, n) == (anchor.s0, anchor.r_start,
                                                        anchor.delta, anchor.n), at)
    rep.add("chain_round", i <= j, at)
    rep.add("chain_link", i <= n and verify_chain_value(s_i, i, s0, n),
            "H^i(s_i) = the committed s_0")
    rep.add("chain_log_hash", *_field3(logs, i, lg, j, field3))


def _chain_drand(lg: dict[str, Any], onchain: OnChain | None) -> tuple[bool | None, str]:
    """Spec §7 step 1, "against the drand pulse" (final review I2): the logged signature and
    randomness are the pulse the chain stores for the logged drand round. sha256(signature) =
    randomness alone holds for any signature a validator grinds; the chain's pulse does not."""
    r = lg["drand_round"]
    if onchain is None:
        return None, "no chain read (ledgerline recompute --chain)"
    if r not in onchain.pulses:
        return None, f"drand round {r}: its pulse was not read"
    p = onchain.pulses[r]
    if p is None:
        return None, f"drand round {r}: the chain holds no pulse (pruned or never stored)"
    same = p.randomness == bytes.fromhex(lg["drand_randomness"])
    sig = lg.get("drand_signature")
    if sig is None or p.signature is None:
        return same, (f"drand round {r}: randomness = the chain's pulse (signature "
                      f"{'not logged' if sig is None else 'not in the chain pulse'})")
    return same and p.signature == bytes.fromhex(sig), (
        f"drand round {r}: signature and randomness = the chain's pulse")


def _candidates(logs: PublishedLogs, row: dict[int, int], newest: int) -> list[int]:
    """Published rounds, newest first, among the newest `newest`, whose submitted vector is
    the chain's row: the rounds `match_chain` may recompute."""
    want = {str(u): w for u, w in sorted(row.items())}
    out = []
    for i in reversed(logs.rounds()[-newest:]):
        vec, status = chain_weights(logs.get(i))
        if status in ON_CHAIN and vec == want:
            out.append(i)
    return out


def read_chain(chain: Chain, logs: PublishedLogs, i: int, *, need_row: bool,
               newest: int = NEWEST) -> tuple[OnChain, dict[int, int] | None]:
    """Everything `recompute --chain` needs, in one read-only pass while the client is open:
    round i's validator commitment, the hotkey holding its uid now, (`need_row`) its weights
    row, and the drand pulse of every round the check may recompute (round i, or every round
    `match_chain` may recompute for that row)."""
    me = logs.get(i)["validator"]
    if not isinstance(me, dict) or not _uint(me.get("uid"), 65535) \
            or not isinstance(me.get("hotkey"), str):
        raise InputError(f"round {i}'s log has no validator uid")
    uid = me["uid"]
    holder = {n.uid: n.hotkey for n in chain.snapshot().neurons}.get(uid)
    commitment = chain.commitment(me["hotkey"])
    row = chain.weights_row(uid) if need_row else None
    pulses: dict[int, Pulse | None] = {}
    for j in [i] if row is None else _candidates(logs, row, newest):
        r = logs.get(j).get("drand_round")
        if _uint(r) and r not in pulses:
            pulses[r] = chain.drand_pulse(r)
    return OnChain(me["hotkey"], commitment, holder, pulses), row


def _field3(logs: PublishedLogs, i: int, lg: dict[str, Any], j: int, field3: bytes
            ) -> tuple[bool | None, str]:
    """Field 3 of round j's commitment is sha256(prev_log_hash_j + state_hash_j), and the
    chain keeps only the latest commitment. So it speaks about round i only when j = i (log i's
    own two hashes) or j = i + 1 with log i+1 published (its prev_log_hash is H(log i), which
    binds every byte of log i)."""
    def h(prev_hex: str, state_hex: str) -> bytes:
        return hashlib.sha256(bytes.fromhex(prev_hex) + bytes.fromhex(state_hex)).digest()

    if j == i:
        return (h(lg["prev_log_hash"], lg["state_hash"]) == field3,
                f"round {i}: sha256(prev_log_hash + state_hash)")
    if j == i + 1 and str(j) in logs.index:
        return (h(logs.index[str(i)]["sha256"], logs.get(j)["state_hash"]) == field3,
                f"round {j}: sha256(H(log {i}) + state_hash of round {j})")
    return None, (f"the latest commitment is round {j}; it speaks about round {i} only while "
                  f"it is round {i}, or round {i + 1} with that round published")


def _by_stratum(js: list[Judgement], strata: dict[str, str], f: Callable[[Judgement], float]
                ) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for j in js:
        out.setdefault(strata[j.doc_id], []).append(f(j))
    return out


def _u16(lg: dict[str, Any], result: MechResult | None) -> dict[str, int] | None:
    if result is None:
        return None
    me, excluded = lg["validator"]["hotkey"], frozenset(lg["exclude_hotkeys"])
    uid = {m["hotkey"]: m["uid"] for m in lg["miners"]
           if is_miner(m["uid"], m["hotkey"], me, excluded)}
    pairs = sorted((uid[hk], w) for hk, w in result.weights.items() if w > 0 and hk in uid)
    if not pairs:
        return {}
    q_uids, q_w = chain_u16([u for u, _ in pairs], [w for _, w in pairs],
                            lg["hyper"]["max_weights_limit"], lg["validator"]["uid"])
    return {str(u): w for u, w in zip(q_uids, q_w)}


def _fallback_cause(lg: dict[str, Any], result: MechResult | None, causes: list[str]
                    ) -> tuple[bool, str]:
    """`loop.Validator._plan_weights` falls back only when the round has an error (aggregate or
    mechanism; then no weights either) or when building this round's `set` vector raised
    ValueError/TypeError. A logged fallback must have one of these causes, reproduced here,
    or the validator chose to re-submit an old vector (review I-1 (b))."""
    if causes:
        return True, "; ".join(causes)
    if result is None:
        return False, "no weights recomputed, and no error both sides agree on"
    try:
        _u16(lg, result)  # the `set` path, as the validator would have built it
    except (ValueError, TypeError) as e:
        return True, f"this round's set vector fails: {_logged_error(e)}"
    return False, "no error, and this round's set vector builds: nothing forced a fallback"


def _vector_status(lg: dict[str, Any], u16: dict[str, int] | None, status: str
                   ) -> tuple[bool, str]:
    """Final review M5: the status `loop.Validator._vector` gives the recomputed vector: no
    uid left after quantization is skip:no_positive_skill, fewer than min_allowed_weights is
    skip:below_min_allowed_weights, anything else is set. No vector at all (an error) is the
    fallback path, never one of these."""
    if u16 is None:
        return False, f"status {status}, but no weights recomputed: the validator falls back"
    n, need = len(u16), lg["hyper"]["min_allowed_weights"]
    want = ("skip:no_positive_skill" if n == 0 else
            "skip:below_min_allowed_weights" if n < need else "set")
    return status == want, (f"recomputed vector: {n} uid(s), min_allowed_weights {need}: "
                            f"{want}; logged {status}")


def _weights_check(lg: dict[str, Any], rep: Report, causes: list[str]) -> None:
    w = lg.get("weights") or {}
    status = str(w.get("status"))
    if status in ("set", "skip:below_min_allowed_weights", "skip:no_positive_skill"):
        rep.u16 = _u16(lg, rep.result)
        rep.add("u16", rep.u16 == (w.get("u16") or {}), f"status {status}")
        rep.add("weights_status", *_vector_status(lg, rep.u16, status))
    elif status == "fallback":
        # The re-submitted vector comes from ValidatorState.last_weights, which is not logged:
        # it is not recomputed (review I-1 (d)), only the reason for re-submitting it.
        rep.add("fallback_cause", *_fallback_cause(lg, rep.result, causes))
        rep.add("u16", None, "fallback re-submits the last set vector: recompute that round")
    elif status == "skip:error":  # the same path as a fallback, with nothing to re-submit
        rep.add("weights_status", *_fallback_cause(lg, rep.result, causes))
        rep.add("u16", None, f"no vector planned this round ({status})")
    else:  # not_due depends on the last call's block, which is state, not logged
        rep.add("u16", None, f"no vector planned this round ({status})")


def match_chain(logs: PublishedLogs, row: dict[int, int], *, verify: Verify | None = None,
                newest: int = NEWEST, onchain: OnChain | None = None
                ) -> tuple[int, list[str]]:
    """Find the published round whose submitted vector the chain now holds, and recompute it.

    Exit 0 only when a round's u16 check ran and passed for that vector; any matching round
    that does not recompute is exit 1. A `fallback` round re-submits a vector from validator
    state that is not logged, so its u16 is not recomputed (review I-1 (a)): the search then
    goes on to older `set` rounds among the newest `newest` with the identical vector (final
    review M4), and without one the chain's row is inconclusive, exit 3."""
    want = {str(u): w for u, w in sorted(row.items())}
    lines: list[str] = []
    fallback: tuple[int, str] | None = None
    for i in _candidates(logs, row, newest):
        status = chain_weights(logs.get(i))[1]
        if fallback is not None and status != "set":
            continue
        rep = recompute_round(logs, i, verify=verify, onchain=onchain)
        out = rep.lines()
        lines.append(f"on-chain row = round {i}'s submitted u16 ({status})")
        if not rep.ok:
            return EXIT_MISMATCH, [*lines, *out]
        if [c.ok for c in rep.checks if c.name == "u16"] == [True]:
            return EXIT_OK, [*lines, *out]
        fallback = fallback or (i, status)
        lines += [*out[:-1], (f"round {i} recomputes; its {status} vector is not recomputed "
                              "(it re-submits an earlier vector from validator state that is "
                              "not logged): looking for an older set round with that vector")]
    if fallback is not None:
        i, status = fallback
        return EXIT_INCONCLUSIVE, [*lines[:-1], (
            f"INCONCLUSIVE: the on-chain row is round {i}'s {status} vector, which recompute "
            "did not verify: a fallback re-submits an earlier vector from validator state that "
            f"is not logged (the round itself recomputes), and no older set round among the "
            f"newest {newest} published submitted the same vector")]
    return EXIT_INCONCLUSIVE, [
        (f"on-chain row {json.dumps(want, sort_keys=True)} is not the submitted vector of any "
         f"of the newest {newest} published rounds; a newer round may not be published yet "
         "(logs are published 2 tempos late). Retry after the next publication.")]
