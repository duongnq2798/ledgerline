import re
import unicodedata

from hypothesis import given
from hypothesis import strategies as st

from ledgerline.gen.doc import DocPlan
from ledgerline.gen.families import BUILDERS
from ledgerline.gen.lines import pct
from ledgerline.schemas import validate

SEED = bytes(range(32))


def plan(schema_id, idx=0, defective=False, seed=SEED):
    return DocPlan(seed=seed, doc_idx=idx, schema_id=schema_id, tier="clean", variant=0,
                   defective=defective)


def assert_arithmetic(truth):
    rows = truth["line_items"]
    for r in rows:
        assert r["amount"] == (round(r["quantity"] * 1000) * r["unit_price"] + 500) // 1000
    assert truth["subtotal"] == sum(r["amount"] for r in rows)
    expected = truth["subtotal"] + (truth["tax_total"] or 0)
    if truth["arithmetic_consistent"]:
        assert truth["total"] == expected
    else:
        assert truth["total"] != expected and truth["total"] >= 0


def assert_nfc(obj):
    if isinstance(obj, str):
        assert unicodedata.is_normalized("NFC", obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            assert_nfc(v)
    elif isinstance(obj, list):
        for v in obj:
            assert_nfc(v)


seeds = st.binary(min_size=32, max_size=32)


@given(seed=seeds, idx=st.integers(0, 50), defective=st.booleans())
def test_commercial_invoice_valid_and_consistent(seed, idx, defective):
    td = BUILDERS["commercial_invoice.v1"](plan("commercial_invoice.v1", idx, defective, seed))
    assert validate("commercial_invoice.v1", td.truth) == []
    assert_arithmetic(td.truth)
    assert td.truth["arithmetic_consistent"] is (not defective)
    assert 1 <= len(td.truth["line_items"]) <= 12
    assert td.truth["country_of_origin"] in {"VN", "CN", "SG", "KR", "JP"}
    assert {"amount_style", "date_style", "currency", "lines"} <= td.view.keys()


def test_commercial_invoice_deterministic():
    a = BUILDERS["commercial_invoice.v1"](plan("commercial_invoice.v1", 3))
    b = BUILDERS["commercial_invoice.v1"](plan("commercial_invoice.v1", 3))
    assert a.truth == b.truth and a.view == b.view


def test_commercial_invoice_varies_by_doc():
    a = BUILDERS["commercial_invoice.v1"](plan("commercial_invoice.v1", 1))
    b = BUILDERS["commercial_invoice.v1"](plan("commercial_invoice.v1", 2))
    assert a.truth != b.truth


@given(seed=seeds, idx=st.integers(0, 50), defective=st.booleans())
def test_receipt_valid_and_consistent(seed, idx, defective):
    td = BUILDERS["receipt.v1"](plan("receipt.v1", idx, defective, seed))
    assert validate("receipt.v1", td.truth) == []
    assert_arithmetic(td.truth)
    assert_nfc(td.truth)
    assert td.truth["currency"] in {"VND", "USD"}
    assert (td.truth["currency"] == "VND") == (td.view["lang"] == "vi")


def test_receipt_covers_all_kinds():
    kinds = set()
    for i in range(200):
        v = BUILDERS["receipt.v1"](plan("receipt.v1", i)).view
        kinds.add("saas" if v["saas"] else v["lang"])
    assert kinds == {"vi", "en", "saas"}


def test_receipt_null_fields_occur():
    truths = [BUILDERS["receipt.v1"](plan("receipt.v1", i)).truth for i in range(200)]
    assert any(t["tax_total"] is None for t in truths)
    assert any(t["payment_method"] is None for t in truths)
    assert any(t["seller"]["tax_id"] is None for t in truths)


@given(seed=seeds, idx=st.integers(0, 50), defective=st.booleans())
def test_vn_einvoice_valid_and_consistent(seed, idx, defective):
    td = BUILDERS["vn_einvoice.v1"](plan("vn_einvoice.v1", idx, defective, seed))
    t = td.truth
    assert validate("vn_einvoice.v1", t) == []
    assert_arithmetic(t)
    assert_nfc(t)
    assert re.fullmatch(r"1[CK]\d{2}[TDLMNBGH][A-Z]{2}", t["ky_hieu"])
    assert t["ky_hieu"][2:4] == t["issue_date"][2:4]
    assert (t["ma_cqt"] is not None) == (t["ky_hieu"][1] == "C")
    assert t["currency"] == "VND"
    assert t["tax_total"] == sum(
        pct(r["amount"], int(r["tax_rate"])) for r in t["line_items"] if r["tax_rate"].isdigit()
    )


def test_vn_einvoice_consumer_sale_occurs():
    truths = [BUILDERS["vn_einvoice.v1"](plan("vn_einvoice.v1", i)).truth for i in range(200)]
    consumer = [t for t in truths if t["buyer"]["name"] is None]
    assert consumer and all(
        t["buyer"] == {"name": None, "tax_id": None, "address": None} for t in consumer
    )
