"""Period windows: past spans end today, next spans start today; months clamp the day."""

from datetime import date

import pytest

from modules.travelling.services.periods import PERIODS, window_range

TODAY = date(2027, 3, 31)


@pytest.mark.parametrize(
    ("period", "expected"),
    [
        ("past_year", (date(2026, 3, 31), TODAY)),
        ("past_6m", (date(2026, 9, 30), TODAY)),
        ("past_3m", (date(2026, 12, 31), TODAY)),
        ("past_1m", (date(2027, 2, 28), TODAY)),
        ("past_2w", (date(2027, 3, 17), TODAY)),
        ("past_week", (date(2027, 3, 24), TODAY)),
        ("next_week", (TODAY, date(2027, 4, 7))),
        ("next_2w", (TODAY, date(2027, 4, 14))),
        ("next_1m", (TODAY, date(2027, 4, 30))),
        ("next_3m", (TODAY, date(2027, 6, 30))),
        ("next_6m", (TODAY, date(2027, 9, 30))),
        ("next_year", (TODAY, date(2028, 3, 31))),
        ("all", (None, None)),
    ],
)
def test_window_range(period: str, expected: tuple[date | None, date | None]) -> None:
    assert window_range(period, TODAY) == expected  # type: ignore[arg-type]


def test_every_period_is_covered() -> None:
    assert len(PERIODS) == 13


def test_leap_year_clamp() -> None:
    assert window_range("past_1m", date(2028, 3, 31)) == (date(2028, 2, 29), date(2028, 3, 31))
    assert window_range("past_year", date(2028, 2, 29)) == (date(2027, 2, 28), date(2028, 2, 29))
