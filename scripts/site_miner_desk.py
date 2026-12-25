"""Write the /be-the-miner page's data and the cases that pin its scoring to the validator's.

usage: uv run python scripts/site_miner_desk.py --docs 730:2:12,721:7:12
       uv run python scripts/site_miner_desk.py --cases-only

--docs takes round:document:uid. Each log is downloaded (sha256-checked), its documents are drawn
again from its seed and must have the logged truth_sha256; the answers and scores are the log's
own, and scoring them again here must give the logged score. Only published rounds can be used:
the truth of an open round is not in any public file. Nothing is sent to a miner.

--cases-only rewrites site/test/fixtures/score-cases.json alone (no network, no browser). The site
scores a visitor's answer with site/lib/score.ts; site/test/score.test.ts and
tests/test_site_score.py read the same cases, so neither side can move without the other.
"""

from __future__ import annotations

import argparse
import base64
import copy
import io
import json
import random
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from PIL import Image

from ledgerline.gen.augment import augment
from ledgerline.gen.prng import Stream
from ledgerline.gen.render import Renderer, page_width, render_html
from ledgerline.gen.round import (
    FAMILIES_V2,
    build_truth,
    families_for,
    plan_round,
    tiers_for,
    truth_sha256,
)
from ledgerline.schemas import get_path, get_schema, validate
from ledgerline.schemas.registry import SCHEMA_IDS, FieldSpec
from ledgerline.score.document import W_HEADER, W_ROWS, score_document
from ledgerline.score.lineitems import MIN_SIM
from ledgerline.score.normalize import canon_id, canon_text

SITE = Path(__file__).resolve().parents[1] / "site"
CONTENT = SITE / "content" / "miner-desk.json"
CASES = SITE / "test" / "fixtures" / "score-cases.json"
IMAGES = SITE / "public" / "miner-desk"
CASES_PER_DOC = 40
FEW = 3  # a miner with more missed fields than this is described by their number alone


def _dump(path: Path, data: Any, indent: int | None = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=indent, ensure_ascii=False) + "\n",
                    encoding="utf-8", newline="\n")


# ---- the page's data -----------------------------------------------------------------------------

def rules() -> dict[str, Any]:
    """The schemas' field types and the constants of ledgerline/score/, for site/lib/score.ts."""
    def spec(f: FieldSpec) -> dict[str, Any]:
        return {k: v for k, v in asdict(f).items() if v or k in ("path", "type")}

    return {"wHeader": W_HEADER, "wRows": W_ROWS, "minSim": MIN_SIM,
            "schemas": {s: {"header": [spec(f) for f in get_schema(s).header],
                            "line": [spec(f) for f in get_schema(s).line]}
                        for s in SCHEMA_IDS}}


def answer_of(result: dict) -> dict | None:
    """The answer a miner gave, or None when the validator had none to score."""
    if not result.get("body_b64") or result["reason"]:
        return None
    return json.loads(base64.b64decode(result["body_b64"]))["result"]


def standing(miner: dict, result: dict, roles: dict[str, str], truth: dict) -> dict:
    answer = answer_of(result)
    missed = [{"field": f, "read": get_path(answer, f), "truth": get_path(truth, f)}
              for f, v in sorted(result["field_values"].items()) if v < 1] if answer else []
    return {"uid": miner["uid"], "role": roles.get(miner["hotkey"]),
            "score": round(result["score"], 4), "reason": result["reason"],
            "f1_rows": round(result["f1_rows"], 4), "missed_count": len(missed),
            "missed": missed if len(missed) <= FEW else []}


def draw(log: dict, k: int, renderer: Any) -> tuple[dict, bytes]:
    """The truth and the image of document k, drawn again from the log's seed: gen/round.py
    render_round, for one document. The truth must be the logged one."""
    formula = log["formula"]
    seed, doc = bytes.fromhex(log["seed"]), log["docs"][k]
    plan = plan_round(seed, len(log["docs"]), tiers_for(formula), families_for(formula))[k]
    drawn = build_truth(plan)
    if truth_sha256(drawn.truth) != doc["truth_sha256"]:
        raise SystemExit(f"document {k}: the generator no longer reproduces this round")
    png = renderer.render(render_html(drawn), page_width(drawn))
    return drawn.truth, augment(png, plan.tier, Stream(seed, k, "augment"))[0]


