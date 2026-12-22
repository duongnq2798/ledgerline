"""Reference baseline (spec §4.2/§9): RapidOCR rows + label rules for digit-heavy fields only.

The rules run on untrusted OCR text, so every pattern is linear-time (no nested or ambiguous
quantifiers) and the input is capped: at most MAX_ROWS rows of MAX_ROW_LEN characters.
"""

from __future__ import annotations

import asyncio
import re
import threading
import unicodedata
from collections import Counter
from collections.abc import Callable
from datetime import date
from typing import Any

from ...schemas import CURRENCY_EXP, validate
from . import Job, MinerOutput

MAX_ROWS = 400
MAX_ROW_LEN = 300
MAX_AMOUNT_LEN = 24

MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december")
NUM = re.compile(r"-?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|-?\d+(?:[.,]\d{1,2})?")
TOTAL = re.compile(r"\btotal\b|amount due|t\w?ng c\w?ng|t\w?ng ti\w?n thanh")
SUBTOTAL = re.compile(r"subtotal|sub-total|t\w?m t\w?nh|c\w?ng ti\w?n h")
TAX = re.compile(r"(?:\bvat|\btax|gtgt)\s*\(\s*\d+\s*%|ti\w?n thu\w? gtgt")
SERVICE = re.compile(r"service charge|ph\w? ph\w?c v\w?")  # receipt.v2 only
TAX_ID = re.compile(r"\b(?:tax code|tax id|vat id|uscc|uen|brn|registration no\.?|ein|mst|"
                    r"ma s\w? ?thu\w?)\s*:\s*([a-z0-9][a-z0-9\-]{5,24})")
INV = (re.compile(r"invoice no\.?\s*:?\s*(#?[a-z0-9][a-z0-9/\-]*)"),
       re.compile(r"receipt no\.?\s*:?\s*(#?[a-z0-9][a-z0-9/\-]*)"),
       re.compile(r"\bs\w? h\w?\s*:\s*(#?[a-z0-9][a-z0-9/\-]*)"),
       re.compile(r"(?:^|\s)s\w?\s*:\s*(\d{1,8})\b"))
_MON3 = tuple(m[:3] for m in MONTHS)
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_VN_DATE = re.compile(r"ng\w?y\s*(\d{1,2})\D{1,10}(\d{1,2})\D{1,10}(\d{4})")
_SLASH = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_LONG = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2}),\s*(\d{4})")
_DMY = re.compile(r"\b(\d{1,2})-(" + "|".join(_MON3) + r")-(\d{4})")
_CCY = re.compile(r"\b(VND|USD|EUR|SGD)\b")


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def group_rows(boxes: Any, txts: Any, tol: float = 0.6) -> list[str]:
    if boxes is None or not txts:
        return []
    items = sorted((float(b[:, 1].mean()), float(b[:, 0].min()),
                    float(b[:, 1].max() - b[:, 1].min()), t) for b, t in zip(boxes, txts))
    rows, cur = [], []
    for it in items:
        if cur and abs(it[0] - sum(c[0] for c in cur) / len(cur)) > tol * max(it[2], 1.0):
            rows.append(cur)
            cur = []
        cur.append(it)
    rows.append(cur)
    return [" ".join(c[3] for c in sorted(r, key=lambda c: c[1])) for r in rows]


def parse_amount(token: str, exp: int) -> int | None:
    t = token.replace(" ", "")
    if len(t) > MAX_AMOUNT_LEN or not re.fullmatch(r"-?[\d.,]*\d", t):
        return None
    neg, t = t.startswith("-"), t.lstrip("-")
    if exp == 0:
        v = int(re.sub(r"\D", "", t))
    else:
        m = re.search(r"[.,](\d+)$", t)
        if m and len(m.group(1)) <= exp:
            whole, frac = t[:m.start()], m.group(1)
        elif m and len(m.group(1)) == 3 and re.search(r"\d[.,]\d{3}$", t):
            whole, frac = t, "0"  # thousands group, not a fraction
        elif m:
            return None  # fraction longer than the currency exponent
        else:
            whole, frac = t, "0"
        v = int(re.sub(r"\D", "", whole) or "0") * 10**exp + int(frac.ljust(exp, "0"))
    return -v if neg else v


def _amount(row: str, exp: int) -> int | None:
    last = None
    for m in NUM.finditer(row):
        if not row.startswith("%", m.end()):
            last = m.group()
    return parse_amount(last, exp) if last is not None else None


