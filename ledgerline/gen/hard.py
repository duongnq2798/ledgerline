"""What the hard tier changes on the page itself (the image side is in augment.py).

A hard page carries more line items, and next to the real issue date and invoice number it
prints a second date and a reference number of the same shape: the confusions real pages
cause (a due date beside the issue date, a buyer's PO number beside the invoice number). They
are view-only: the ground truth fields keep their meaning, so a miner that reads the wrong
date or number loses the field. Every draw here comes from its own stream, and nothing here
runs for the other tiers, so their pages are unchanged byte for byte.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .augment import HARD
from .doc import DocPlan
from .fmt import format_date
from .prng import Stream


def is_hard(plan: DocPlan) -> bool:
    return plan.tier == HARD


def line_count(ls: Stream, plan: DocPlan, lo: int, hi: int, hard_lo: int, hard_hi: int) -> int:
    """The number of line items: the family's usual range, or the longer hard range."""
    return ls.randint(hard_lo, hard_hi) if is_hard(plan) else ls.randint(lo, hi)


def distractors(plan: DocPlan, family: str, issue: date, date_style: str,
                days: tuple[int, int] = (7, 45)) -> dict[str, Any]:
    """View keys for a hard page: `hard`, `other_date` (same format as the issue date) and
    `ref_no`. Empty for every other tier, so templates print nothing extra."""
    if not is_hard(plan):
        return {}
    s = Stream(plan.seed, plan.doc_idx, f"{family}/hard")
    other = issue + timedelta(days=s.randint(*days))
    ref = s.choice((f"PO-{issue.year}-{s.randint(1000, 99999):05d}",
                    f"PO{s.randint(100000, 999999)}",
                    f"SO/{issue.year % 100:02d}/{s.randint(1, 9999):04d}"))
    return {"hard": True, "other_date": format_date(other, date_style), "ref_no": ref}
