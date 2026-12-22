"""Score miners on real receipts: CORD v2 (photographed Indonesian receipts, 100 per split).

CORD is CC BY 4.0 (Park et al. 2019, https://huggingface.co/datasets/naver-clova-ix/cord-v2).
The images are not in this repo. The steps are apart so that the answer key never reaches a miner:

    prepare  parquet -> a bundle of images, normalised exactly as the gateway does
    ask      send the bundle to running miners as the validator would (signed, 20 s limit)
    baseline run the fixed OCR baseline on the bundle, locally
    score    compare the answers with CORD's labels, using the production comparators
    synthetic  the same measure on the generated receipts of published live rounds

What is scored (fixed before any answer was seen, 2026-12-22):
- CORD labels only part of `receipt.v1`: total, subtotal, tax, payment and the lines. It has no
  invoice number, date or seller, so a field without a label is skipped, never counted as null.
- Amounts are whole rupiah. The schema names no exponent for IDR and ISO 4217 says 2, so a
  document whose amounts are all exactly 100 times too large is also reported, separately.
- A label that is a list, or does not parse to one whole number, is skipped as ambiguous.
- Lines are scored only on receipts with no sub-items (add-ons under a line, which `receipt.v1`
  cannot express), on description and amount, plus quantity and unit price when every line of
  the receipt has that label.
- No answer (error, timeout, bad signature) scores 0, as in a live round.

Added after the answers were seen, and reported apart from the score: `tax_is_tax_plus_service`,
the receipts where a wrong tax_total equals the labelled tax plus the labelled service charge.

For the comparison of `receipt.v1` with `receipt.v2` on the validation split (`--schema`), fixed
on 2026-12-22 before that split was opened:
- The score that counts is `declared_scale`: the same labelled fields for both schemas, with every
  amount read at the scale the answer's own currency gives (docs/API.md, Amounts). Without a
  three-letter currency code, the scale is hundredths when the labels print two decimals and whole
  units otherwise. `whole_rupiah` stays in the report, to compare with the first run.
- The prompt miners run today never states that rule for a missing currency, so part of a gain in
  `declared_scale` comes from the rule, not from the new field. `x100_allowed`, which forgives a
  document that is 100 times too large, does not depend on it: a gain is credited to
  `service_charge` only as far as `x100_allowed` shows it too.
- Corrected after the first answers on that split: the row cap was measured against 0 rows on a
  receipt whose lines are not scored, which refused two right answers. It now uses `row_count`.
- `service_charge` is counted apart and never enters the score, since `receipt.v1` cannot give it.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA = "receipt.v1"
TIMEOUT_S = 20.0
HEADER = ("total", "subtotal", "tax_total", "payment_method")
AMOUNTS = ("total", "subtotal", "tax_total")
NOT_WHOLE = -(10**15)  # stands for an amount that is no whole number of rupiah: never right
_NUM = re.compile(r"-?\d[\d.,]*")
_PAY = {"cashprice": "cash", "creditcardprice": "card", "emoneyprice": "e_wallet"}


# --- CORD labels -> receipt.v1 -------------------------------------------------------------

def rupiah(label: Any) -> int | None:
    """'Rp. 45,000' / '@11000' / '60.000' / '45,000.00' -> whole rupiah. None if ambiguous."""
    if not isinstance(label, str):
        return None
    found = _NUM.findall(label.replace(" ", ""))
    if len(found) != 1:
        return None
    t = found[0].rstrip(".,")
    m = re.fullmatch(r"(-?\d{1,3}(?:[.,]\d{3})+|-?\d+)(?:[.,](\d{1,2}))?", t)
    if not m or (m.group(2) and int(m.group(2))):
        return None  # not a grouped whole number, or a real fraction
    return int(re.sub(r"[.,]", "", m.group(1)))


def quantity(label: Any) -> float | int | None:
    """'2' / '1X' / '2.00' / 'x3' -> a number."""
    if not isinstance(label, str):
        return None
    found = re.findall(r"\d+(?:[.,]\d+)?", label)
    if len(found) != 1:
        return None
    v = float(found[0].replace(",", "."))
    return int(v) if v.is_integer() else v


def _as_list(v: Any) -> list[Any]:
    return v if isinstance(v, list) else [] if v is None else [v]


def truth_from_cord(parse: dict[str, Any]) -> tuple[dict[str, Any], tuple[str, ...]]:
    """(labelled header fields, plus `line_items` when scorable; the line fields to score)."""
    total, sub = parse.get("total") or {}, parse.get("sub_total") or {}
    out: dict[str, Any] = {}
    for path, label in (("total", total.get("total_price")), ("subtotal", sub.get("subtotal_price")),
                        ("tax_total", sub.get("tax_price"))):
        v = rupiah(label)
        if v is not None:
            out[path] = v
    paid = [m for k, m in _PAY.items() if k in total]
    if len(paid) == 1:
        out["payment_method"] = paid[0]
    menu = _as_list(parse.get("menu"))
    rows = [{"description": m.get("nm"), "amount": rupiah(m.get("price")),
             "quantity": quantity(m.get("cnt")), "unit_price": rupiah(m.get("unitprice"))}
            for m in menu if isinstance(m, dict)]
    if not rows or len(rows) != len(menu) or any("sub" in m for m in menu) or any(
            not isinstance(r["description"], str) or r["amount"] is None for r in rows):
        return out, ()
    fields = ("description", "amount") + tuple(
        f for f in ("quantity", "unit_price") if all(r[f] is not None for r in rows))
    out["line_items"] = [{f: r[f] for f in fields} for r in rows]
    return out, fields


def row_count(parse: dict[str, Any]) -> int:
    """Every labelled line and sub-item: what the validator's row cap is measured against."""
    menu = [m for m in _as_list(parse.get("menu")) if isinstance(m, dict)]
    return len(menu) + sum(len(_as_list(m.get("sub"))) for m in menu)


