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


# Specification text a hard page appends to some item descriptions. The truth description is
# the whole printed text, so a miner that keeps only the first line loses part of the field.
SPECS = {
    "ci": ("packed in export cartons, 24 units per carton, shipping marks as per buyer's order",
           "packed as per buyer's instructions, each unit individually wrapped",
           "assorted sizes and colours as per purchase order, labelled for retail",
           "origin certificate form E attached, lot no. printed on each carton",
           "packed on wooden pallets, stretch wrapped, max 1,000 kg per pallet"),
    "vn": ("quy cách: thùng 24 chai x 500ml, hàng mới 100%",
           "theo hợp đồng số 15/2025/HĐKT, giao tại kho bên mua",
           "đóng bao 50 kg, xuất xứ Việt Nam, bảo hành 12 tháng",
           "bao gồm chi phí lắp đặt và vận chuyển trong nội thành",
           "kỳ thanh toán theo biên bản nghiệm thu đính kèm"),
    "rc_vn": ("hàng khuyến mãi, tối đa 2 sản phẩm/khách", "giá đã gồm VAT, không đổi trả",
              "mua kèm giảm giá, áp dụng đến hết tháng", "hàng tặng kèm theo chương trình"),
    "rc_en": ("sale price, limit 2 per customer", "member price with rewards card",
              "final sale, no returns", "buy one get one, second item at 50%"),
    "rc_saas": ("billed annually, prorated from the 14th of the month",
                "usage period as shown on your account dashboard",
                "includes taxes where applicable, renews automatically"),
}
# Hard pages split their table in two, as a two-page invoice photographed side by side:
# a "carried forward" line with the first part's sum ends the first part, and the second
# repeats the header and opens with "brought forward". Neither is a line item.
PAGE_LABELS = {
    "ci": ("Carried forward", "Brought forward", "Page {n} of 2"),
    "vn": ("Cộng chuyển sang trang sau", "Cộng trang trước chuyển sang", "Trang {n}/2"),
}


def long_desc(plan: DocPlan, family: str, i: int, desc: str) -> str:
    """The description of row i: unchanged, or (on a hard page, 2 rows in 5) with a
    specification appended."""
    if not is_hard(plan):
        return desc
    s = Stream(plan.seed, plan.doc_idx, f"{family}/hard/desc/{i}")
    return f"{desc}, {s.choice(SPECS[family])}" if s.chance(0.4) else desc


def pages(plan: DocPlan, family: str, vrows: list[dict[str, Any]], amounts: list[int],
          fa) -> dict[str, Any]:
    """View keys that split a hard page's table in two (`page1`, `page2`, `carried` and the
    labels). Rows keep their running number in `no`."""
    if not is_hard(plan) or len(vrows) < 4:
        return {}
    s = Stream(plan.seed, plan.doc_idx, f"{family}/hard/pages")
    cut = s.randint(len(vrows) // 3, 2 * len(vrows) // 3)
    rows = [{**r, "no": n} for n, r in enumerate(vrows, start=1)]
    carried, brought, page = PAGE_LABELS[family]
    return {"page1": rows[:cut], "page2": rows[cut:], "carried": fa(sum(amounts[:cut])),
            "carried_label": carried, "brought_label": brought,
            "page1_label": page.format(n=1), "page2_label": page.format(n=2)}


def faded(plan: DocPlan, family: str, n: int) -> list[bool]:
    """Which of a hard receipt's n rows printed faint (a worn thermal head)."""
    if not is_hard(plan):
        return [False] * n
    s = Stream(plan.seed, plan.doc_idx, f"{family}/hard/fade")
    return [s.chance(0.3) for _ in range(n)]
