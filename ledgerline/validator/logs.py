"""Round logs (spec §7): canonical, hashed, gzip(mtime=0); published >= 2 tempos later.

The index.json files assume a single writer: `ledgerline validator init|run` hold an exclusive
lock on the data dir for their lifetime (validator.lock), so a second process exits instead.

Log format `ll-round/3` adds, for clusters and the winner pool (Plan 3):
- registered (sorted metagraph hotkeys at snapshot_block: which state entries were forgotten),
  miners[].axon ("ip:port", the IP evidence), formula_change ({"from", "to"} or null),
  mechanism (the formula's constants, score/mechanism.py), coldkey_exempt, window_rounds (the
  completed rounds whose observations fed the mechanism, this round included),
  mechanism_error, clusters ({"clusters", "links"} or null), payout ({"weights", "top",
  "incumbent", "challenge"} or null).
`ll-round/2` logs remain readable: they feed the window and recompute replays them.

Log format `ll-round/2` (v1 lacked the recompute inputs marked *):
- round, end_block (the chain block read just before the queries; publication counts from
  it), *snapshot_block (the metagraph the round used);
- drand_round, drand_randomness, *drand_signature (quicknet: randomness = sha256(signature),
  so the seed is checkable offline against drand's public key), chain_value s_i, seed, anchor;
- *hyper (subnet hyperparameters used: tempo, max_weights_limit, min_allowed_weights,
  weights_version, commit_reveal_*), *validator {hotkey, uid}, *exclude_hotkeys,
  *query {timeout_s, per_miner, allow_local};
- generator: font_pack, ledgerline version, *code_sha (deployed commit), *chromium, *playwright;
- docs, *baseline[k].result (the baseline's raw output), miners (signed bodies + sigs);
- skills, pre_state_hash, post_state, state_hash, weights, commit.
- commit.block / weights.receipt.block: the inclusion block, parsed from the SDK's
  extrinsic_id "<block>-<idx>". The CRv3 `reveal_round` is not logged: the SDK's
  ExtrinsicResult does not expose the built call's extras (research/SDK_11_3_8_API.md Q7); it
  can be read from the committed extrinsic at that block on an archive node.

Recompute of commitment field 3 for round i, from published logs alone:
`sha256(bytes.fromhex(log_i["prev_log_hash"]) + bytes.fromhex(log_i["state_hash"]))`, where
`prev_log_hash` is the sha256 of the canonical bytes (the gunzipped file) of the last
*completed* round before i, which is not i-1 when rounds were missed (see `missed`), and is
64 zeros for the first round. Secrets are never logged: not `x`, and no s_j for j > i.
"""

from __future__ import annotations

import gzip
import html
import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

from .. import brand
from ..canon import canonical_json, sha256_hex
from .state import atomic_write

LOG_VERSION = "ll-round/3"
PUBLISH_TEMPOS = 2


def log_bytes(log: dict[str, Any]) -> bytes:
    return canonical_json(log)


def log_hash(log: dict[str, Any]) -> str:
    return sha256_hex(log_bytes(log))


def log_name(i: int) -> str:
    return f"round-{int(i):06d}.json.gz"


class PublishConflict(ValueError):
    """`public/rounds` holds a round this data dir's `rounds/` did not write: its index is
    missing from the private index, or present with a different sha256 (another anchor's round
    with the same index, or a tampered copy). Never overwritten and never skipped silently."""


def load_index(d: Path) -> dict[str, dict[str, Any]]:
    p = Path(d) / "index.json"
    return json.loads(p.read_bytes()) if p.exists() else {}


def public_conflicts(index: dict[str, dict[str, Any]],
                     published: dict[str, dict[str, Any]]) -> list[int]:
    """Published round indices that do not match the private index (see PublishConflict)."""
    return sorted(int(i) for i, m in published.items()
                  if i not in index or m.get("sha256") != index[i].get("sha256"))


