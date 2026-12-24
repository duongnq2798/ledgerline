"""Render one round into ./out so a human can look at it.

usage: uv run python scripts/demo_round.py [--seed HEX64] [--k 8] [--formula ID] [--out out]
"""

import argparse
import json
import pathlib
import sys

from ledgerline.gen.render import Renderer, font_pack_hash
from ledgerline.gen.round import families_for, render_round, tiers_for
from ledgerline.score.document import score_document
from ledgerline.score.mechanism import mechanism


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", default="00" * 32)
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--formula", default=None,
                    help="draw as this formula's rounds do (default: the newest)")
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    seed = bytes.fromhex(a.seed)
    if len(seed) != 32:
        print("seed must be 64 hex characters", file=sys.stderr)
        return 2
    if a.formula is not None:
        try:
            mechanism(a.formula)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 2
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with Renderer() as r:
        docs = render_round(seed, r, a.k, tiers_for(a.formula), families_for(a.formula))
    print(f"font pack {font_pack_hash()[:16]}")
    for d in docs:
        ext = "png" if d.mime == "image/png" else "jpg"
        stem = f"{d.plan.doc_idx:02d}_{d.plan.schema_id.split('.')[0]}_{d.plan.tier}_v{d.plan.variant}"
        (out / f"{stem}.{ext}").write_bytes(d.image)
        (out / f"{stem}.json").write_text(
            json.dumps(d.truth, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self_score = score_document(d.plan.schema_id, d.truth, d.truth).doc_acc
        print(f"{stem:42s} defective={d.plan.defective!s:5s} "
              f"rows={len(d.truth['line_items']):2d} bytes={len(d.image):7d} self={self_score:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
