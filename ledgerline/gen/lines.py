from __future__ import annotations

from .prng import Stream


def line_amount(q_milli: int, unit_price: int) -> int:
    """quantity (in thousandths) x unit price, rounded half-up to whole minor units."""
    return (q_milli * unit_price + 500) // 1000


def pct(amount: int, rate_pct: int) -> int:
    return (amount * rate_pct + 50) // 100


def defect_delta(s: Stream, total: int) -> int:
    """A non-zero printing error for defective documents; never makes the total negative."""
    step = max(1, total // 100)
    delta = step * s.randint(1, 9)
    if s.chance(0.5) and total - delta >= 0:
        return -delta
    return delta