def desk_doc(log: dict, truth: dict, image: bytes, k: int, uid: int, roles: dict[str, str]
             ) -> tuple[dict, bytes]:
    from scripts.site_specimen import to_webp

    doc = log["docs"][k]
    results = [(m, next(r for r in m["results"] if r["doc_id"] == doc["doc_id"]))
               for m in log["miners"]]
    for m, r in results:
        answer = answer_of(r)
        if answer is not None:
            again = score_document(doc["schema_id"], truth, answer).doc_acc
            if abs(again - r["score"]) > 1e-9:
                raise SystemExit(f"uid {m['uid']}: scored {again} here, {r['score']} in the log")
    draft = answer_of(next(r for m, r in results if m["uid"] == uid))
    if draft is None:
        raise SystemExit(f"uid {uid} has no answer for document {k}")
    webp = to_webp(image)
    width, height = Image.open(io.BytesIO(webp)).size
    n = log["round"]
    return {
        "round": n, "formula": log["formula"], "doc_index": k, "doc_count": len(log["docs"]),
        "schema_id": doc["schema_id"], "tier": doc["tier"], "defective": doc["defective"],
        "truth_sha256": doc["truth_sha256"],
        "image": f"/miner-desk/round-{n:06d}-doc-{k}.webp",
        "image_width": width, "image_height": height,
        "truth": truth, "draft_uid": uid, "draft": draft,
        "standings": sorted((standing(m, r, roles, truth) for m, r in results),
                            key=lambda s: (-s["score"], s["uid"])),
    }, webp


def pay(log: dict, uid: int) -> dict:
    """One miner's road from a round's document scores to its weight, from the round's own log."""
    miner = next(m for m in log["miners"] if m["uid"] == uid)
    hk, state = miner["hotkey"], log["post_state"]
    return {"round": log["round"], "uid": uid,
            "scores": [round(r["score"], 4) for r in miner["results"]],
            "average": round(state["miners"][hk]["ema"]["syn"], 4),
            "baseline": round(state["baseline"]["ema"]["syn"], 4),
            "skill": round(log["skills"][hk], 4),
            "weight": round(log["payout"]["weights"][hk], 4)}


def write_page(docs: str, public_url: str) -> None:
    from ledgerline.validator.logs import log_name, read_log
    from ledgerline.verify import fetch_window

    roles = json.loads((SITE / "content" / "roles.json").read_text(encoding="utf-8"))
    out, first = [], None
    IMAGES.mkdir(parents=True, exist_ok=True)
    keep = set()
    for spec in docs.split(","):
        n, k, uid = map(int, spec.split(":"))
        with tempfile.TemporaryDirectory() as tmp:
            fetch_window(public_url, Path(tmp), n)
            log = read_log(Path(tmp) / "rounds" / log_name(n))
        with Renderer() as renderer:
            truth, image = draw(log, k, renderer)
        entry, webp = desk_doc(log, truth, image, k, uid, roles)
        first = first or pay(log, uid)
        name = entry["image"].rpartition("/")[2]
        (IMAGES / name).write_bytes(webp)
        keep.add(name)
        out.append(entry)
        print(n, k, entry["schema_id"], entry["tier"], len(webp) // 1024, "KB",
              [(s["uid"], s["score"]) for s in entry["standings"]])
    for old in IMAGES.glob("round-*-doc-*.webp"):
        if old.name not in keep:
            old.unlink()
    _dump(CONTENT, {"command": f"uv run python scripts/site_miner_desk.py --docs {docs}",
                    "rules": rules(), "pay": first, "docs": out})


# ---- the cases both languages score --------------------------------------------------------------

def case_truths() -> list[tuple[str, dict]]:
    """The page's own documents, then one of each family and tier drawn from fixed seeds."""
    page = json.loads(CONTENT.read_text(encoding="utf-8"))["docs"]
    out = [(d["schema_id"], d["truth"]) for d in page]
    for seed in (b"\x01", b"\x02"):
        seen = set()
        for plan in plan_round(seed * 32, 9, families=FAMILIES_V2):
            if plan.schema_id not in seen:
                seen.add(plan.schema_id)
                out.append((plan.schema_id, build_truth(plan).truth))
    return out


