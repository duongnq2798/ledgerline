"""Do miners keep a service charge out of the tax? Generated receipts that all print a charge.

    bundle  render the receipts into a folder `scripts/cord_check.py ask` can send
    score   judge the answers against the generator's own truth

The bar, fixed before any miner was asked (2026-12-22,
docs/superpowers/specs/2026-12-22-receipt-v2-design.md section 6): on 24 receipts every miner has
service_charge and tax_total exact on at least 22, and at most 1 receipt has the same wrong tax
from two miners. Shared wrong values are what the copy detector looks for, so a common mistake
here could link two honest miners. An answer in null counts as exact only when the truth is null.

`--attempt` picks the receipts. Attempt 1 was measured on 2026-12-22 and did not pass; every attempt
is recorded in docs/evidence/service-charge.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from itertools import combinations, count
from pathlib import Path
from typing import Any

from cord_check import parse_answer

from ledgerline.gen.augment import ALL_TIERS
from ledgerline.gen.doc import DocPlan, TruthDoc
from ledgerline.gen.round import build_truth

SCHEMA = "receipt.v2"
N = 24
MIN_EXACT = 22
MAX_SHARED = 1


def plan(n: int, attempt: int = 1, tiers: tuple[str, ...] = ALL_TIERS) -> list[TruthDoc]:
    """n receipts with a charge, over the tiers and three layouts in turn. Each attempt at the bar
    has its own receipts: a miner changed after attempt 1 was changed knowing its receipts."""
    out: list[TruthDoc] = []
    for i in count():
        if len(out) == n:
            return out
        seed = hashlib.sha256(f"ledgerline-service-check/{attempt}/{i}".encode()).digest()
        k = len(out)
        td = build_truth(DocPlan(seed, 0, SCHEMA, tiers[k % len(tiers)],
                                k // len(tiers) % 3, False))
        if td.truth["service_charge"] is not None:
            out.append(td)
    raise AssertionError("unreachable")


def judge(docs: list[TruthDoc], answers: dict[str, list[dict[str, Any] | None]]) -> dict[str, Any]:
    truths = [td.truth for td in docs]
    miners = {name: {"answered": sum(r is not None for r in rs), **{
        f: sum(r is not None and r.get(f) == t[f] for r, t in zip(rs, truths, strict=True))
        for f in ("service_charge", "tax_total")}} for name, rs in answers.items()}
    shared = {f"{a}+{b}": sum(
        x is not None and y is not None and x.get("tax_total") is not None
        and x.get("tax_total") == y.get("tax_total") != t["tax_total"]
        for x, y, t in zip(answers[a], answers[b], truths, strict=True))
        for a, b in combinations(answers, 2)}
    ok = all(m[f] >= MIN_EXACT for m in miners.values() for f in ("service_charge", "tax_total"))
    return {"receipts": len(docs), "miners": miners, "same_wrong_tax": shared,
            "pass": ok and bool(shared) and all(v <= MAX_SHARED for v in shared.values())}


def cmd_bundle(a: argparse.Namespace) -> None:
    from ledgerline.gen.augment import augment
    from ledgerline.gen.prng import Stream
    from ledgerline.gen.render import Renderer, page_width, render_html

    out, index = Path(a.out), []
    out.mkdir(parents=True, exist_ok=True)
    with Renderer() as r:
        for i, td in enumerate(plan(N, a.attempt)):
            img, mime = augment(r.render(render_html(td), page_width(td)), td.plan.tier,
                                Stream(td.plan.seed, 0, "augment"))
            name = f"{i:03d}.{'png' if mime == 'image/png' else 'jpg'}"
            (out / name).write_bytes(img)
            index.append({"i": i, "file": name, "mime": mime,
                          "sha256": hashlib.sha256(img).hexdigest()})
    (out / "index.json").write_text(json.dumps(index), "utf-8")
    print(f"{len(index)} receipts in {out}")


def cmd_score(a: argparse.Namespace) -> int:
    docs, answers, reasons = plan(N, a.attempt), {}, {}
    for name, rs in json.loads(Path(a.answers).read_text("utf-8")).items():
        got = [parse_answer(rs[str(i)], str(i), len(td.truth["line_items"]), SCHEMA)
               for i, td in enumerate(docs)]
        answers[name] = [r for r, _ in got]
        reasons[name] = {str(i): why for i, (_, why) in enumerate(got) if why}
    report = {**judge(docs, answers), "not_answered": reasons, "documents": [
        {"i": i, "tier": td.plan.tier, "currency": td.truth["currency"],
         **{f: {"truth": td.truth[f], **{n: (rs[i] or {}).get(f) for n, rs in answers.items()}}
            for f in ("subtotal", "service_charge", "tax_total", "total")}}
        for i, td in enumerate(docs)]}
    Path(a.out).write_text(json.dumps(report, indent=1), "utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "documents"}, indent=1))
    return 0 if report["pass"] else 1


def main() -> int | None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    c = sub.add_parser("bundle")
    c.add_argument("--out", required=True)
    c.add_argument("--attempt", type=int, required=True)
    c.set_defaults(fn=cmd_bundle)
    c = sub.add_parser("score")
    c.add_argument("--answers", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--attempt", type=int, required=True)
    c.set_defaults(fn=cmd_score)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
