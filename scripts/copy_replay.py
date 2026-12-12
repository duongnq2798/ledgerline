"""Replay a synthetic copier against published Ledgerline round logs.

Anyone can check what the mechanism-integrity layer (spec §6.5) would do with a copier that is
not on the subnet: this script reads the published round logs, adds one synthetic hotkey that
copies a chosen source miner on every document the source answered, and runs the production
clustering (`ledgerline.score.clusters.find_clusters`, unchanged) over the newest round's
window, built from the logs with `ledgerline.score.window.obs_from_record` exactly as the
validator and `ledgerline recompute` build it.

Strategies (what the synthetic copier sends, given the source's logged result):
- exact: the source's result unchanged;
- noisy: the live `noisy` demo miner's rule (`noisy_result`, about 20% of documents get one
  present header field blanked), keyed on a synthetic request id derived from --seed and the
  document id (the copier's own request ids are not in the logs);
- typo: one character changed in every non-empty text field (header and line items).

The logs carry no ground truth, so the synthetic copier's per-field correctness is derived
from the source's: a field the strategy leaves alone keeps the source's logged value, and a
field it changes is marked "not fully correct" (field value and f1_rows capped at 0.0). The
window uses only "fully correct or not" (`window._doc_obs`), and a blanked field is an
abstention, which the statistical link never treats as a wrong value. So a blank of a field
whose truth is null keeps the source's -1 here (live it would score 1.0); that is negligible,
because the statistical link never counts an abstention and the identity link compares
fingerprints, not field values. Document scores are copied from the source; clustering does
not read them.

Examples (from the repository root):
    uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy noisy
    uv run --offline python scripts/copy_replay.py --source-uid 11 --strategy typo \\
        --dir public/rounds
"""

from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import json
import sys
import tempfile
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ledgerline.canon import canonical_json
from ledgerline.miner.backends.adversarial import NOISY_RATE, noisy_result
from ledgerline.schemas import get_path, get_schema
from ledgerline.score.clusters import (
    Clustering,
    coldkey_links,
    components,
    find_clusters,
    identity_links,
)
from ledgerline.score.fingerprint import LINE_FIELD, field_digests, field_names
from ledgerline.score.llr import PairEvidence, is_linked, llr_evidence
from ledgerline.score.mechanism import Mechanism, mechanism
from ledgerline.score.window import DocObs, obs_from_record
from ledgerline.validator.logs import load_index, log_hash, log_name, read_log
from ledgerline.validator.query import axon_ip

DEFAULT_BASE_URL = "https://ledgerline-subnet.vercel.app/data"
STRATEGIES = ("exact", "noisy", "typo")
SYNTHETIC = "SYNTHETIC-COPY"
SYNTHETIC_COLDKEY = "synthetic-copy-coldkey"  # its own coldkey: no ownership link


# ---------------------------------------------------------------- strategies (pure)

def typo_text(s: str) -> str:
    """`s` with one character changed: the last letter or digit (else the last non-space
    character) becomes "x", or "q" where it already is an x. The change survives the scorer's
    and the fingerprint's text normalization (whitespace, case, Unicode form)."""
    t = unicodedata.normalize("NFC", s)
    idx = [i for i, c in enumerate(t) if c.isalnum()] or [i for i, c in enumerate(t)
                                                          if not c.isspace()]
    if not idx:
        return s
    i = idx[-1]
    return t[:i] + ("q" if t[i].casefold() == "x" else "x") + t[i + 1:]


def _non_empty_text(v: Any) -> bool:
    return isinstance(v, str) and bool(v.strip())


def typo_result(schema_id: str, result: Any) -> Any:
    """One character changed in every non-empty text field: header and line items."""
    if not isinstance(result, dict):
        return result
    spec = get_schema(schema_id)
    out = copy.deepcopy(result)
    for f in spec.header:
        if f.type == "text" and _non_empty_text(v := get_path(out, f.path)):
            *parents, leaf = f.path.split(".")
            node = out
            for p in parents:
                node = node[p]
            node[leaf] = typo_text(v)
    rows = out.get(LINE_FIELD)
    if isinstance(rows, list):
        text = [f.path for f in spec.line if f.type == "text"]
        for row in rows:
            if isinstance(row, dict):
                for k in text:
                    if _non_empty_text(row.get(k)):
                        row[k] = typo_text(row[k])
    return out


def synthetic_request_id(seed: int, doc_id: str) -> str:
    return hashlib.sha256(f"copy-replay/{seed}/{doc_id}".encode()).hexdigest()[:32]


