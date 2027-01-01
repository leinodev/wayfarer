"""Occurrence dates, monthly equivalents and the graph's time windows (pure functions)."""

import time
from datetime import date
from decimal import Decimal

import pytest

from modules.finances.models import Frequency
from modules.finances.services.recurrence import (
    WINDOWS,
    monthly_equivalent,
    occurrences,
    window_range,
)

D = date
WIDE = (D(2000, 1, 1), D(2100, 1, 1))


def test_monthly_keeps_the_anchor_day_and_clamps_short_months() -> None:
    got = occurrences(Frequency.MONTHLY, D(2026, 1, 31), None, D(2026, 1, 1), D(2026, 4, 30))
    assert got == [D(2026, 1, 31), D(2026, 2, 28), D(2026, 3, 31), D(2026, 4, 30)]


def test_monthly_uses_the_leap_day() -> None:
    got = occurrences(Frequency.MONTHLY, D(2028, 1, 30), None, D(2028, 2, 1), D(2028, 2, 29))
    assert got == [D(2028, 2, 29)]


def test_annual_from_a_leap_day() -> None:
    got = occurrences(Frequency.ANNUAL, D(2028, 2, 29), None, D(2029, 1, 1), D(2032, 12, 31))
    assert got == [D(2029, 2, 28), D(2030, 2, 28), D(2031, 2, 28), D(2032, 2, 29)]


@pytest.mark.parametrize(
    ("freq", "expected"),
    [
        (Frequency.WEEKLY, [D(2026, 3, 2), D(2026, 3, 9), D(2026, 3, 16), D(2026, 3, 23)]),
        (Frequency.BIWEEKLY, [D(2026, 3, 2), D(2026, 3, 16)]),
        (Frequency.QUARTERLY, [D(2026, 3, 2)]),
    ],
)
def test_fixed_steps(freq: Frequency, expected: list[date]) -> None:
    assert occurrences(freq, D(2026, 3, 2), None, D(2026, 3, 1), D(2026, 3, 29)) == expected


def test_quarterly_and_semiannual() -> None:
    lo, hi = D(2026, 1, 1), D(2026, 12, 31)
    assert occurrences(Frequency.QUARTERLY, D(2025, 11, 15), None, lo, hi) == [
        D(2026, 2, 15),
        D(2026, 5, 15),
        D(2026, 8, 15),
        D(2026, 11, 15),
    ]
    assert occurrences(Frequency.SEMIANNUAL, D(2025, 11, 15), None, lo, hi) == [
        D(2026, 5, 15),
        D(2026, 11, 15),
    ]


def test_end_date_is_inclusive() -> None:
    got = occurrences(Frequency.MONTHLY, D(2026, 1, 10), D(2026, 3, 10), *WIDE)
    assert got == [D(2026, 1, 10), D(2026, 2, 10), D(2026, 3, 10)]


def test_nothing_before_the_start() -> None:
    assert occurrences(Frequency.WEEKLY, D(2026, 6, 1), None, D(2026, 1, 1), D(2026, 5, 31)) == []


def test_once() -> None:
    assert occurrences(Frequency.ONCE, D(2026, 6, 1), None, *WIDE) == [D(2026, 6, 1)]
    assert occurrences(Frequency.ONCE, D(2026, 6, 1), None, D(2026, 6, 2), D(2026, 7, 1)) == []


def test_cap_limits_the_result() -> None:
    assert len(occurrences(Frequency.WEEKLY, D(2000, 1, 3), None, *WIDE, cap=10)) == 10


def test_an_old_item_in_a_narrow_window_is_computed_not_iterated() -> None:
    started = time.perf_counter()
    for freq in (Frequency.WEEKLY, Frequency.MONTHLY, Frequency.ANNUAL):
        occurrences(freq, D(1900, 1, 1), None, D(2026, 12, 7), D(2026, 12, 13))
    got = occurrences(Frequency.WEEKLY, D(2000, 1, 3), None, D(2026, 12, 7), D(2026, 12, 13))
    assert got == [D(2026, 12, 7)]  # 2000-01-03 and 2026-12-07 are both Mondays
    assert time.perf_counter() - started < 0.05


@pytest.mark.parametrize(
    ("freq", "amount", "expected"),
    [
        (Frequency.WEEKLY, "52", "225.33"),
        (Frequency.BIWEEKLY, "100", "216.67"),
        (Frequency.MONTHLY, "900", "900.00"),
        (Frequency.QUARTERLY, "120", "40.00"),
        (Frequency.SEMIANNUAL, "600", "100.00"),
        (Frequency.ANNUAL, "1200", "100.00"),
    ],
)
def test_monthly_equivalent(freq: Frequency, amount: str, expected: str) -> None:
    assert monthly_equivalent(Decimal(amount), freq) == Decimal(expected)


def test_one_time_items_have_no_monthly_equivalent() -> None:
    with pytest.raises(ValueError, match="one-time"):
        monthly_equivalent(Decimal("10"), Frequency.ONCE)


TODAY = D(2026, 12, 10)  # a Thursday


@pytest.mark.parametrize(
    ("window", "expected"),
    [
        ("regular", None),
        ("year", (D(2025, 12, 11), TODAY)),
        ("6m", (D(2026, 6, 11), TODAY)),
        ("3m", (D(2026, 9, 11), TODAY)),
        ("1m", (D(2026, 11, 11), TODAY)),
        ("2w", (D(2026, 11, 27), TODAY)),
        ("week", (D(2026, 12, 7), D(2026, 12, 13))),
        ("today", (TODAY, TODAY)),
    ],
)
def test_window_ranges(window: str, expected: tuple[date, date] | None) -> None:
    assert window_range(window, TODAY) == expected  # type: ignore[arg-type]


def test_month_windows_clamp_at_month_ends() -> None:
    assert window_range("1m", D(2026, 3, 31)) == (D(2026, 3, 1), D(2026, 3, 31))
    assert window_range("6m", D(2026, 8, 31)) == (D(2026, 3, 1), D(2026, 8, 31))


def test_windows_are_listed_in_order() -> None:
    assert WINDOWS == ("regular", "year", "6m", "3m", "1m", "2w", "week", "today")
