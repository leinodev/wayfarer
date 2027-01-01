from datetime import UTC, date, datetime

import pytest
import time_machine

from app.core.dates import is_valid_timezone, user_today


@pytest.mark.parametrize(
    ("now", "tz", "expected"),
    [
        (datetime(2026, 10, 12, 23, 30, tzinfo=UTC), "Asia/Tokyo", date(2026, 10, 13)),
        (datetime(2026, 10, 12, 1, 0, tzinfo=UTC), "America/Los_Angeles", date(2026, 10, 11)),
        (datetime(2026, 10, 12, 12, 0, tzinfo=UTC), "UTC", date(2026, 10, 12)),
    ],
)
def test_user_today_uses_local_calendar_date(now: datetime, tz: str, expected: date) -> None:
    assert user_today(tz, now=now) == expected


def test_user_today_defaults_to_current_time() -> None:
    with time_machine.travel(datetime(2026, 3, 1, 23, 59, tzinfo=UTC), tick=False):
        assert user_today("Europe/Berlin") == date(2026, 3, 2)


@pytest.mark.parametrize(
    ("tz", "valid"),
    [("Europe/Berlin", True), ("UTC", True), ("Mars/Olympus", False), ("", False)],
)
def test_is_valid_timezone(tz: str, valid: bool) -> None:
    assert is_valid_timezone(tz) is valid