def strategy_result(strategy: str, schema_id: str, doc_id: str, result: Any, *, seed: int = 0,
                    rate: float = NOISY_RATE) -> Any:
    if strategy == "exact":
        return copy.deepcopy(result)
    if strategy == "noisy":
        return noisy_result(schema_id, synthetic_request_id(seed, doc_id), result, rate)
    if strategy == "typo":
        return typo_result(schema_id, result)
    raise ValueError(f"unknown strategy {strategy!r}; choose from {', '.join(STRATEGIES)}")


def copy_results(source_results: Sequence[dict[str, Any]], schema_of: dict[str, str],
                 strategy: str, *, seed: int = 0, rate: float = NOISY_RATE
                 ) -> list[dict[str, Any]]:
    """The synthetic copier's logged results, derived from the source's (see module doc)."""
    out = []
    for r in source_results:
        r = copy.deepcopy(r)
        r["hotkey"] = SYNTHETIC
        out.append(r)
        if r.get("valid") is not True or not r.get("body_b64"):
            continue  # the source failed this document: so does its copy
        sid = schema_of[r["doc_id"]]
        body = json.loads(base64.b64decode(r["body_b64"], validate=True))
        before = body["result"]
        if not isinstance(before, dict):
            continue  # obs_from_record rejects this record anyway
        after = strategy_result(strategy, sid, r["doc_id"], before, seed=seed, rate=rate)
        body["result"] = after
        r["body_b64"] = base64.b64encode(canonical_json(body)).decode()
        fv = dict(r.get("field_values") or {})
        names = field_names(sid)
        changed = {n for n, x, y in zip(names, field_digests(sid, before),
                                        field_digests(sid, after), strict=True) if x != y}
        for p in names[:-1]:
            if p in changed:
                fv[p] = min(float(fv.get(p, 0.0)), 0.0)
        r["field_values"] = fv
        if LINE_FIELD in changed:
            r["f1_rows"] = min(float(r.get("f1_rows", 0.0)), 0.0)
    return out


def inject(record: dict[str, Any], source: str, strategy: str, *, seed: int = 0,
           rate: float = NOISY_RATE) -> dict[str, Any]:
    """A copy of one round record with the synthetic copier added where `source` was judged."""
    rec = copy.deepcopy(record)
    src = next((m for m in rec["miners"] if m["hotkey"] == source), None)
    if src is None:
        return rec
    schema_of = {d["doc_id"]: d["schema_id"] for d in rec["docs"]}
    rec["miners"].append({"uid": -1, "hotkey": SYNTHETIC, "coldkey": SYNTHETIC_COLDKEY,
                          "axon": None,
                          "results": copy_results(src["results"], schema_of, strategy,
                                                  seed=seed, rate=rate)})
    return rec


# ---------------------------------------------------------------- the window and clustering

@dataclass(frozen=True)
class Replay:
    rounds: list[int]  # the window's rounds, newest last
    missing: list[int]  # window rounds the newest log names that were not loaded
    docs: int
    mech: Mechanism
    source: str
    hotkeys: list[str]  # the eligible hotkeys, synthetic included
    labels: dict[str, str]
    shared: int  # documents where source and synthetic both passed the gate
    same: int  # ...with canonically identical answers
    evidence: PairEvidence | None  # None: same hard-link group (no statistical test)
    clustering: Clustering
    logged_reproduced: bool | None  # the replay without the synthetic matches the log


