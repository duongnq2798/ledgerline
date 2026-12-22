import pytest

from ledgerline.schemas import SCHEMA_IDS, get_path, get_schema, json_schema, validate

GOOD_CI = {
    "invoice_number": "CI-2026-00042",
    "issue_date": "2026-03-05",
    "currency": "USD",
    "seller": {"name": "Pacific Trading Ltd.", "address": "1 Robinson Road", "tax_id": "201912345K"},
    "buyer": {"name": "Atlas Foods LLC", "address": "9 Pine St", "tax_id": None},
    "incoterms": "FOB",
    "port_of_loading": "Singapore",
    "port_of_discharge": "Los Angeles",
    "country_of_origin": "SG",
    "subtotal": 125000,
    "tax_total": 0,
    "total": 125000,
    "arithmetic_consistent": True,
    "line_items": [
        {"description": "Cotton T-shirts, knitted", "hs_code": "6109.10", "quantity": 500,
         "unit_price": 250, "amount": 125000}
    ],
}


def test_registered_schemas():
    assert SCHEMA_IDS == ("commercial_invoice.v1", "receipt.v2", "receipt.v1", "vn_einvoice.v1")
    for sid in SCHEMA_IDS:
        spec = get_schema(sid)
        assert spec.schema_id == sid
        crit = {f.path for f in spec.header if f.critical}
        assert {"invoice_number", "issue_date", "seller.tax_id", "tax_total", "total"} <= crit


def test_unknown_schema():
    with pytest.raises(KeyError):
        get_schema("nope.v1")


def test_good_document_validates():
    assert validate("commercial_invoice.v1", GOOD_CI) == []


def test_missing_keys_are_allowed():
    assert validate("commercial_invoice.v1", {"total": 5}) == []


def test_unknown_key_rejected():
    errs = validate("commercial_invoice.v1", {**GOOD_CI, "notes": "hi"})
    assert errs and "notes" in errs[0]


def test_amount_float_rejected():
    errs = validate("commercial_invoice.v1", {**GOOD_CI, "total": 125000.0})
    assert any("total" in e and "integer" in e for e in errs)


def test_amount_string_rejected():
    assert validate("commercial_invoice.v1", {**GOOD_CI, "total": "125000"})


def test_amount_bool_rejected():
    assert validate("commercial_invoice.v1", {**GOOD_CI, "subtotal": True})


def test_line_amount_float_rejected():
    bad = {**GOOD_CI, "line_items": [{**GOOD_CI["line_items"][0], "amount": 1.5}]}
    assert any("line_items/0/amount" in e for e in validate("commercial_invoice.v1", bad))


def test_bad_date_pattern_rejected():
    assert validate("commercial_invoice.v1", {**GOOD_CI, "issue_date": "05/03/2026"})


def test_enum_rejected():
    assert validate("commercial_invoice.v1", {**GOOD_CI, "incoterms": "XYZ"})


def test_too_many_rows_rejected():
    rows = [GOOD_CI["line_items"][0]] * 201
    assert validate("commercial_invoice.v1", {**GOOD_CI, "line_items": rows})


def test_non_object_rejected():
    assert validate("receipt.v1", ["not", "an", "object"])


def test_get_path():
    assert get_path(GOOD_CI, "seller.name") == "Pacific Trading Ltd."
    assert get_path(GOOD_CI, "buyer.tax_id") is None
    assert get_path(GOOD_CI, "nothing.here") is None
    assert get_path({"seller": None}, "seller.name") is None


def test_json_schema_shape():
    js = json_schema("vn_einvoice.v1")
    assert js["$schema"].endswith("2020-12/schema")
    assert js["properties"]["seller"]["properties"]["tax_id"]["type"] == ["string", "null"]
    assert js["properties"]["line_items"]["items"]["properties"]["tax_rate"]["enum"][-1] is None


def test_ledger_field_descriptions():
    from ledgerline.schemas import json_schema
    props = json_schema("commercial_invoice.v1")["properties"]
    assert "#" in props["invoice_number"]["description"]
    item = props["country_of_origin"]
    assert "alpha-2" in item["description"] and "pattern" not in item


def test_schema_documents_encodings():
    from ledgerline.schemas import json_schema

    s = json_schema("commercial_invoice.v1")["properties"]
    assert "minor units" in s["total"]["description"]
    assert "YYYY-MM-DD" in s["issue_date"]["description"]
    assert "ISO 3166-1 alpha-2" in s["country_of_origin"]["description"]
    assert '"#"' in s["invoice_number"]["description"]
    row = s["line_items"]["items"]["properties"]
    assert "minor units" in row["unit_price"]["description"]
    assert "3 decimals" in row["quantity"]["description"]


def test_receipt_v2_is_v1_plus_a_service_charge():
    v1, v2 = get_schema("receipt.v1"), get_schema("receipt.v2")
    added = [f for f in v2.header if f not in v1.header]
    assert [(f.path, f.type, f.critical) for f in added] == [("service_charge", "amount", False)]
    assert tuple(f for f in v2.header if f.path != "service_charge") == v1.header
    paths = [f.path for f in v2.header]
    assert paths[paths.index("service_charge") - 1:][:3] == ["subtotal", "service_charge",
                                                            "tax_total"]
    assert v2.line == v1.line


def test_service_charge_belongs_to_receipt_v2_only():
    assert validate("receipt.v2", {"service_charge": 5000}) == []
    assert validate("receipt.v2", {"service_charge": None}) == []
    assert validate("receipt.v1", {"service_charge": 5000})
    assert "tax" in json_schema("receipt.v2")["properties"]["service_charge"]["description"]


def test_scale_rule_names_every_whole_unit_currency():
    from ledgerline.schemas import AMOUNT_RULE, CURRENCY_EXP

    whole = [c for c, e in CURRENCY_EXP.items() if e == 0]
    assert whole == ["VND", "IDR", "JPY", "KRW"]
    amount = json_schema("receipt.v1")["properties"]["total"]["description"]
    for text in (AMOUNT_RULE, amount):
        assert "whole units for VND, IDR, JPY and KRW" in text and "hundredths" in text


def test_currency_is_described_as_a_code_and_never_a_guess():
    desc = json_schema("receipt.v1")["properties"]["currency"]["description"]
    assert "three-letter" in desc and "Rp is IDR" in desc and "null" in desc
