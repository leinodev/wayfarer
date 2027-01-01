"""When items fall due, what they cost per month, and which dates each graph window covers."""

import calendar
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from modules.finances.models import Frequency

Window = Literal["regular", "year", "6m", "3m", "1m", "2w", "week", "today"]
WINDOWS: tuple[Window, ...] = ("regular", "year", "6m", "3m", "1m", "2w", "week", "today")

MAX_OCCURRENCES = 1000
_DAY_STEPS = {Frequency.WEEKLY: 7, Frequency.BIWEEKLY: 14}
_MONTH_STEPS = {
    Frequency.MONTHLY: 1,
    Frequency.QUARTERLY: 3,
    Frequency.SEMIANNUAL: 6,
    Frequency.ANNUAL: 12,
}
_PER_MONTH = {
    Frequency.WEEKLY: Decimal(52) / 12,
    Frequency.BIWEEKLY: Decimal(26) / 12,
    Frequency.MONTHLY: Decimal(1),
    Frequency.QUARTERLY: Decimal(1) / 3,
    Frequency.SEMIANNUAL: Decimal(1) / 6,
    Frequency.ANNUAL: Decimal(1) / 12,
}
CENT = Decimal("0.01")


def add_months(day: date, months: int, anchor_day: int | None = None) -> date:
    """`day` moved by whole months, keeping `anchor_day` (default: day.day) where it exists."""
    year, month = divmod(day.month - 1 + months, 12)
    year, month = day.year + year, month + 1
    return date(year, month, min(anchor_day or day.day, calendar.monthrange(year, month)[1]))


def occurrences(
    freq: Frequency,
    start: date,
    end: date | None,
    lo: date,
    hi: date,
    cap: int = MAX_OCCURRENCES,
) -> list[date]:
    """Due dates in [lo, hi] (inclusive) of an item starting on `start` and ending on `end`.

    Month-based schedules are counted from the anchor month, so a 31st stays the 31st wherever
    the month has one. The first date in range is computed, never found by walking from `start`.
    """
    first, last = max(lo, start), min(hi, end) if end else hi
    if first > last:
        return []
    if freq == Frequency.ONCE:
        return [start] if first <= start <= last else []
    out: list[date] = []
    if freq in _DAY_STEPS:
        step = _DAY_STEPS[freq]
        k = -(-(first - start).days // step)  # ceiling division
        day = start + timedelta(days=k * step)
        while day <= last and len(out) < cap:
            out.append(day)
            day += timedelta(days=step)
        return out
    step = _MONTH_STEPS[freq]
    months = (first.year - start.year) * 12 + first.month - start.month
    k = max(0, months // step * step)
    while len(out) < cap:
        day = add_months(start, k, start.day)
        if day > last:
            break
        if day >= first:
            out.append(day)
        k += step
    return out


def monthly_equivalent(amount: Decimal, freq: Frequency) -> Decimal:
    if freq == Frequency.ONCE:
        raise ValueError("one-time items have no monthly equivalent")
    return (amount * _PER_MONTH[freq]).quantize(CENT, rounding=ROUND_HALF_UP)


def window_range(window: Window, today: date) -> tuple[date, date] | None:
    """Inclusive dates a window covers; None for "regular" (recurring items, per month)."""
    months = {"6m": 6, "3m": 3, "1m": 1}
    if window == "regular":
        return None
    if window == "year":
        return today - timedelta(days=364), today
    if window in months:
        return add_months(today, -months[window]) + timedelta(days=1), today
    if window == "2w":
        return today - timedelta(days=13), today
    if window == "week":
        monday = today - timedelta(days=today.weekday())
        return monday, monday + timedelta(days=6)
    return today, today
