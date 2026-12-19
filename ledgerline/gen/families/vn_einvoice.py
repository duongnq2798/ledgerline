from __future__ import annotations

from .. import vocab as V
from ..doc import DocPlan, TruthDoc
from ..entities import random_date, vn_address, vn_company, vn_person, vn_tax_id
from ..fmt import format_amount, format_date, format_qty, qty_value
from ..hard import distractors, line_count, long_desc, pages
from ..lines import defect_delta, line_amount, pct
from ..prng import Stream

SCHEMA_ID = "vn_einvoice.v1"
_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXY"
_ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_RATES = ("10", "10", "8", "5", "0", "KCT", "KKKNT")


def build(plan: DocPlan) -> TruthDoc:
    def S(name: str) -> Stream:
        return Stream(plan.seed, plan.doc_idx, f"vn/{name}")

    issue = random_date(S("issue_date"))
    has_code = S("has_code").chance(0.85)
    ky_hieu = ("1" + ("C" if has_code else "K") + f"{issue.year % 100:02d}"
               + S("kh.type").choice("TDLMNBGH") + S("kh.a").choice(_LETTERS)
               + S("kh.b").choice(_LETTERS))
    number = str(S("number").randint(1, 9_999_999))
    # Format approximated (23 uppercase alphanumerics); verify against Circular 91/2026 (spec V3).
    mc = S("ma_cqt")
    ma_cqt = "".join(mc.choice(_ALNUM) for _ in range(23)) if has_code else None

    seller = {"name": vn_company(S("seller.name")), "tax_id": vn_tax_id(S("seller.tax_id")),
              "address": vn_address(S("seller.address"))}
    if S("buyer.consumer").chance(0.15):
        buyer = {"name": None, "tax_id": None, "address": None}
    elif S("buyer.individual").chance(0.2):
        buyer = {"name": vn_person(S("buyer.name")), "tax_id": None,
                 "address": vn_address(S("buyer.address"))}
    else:
        buyer = {"name": vn_company(S("buyer.name")), "tax_id": vn_tax_id(S("buyer.tax_id")),
                 "address": vn_address(S("buyer.address"))}

    amount_style = S("style.amount").choice(("vn_dot", "vn_dot", "vn_comma"))
    date_style = "vn_long" if S("style.date").chance(0.8) else "dmy_slash"
    fa = lambda v: format_amount(v, "VND", amount_style)
    # Comma-thousands amounts must not sit next to comma-decimal quantities ("37,305" reads 37305).
    qty_style = "en" if amount_style == "vn_comma" else "vn"
    mixed = S("rates.mixed").chance(0.2)
    main_rate = S("rates.main").choice(_RATES)

    ls = S("lines")
    rows, vrows = [], []
    tax_total = 0
    for i in range(line_count(ls, plan, 1, 15, 16, 30)):
        desc, unit, price = ls.choice(V.VN_EINVOICE_GOODS)
        desc = long_desc(plan, "vn", i, desc)
        q_milli = ls.randint(500, 80_000) if unit == "tấn" else ls.randint(1, 50) * 1000
        rate = ls.choice(_RATES) if mixed else main_rate
        amt = line_amount(q_milli, price)
        if rate.isdigit():
            tax_total += pct(amt, int(rate))
        rows.append({"description": desc, "unit": unit, "quantity": qty_value(q_milli),
                     "unit_price": price, "amount": amt, "tax_rate": rate})
        vrows.append({"description": desc, "unit": unit, "quantity": format_qty(q_milli, qty_style),
                      "unit_price": fa(price), "amount": fa(amt),
                      "tax_rate": f"{rate}%" if rate.isdigit() else rate})

    subtotal = sum(r["amount"] for r in rows)
    total = subtotal + tax_total
    if plan.defective:
        total += defect_delta(S("defect"), total)

    truth = {
        "ky_hieu": ky_hieu,
        "invoice_number": number,
        "issue_date": issue.isoformat(),
        "ma_cqt": ma_cqt,
        "currency": "VND",
        "seller": seller,
        "buyer": buyer,
        "subtotal": subtotal,
        "tax_total": tax_total,
        "total": total,
        "arithmetic_consistent": not plan.defective,
        "line_items": rows,
    }
    view = {
        "currency": "VND", "ky_hieu": ky_hieu, "invoice_number": number, "ma_cqt": ma_cqt,
        "issue_date": format_date(issue, date_style),
        "seller_name": seller["name"], "seller_tax_id": seller["tax_id"],
        "seller_address": seller["address"],
        "buyer_name": buyer["name"], "buyer_tax_id": buyer["tax_id"],
        "buyer_address": buyer["address"],
        "lines": vrows,
        "subtotal": fa(subtotal), "tax_total": fa(tax_total), "total": fa(total),
        "amount_style": amount_style, "date_style": date_style,
        **distractors(plan, "vn", issue, date_style, days=(1, 10)),
        **pages(plan, "vn", vrows, [r["amount"] for r in rows], fa),
    }
    return TruthDoc(plan=plan, truth=truth, view=view)
