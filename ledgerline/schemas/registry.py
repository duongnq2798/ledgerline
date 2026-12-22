"""Field-level schema definitions: the single source of truth for gen, score and miners."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from typing import Any, Literal

from jsonschema import Draft202012Validator

FieldType = Literal["amount", "quantity", "date", "id", "enum", "text", "bool"]

INCOTERMS = ("EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP")
PAYMENT_METHODS = ("cash", "card", "bank_transfer", "e_wallet")
VN_TAX_RATES = ("0", "5", "8", "10", "KCT", "KKKNT")
# Minor-unit exponent per currency; any currency not listed has 2. IDR is 0 here although ISO 4217
# says 2: rupiah is priced and read in whole units.
CURRENCY_EXP = {"VND": 0, "IDR": 0, "JPY": 0, "KRW": 0, "USD": 2, "EUR": 2, "SGD": 2}
# The one scale rule for every amount (docs/API.md, Amounts): schema descriptions, miner prompt.
AMOUNT_RULE = (
    "Amounts are JSON integers in minor units, scaled by the document's currency: whole units for "
    "VND, IDR, JPY and KRW; hundredths for every other currency. A printed \",00\" or \".00\" on a "
    "whole-unit currency is dropped; other decimals are rounded half up. If the document prints no "
    "currency, use hundredths when its amounts print two decimals, whole units otherwise.")
MAX_ROWS = 200
MAX_STR = 1024


@dataclass(frozen=True)
class FieldSpec:
    path: str
    type: FieldType
    critical: bool = False
    enum: tuple[str, ...] = ()
    casefold: bool = False


@dataclass(frozen=True)
class SchemaSpec:
    schema_id: str
    header: tuple[FieldSpec, ...]
    line: tuple[FieldSpec, ...]


def _party(prefix: str) -> tuple[FieldSpec, ...]:
    return (
        FieldSpec(f"{prefix}.name", "text", casefold=True),
        FieldSpec(f"{prefix}.tax_id", "id", critical=(prefix == "seller")),
        FieldSpec(f"{prefix}.address", "text"),
    )


_DOC_ID = (
    FieldSpec("invoice_number", "id", critical=True),
    FieldSpec("issue_date", "date", critical=True),
    FieldSpec("currency", "id"),
)
_TOTALS = (
    FieldSpec("subtotal", "amount"),
    FieldSpec("tax_total", "amount", critical=True),
    FieldSpec("total", "amount", critical=True),
    FieldSpec("arithmetic_consistent", "bool"),
)

_RECEIPT_LINE = (
    FieldSpec("description", "text"),
    FieldSpec("quantity", "quantity"),
    FieldSpec("unit_price", "amount"),
    FieldSpec("amount", "amount"),
)
_RECEIPT_TOP = (
    _DOC_ID + _party("seller") + (FieldSpec("payment_method", "enum", enum=PAYMENT_METHODS),)
)

_SCHEMAS: dict[str, SchemaSpec] = {
    "commercial_invoice.v1": SchemaSpec(
        "commercial_invoice.v1",
        header=_DOC_ID
        + _party("seller")
        + _party("buyer")
        + (
            FieldSpec("incoterms", "enum", enum=INCOTERMS),
            FieldSpec("port_of_loading", "text"),
            FieldSpec("port_of_discharge", "text"),
            FieldSpec("country_of_origin", "id"),
        )
        + _TOTALS,
        line=(
            FieldSpec("description", "text"),
            FieldSpec("hs_code", "id"),
            FieldSpec("quantity", "quantity"),
            FieldSpec("unit_price", "amount"),
            FieldSpec("amount", "amount"),
        ),
    ),
    "receipt.v1": SchemaSpec(
        "receipt.v1",
        header=_RECEIPT_TOP + _TOTALS,
        line=_RECEIPT_LINE,
    ),
    # receipt.v1 plus the charge a seller adds for service (formula v6-service-charge).
    "receipt.v2": SchemaSpec(
        "receipt.v2",
        header=_RECEIPT_TOP + (_TOTALS[0], FieldSpec("service_charge", "amount"), *_TOTALS[1:]),
        line=_RECEIPT_LINE,
    ),
    "vn_einvoice.v1": SchemaSpec(
        "vn_einvoice.v1",
        header=(FieldSpec("ky_hieu", "id"),)
        + _DOC_ID
        + (FieldSpec("ma_cqt", "id"),)
        + _party("seller")
        + _party("buyer")
        + _TOTALS,
        line=(
            FieldSpec("description", "text"),
            FieldSpec("unit", "text"),
            FieldSpec("quantity", "quantity"),
            FieldSpec("unit_price", "amount"),
            FieldSpec("amount", "amount"),
            FieldSpec("tax_rate", "enum", enum=VN_TAX_RATES),
        ),
    ),
}
# Accepted on the wire, newest receipt first. Rounds draw from gen/round.py FAMILIES, not this.
SCHEMA_IDS: tuple[str, ...] = ("commercial_invoice.v1", "receipt.v2", "receipt.v1",
                               "vn_einvoice.v1")


def get_schema(schema_id: str) -> SchemaSpec:
    return _SCHEMAS[schema_id]


_TYPE_SCHEMA: dict[str, dict[str, Any]] = {
    "amount": {"type": ["integer", "null"]},
    "quantity": {"type": ["number", "null"]},
    "date": {"type": ["string", "null"], "pattern": r"^\d{4}-\d{2}-\d{2}$"},
    "id": {"type": ["string", "null"], "maxLength": MAX_STR},
    "text": {"type": ["string", "null"], "maxLength": MAX_STR},
    "bool": {"type": ["boolean", "null"]},
}


_DESCRIPTIONS: dict[str, str] = {
    "country_of_origin": ('ISO 3166-1 alpha-2 code, e.g. "VN", even though the document prints '
                          "the country name."),
    "currency": ("ISO 4217 three-letter code: Rp is IDR, đ is VND, € is EUR, a bare $ is USD "
                 "unless the document names another dollar. null if the document prints none; "
                 "never guess it."),
    "service_charge": ("A charge for service that the seller adds to the bill, an added gratuity "
                       "included; never part of tax_total. null if none is printed. A tip the "
                       "customer writes in is not a service charge. In minor units, as every "
                       "amount."),
    "invoice_number": 'Copy exactly as printed; a leading "#" is ignored by scoring.',
}


_TYPE_DESCRIPTIONS: dict[str, str] = {
    "amount": ("JSON integer in minor units: whole units for VND, IDR, JPY and KRW, hundredths "
               "for every other currency. A float or a string invalidates the document."),
    "quantity": "JSON number with at most 3 decimals.",
    "date": "ISO date YYYY-MM-DD.",
    "id": "Copy as printed; scoring trims, uppercases and maps confusables (O/0, I/1).",
}


def _prop(f: FieldSpec) -> dict[str, Any]:
    if f.type == "enum":
        return {"enum": [*f.enum, None]}
    node = dict(_TYPE_SCHEMA[f.type])
    desc = _DESCRIPTIONS.get(f.path) or _TYPE_DESCRIPTIONS.get(f.type)
    if desc:
        node["description"] = desc
    return node


@cache
def _json_schema_cached(schema_id: str) -> dict[str, Any]:
    spec = get_schema(schema_id)
    root: dict[str, Any] = {"type": "object", "additionalProperties": False, "properties": {}}
    for f in spec.header:
        node = root
        *parents, leaf = f.path.split(".")
        for p in parents:
            node = node["properties"].setdefault(
                p, {"type": ["object", "null"], "additionalProperties": False, "properties": {}}
            )
        node["properties"][leaf] = _prop(f)
    root["properties"]["line_items"] = {
        "type": ["array", "null"],
        "maxItems": MAX_ROWS,
        "items": {
            "type": "object",
            "additionalProperties": False,
            "properties": {f.path: _prop(f) for f in spec.line},
        },
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"urn:ledgerline:schema:{schema_id}",
        **root,
    }


def json_schema(schema_id: str) -> dict[str, Any]:
    import copy

    return copy.deepcopy(_json_schema_cached(schema_id))


@cache
def _validator(schema_id: str) -> Draft202012Validator:
    return Draft202012Validator(_json_schema_cached(schema_id))


def get_path(obj: Any, path: str) -> Any:
    node = obj
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _strict(f: FieldSpec, value: Any, where: str) -> list[str]:
    if value is None:
        return []
    if f.type == "amount" and (isinstance(value, bool) or not isinstance(value, int)):
        return [f"{where}: amount must be a JSON integer in minor units"]
    if f.type == "quantity" and (isinstance(value, bool) or not isinstance(value, (int, float))):
        return [f"{where}: quantity must be a JSON number"]
    return []


def validate(schema_id: str, obj: Any) -> list[str]:
    spec = get_schema(schema_id)
    errors = [
        f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
        for e in _validator(schema_id).iter_errors(obj)
    ]
    if errors:
        return errors
    for f in spec.header:
        errors += _strict(f, get_path(obj, f.path), f.path)
    for i, row in enumerate(obj.get("line_items") or []):
        for f in spec.line:
            errors += _strict(f, row.get(f.path), f"line_items/{i}/{f.path}")
    return errors
