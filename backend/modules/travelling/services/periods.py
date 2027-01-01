"""Period windows for the globe. Past spans end today; next spans start today."""

import calendar
from datetime import date, timedelta
from typing import Literal, get_args

Period = Literal[
    "past_year", "past_6m", "past_3m", "past_1m", "past_2w", "past_week",
    "next_week", "next_2w", "next_1m", "next_3m", "next_6m", "next_year",
    "all",
]  # fmt: skip
PERIODS: tuple[Period, ...] = get_args(Period)

_MONTHS = {"year": 12, "6m": 6, "3m": 3, "1m": 1}
_DAYS = {"2w": 14, "week": 7}


def add_months(day: date, months: int) -> date:
    """`day` moved by whole months, clamped to the target month's length (31 Mar - 1m = 28 Feb)."""
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    last = calendar.monthrange(year, month + 1)[1]
    return date(year, month + 1, min(day.day, last))


def window_range(period: Period, today: date) -> tuple[date | None, date | None]:
    """The inclusive date range a period covers; `all` is unbounded on both sides."""
    if period == "all":
        return None, None
    direction, span = period.split("_", 1)
    sign = -1 if direction == "past" else 1
    if span in _MONTHS:
        other = add_months(today, sign * _MONTHS[span])
    else:
        other = today + timedelta(days=sign * _DAYS[span])
    return (other, today) if sign < 0 else (today, other)
