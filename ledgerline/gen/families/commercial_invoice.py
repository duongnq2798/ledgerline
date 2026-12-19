from __future__ import annotations

from ...schemas import INCOTERMS
from .. import vocab as V
from ..doc import DocPlan, TruthDoc
from ..entities import (
    country_name,
    en_address,
    en_company,
    foreign_tax_id,
    invoice_no,
    port_of,
    random_date,
    tax_label,
)
from ..fmt import format_amount, format_date, format_qty, qty_value
from ..hard import distractors, line_count, long_desc, pages
from ..lines import defect_delta, line_amount, pct
from ..prng import Stream

SCHEMA_ID = "commercial_invoice.v1"
SELLER_COUNTRIES = ("VN", "CN", "SG", "KR", "JP")
BUYER_COUNTRIES = ("US", "DE", "SG", "JP", "KR", "VN")


def build(plan: DocPlan) -> TruthDoc:
    def S(name: str) -> Stream:
        return Stream(plan.seed, plan.doc_idx, f"ci/{name}")

    sc = S("seller.country").choice(SELLER_COUNTRIES)
    bc = S("buyer.country").choice(tuple(c for c in BUYER_COUNTRIES if c != sc))
    if bc == "DE" and S("currency.eur").chance(0.6):
        currency = "EUR"
    else:
        currency = S("currency").choice(("USD", "USD", "USD", "SGD"))
    seller = {
        "name": en_company(S("seller.name")),
        "address": en_address(S("seller.address"), sc),
        "tax_id": foreign_tax_id(S("seller.tax_id"), sc),
    }
    buyer_tax = foreign_tax_id(S("buyer.tax_id"), bc) if S("buyer.has_tax").chance(0.6) else None
    buyer = {
        "name": en_company(S("buyer.name")),
        "address": en_address(S("buyer.address"), bc),
        "tax_id": buyer_tax,
    }
    issue = random_date(S("issue_date"))
    number = invoice_no(S("invoice_number"), "ci", issue.year)
    incoterm = S("incoterms").choice(INCOTERMS)

    style = S("style")
    amount_style = style.choice(("en", "en", "eu", "plain"))
    date_style = style.choice(("en_long", "dmy_mon", "iso", "dmy_slash"))
    qty_style = "vn" if amount_style == "eu" else "en"
    fa = lambda v: format_amount(v, currency, amount_style)

    ls = S("lines")
    rows, vrows = [], []
    for i in range(line_count(ls, plan, 1, 12, 16, 30)):
        desc, hs, unit, (lo, hi) = ls.choice(V.TRADE_GOODS)
        desc = long_desc(plan, "ci", i, desc)
        if unit == "kg":
            q_milli = ls.randint(50_000, 20_000_000)
        elif unit == "MT":
            q_milli = ls.randint(1_000, 500_000)
        else:
            q_milli = ls.randint(10, 20_000) * 1000
        price = ls.randint(lo, hi)
        amt = line_amount(q_milli, price)
        rows.append({"description": desc, "hs_code": hs, "quantity": qty_value(q_milli),
                     "unit_price": price, "amount": amt})
        vrows.append({"description": desc, "hs_code": hs, "unit": unit,
                      "quantity": format_qty(q_milli, qty_style),
                      "unit_price": fa(price), "amount": fa(amt)})

    subtotal = sum(r["amount"] for r in rows)
    rate = 10 if S("tax").chance(0.2) else 0
    tax_total = pct(subtotal, rate)
    total = subtotal + tax_total
    if plan.defective:
        total += defect_delta(S("defect"), total)

    truth = {
        "invoice_number": number,
        "issue_date": issue.isoformat(),
        "currency": currency,
        "seller": seller,
        "buyer": buyer,
        "incoterms": incoterm,
        "port_of_loading": port_of(sc),
        "port_of_discharge": port_of(bc),
        "country_of_origin": sc,
        "subtotal": subtotal,
        "tax_total": tax_total,
        "total": total,
        "arithmetic_consistent": not plan.defective,
        "line_items": rows,
    }
    view = {
        "seller_name": seller["name"], "seller_address": seller["address"],
        "seller_tax_id": seller["tax_id"], "tax_label": tax_label(sc),
        "buyer_name": buyer["name"], "buyer_address": buyer["address"],
        "buyer_tax_id": buyer_tax, "tax_label_buyer": tax_label(bc),
        "invoice_number": number, "issue_date": format_date(issue, date_style),
        "incoterms": incoterm, "currency": currency,
        "port_of_loading": port_of(sc), "port_of_discharge": port_of(bc),
        "country_of_origin": country_name(sc),
        "lines": vrows,
        "subtotal": fa(subtotal), "tax_label_line": f"VAT ({rate}%)", "tax_total": fa(tax_total),
        "total": fa(total),
        "amount_style": amount_style, "date_style": date_style,
        **distractors(plan, "ci", issue, date_style),
        **pages(plan, "ci", vrows, [r["amount"] for r in rows], fa),
    }
    return TruthDoc(plan=plan, truth=truth, view=view)