def service_charge(parse: dict[str, Any]) -> int | None:
    return rupiah((parse.get("sub_total") or {}).get("service_price"))


def service_outcome(parse: dict[str, Any], result: dict[str, Any]) -> str:
    """right / blank / wrong against the label, "unlabelled" for a charge CORD has no label for,
    "" when there is nothing to count (neither, or a label that is not one whole number)."""
    label, given = (parse.get("sub_total") or {}).get("service_price"), result.get("service_charge")
    if label is None:
        return "" if given is None else "unlabelled"
    want = rupiah(label)
    if want is None:
        return ""
    return "blank" if given is None else "right" if given == want else "wrong"


def exponent(result: dict[str, Any], parse: dict[str, Any]) -> int:
    """The scale rule of docs/API.md, from the answer's own currency."""
    from ledgerline.schemas import CURRENCY_EXP

    ccy = result.get("currency")
    if isinstance(ccy, str) and re.fullmatch(r"[A-Za-z]{3}", ccy.strip()):
        return CURRENCY_EXP.get(ccy.strip().upper(), 2)
    total, sub = parse.get("total") or {}, parse.get("sub_total") or {}
    labels = [total.get("total_price"), sub.get("subtotal_price"), sub.get("tax_price"),
              *(m.get("price") for m in _as_list(parse.get("menu")) if isinstance(m, dict))]
    return 2 if any(isinstance(x, str) and re.search(r"[.,]\d\d\s*$", x) for x in labels) else 0


# --- scoring -------------------------------------------------------------------------------

def _amount_places(out: dict[str, Any]) -> list[tuple[dict[str, Any], str]]:
    return [(out, f) for f in (*AMOUNTS, "service_charge")] + [
        (r, f) for r in out.get("line_items") or [] if isinstance(r, dict)
        for f in ("amount", "unit_price")]


def at_scale(result: dict[str, Any], exp: int) -> dict[str, Any]:
    """The answer in whole rupiah; an amount that is no whole number there is NOT_WHOLE."""
    out = json.loads(json.dumps(result))
    for node, f in _amount_places(out):
        if type(node.get(f)) is int:
            whole, rest = divmod(node[f], 10**exp)
            node[f] = NOT_WHOLE if rest else whole
    return out


def rescale(result: dict[str, Any], k: int = 100) -> dict[str, Any] | None:
    """Every amount divided by k, or None unless all of them are multiples of k."""
    out = json.loads(json.dumps(result))
    for node, f in _amount_places(out):
        v = node.get(f)
        if v is None:
            continue
        if type(v) is not int or v % k:
            return None
        node[f] = v // k
    return out


