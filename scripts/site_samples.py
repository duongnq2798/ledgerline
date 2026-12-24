"""Write the /try page's samples: one document per family from a published round, with the
answer a miner really gave for it.

usage: uv run python scripts/site_samples.py --round 691 --uid 12 --docs 3,1,4

The log is downloaded (sha256-checked), the documents are drawn again from its seed and must have
the logged truth_sha256, and the answer, its score and its time are the log's own. Nothing is
sent to a miner. The checks are the gateway's (ledgerline/gateway/checks.py).
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image

from ledgerline.gateway.checks import check_result
from ledgerline.gen.render import Renderer
from ledgerline.validator.logs import log_name, read_log
from ledgerline.verify import DEFAULT_PUBLIC_URL, fetch_window
from scripts.site_specimen import check_truth, render_logged, to_webp


def misread(answer: dict, truth: dict, wrong: list[str]) -> list[dict]:
    """Every value that differs from the truth: scored header fields, then rows in order (only
    when no row is missing or extra, so that row i is row i)."""
    def dig(d: dict | None, path: str) -> object:
        for part in path.split("."):
            d = (d or {}).get(part)
        return d

    out = [{"row": None, "field": f, "read": dig(answer, f), "truth": dig(truth, f)}
           for f in wrong]
    rows, true_rows = answer.get("line_items") or [], truth.get("line_items") or []
    if len(rows) != len(true_rows):
        raise SystemExit(f"{len(rows)} rows read, {len(true_rows)} on the document")
    for i, (got, want) in enumerate(zip(rows, true_rows, strict=True), 1):
        out += [{"row": i, "field": f, "read": got.get(f), "truth": want[f]}
                for f in want if got.get(f) != want[f]]
    return out


def sample(log: dict, rendered: list, uid: int, k: int, number: int) -> tuple[dict, bytes]:
    doc, drawn = log["docs"][k], rendered[k]
    miner = next(m for m in log["miners"] if m["uid"] == uid)
    result = next(r for r in miner["results"] if r["doc_id"] == doc["doc_id"])
    if not result.get("body_b64"):
        raise SystemExit(f"uid {uid} has no answer for document {k}")
    answer = json.loads(base64.b64decode(result["body_b64"]))["result"]
    webp = to_webp(drawn.image)
    width, height = Image.open(io.BytesIO(webp)).size
    wrong = sorted(name for name, score in result["field_values"].items() if score < 1)
    return {
        "round": number, "doc_index": k, "schema_id": doc["schema_id"], "tier": doc["tier"],
        "image": f"/samples/round-{number:06d}-doc-{k}.webp",
        "image_width": width, "image_height": height,
        "uid": uid, "latency_s": result["latency_s"], "doc_score": round(result["score"], 4),
        "misread": misread(answer, drawn.truth, wrong), "defective": doc["defective"], "result": answer, "checks": check_result(answer),
    }, webp


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--uid", type=int, required=True)
    ap.add_argument("--docs", required=True, help="document indexes, in page order: 2,0,1")
    ap.add_argument("--public-url", default=DEFAULT_PUBLIC_URL)
    a = ap.parse_args()
    site = Path(__file__).resolve().parents[1] / "site"
    with tempfile.TemporaryDirectory() as tmp:
        fetch_window(a.public_url, Path(tmp), a.round)
        log = read_log(Path(tmp) / "rounds" / log_name(a.round))
    with Renderer() as renderer:
        rendered = render_logged(log, renderer)
    check_truth(rendered, log["docs"])
    images = site / "public" / "samples"
    images.mkdir(parents=True, exist_ok=True)
    for old in images.glob("round-*-doc-*.webp"):
        old.unlink()
    out = []
    for k in map(int, a.docs.split(",")):
        entry, webp = sample(log, rendered, a.uid, k, a.round)
        (site / "public" / entry["image"].lstrip("/")).write_bytes(webp)
        out.append(entry)
        print(k, entry["schema_id"], entry["tier"], entry["doc_score"], len(entry["misread"]), "misread",
              [c["status"] for c in entry["checks"]], len(webp) // 1024, "KB")
    path = site / "content" / "try-samples.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
                    newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
