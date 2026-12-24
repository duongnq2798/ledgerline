"""Generate the site's specimen, share-story and roles content from published round logs.

usage: uv run --offline python scripts/site_specimen.py --round 135 --before 132 --after 135

Downloads the logs (sha256-checked), regenerates the round's documents from its logged seed,
and writes site/content/{specimen,share-story,roles}.json plus the specimen image. Nothing is
re-scored: the check marks and scores are the ones in the published log.
"""

from __future__ import annotations

import argparse
import base64
import datetime
import io
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image

from ledgerline.gen.render import Renderer
from ledgerline.gen.round import families_for, render_round, tiers_for
from ledgerline.validator.logs import log_name, read_log
from ledgerline.verify import DEFAULT_PUBLIC_URL, FetchError, fetch_window

# Port -> role, from the program table in deploy/supervisord.conf.template.
PORT_ROLES: dict[int, str] = {
    8091: "honest VLM",
    8092: "honest VLM-b",
    8093: "floor: baseline",
    8094: "floor: random",
    8095: "floor: prior",
    8096: "floor: oversize",
    8097: "exact copy",
    8098: "exact copy",
    8099: "perturbed copy",
    8102: "noisy copy",
}
FLEET_HOST = "77.216.230.5"  # an outside miner may use a fleet port on its own host
OPERATOR_ROLES = ("honest VLM", "exact copy", "perturbed copy", "noisy copy")
MAX_WIDTH = 1200
MAX_BYTES = 180 * 1024


def roles_from_log(log: dict, port_roles: dict[int, str], host: str = FLEET_HOST
                   ) -> dict[str, str]:
    out = {}
    for m in log["miners"]:
        ip, _, port = m["axon"].rpartition(":")
        role = port_roles.get(int(port)) if ip == host else None
        if role is not None:
            out[m["hotkey"]] = role
    return out


def choose_doc(results: list[dict]) -> int:
    for i, r in enumerate(results):
        vals = list(r["field_values"].values())
        if any(v < 1.0 for v in vals) and sum(1 for v in vals if v == 1.0) >= 5:
            return i
    return max(range(len(results)), key=lambda i: len(results[i]["field_values"]))


def _dig(d: Any, dotted: str) -> Any:
    for part in dotted.split("."):
        if not isinstance(d, dict) or part not in d:
            return None
        d = d[part]
    return d


def _display(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, (bool, list, dict)):  # JSON style: true/false, not Python's True/False
        return json.dumps(v, ensure_ascii=False)
    return str(v)


class TruthMismatch(Exception):
    """The regenerated documents' truth differs from the log: the generator no longer reproduces
    the round, so the specimen would pair a log's answers with a different truth."""


def render_logged(log: dict, renderer: Any) -> list[Any]:
    """The round's documents again, drawn with the tiers and schemas of its own formula."""
    return render_round(bytes.fromhex(log["seed"]), renderer, len(log["docs"]),
                        tiers_for(log["formula"]), families_for(log["formula"]))


def check_truth(rendered: list[Any], log_docs: list[dict]) -> None:
    """Raise TruthMismatch unless every regenerated document's truth_sha256 equals the logged one."""
    if len(rendered) != len(log_docs):
        raise TruthMismatch(f"regenerated {len(rendered)} documents, the log has "
                            f"{len(log_docs)} documents")
    for i, (rd, doc) in enumerate(zip(rendered, log_docs, strict=True)):
        if rd.truth_sha256 != doc["truth_sha256"]:
            raise TruthMismatch(f"truth_sha256 of document {i} differs from the log: "
                                "the generator no longer reproduces this round")


def field_rows(result: dict, truth: dict, answer: dict) -> list[dict]:
    return [{"name": name, "miner": _display(_dig(answer, name)),
             "truth": _display(_dig(truth, name)), "score": score}
            for name, score in result["field_values"].items()]


def _shares(log: dict) -> dict[str, float]:
    w = log["payout"]["weights"]
    total = sum(w.values())
    return {h: v / total for h, v in w.items()} if total else {}


def _side(log: dict, roles: dict[str, str]) -> dict:
    shares = _shares(log)
    clusters = log["clusters"]["clusters"]
    cluster_of = {h: i for i, c in enumerate(clusters) for h in c}
    by_role = {r: [h for h in roles if roles[h] == r] for r in set(roles.values())}
    operator = sum(shares.get(h, 0.0) for r in OPERATOR_ROLES for h in by_role.get(r, []))
    vlm_b = sum(shares.get(h, 0.0) for h in by_role.get("honest VLM-b", []))
    vlm = {cluster_of[h] for h in by_role.get("honest VLM", []) if h in cluster_of}
    noisy = {cluster_of[h] for h in by_role.get("noisy copy", []) if h in cluster_of}
    rows = [{"hotkey": h, "role": roles.get(h, "unlabelled"), "share": s,
             "cluster": cluster_of.get(h)}
            for h, s in sorted(shares.items(), key=lambda kv: -kv[1])]
    return {"round": log["round"], "operator_share": round(operator, 3),
            "vlm_b_share": round(vlm_b, 3), "noisy_linked": bool(vlm & noisy), "rows": rows}


