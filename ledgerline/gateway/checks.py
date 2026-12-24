"""Checks a reader can do on an answer without knowing the truth: do its own numbers agree?

Computed by the gateway from the miner's result, so a miner cannot claim them. A pass does not
prove a value was read correctly, and a fail can be the document's own mistake or a price list
that already includes tax: it says where a person should look first.
"""

from __future__ import annotations

import datetime as dt
from fractions import Fraction
from typing import Any

PASS, FAIL, SKIP = "pass", "fail", "not_checkable"


def _row(name: str, status: str, detail: str) -> dict[str, Any]:
    return {"check": name, "status": status, "detail": detail}


def _equal(name: str, got: int, want: int, what: str, printed: str) -> dict[str, Any]:
    """`computed` and `printed` are the two amounts compared, in minor units."""
    if got == want:
        row = _row(name, PASS, f"{what} = {printed}")
    else:
        row = _row(name, FAIL, f"{what} is {got}, but {printed} is {want}")
    return {**row, "computed": got, "printed": want}


def _products(rows: list[dict[str, Any]]) -> dict[str, Any]:
    name, bad, seen = "row_amounts", [], 0
    for i, r in enumerate(rows, 1):
        q, p, a = r.get("quantity"), r.get("unit_price"), r.get("amount")
        if q is None or p is None or a is None:
            continue
        seen += 1
        if abs(Fraction(str(q)) * p - a) > 1:  # one minor unit: the document's own rounding
            bad.append(i)
    if bad:
        rows_s = ", ".join(map(str, bad[:10])) + (", ..." if len(bad) > 10 else "")
        return {**_row(name, FAIL, f"quantity x unit_price is not amount in row {rows_s}"),
                "rows": bad}
    if not seen:
        return _row(name, SKIP, "no row has a quantity, a unit_price and an amount")
    return _row(name, PASS, f"quantity x unit_price = amount in {seen} of {len(rows)} rows")


def check_result(result: dict[str, Any]) -> list[dict[str, Any]]:
    """The checks for one schema-valid result, amounts in minor units, always in this order."""
    rows = result.get("line_items") or []
    subtotal, tax, total = (result.get(k) for k in ("subtotal", "tax_total", "total"))
    service = result.get("service_charge")
    out = [_products(rows)]

    amounts = [r.get("amount") for r in rows]
    if not amounts or None in amounts or subtotal is None:
        out.append(_row("rows_to_subtotal", SKIP, "a row amount or the subtotal is missing"))
    else:
        out.append(_equal("rows_to_subtotal", sum(amounts), subtotal, "the sum of the rows",
                          "subtotal"))

    if subtotal is None or tax is None or total is None:
        out.append(_row("subtotal_to_total", SKIP, "subtotal, tax_total or total is missing"))
    else:
        what = "subtotal + tax_total" + (" + service_charge" if service is not None else "")
        out.append(_equal("subtotal_to_total", subtotal + tax + (service or 0), total, what,
                          "total"))

    date = result.get("issue_date")
    if date is None:
        out.append(_row("issue_date", SKIP, "no issue_date"))
    else:
        try:
            dt.date.fromisoformat(date)
            out.append(_row("issue_date", PASS, "a real calendar date"))
        except ValueError:
            out.append(_row("issue_date", FAIL, "not a real calendar date"))
    return out