def _typo(rng: random.Random, s: str) -> str:
    i = rng.randrange(len(s) + 1)
    return rng.choice([s[:i] + s[i + 1:], s[:i] + rng.choice("aZ0đớ -") + s[i:], s.upper(),
                       s.lower(), f"  {s} ", s.replace(" ", "  "), s[: len(s) // 2],
                       "#" + s, s[::-1], "\u00a0" + s])


def _wrong(rng: random.Random, f: FieldSpec, value: Any) -> Any:
    """A schema-valid value for `f`: blank, near the truth, or unrelated."""
    if rng.random() < 0.25:
        return None
    if f.type == "amount":
        return (value or 0) + rng.choice([0, 1, -1, 1000, -(value or 0)])
    if f.type == "quantity":
        return (value or 1) + rng.choice([0, 0.0004, 0.0006, 0.001, 1])
    if f.type == "date":
        return rng.choice([value, "2026-01-31", "1999-12-01"])
    if f.type == "enum":
        return rng.choice([value, *f.enum])
    if f.type == "bool":
        return rng.choice([True, False])
    return _typo(rng, value) if value else rng.choice(["", " ", "x", "Đ"])


def _set(obj: dict, path: str, value: Any) -> None:
    *parents, leaf = path.split(".")
    for p in parents:
        if not isinstance(obj.get(p), dict):
            obj[p] = {}
        obj = obj[p]
    obj[leaf] = value


def _case(rng: random.Random, schema_id: str, truth: dict) -> dict:
    """The changes that turn the truth into one answer: header values by path, and the rows as
    (index of the true row, changed cells), so that the file stays small."""
    spec, chance = get_schema(schema_id), rng.choice([0.05, 0.2, 0.6])
    header = {f.path: _wrong(rng, f, get_path(truth, f.path))
              for f in spec.header if rng.random() < chance}
    order = list(range(len(truth["line_items"])))
    if rng.random() < 0.3:
        rng.shuffle(order)
    if rng.random() < 0.3:
        order = order[: rng.randrange(len(order) + 1)]
    if order and rng.random() < 0.2:
        order.append(rng.choice(order))
    rows = [[i, {f.path: _wrong(rng, f, truth["line_items"][i].get(f.path))
                 for f in spec.line if rng.random() < chance}] for i in order]
    return {"header": header, "rows": rows}


def build_answer(truth: dict, case: dict) -> dict:
    answer = copy.deepcopy(truth)
    for path, value in case["header"].items():
        _set(answer, path, value)
    answer["line_items"] = [{**truth["line_items"][i], **cells} for i, cells in case["rows"]]
    return answer


TEXTS = ["", " ", "Công ty TNHH Hoà Bình", "Công ty TNHH Hòa Bình", "THUỶ", "Thủy", "quý", "QUÝ",
         "khoẻ", "khỏe", "Ðà Nẵng", "Đà Nẵng", "đường", "ðường", "Straße", "STRASSE", "ẞ",
         "ﬁle", "ΣΑΣ", "σας", "İstanbul", "ısı", "a\u00a0b\u2003c", "a\u200bb", "a\x1fb",
         "e\u0301", "é", "e\u0323\u0302", "hoà.", "hoàn", "hoà1", "hoà²", "µm", "ŉ", "😀 é",
         "##12 34", "ab-12", "ａｂ１２", "№ 5", "1½", "\ufeffx", "Ɖ", "ɖ", "oá\u0323", "x\u0085y"]


def cases() -> dict[str, Any]:
    rng = random.Random(697)
    docs = []
    for schema_id, truth in case_truths():
        made = []
        for _ in range(CASES_PER_DOC):
            case = _case(rng, schema_id, truth)
            answer = build_answer(truth, case)
            if errors := validate(schema_id, answer):
                raise SystemExit(f"an invalid case: {errors[0]}")
            made.append({**case, **expected(schema_id, truth, answer)})
        docs.append({"schema_id": schema_id, "truth": truth, "cases": made})
    return {"texts": [[s, canon_text(s), canon_text(s, casefold=True), canon_id(s)]
                      for s in TEXTS], "docs": docs}


def expected(schema_id: str, truth: dict, answer: dict) -> dict[str, Any]:
    s = score_document(schema_id, truth, answer)
    return {"doc_acc": s.doc_acc, "h": s.header, "f1_rows": s.f1_rows,
            "values": {k: v for k, v in s.field_values.items() if v != 1.0}}


def dump_cases(path: Path = CASES) -> None:
    data = cases()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(c, ensure_ascii=False) for c in data["docs"]]
    path.write_text('{"texts": ' + json.dumps(data["texts"]) + ',\n"docs": [\n'
                    + ",\n".join(lines) + "\n]}\n", encoding="utf-8", newline="\n")


def main() -> int:
    from ledgerline.verify import DEFAULT_PUBLIC_URL

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--docs", help="round:document:uid, comma separated, in page order")
    ap.add_argument("--cases-only", action="store_true")
    ap.add_argument("--public-url", default=DEFAULT_PUBLIC_URL)
    a = ap.parse_args()
    if bool(a.docs) == a.cases_only:
        ap.error("give either --docs or --cases-only")
    if a.docs:
        write_page(a.docs, a.public_url)
    dump_cases()
    return 0


if __name__ == "__main__":
    sys.exit(main())