def share_story(before: dict, after: dict, roles: dict[str, str]) -> dict:
    return {"before": _side(before, roles), "after": _side(after, roles)}


def to_webp(png: bytes) -> bytes:
    im = Image.open(io.BytesIO(png)).convert("RGB")
    if im.width > MAX_WIDTH:
        im = im.resize((MAX_WIDTH, round(im.height * MAX_WIDTH / im.width)), Image.LANCZOS)
    for q in range(80, 45, -5):
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=q, method=6)
        if buf.tell() <= MAX_BYTES:
            return buf.getvalue()
    raise SystemExit(f"image still {buf.tell()} bytes at quality 50")


def _dump(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, default=135)
    ap.add_argument("--before", type=int, default=132)
    ap.add_argument("--after", type=int, default=135)
    ap.add_argument("--public-url", default=DEFAULT_PUBLIC_URL)
    ap.add_argument("--doc", type=int, default=None, help="override the chosen document index")
    ap.add_argument("--out-site", default="site")
    a = ap.parse_args()
    site = Path(a.out_site)

    with tempfile.TemporaryDirectory() as tmp:
        try:
            for r in dict.fromkeys((a.round, a.before, a.after)):
                fetch_window(a.public_url, Path(tmp), r)
        except FetchError as e:
            print(f"download failed: {e}", file=sys.stderr)
            return 2
        rounds_dir = Path(tmp) / "rounds"
        index = json.loads((rounds_dir / "index.json").read_text(encoding="utf-8"))
        logs = {r: read_log(rounds_dir / log_name(r))
                for r in dict.fromkeys((a.round, a.before, a.after))}
    log, before, after = logs[a.round], logs[a.before], logs[a.after]
    for r, lg in ((a.before, before), (a.after, after)):
        lg.setdefault("round", r)

    roles = roles_from_log(log, PORT_ROLES)
    vlm = next((m for m in log["miners"] if roles.get(m["hotkey"]) == "honest VLM"), None)
    if vlm is None:
        print("no honest VLM miner in the round's log", file=sys.stderr)
        return 1
    ri = a.doc if a.doc is not None else choose_doc(vlm["results"])
    result = vlm["results"][ri]
    docs = log["docs"]
    k = next(i for i, d in enumerate(docs) if d["doc_id"] == result["doc_id"])

    with Renderer() as renderer:
        rendered = render_logged(log, renderer)
    try:
        check_truth(rendered, docs)
    except TruthMismatch as e:
        print(e, file=sys.stderr)
        return 1
    rd = rendered[k]
    answer = json.loads(base64.b64decode(result["body_b64"]))["result"]

    webp = to_webp(rd.image)
    img_dir = site / "public" / "specimen"
    img_dir.mkdir(parents=True, exist_ok=True)
    for old in img_dir.glob("round-*-doc-*.webp"):
        old.unlink()
    name = f"round-{a.round:06d}-doc-{k}.webp"
    (img_dir / name).write_bytes(webp)
    w, h = Image.open(io.BytesIO(webp)).size

    content = site / "content"
    content.mkdir(parents=True, exist_ok=True)
    _dump(content / "specimen.json", {
        "round": a.round, "doc_index": k, "doc_count": len(docs), "doc_id": rd.doc_id,
        "schema_id": docs[k]["schema_id"], "truth_sha256": rd.truth_sha256,
        "image": f"/specimen/{name}", "image_width": w, "image_height": h,
        "image_matches_log": rd.image_sha256 == docs[k]["image_sha256"],
        "miner": {"uid": vlm["uid"], "hotkey": vlm["hotkey"], "role": "honest VLM"},
        "doc_score": round(result["score"], 4),
        "fields": field_rows(result, rd.truth, answer),
        "flow": {"seed_prefix": log["seed"][:8], "drand_round": log["drand_round"],
                 "miners": len(log["miners"]),
                 "log_sha256_prefix": index[str(a.round)]["sha256"][:8]},
        "generated_at": datetime.datetime.now(datetime.UTC)
        .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "command": "uv run --offline python scripts/site_specimen.py "
                   + " ".join(sys.argv[1:]),
    })
    story = share_story(before, after, roles_from_log(after, PORT_ROLES))
    story["command"] = "uv run --offline python scripts/site_specimen.py " + " ".join(sys.argv[1:])
    _dump(content / "share-story.json", story)
    _dump(content / "roles.json", roles)
    print(f"specimen round {a.round} doc {k} ({len(webp) // 1024} KB), "
          f"image_matches_log={rd.image_sha256 == docs[k]['image_sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
