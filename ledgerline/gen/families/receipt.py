from __future__ import annotations

from ...schemas import PAYMENT_METHODS
from .. import vocab as V
from ..doc import DocPlan, TruthDoc
from ..entities import (
    en_address,
    en_company,
    foreign_tax_id,
    invoice_no,
    random_date,
    tax_label,
    vn_address,
    vn_company,
    vn_tax_id,
)
from ..fmt import format_amount, format_date, format_qty, qty_value
from ..hard import distractors, faded, is_hard, line_count, long_desc
from ..lines import defect_delta, line_amount, pct
from ..prng import Stream

SCHEMA_ID = "receipt.v1"
SCHEMA_ID_V2 = "receipt.v2"  # v1 plus service_charge
SERVICE_RATE = 0.40  # share of receipt.v2 shop receipts that print a service charge
SERVICE = {  # label and rates by receipt kind; subscriptions never charge for service
    "vn": ("Phí phục vụ ({rate}%)", (5, 10)),
    "en": ("Service charge ({rate}%)", (10, 15, 18, 20)),
}
PAY_LABEL = {
    "vi": {"cash": "Tiền mặt", "card": "Thẻ", "bank_transfer": "Chuyển khoản",
           "e_wallet": "Ví điện tử"},
    "en": {"cash": "Cash", "card": "Card", "bank_transfer": "Bank transfer",
           "e_wallet": "E-wallet"},
}
LABELS = {
    "vn": {"title": "HÓA ĐƠN BÁN LẺ", "no": "Số HĐ", "date": "Ngày", "subtotal": "Tạm tính",
           "tax": "Thuế GTGT ({rate}%)", "total": "Tổng cộng (VND)", "payment": "Thanh toán",
           "thanks": "Cảm ơn quý khách!"},
    "en": {"title": "RECEIPT", "no": "Receipt No.", "date": "Date", "subtotal": "Subtotal",
           "tax": "Sales tax ({rate}%)", "total": "TOTAL (USD)", "payment": "Paid by",
           "thanks": "Thank you!"},
    "saas": {"title": "INVOICE", "no": "Invoice No.", "date": "Invoice date",
             "subtotal": "Subtotal", "tax": "Tax ({rate}%)", "total": "Amount due (USD)",
             "payment": "Payment method", "thanks": "Thank you for your business."},
}

# Labels of the hard tier's second date and reference number (gen/hard.py).
HARD_LABELS = {
    "vn": {"other_label": "Hạn đổi trả", "ref_label": "Mã đơn"},
    "en": {"other_label": "Return by", "ref_label": "Order #"},
    "saas": {"other_label": "Due date", "ref_label": "PO number"},
}