def score_one(truth: dict[str, Any], fields: tuple[str, ...],
              result: dict[str, Any] | None, schema: str = SCHEMA) -> dict[str, Any]:
    """Production comparators and weights over the labelled fields only. result None: no answer."""
    from ledgerline.schemas import get_schema
    from ledgerline.score.document import W_HEADER, W_ROWS
    from ledgerline.score.fields import field_value
    from ledgerline.score.lineitems import score_rows

    spec = get_schema(schema)
    values: dict[str, float] = {}
    num = den = 0.0
    for f in spec.header:
        if f.path not in HEADER or f.path not in truth:
            continue
        v = field_value(f, truth[f.path], result.get(f.path)) if result is not None else 0.0
        w = 2.0 if f.critical else 1.0
        values[f.path], num, den = v, num + w * v, den + w
    header = max(0.0, num / den) if den else None
    rows = None
    if fields:
        line = [f for f in spec.line if f.path in fields]
        rows = score_rows(line, truth["line_items"],
                          (result or {}).get("line_items")).f1 if result is not None else 0.0
    acc = (header if rows is None else rows if header is None
           else W_HEADER * header + W_ROWS * rows)
    return {"values": values, "header": header, "rows": rows, "acc": acc}


def parse_answer(ans: dict[str, Any], doc_id: str, n_rows: int,
                 schema: str = SCHEMA) -> tuple[Any, str]:
    """(result, "") or (None, reason): the validator's own gates on the raw body."""
    from ledgerline.protocol.caps import check_response
    from ledgerline.protocol.models import envelope_problem
    from ledgerline.schemas import validate

    if ans.get("error"):
        return None, ans["error"]
    if not ans.get("sig_ok"):
        return None, "bad_signature"
    cap = check_response(base64.b64decode(ans["body_b64"]), n_rows)
    if not cap.ok:
        return None, "cap:" + cap.reason
    problem = envelope_problem(cap.obj, ans["request_id"], schema)
    if not problem and validate(schema, cap.obj["result"]):
        problem = "schema"
    return (None, problem) if problem else (cap.obj["result"], "")


# --- commands ------------------------------------------------------------------------------

def _load_cord(path: str) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq

    return pq.read_table(path).to_pylist()


def cmd_prepare(a: argparse.Namespace) -> None:
    from ledgerline.gateway import inputs
    from ledgerline.gateway.decode import decode

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    index = []
    for i, r in enumerate(_load_cord(a.parquet)):
        img, mime, w, h = decode(r["image"]["bytes"], "png", inputs._caps("png"))
        name = f"{i:03d}.{'png' if mime == 'image/png' else 'jpg'}"
        (out / name).write_bytes(img)
        index.append({"i": i, "file": name, "mime": mime, "width": w, "height": h,
                      "sha256": hashlib.sha256(img).hexdigest()})
    (out / "index.json").write_text(json.dumps(index), "utf-8")
    print(f"{len(index)} images, {sum((out / d['file']).stat().st_size for d in index):,} bytes")


def _bundle(path: str, limit: int | None) -> list[tuple[dict[str, Any], bytes]]:
    root = Path(path)
    docs = json.loads((root / "index.json").read_text("utf-8"))[:limit]
    return [(d, (root / d["file"]).read_bytes()) for d in docs]


def cmd_ask(a: argparse.Namespace) -> None:
    import os

    from ledgerline.cli import _wallet
    from ledgerline.config import wallet_settings
    from ledgerline.protocol.auth import BtRequestSigner
    from ledgerline.protocol.models import build_request, new_request_id, to_body
    from ledgerline.protocol.signing import verify_response
    from ledgerline.validator.query import Target, run_queries

    docs = _bundle(a.bundle, a.limit)
    signer = BtRequestSigner(_wallet(wallet_settings(os.environ)))
    plan, rids = {}, {}
    for m in a.miner:
        name, hotkey, url = m.split(",")
        reqs = []
        for d, img in docs:
            rid = rids[name, d["i"]] = new_request_id()
            reqs.append((str(d["i"]), to_body(build_request(a.schema, img, d["mime"], rid,
                                                            int(TIMEOUT_S * 1000)))))
        plan[hotkey] = (Target(-1, hotkey, "", url), reqs)
    replies = run_queries(plan, signer, per_miner=2, timeout=TIMEOUT_S)
    out = {}
    for m in a.miner:
        name, hotkey, _ = m.split(",")
        out[name] = {}
        for d, _img in docs:
            r, rid = replies[hotkey][str(d["i"])], rids[name, d["i"]]
            body = r.body or b""
            out[name][str(d["i"])] = {
                "request_id": rid, "error": r.error, "latency_s": r.latency_s,
                "sig_ok": not r.error and verify_response(hotkey, rid, body, r.sig),
                "body_b64": base64.b64encode(body).decode()}
    Path(a.out).write_text(json.dumps(out), "utf-8")
    for name, rs in out.items():
        print(name, len(rs), "asked,", sum(bool(x["sig_ok"]) for x in rs.values()), "signed answers")


