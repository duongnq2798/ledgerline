"""Write the home page's exhibit: one page of one published round, followed from seed to pay.

usage: uv run python scripts/site_exhibit.py --round 1043 --doc 3 --pay 1041,1044,1047

The log is downloaded (sha256-checked) and the page is drawn again from its seed; its
truth_sha256 must be the logged one. Every answer, score, time and share is the log's own, and
every misread value is found by comparing the signed answer with the truth. Nothing is typed in
by hand except where a field stands on the page (BOXES), which only places a pencil mark. The pay
is the weight vector three rounds really set on chain (weights.u16), not the payout a round
computed and did not send.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from ledgerline.gen.render import Renderer
from ledgerline.validator.logs import log_name, read_log
from ledgerline.verify import DEFAULT_PUBLIC_URL, FetchError, fetch_window
from scripts.site_specimen import PORT_ROLES, check_truth, render_logged, roles_from_log

# Where each marked value stands on round 1043's page 3, turned upright: left, top, width and
# height in the picture's own pixels (788 x 1380). Measured on the picture.
BOXES: dict[tuple[int, int], dict[str, tuple[int, int, int, int]]] = {
    (1043, 3): {
        "invoice_number": (186, 92, 70, 18),
        "seller.tax_id": (139, 65, 84, 18),
        "issue_date": (492, 89, 94, 18),
        "buyer.tax_id": (86, 211, 68, 18),
        "line_items.21.quantity": (565, 927, 46, 18),
        "line_items.21.amount": (685, 924, 52, 18),
    },
}


CHECKS = "http://77.216.230.5:8100/rounds"  # check files are only on the validator
QUALITY = 62  # the picture is the page's first large paint; text on it stays sharp at 62


def values(obj: Any, path: str = "") -> Iterator[tuple[str, Any]]:
    """Every single value with its dotted path; rows count from 1, as on the page."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from values(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj, 1):
            yield from values(v, f"{path}.{i}")
    else:
        yield path, obj


def printed(truth: dict) -> dict[str, Any]:
    """The truth's values that are printed on the page: arithmetic_consistent is a verdict on
    the page, not a value on it, and a null is a field the page does not have."""
    return {k: v for k, v in values(truth) if k != "arithmetic_consistent" and v is not None}


def misread(answer: dict, truth: dict) -> list[str]:
    """Paths of printed values the answer does not give exactly."""
    got = dict(values(answer))
    return [k for k, v in printed(truth).items() if got.get(k) != v]


def readers(log: dict, k: int, truth: dict, roles: dict[str, str]) -> list[dict]:
    """Every miner's reading of page k, best score first, with what it got wrong."""
    total = sum(log["payout"]["weights"].values())
    clusters = {h: i for i, c in enumerate(log["clusters"]["clusters"]) for h in c}
    out = []
    for m in log["miners"]:
        r = m["results"][k]
        answer = None
        if r["valid"] and r.get("body_b64"):
            answer = json.loads(base64.b64decode(r["body_b64"])).get("result")
        out.append({
            "uid": m["uid"], "role": roles.get(m["hotkey"]), "cluster": clusters[m["hotkey"]],
            "score": r["score"], "valid": r["valid"], "latency_s": round(r["latency_s"] or 0, 1),
            "mean": round(sum(x["score"] for x in m["results"]) / len(m["results"]), 4),
            "share": log["payout"]["weights"].get(m["hotkey"], 0) / total,
            "wrong": None if answer is None else misread(answer, truth),
            "read": None if answer is None else dict(values(answer)),
            "fields": r["field_values"],
        })
    return sorted(out, key=lambda x: (-x["score"], -x["share"], x["uid"]))


def why_linked(log: dict, uids: list[int]) -> dict:
    """What ties the copies together: identical answers, and the same rare mistakes."""
    uid = {m["hotkey"]: m["uid"] for m in log["miners"]}
    links = [x for x in log["clusters"]["links"] if {uid[x["a"]], uid[x["b"]]} <= set(uids)]
    same = [x for x in links if x["kind"] == "identity"]
    llr = [x for x in links if x["kind"] == "llr"]
    return {"identity": {"uids": sorted({uid[x[k]] for x in same for k in "ab"}),
                         "docs": min(x["docs"] for x in same), "same": min(x["same"] for x in same)},
            "llr": {"uids": sorted({uid[x["a"]] for x in llr}),
                    "llr": min(x["llr"] for x in llr),
                    "mistakes": min(x["informative"] for x in llr)}}