def build(plan: DocPlan) -> TruthDoc:
    def S(name: str) -> Stream:
        return Stream(plan.seed, plan.doc_idx, f"rc/{name}")

    kind = S("kind").choice(("vn", "vn", "vn", "en", "saas"))
    issue = random_date(S("issue_date"))
    if kind == "vn":
        currency, qty_style = "VND", "vn"
        if S("seller.form").chance(0.5):
            seller_name = vn_company(S("seller.name"))
        else:
            prefix = S("seller.shop").choice(V.VN_SHOP_PREFIX)
            seller_name = f"{prefix} {S('seller.brand').choice(V.VN_BRANDS)}"
        seller_address = vn_address(S("seller.address"))
        seller_tax = vn_tax_id(S("seller.tax_id")) if S("seller.has_tax").chance(0.6) else None
        tax_lbl, items = "MST", V.VN_RECEIPT_ITEMS
        number = invoice_no(S("number"), "rc_vn", issue.year)
        amount_style = S("style.amount").choice(("vn_dot", "vn_comma"))
        date_style = S("style.date").choice(("dmy_slash", "dmy_slash", "iso"))
        rate = S("tax").choice((0, 8, 10))
    elif kind == "en":
        currency, qty_style = "USD", "en"
        prefix = S("seller.shop").choice(V.EN_SHOP_PREFIX)
        seller_name = f"{prefix} {S('seller.brand').choice(V.EN_BRAND_A)} Market"
        seller_address = en_address(S("seller.address"), "US")
        has_tax = S("seller.has_tax").chance(0.2)
        seller_tax = foreign_tax_id(S("seller.tax_id"), "US") if has_tax else None
        tax_lbl, items = "EIN", V.EN_RECEIPT_ITEMS
        number = invoice_no(S("number"), "rc_en", issue.year)
        amount_style = "en"
        date_style = S("style.date").choice(("mdy_slash", "en_long"))
        rate = S("tax").choice((0, 6, 7, 8, 9, 10))
    else:
        currency, qty_style = "USD", "en"
        cc = S("seller.country").choice(("US", "SG"))
        seller_name = en_company(S("seller.name"))
        seller_address = en_address(S("seller.address"), cc)
        seller_tax = foreign_tax_id(S("seller.tax_id"), cc)
        tax_lbl, items = tax_label(cc), V.SAAS_ITEMS
        number = invoice_no(S("number"), "saas", issue.year)
        amount_style = "en"
        date_style = S("style.date").choice(("en_long", "dmy_mon", "iso"))
        rate = S("tax").choice((0, 9, 10))

    fa = lambda v: format_amount(v, currency, amount_style)
    ls = S("lines")
    rows, vrows = [], []
    for i in range(line_count(ls, plan, 1, 8, 12, 22)):
        desc, price = ls.choice(items)
        desc = long_desc(plan, f"rc_{kind}", i, desc)
        q_milli = ls.randint(1, 20) * 1000 if kind == "saas" else ls.randint(1, 4) * 1000
        amt = line_amount(q_milli, price)
        rows.append({"description": desc, "quantity": qty_value(q_milli), "unit_price": price,
                     "amount": amt})
        vrows.append({"description": desc, "quantity": format_qty(q_milli, qty_style),
                      "unit_price": fa(price), "amount": fa(amt)})

    subtotal = sum(r["amount"] for r in rows)
    service, service_label = None, None
    if plan.schema_id == SCHEMA_ID_V2 and kind in SERVICE and (
            S("service.shown").chance(SERVICE_RATE)):
        label, rates = SERVICE[kind]
        service_rate = S("service.rate").choice(rates)
        service, service_label = pct(subtotal, service_rate), label.format(rate=service_rate)
    taxed = subtotal + (service or 0)  # tax is charged on the service too
    tax_total = pct(taxed, rate) if rate else None
    total = taxed + (tax_total or 0)
    if plan.defective:
        total += defect_delta(S("defect"), total)
    pay = S("pay").choice(PAYMENT_METHODS) if S("pay.shown").chance(0.8) else None
    lang = "vi" if kind == "vn" else "en"
    L = LABELS[kind]

    truth = {
        "invoice_number": number,
        "issue_date": issue.isoformat(),
        "currency": currency,
        "seller": {"name": seller_name, "address": seller_address, "tax_id": seller_tax},
        "payment_method": pay,
        "subtotal": subtotal,
        **({"service_charge": service} if plan.schema_id == SCHEMA_ID_V2 else {}),
        "tax_total": tax_total,
        "total": total,
        "arithmetic_consistent": not plan.defective,
        "line_items": rows,
    }
    view = {
        "lang": lang, "saas": kind == "saas", "currency": currency,
        "seller_name": seller_name, "seller_address": seller_address,
        "seller_tax_id": seller_tax, "tax_label": tax_lbl,
        "title": L["title"], "no_label": L["no"], "invoice_number": number,
        "date_label": L["date"], "issue_date": format_date(issue, date_style),
        "lines": vrows,
        "subtotal_label": L["subtotal"], "subtotal": fa(subtotal),
        "service_label": service_label, "service": None if service is None else fa(service),
        "tax_label_line": L["tax"].format(rate=rate),
        "tax_total": None if tax_total is None else fa(tax_total),
        "total_label": L["total"], "total": fa(total),
        "payment_label": L["payment"],
        "payment_method": PAY_LABEL[lang][pay] if pay else None,
        "thanks": L["thanks"],
        "amount_style": amount_style, "date_style": date_style,
        **distractors(plan, "rc", issue, date_style),
        **(HARD_LABELS[kind] if is_hard(plan) else {}),
        **({"hard_lines": [{**r, "faded": f} for r, f in
                            zip(vrows, faded(plan, "rc", len(vrows)), strict=True)]}
           if is_hard(plan) else {}),
    }
    return TruthDoc(plan=plan, truth=truth, view=view)
