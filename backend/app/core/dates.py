from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo, available_timezones


@lru_cache(maxsize=1)
def _timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def is_valid_timezone(tz: str) -> bool:
    return tz in _timezones()


def user_today(tz: str, now: datetime | None = None) -> date:
    """The calendar date in the user's timezone. Never use date.today() for user data."""
    current = now or datetime.now(UTC)
    return current.astimezone(ZoneInfo(tz)).date()


DEFAULT_RANGE_DAYS = 90


def resolve_range(start: date | None, end: date | None, today: date) -> tuple[date, date]:
    """Inclusive (start, end) for list endpoints; defaults to the last 90 days.
    Raises ValueError when the range is inverted."""
    end = end or today
    start = start or end - timedelta(days=DEFAULT_RANGE_DAYS - 1)
    if start > end:
        raise ValueError("'from' must not be after 'to'")
    return start, end