def paid(log: dict, uids: dict[str, list[int]]) -> dict:
    """What the weights this round set on chain give each group of uids, as shares of all."""
    w = log["weights"]
    if w["status"] != "set":
        raise SystemExit(f"round {log['round']} set no weights on chain ({w['status']})")
    total = sum(w["u16"].values())
    return {"round": log["round"],
            **{name: sum(w["u16"].get(str(u), 0) for u in us) / total for name, us in uids.items()}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, default=1043)
    ap.add_argument("--doc", type=int, default=3)
    ap.add_argument("--pay", default="1041,1044,1047", help="rounds that set weights on chain")
    ap.add_argument("--public-url", default=DEFAULT_PUBLIC_URL)
    ap.add_argument("--out-site", default="site")
    a = ap.parse_args()
    site, boxes = Path(a.out_site), BOXES[(a.round, a.doc)]

    with tempfile.TemporaryDirectory() as tmp:
        try:
            pay_rounds = [int(r) for r in a.pay.split(",")]
            for r in (a.round, *pay_rounds):
                fetch_window(a.public_url, Path(tmp), r)
        except FetchError as e:
            print(f"download failed: {e}", file=sys.stderr)
            return 2
        folder = Path(tmp) / "rounds"
        index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
        log = read_log(folder / log_name(a.round))
        gz = hashlib.sha256((folder / log_name(a.round)).read_bytes()).hexdigest()
        pay_logs = [read_log(folder / log_name(r)) for r in pay_rounds]
    check = httpx.get(f"{CHECKS}/round-{a.round:06d}.check.json", timeout=20).raise_for_status()
    check = check.json()
    if check["verdict"] != "MATCH" or check["log_sha256"] != gz:
        print("the round's published check is not a MATCH for these log bytes", file=sys.stderr)
        return 1
    with Renderer() as renderer:
        rendered = render_logged(log, renderer)
    check_truth(rendered, log["docs"])
    revealed = bytes.fromhex(log["chain_value"])
    for _ in range(a.round):  # the page says this, so it is checked here too
        revealed = hashlib.sha256(revealed).digest()
    if revealed.hex() != log["anchor"]["s0"]:
        print("the chain value does not hash to the committed anchor", file=sys.stderr)
        return 1
    page, doc = rendered[a.doc], log["docs"][a.doc]

    picture = Image.open(io.BytesIO(page.image)).convert("RGB")
    upright = picture.rotate(90, expand=True) if picture.width > picture.height else picture
    name = f"round-{a.round:06d}-doc-{a.doc}-upright.webp"
    out = site / "public" / "specimen" / name
    out.parent.mkdir(parents=True, exist_ok=True)
    upright.save(out, "WEBP", quality=QUALITY, method=6)

    truth = printed(page.truth)
    everyone = readers(log, a.doc, page.truth, roles_from_log(log, PORT_ROLES))
    best = everyone[0]
    alike = [r["uid"] for r in everyone
             if r["cluster"] == next(x["cluster"] for x in everyone if x["role"] == "honest VLM")]
    groups = {"best": [best["uid"]], "copies": sorted(alike),
              "vlm_b": [r["uid"] for r in everyone if r["role"] == "honest VLM-b"]}
    for r in everyone:  # the page needs the marked values only, not 190 of them per miner
        read = r.pop("read")
        r["read"] = None if read is None else {f: read.get(f) for f in boxes}
        # A blank scores 0, a wrong name or address up to -1, a wrong number that matters -3.
        r["fields"] = {f: r["fields"][f] for f in boxes if f in r["fields"]}
    (site / "content" / "exhibit.json").write_text(json.dumps({
        "round": a.round, "doc_index": a.doc, "doc_count": len(log["docs"]),
        "schema_id": doc["schema_id"], "tier": doc["tier"], "formula": log["formula"],
        "sideways": upright is not picture,
        "image": f"/specimen/{name}", "image_width": upright.width, "image_height": upright.height,
        "image_matches_log": page.image_sha256 == doc["image_sha256"],
        "truth_sha256": doc["truth_sha256"], "values": len(truth),
        "rows": len(page.truth["line_items"]),
        "chain_anchor": log["anchor"]["s0"], "chain_value": log["chain_value"], "drand_round": log["drand_round"],
        "drand_randomness": log["drand_randomness"], "seed": log["seed"],
        "log_sha256": index[str(a.round)]["sha256"],
        "check": {"verdict": check["verdict"], **check["counts"]},
        "marks": [{"field": f, "truth": truth[f], "box": list(b)} for f, b in boxes.items()],
        "timeout_s": log["query"]["timeout_s"], "readers": everyone,
        "links": why_linked(log, groups["copies"]),
        "groups": groups, "pay": [paid(x, groups) for x in pay_logs],
        "command": "uv run python scripts/site_exhibit.py " + " ".join(sys.argv[1:]),
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"round {a.round} page {a.doc}: {len(truth)} values, best uid {best['uid']} "
          f"{best['score']:.3f}, {out.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