def check_public(rounds_dir: Path, public_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Raise PublishConflict unless every published round is one of ours, byte for byte.
    Returns (private index, published index)."""
    rounds_dir, out = Path(rounds_dir), Path(public_dir) / "rounds"
    index, published = load_index(rounds_dir), load_index(out)
    bad = public_conflicts(index, published)
    if bad:
        shown = ", ".join(map(str, bad[:5])) + (" ..." if len(bad) > 5 else "")
        raise PublishConflict(f"{out} holds round(s) {shown} that {rounds_dir} did not write "
                              "(another anchor's rounds, or a changed copy)")
    return index, published


def write_log(rounds_dir: Path, log: dict[str, Any]) -> str:
    rounds_dir = Path(rounds_dir)
    i, end_block = int(log["round"]), int(log["end_block"])
    data = log_bytes(log)
    h = sha256_hex(data)
    atomic_write(rounds_dir / log_name(i), gzip.compress(data, compresslevel=9, mtime=0))
    index = load_index(rounds_dir)
    index[str(i)] = {"end_block": end_block, "sha256": h}
    atomic_write(rounds_dir / "index.json", canonical_json(index))
    return h


def read_log(path: Path) -> dict[str, Any]:
    return json.loads(gzip.decompress(Path(path).read_bytes()))


def publish_due(rounds_dir: Path, public_dir: Path, current_block: int, tempo: int) -> list[int]:
    """Copy the private logs that are >= PUBLISH_TEMPOS tempos old to `public/rounds`. A round
    already published with the same sha256 is a no-op; a published round that is not ours
    (PublishConflict) stops publishing instead of being skipped or overwritten (review I-1)."""
    if tempo <= 0:
        raise ValueError(f"tempo must be positive, got {tempo}")
    rounds_dir, out = Path(rounds_dir), Path(public_dir) / "rounds"
    index, published = check_public(rounds_dir, public_dir)
    due = sorted(
        int(i)
        for i, m in index.items()
        if i not in published and m["end_block"] + PUBLISH_TEMPOS * tempo <= current_block
    )
    # Verify every due round before touching the public side.
    payloads: dict[int, bytes] = {}
    for i in due:
        src = rounds_dir / log_name(i)
        try:
            ok = log_hash(read_log(src)) == index[str(i)]["sha256"]
        except (OSError, ValueError, EOFError) as e:
            raise ValueError(f"round {i}: private log unreadable: {e}") from e
        if not ok:
            raise ValueError(f"round {i}: private log does not match its indexed sha256")
        payloads[i] = src.read_bytes()
    for i in due:
        atomic_write(out / log_name(i), payloads[i])
        published[str(i)] = index[str(i)]
    if due:
        atomic_write(out / "index.json", canonical_json(published))
    return due


def latest_published(public_dir: Path) -> dict[str, Any] | None:
    out = Path(public_dir) / "rounds"
    published = load_index(out)
    if not published:
        return None
    return read_log(out / log_name(max(int(i) for i in published)))


ON_CHAIN = frozenset({"set", "fallback"})  # statuses of a set_weights call that was sent


def chain_weights(log: dict[str, Any]) -> tuple[dict[str, int] | None, str]:
    """(u16 vector that reached the chain, weights status) for a round log.

    The vector is returned only when it was actually submitted: a `set`/`fallback` call with a
    receipt, or, in a round where weights were not due, the vector carried from the last set
    (`last_set_u16`). Anything else (an `error`, a `skip:*` plan whose `u16` was never sent, a
    call resumed after a restart whose outcome is unknown, and the not-due rounds that carry
    such a call's vector, `last_set_unconfirmed`) returns None: "not set".
    """
    w = log.get("weights") or {}
    status = str(w.get("status") or "unknown")
    if status in ON_CHAIN:
        if w.get("receipt"):
            return dict(w.get("u16") or {}), status
        if w.get("resumed"):
            return None, f"{status}:unconfirmed"  # sent before a restart; outcome unknown
        return None, f"{status}:no_receipt"
    if status == "not_due" and isinstance(w.get("last_set_u16"), dict):
        if w.get("last_set_unconfirmed"):
            return None, f"{status}:unconfirmed"  # carried from a resumed call (Plan 2 M6)
        return dict(w["last_set_u16"]), status
    return None, status


def weights_round(public_dir: Path, log: dict[str, Any], vector: dict[str, int] | None, *,
                  max_back: int = 64) -> int | None:
    """The newest published round, at or before `log`'s round, whose set_weights call reached
    the chain with a receipt and whose u16 vector equals `vector` (the one the leaderboard
    shows). None when `vector` is None or no such round is within `max_back` published logs.
    Reads published logs only; no round-log field is added."""
    if vector is None:
        return None
    rounds_dir = Path(public_dir) / "rounds"
    index = load_index(rounds_dir)
    upto = int(log["round"])
    candidates = sorted((int(k) for k in index if int(k) <= upto), reverse=True)[:max_back]
    for r in candidates:
        try:
            lg = log if r == upto else read_log(rounds_dir / log_name(r))
        except (OSError, ValueError, EOFError):
            continue  # missing or corrupt older log: skip it, keep scanning
        if not isinstance(lg, dict):
            continue  # valid JSON that is not a round log (an array, a string): skip it too
        w = lg.get("weights") or {}
        if (str(w.get("status")) in ON_CHAIN and w.get("receipt")
                and dict(w.get("u16") or {}) == vector):
            return r
    return None


def cluster_membership(log: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """hotkey -> {"cluster": 1-based index, "cluster_size", "winner_pool"} from an ll-round/3
    log; empty for logs whose formula has no clusters (spec §10 leaderboard column)."""
    clusters = (log.get("clusters") or {}).get("clusters") or []
    top = set((log.get("payout") or {}).get("top") or [])
    return {hk: {"cluster": k, "cluster_size": len(members), "winner_pool": hk in top}
            for k, members in enumerate(clusters, start=1) for hk in members}


def leaderboard_rows(log: dict[str, Any]) -> list[dict[str, Any]]:
    state = log.get("post_state", {}).get("miners", {})
    u16, _ = chain_weights(log)
    member = cluster_membership(log)
    rows = []
    for m in log.get("miners", []):
        hk = m["hotkey"]
        track = state.get(hk, {})
        lats = [x for rnd in track.get("latencies", []) for x in rnd]
        results = m.get("results", [])
        rows.append(
            {
                "uid": m["uid"],
                "hotkey": hk,
                "coldkey": m.get("coldkey", ""),
                "skill": float(log.get("skills", {}).get(hk, 0.0)),
                "ema_syn": float(track.get("ema", {}).get("syn", 0.0)),
                "rounds": int(track.get("n", {}).get("syn", 0)),
                "median_latency_s": statistics.median(lats) if lats else None,
                # None: no vector reached the chain this round (see chain_weights)
                "weight_u16": None if u16 is None else int(u16.get(str(m["uid"]), 0)),
                "docs": len(results),
                "valid_docs": sum(1 for r in results if not r.get("reason")),
                "reasons": dict(
                    Counter(r["reason"].split(":")[0] for r in results if r.get("reason"))
                ),
                # None: this round's formula has no clusters (Plan 2 logs, v1-syn)
                "cluster": member.get(hk, {}).get("cluster"),
                "cluster_size": member.get(hk, {}).get("cluster_size"),
                "winner_pool": member.get(hk, {}).get("winner_pool", False),
            }
        )
    rows.sort(key=lambda r: (-r["skill"], r["uid"]))
    return rows


_LB_NAV = (("rounds/index.html", "Rounds and self-check"),)


def write_leaderboard(public_dir: Path) -> None:
    public_dir = Path(public_dir)
    log = latest_published(public_dir)
    e = html.escape
    if log is None:
        page = brand.page("Ledgerline leaderboard", (
            "<h1>Leaderboard</h1><p>No published rounds yet. Logs are published "
            f"{PUBLISH_TEMPOS} tempos after each round.</p>"), _LB_NAV)
        atomic_write(public_dir / "index.html", page.encode())
        return
    rows = leaderboard_rows(log)
    vector, weights_status = chain_weights(log)
    wr = weights_round(public_dir, log, vector)
    if weights_status in ON_CHAIN:
        meaning = "submitted on chain"
    elif vector is not None:
        meaning = "not due; the column shows the vector last set"
    elif weights_status.endswith(":unconfirmed"):
        meaning = "the last vector was sent just before a restart and its outcome is unknown"
    else:
        meaning = "not set: no weight vector reached the chain in this round"
    atomic_write(
        public_dir / "leaderboard.json",
        canonical_json({"round": log["round"], "weights_status": weights_status,
                        "weights_round": wr, "rows": rows}),
    )

    def cluster_cell(r: dict[str, Any]) -> str:
        if r["cluster"] is None:
            return "&mdash;"
        size = r["cluster_size"]
        return (f"#{r['cluster']} ({size} member{'s' if size != 1 else ''}"
                f"{', winner pool' if r['winner_pool'] else ''})")

    trs = "".join(
        f'<tr><td class="n">{e(str(r["uid"]))}</td><td><code>{e(r["hotkey"])}</code></td>'
        f"<td>{cluster_cell(r)}</td>"
        f'<td class="n">{r["skill"]:.4f}</td><td class="n">{r["ema_syn"]:.4f}</td>'
        f'<td class="n">{r["rounds"]}</td>'
        '<td class="n">'
        f"{'' if r['median_latency_s'] is None else format(r['median_latency_s'], '.1f')}</td>"
        f'<td class="n">{"not set" if r["weight_u16"] is None else r["weight_u16"]}</td>'
        f'<td class="n">{r["valid_docs"]}/{r["docs"]}</td>'
        f"<td>{e(', '.join(f'{k}×{v}' for k, v in sorted(r['reasons'].items())))}</td></tr>"
        for r in rows
    )
    published = sorted(int(i) for i in load_index(public_dir / "rounds"))
    links = " ".join(f'<a href="rounds/{log_name(i)}">{i}</a>' for i in published[-50:])
    page = brand.page("Ledgerline leaderboard", (
        f"<h1>Leaderboard</h1><p>As of published round {int(log['round'])} "
        f"(published {PUBLISH_TEMPOS} tempos after it ran, so scores cannot undo "
        "commit-reveal). Skill is relative to the validator's OCR baseline.</p>"
        f"<p>Weights in this round: <b>{e(weights_status)}</b> ({meaning})."
        f"{f' Weights set at round {wr}.' if wr is not None and wr != int(log['round']) else ''}"
        "</p>"
        f"<p>Formula <b>{e(str(log.get('formula', '?')))}</b>. A cluster is a set of hotkeys "
        "linked by a shared coldkey or by their answers; it is paid as one miner and its "
        "members split that weight equally.</p>"
        '<div class="scroll"><table><tr><th class="n">UID</th><th>Hotkey</th><th>Cluster</th>'
        '<th class="n">Skill</th><th class="n">EMA syn</th><th class="n">Rounds</th>'
        '<th class="n">Median latency (s)</th>'
        '<th class="n">Submitted weight (u16; revealed after commit-reveal)</th>'
        '<th class="n">Valid docs</th><th>Reasons</th>'
        f"</tr>{trs}</table></div><h2>Round logs</h2><p>{links}</p>"), _LB_NAV)
    atomic_write(public_dir / "index.html", page.encode())