def _currency(rows: list[str], schema_id: str) -> str | None:
    seen = Counter(c for r in rows for c in _CCY.findall(r.upper()))
    if seen:
        return seen.most_common(1)[0][0]
    return "VND" if schema_id == "vn_einvoice.v1" else None


def _date(frows: list[str], month_first: bool) -> str | None:
    for r in frows:
        cands = []
        for m in _ISO.finditer(r):
            cands.append((int(m[1]), int(m[2]), int(m[3])))
        for m in _VN_DATE.finditer(r):
            cands.append((int(m[3]), int(m[2]), int(m[1])))
        for m in _SLASH.finditer(r):
            a, b, y = int(m[1]), int(m[2]), int(m[3])
            cands.append((y, a, b) if month_first else (y, b, a))
        for m in _LONG.finditer(r):
            cands.append((int(m[3]), MONTHS.index(m[1]) + 1, int(m[2])))
        for m in _DMY.finditer(r):
            cands.append((int(m[3]), _MON3.index(m[2]) + 1, int(m[1])))
        for y, mo, d in cands:
            try:
                return date(y, mo, d).isoformat()
            except ValueError:
                continue
    return None


def _first(frows: list[str], pats: tuple[re.Pattern[str], ...]) -> str | None:
    for pat in pats:
        for r in frows:
            m = pat.search(r)
            if m:
                return m.group(1).upper()
    return None


def _build(frows: list[str], rows: list[str], schema_id: str, *, amounts: bool) -> dict[str, Any]:
    currency = _currency(rows, schema_id)
    exp = CURRENCY_EXP.get(currency or "", 0 if schema_id == "vn_einvoice.v1" else 2)
    month_first = schema_id.startswith("receipt.") and currency == "USD"
    sub = svc = tax = tot = None
    if amounts:
        sub = next((a for r in frows if SUBTOTAL.search(r)
                    and (a := _amount(r, exp)) is not None), None)
        if schema_id == "receipt.v2":
            svc = next((a for r in frows if SERVICE.search(r)
                        and (a := _amount(r, exp)) is not None), None)
        tax = next((a for r in frows if TAX.search(r)
                    and (a := _amount(r, exp)) is not None), None)
        tot = next((a for r in reversed(frows) if TOTAL.search(r)
                    and (a := _amount(r, exp)) is not None), None)
    parts = None if sub is None or tax is None else sub + (svc or 0) + tax
    if parts is not None and tot is not None and parts != tot:
        sub = svc = tax = tot = None  # amounts disagree: prefer null over confident wrong
    if tot == 0:
        tot = None
    if tax is not None and tot is not None and tax > tot:
        tax = None
    tax_id = _first(frows, (TAX_ID,))
    out: dict[str, Any] = {
        "invoice_number": _first(frows, INV),
        "issue_date": _date(frows, month_first),
        "currency": currency,
        "seller": {"tax_id": tax_id} if tax_id else None,
        "subtotal": sub, "service_charge": svc, "tax_total": tax, "total": tot,
        "arithmetic_consistent": (True if None not in (sub, tax, tot) and parts == tot
                                  else None),
    }
    return {k: v for k, v in out.items() if v is not None}


def extract_from_rows(rows: list[str], schema_id: str) -> dict[str, Any]:
    """Always returns a schema-valid dict (possibly empty) whatever the rows are."""
    rows = [str(r)[:MAX_ROW_LEN] for r in rows[:MAX_ROWS]]
    frows = [fold(r) for r in rows]
    for amounts in (True, False):
        out = _build(frows, rows, schema_id, amounts=amounts)
        if not validate(schema_id, out):
            return out
    return {}


class OcrEngine:
    """Lazy, thread-safe RapidOCR (default bundled PP-OCRv6 small models), built once."""

    def __init__(self) -> None:
        self._eng: Any = None
        self._lock = threading.Lock()

    def __call__(self, image: bytes) -> list[str]:
        with self._lock:
            if self._eng is None:
                from rapidocr import RapidOCR

                self._eng = RapidOCR(params={"Global.log_level": "warning"})
            out = self._eng(image)
        return group_rows(out.boxes, out.txts)


class BaselineBackend:
    name = "baseline"

    def __init__(self, engine: Callable[[bytes], list[str]] | None = None) -> None:
        self._engine = engine or OcrEngine()

    def extract_sync(self, image: bytes, schema_id: str) -> dict[str, Any]:
        return extract_from_rows(self._engine(image), schema_id)

    async def extract(self, job: Job) -> MinerOutput:
        return await asyncio.to_thread(self.extract_sync, job.image, job.schema_id)