def window_records(records: Sequence[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[int]]:
    """The records of the newest round's window (its `window_rounds`, as the validator logged
    them), restricted to the ones loaded and to the newest round's anchor."""
    newest = max(records, key=lambda r: r["round"])
    wr = newest.get("window_rounds")
    by_round = {r["round"]: r for r in records if r.get("anchor") == newest.get("anchor")}
    if wr is None:  # an ll-round/2 log: every loaded round of the window
        size = mechanism(newest["formula"]).window
        wr = [j for j in sorted(by_round) if newest["round"] - size < j <= newest["round"]]
    return [by_round[j] for j in wr if j in by_round], [j for j in wr if j not in by_round]


def eligible(newest: dict[str, Any]) -> list[str]:
    """The hotkeys the validator clustered: logged skills of this round's judged miners."""
    judged = {m["hotkey"] for m in newest["miners"]}
    return sorted(hk for hk in newest.get("skills") or {} if hk in judged)


def _cluster(window: list[DocObs], hks: list[str], newest: dict[str, Any],
             coldkeys: dict[str, str], ips: dict[str, str | None], mech: Mechanism
             ) -> Clustering:
    return find_clusters(window, hks, coldkeys, mech, ips=ips,
                         coldkey_exempt=frozenset(newest.get("coldkey_exempt") or ()))


def replay(records: Sequence[dict[str, Any]], source: str, strategy: str, *, seed: int = 0,
           rate: float = NOISY_RATE) -> Replay:
    recs, missing = window_records(records)
    if not recs:
        raise ValueError("no round of the newest round's window was loaded")
    newest = recs[-1]
    mech = mechanism(newest["formula"])
    if not mech.clusters:
        raise ValueError(f"formula {newest['formula']} has no clusters")
    miners = {m["hotkey"]: m for m in newest["miners"]}
    if source not in miners:
        raise ValueError(f"source {source} was not judged in round {newest['round']}")
    coldkeys = {hk: m["coldkey"] for hk, m in miners.items()}
    ips = {hk: axon_ip(m.get("axon")) for hk, m in miners.items()}
    hks = eligible(newest)

    plain = [o for r in recs for o in obs_from_record(r)]
    logged = newest.get("clusters")
    reproduced = None if logged is None else (
        _cluster(plain, hks, newest, coldkeys, ips, mech).to_dict() == logged)

    window = [o for r in recs for o in obs_from_record(inject(r, source, strategy, seed=seed,
                                                              rate=rate))]
    hks_s = sorted({*hks, source, SYNTHETIC})
    coldkeys_s = {**coldkeys, SYNTHETIC: SYNTHETIC_COLDKEY}
    ips_s = {**ips, SYNTHETIC: None}
    clustering = _cluster(window, hks_s, newest, coldkeys_s, ips_s, mech)

    shared = sum(1 for o in window if source in o.fps and SYNTHETIC in o.fps)
    same = sum(1 for o in window
               if source in o.fps and SYNTHETIC in o.fps and o.fps[source] == o.fps[SYNTHETIC])
    exempt = frozenset(newest.get("coldkey_exempt") or ())
    hard = coldkey_links({h: coldkeys_s.get(h, "") for h in hks_s}, exempt)
    hard += identity_links(window, hks_s, mech.identity_min_docs, mech.identity_share)
    groups = components(hks_s, hard)  # what find_clusters passes to llr_evidence
    ev = llr_evidence(window, [source, SYNTHETIC], mech, ips_s, groups)
    evidence = next(iter(ev.values()), None)

    labels = {hk: f"uid {m['uid']}" for hk, m in miners.items()}
    labels[SYNTHETIC] = "synthetic"
    return Replay([r["round"] for r in recs], missing, len(window), mech, source, hks_s,
                  labels, shared, same, evidence, clustering, reproduced)


def _label_order(s: str) -> tuple[int, int, str]:
    """uids in numeric order, then unknown hotkeys, the synthetic copier last."""
    if s == "synthetic":
        return (2, 0, s)
    num = s.removeprefix("uid ")
    return (0, int(num), s) if num.lstrip("-").isdecimal() else (1, 0, s)


def report(rp: Replay, strategy: str, seed: int, rate: float) -> str:
    m = rp.mech
    lab = rp.labels
    pair = {rp.source, SYNTHETIC}
    out = [(f"window: rounds {rp.rounds[0]}..{rp.rounds[-1]} ({len(rp.rounds)} rounds, "
            f"{rp.docs} documents), formula {m.formula}")]
    if rp.missing:
        out.append(f"  window rounds named by round {rp.rounds[-1]} but not loaded: {rp.missing}")
    out.append("logged clusters reproduced without the synthetic copier: "
               + {True: "yes", False: "NO", None: "not logged"}[rp.logged_reproduced])
    detail = f", rate {rate}, seed {seed}" if strategy == "noisy" else ""
    out.append(f"synthetic copier of {lab[rp.source]} ({rp.source[:8]}…): strategy {strategy}"
               f"{detail}")
    frac = rp.same / rp.shared if rp.shared else 0.0
    ident = any(lk.kind == "identity" and {lk.a, lk.b} == pair for lk in rp.clustering.links)
    out.append(f"  identity: {rp.same}/{rp.shared} shared documents canonically identical "
               f"({frac:.3f}; links at >= {m.identity_share} over >= {m.identity_min_docs}) "
               f"-> {'linked' if ident else 'not linked'}")
    ev = rp.evidence
    if m.llr_tau is None:
        out.append(f"  llr: formula {m.formula} has no statistical link")
    elif ev is None:
        out.append("  llr: not tested (source and copier are already in one hard-link group)")
    else:
        out.append(f"  llr: {ev.llr:.2f} (tau {m.llr_tau:.3f}), informative {ev.informative} "
                   f"(min {m.llr_min_informative}) over {ev.docs} documents -> "
                   f"{'linked' if is_linked(ev, m) else 'not linked'}")
    mine = [lk for lk in rp.clustering.links if SYNTHETIC in (lk.a, lk.b)]
    out.append(f"links of the synthetic copier: {len(mine)}")
    for lk in mine:
        other = lk.b if lk.a == SYNTHETIC else lk.a
        extra = (f" {lk.same}/{lk.docs}" if lk.kind == "identity" else
                 f" llr {lk.llr:.2f}, informative {lk.informative}" if lk.kind == "llr" else "")
        out.append(f"  {lk.kind} with {lab.get(other, other[:8])}{extra}")
    out.append("clusters:")
    for c in rp.clustering.clusters:
        names = sorted((lab.get(h, h[:8]) for h in c), key=_label_order)
        out.append("  [" + ", ".join(names) + "]")
    return "\n".join(out)


# ---------------------------------------------------------------- loading published logs

def resolve_rounds_dir(d: Path) -> Path:
    """Accept the `rounds/` directory itself or the public directory that holds it."""
    return d / "rounds" if (d / "rounds" / "index.json").exists() else d


def newest_rounds(index: dict[str, Any], n: int) -> list[int]:
    return sorted(int(k) for k in index if k.isdecimal())[-n:]


def load_records(rounds_dir: Path, n: int) -> list[dict[str, Any]]:
    """The newest n published logs, each checked against index.json's sha256."""
    index = load_index(rounds_dir)
    if not index:
        raise SystemExit(f"no index.json in {rounds_dir}")
    out = []
    for i in newest_rounds(index, n):
        p = rounds_dir / log_name(i)
        try:
            rec = read_log(p)
        except (OSError, EOFError, ValueError) as e:
            print(f"skipping round {i}: {type(e).__name__}", file=sys.stderr)
            continue
        if log_hash(rec) != index[str(i)].get("sha256") or rec.get("round") != i:
            print(f"skipping round {i}: does not match index.json", file=sys.stderr)
            continue
        out.append(rec)
    return out


def download(base_url: str, dest: Path, n: int) -> None:
    """index.json and the newest n round logs from `base_url` (the published `data/` root)
    into `dest`; a file already there with the published sha256 is kept."""
    import httpx

    dest.mkdir(parents=True, exist_ok=True)
    base = base_url.rstrip("/") + "/rounds"
    with httpx.Client(timeout=120.0, follow_redirects=True) as c:
        r = c.get(f"{base}/index.json")
        r.raise_for_status()
        index = r.json()
        if not isinstance(index, dict):
            raise SystemExit("published index.json is not an object")
        (dest / "index.json").write_bytes(r.content)
        for i in newest_rounds(index, n):
            p = dest / log_name(i)
            if p.exists():
                try:
                    if log_hash(read_log(p)) == index[str(i)].get("sha256"):
                        continue
                except (OSError, EOFError, ValueError):
                    pass
            r = c.get(f"{base}/{log_name(i)}")
            r.raise_for_status()
            p.write_bytes(r.content)


def resolve_source(records: Sequence[dict[str, Any]], uid: int | None, hotkey: str | None
                   ) -> str:
    newest = max(records, key=lambda r: r["round"])
    if hotkey is not None:
        return hotkey
    for m in newest["miners"]:
        if m["uid"] == uid:
            return m["hotkey"]
    raise SystemExit(f"uid {uid} was not judged in round {newest['round']}")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--source-uid", type=int, help="uid of the miner to copy")
    src.add_argument("--source-hotkey", help="hotkey of the miner to copy")
    ap.add_argument("--strategy", choices=STRATEGIES, required=True)
    ap.add_argument("--rounds", type=int, default=50, help="newest N published rounds to load")
    loc = ap.add_mutually_exclusive_group()
    loc.add_argument("--dir", type=Path, help="local rounds/ directory (or its public dir)")
    loc.add_argument("--base-url", default=DEFAULT_BASE_URL,
                     help=f"published data root to download from (default {DEFAULT_BASE_URL})")
    ap.add_argument("--save", type=Path, help="keep downloaded logs here (default: a temp dir)")
    ap.add_argument("--seed", type=int, default=0, help="noisy: synthetic request id seed")
    ap.add_argument("--rate", type=float, default=NOISY_RATE, help="noisy: blank rate")
    a = ap.parse_args(argv)
    if a.rounds < 1:
        ap.error("--rounds must be >= 1")

    def run(rounds_dir: Path) -> int:
        records = load_records(rounds_dir, a.rounds)
        if not records:
            raise SystemExit(f"no usable round logs in {rounds_dir}")
        source = resolve_source(records, a.source_uid, a.source_hotkey)
        try:
            rp = replay(records, source, a.strategy, seed=a.seed, rate=a.rate)
        except ValueError as e:
            raise SystemExit(f"copy_replay: {e}") from e
        print(report(rp, a.strategy, a.seed, a.rate))
        return 0

    if a.dir is not None:
        return run(resolve_rounds_dir(a.dir))
    if a.save is not None:
        download(a.base_url, a.save, a.rounds)
        return run(a.save)
    with tempfile.TemporaryDirectory() as tmp:
        download(a.base_url, Path(tmp), a.rounds)
        return run(Path(tmp))


if __name__ == "__main__":
    raise SystemExit(main())