def cmd_baseline(a: argparse.Namespace) -> None:
    from ledgerline.canon import canonical_json
    from ledgerline.miner.backends.baseline import BaselineBackend

    b, out = BaselineBackend(), {}
    for d, img in _bundle(a.bundle, a.limit):
        body = canonical_json({"request_id": "0" * 32, "schema_id": a.schema, "confidence": {},
                               "result": b.extract_sync(img, a.schema)})
        out[str(d["i"])] = {"request_id": "0" * 32, "error": "", "latency_s": 0.0, "sig_ok": True,
                            "body_b64": base64.b64encode(body).decode()}
    Path(a.out).write_text(json.dumps({"baseline": out}), "utf-8")


def _mean(xs: list[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    s: dict[str, Any] = {"receipts": len(rows), "answered": sum(not r["reason"] for r in rows),
                         "acc": _mean([r["acc"] for r in rows if r["acc"] is not None]),
                         "acc_answered": _mean([r["acc"] for r in rows
                                                if r["acc"] is not None and not r["reason"]]),
                         "rows_f1": _mean([r["rows"] for r in rows if r["rows"] is not None]),
                         "rows_n": sum(r["rows"] is not None for r in rows), "exact": {}}
    for f in HEADER:
        vs = [r["values"][f] for r in rows if f in r["values"]]
        s["exact"][f] = {"n": len(vs), "right": sum(v == 1.0 for v in vs),
                         "blank": sum(v == 0.0 for v in vs), "wrong": sum(v < 0 for v in vs)}
    return s


def cmd_score(a: argparse.Namespace) -> None:
    parses = [json.loads(r["ground_truth"])["gt_parse"] for r in _load_cord(a.parquet)]
    truths = [truth_from_cord(p) for p in parses]
    report: dict[str, Any] = {"scored": "whole rupiah, labelled fields only",
                              "schema": a.schema, "miners": {}}
    for path in a.answers:
        for name, answers in json.loads(Path(path).read_text("utf-8")).items():
            docs = []
            for key, ans in answers.items():
                (truth, fields), parse = truths[int(key)], parses[int(key)]
                result, reason = parse_answer(ans, key, row_count(parse), a.schema)
                d = {"i": int(key), "reason": reason, "latency_s": round(ans["latency_s"], 2),
                     **score_one(truth, fields, result)}
                scaled = at_scale(result, exponent(result, parse)) if result else None
                d["declared"] = score_one(truth, fields, scaled)
                d["service"] = service_outcome(parse, scaled) if scaled else ""
                small = rescale(result) if result else None
                if small is not None and score_one(truth, fields, small)["acc"] > (d["acc"] or 0):
                    d["x100"] = score_one(truth, fields, small)
                service, tax = service_charge(parse), truth.get("tax_total")
                if result and service and tax is not None and (
                        result.get("tax_total") == tax + service):
                    d["tax_plus_service"] = score_one(truth, fields, {**result, "tax_total": tax})
                docs.append(d)
            alt = [{**d, **d["x100"]} if "x100" in d else d for d in docs]
            report["miners"][name] = {"declared_scale": summarise(
                                          [{**d, **d["declared"]} for d in docs]),
                                      "service_charge": {k: sum(d["service"] == k for d in docs)
                                                         for k in ("right", "blank", "wrong",
                                                                   "unlabelled")},
                                      "whole_rupiah": summarise(docs),
                                      "x100_documents": sum("x100" in d for d in docs),
                                      "x100_allowed": summarise(alt),
                                      "tax_is_tax_plus_service": sum(
                                          "tax_plus_service" in d for d in docs),
                                      "both_allowed": summarise(
                                          [{**d, **d.get("tax_plus_service", {})} for d in alt]),
                                      "documents": docs}
    Path(a.out).write_text(json.dumps(report, indent=1), "utf-8")
    for name, m in report["miners"].items():
        print(name, json.dumps({k: v for k, v in m.items() if k != "documents"}, indent=1))


def cmd_synthetic(a: argparse.Namespace) -> None:
    """Published rounds -> the same measure on their receipts, per tier."""
    import gzip
    import urllib.request
    from concurrent.futures import ThreadPoolExecutor

    from ledgerline.gen.round import build_truth, doc_id, families_for, plan_round, tiers_for

    def get(n: int) -> dict[str, Any]:
        req = urllib.request.Request(f"{a.base}/rounds/round-{n:06d}.json.gz",
                                     headers={"user-agent": "ledgerline-cord-check"})
        raw = urllib.request.urlopen(req, timeout=30).read()
        return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)

    names = dict(reversed(m.split(",")) for m in a.miner)  # hotkey -> name
    rows: dict[str, list[dict[str, Any]]] = {n: [] for n in names.values()}
    fields = ("description", "quantity", "unit_price", "amount")
    with ThreadPoolExecutor(6) as ex:
        logs = list(ex.map(get, range(a.first, a.last + 1)))
    for lg in logs:
        seed = bytes.fromhex(lg["seed"])
        plans = plan_round(seed, len(lg["docs"]), tiers_for(lg["formula"]),
                           families_for(lg["formula"]))
        for plan, d in zip(plans, lg["docs"], strict=True):
            if doc_id(seed, plan.doc_idx) != d["doc_id"]:
                raise SystemExit(f"round {lg['round']}: document ids do not match the seed")
            if not plan.schema_id.startswith("receipt."):
                continue
            full = build_truth(plan).truth
            truth = {k: full[k] for k in (*HEADER, "line_items") if full.get(k) is not None}
            for m in lg["miners"]:
                if m["hotkey"] not in names:
                    continue
                x = next(x for x in m["results"] if x["doc_id"] == d["doc_id"])
                res = json.loads(base64.b64decode(x["body_b64"]))["result"] if x["valid"] else None
                rows[names[m["hotkey"]]].append(
                    {"tier": plan.tier, "reason": "" if x["valid"] else x["reason"] or "invalid",
                     **score_one(truth, fields, res)})
    report = {"rounds": [a.first, a.last], "miners": {
        n: {"all": summarise(rs), **{t: summarise([r for r in rs if r["tier"] == t])
                                     for t in sorted({r["tier"] for r in rs})}}
        for n, rs in rows.items()}}
    Path(a.out).write_text(json.dumps(report, indent=1), "utf-8")
    print(json.dumps(report, indent=1))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    c = sub.add_parser("prepare")
    c.add_argument("--parquet", required=True)
    c.add_argument("--out", required=True)
    c.set_defaults(fn=cmd_prepare)
    for name, fn in (("ask", cmd_ask), ("baseline", cmd_baseline)):
        c = sub.add_parser(name)
        c.add_argument("--bundle", required=True)
        c.add_argument("--limit", type=int)
        c.add_argument("--schema", default=SCHEMA, choices=("receipt.v1", "receipt.v2"))
        c.add_argument("--out", required=True)
        if name == "ask":
            c.add_argument("--miner", action="append", required=True, help="name,hotkey,url")
        c.set_defaults(fn=fn)
    c = sub.add_parser("score")
    c.add_argument("--parquet", required=True)
    c.add_argument("--answers", action="append", required=True)
    c.add_argument("--schema", default=SCHEMA, choices=("receipt.v1", "receipt.v2"))
    c.add_argument("--out", required=True)
    c.set_defaults(fn=cmd_score)
    c = sub.add_parser("synthetic")
    c.add_argument("--base", default="https://ledgerline-subnet.vercel.app/data")
    c.add_argument("--first", type=int, required=True)
    c.add_argument("--last", type=int, required=True)
    c.add_argument("--miner", action="append", required=True, help="name,hotkey")
    c.add_argument("--out", required=True)
    c.set_defaults(fn=cmd_synthetic)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
