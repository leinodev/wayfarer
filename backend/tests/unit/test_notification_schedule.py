"""When each reminder kind is due: the user's local time, once a day, never in quiet hours."""

from datetime import UTC, datetime, time

from app.models import NotificationPrefs
from app.services.notifications import due_kinds

TOKYO = "Asia/Tokyo"  # UTC+9, no daylight saving: 21:00 there is 12:00 UTC


def prefs(**kw: object) -> NotificationPrefs:
    base: dict[str, object] = {
        "email": True,
        "push": False,
        "times": {"checkin": "21:00"},
        "weekly_day": 6,
        "quiet_start": None,
        "quiet_end": None,
    }
    return NotificationPrefs(**(base | kw))


def at(hour: int, minute: int = 0, day: int = 14) -> datetime:
    """A UTC instant in October 2026 (the 14th is a Wednesday, the 18th a Sunday)."""
    return datetime(2026, 10, day, hour, minute, tzinfo=UTC)


def test_due_once_its_local_time_has_passed() -> None:
    assert due_kinds(prefs(), TOKYO, at(11, 55), sent=set()) == []
    assert due_kinds(prefs(), TOKYO, at(12, 0), sent=set()) == ["checkin"]
    assert due_kinds(prefs(), TOKYO, at(12, 4), sent=set()) == ["checkin"]


def test_not_again_the_same_day() -> None:
    assert due_kinds(prefs(), TOKYO, at(12, 5), sent={"checkin"}) == []


def test_a_late_worker_does_not_send_stale_reminders() -> None:
    assert due_kinds(prefs(), TOKYO, at(13, 55), sent=set()) == ["checkin"]
    assert due_kinds(prefs(), TOKYO, at(14, 0), sent=set()) == []


def test_kinds_without_a_time_are_off() -> None:
    assert due_kinds(prefs(times={}), TOKYO, at(12, 0), sent=set()) == []


def test_quiet_hours_suppress_even_across_midnight() -> None:
    quiet = prefs(quiet_start=time(20, 0), quiet_end=time(7, 0))
    assert due_kinds(quiet, TOKYO, at(12, 0), sent=set()) == []
    same_day = prefs(quiet_start=time(21, 0), quiet_end=time(21, 30))
    assert due_kinds(same_day, TOKYO, at(12, 10), sent=set()) == []
    # After quiet hours end, a reminder still inside its catch-up window goes out.
    assert due_kinds(same_day, TOKYO, at(12, 35), sent=set()) == ["checkin"]


def test_weekly_review_only_on_its_day() -> None:
    weekly = prefs(times={"weekly": "18:00"}, weekly_day=6)  # Sunday 18:00 Tokyo = 09:00 UTC
    assert due_kinds(weekly, TOKYO, at(9, 0, day=17), sent=set()) == []  # Saturday
    assert due_kinds(weekly, TOKYO, at(9, 0, day=18), sent=set()) == ["weekly"]


def test_several_kinds_in_a_stable_order() -> None:
    both = prefs(times={"habits": "08:00", "checkin": "08:00", "finances.bills": "08:00"})
    assert due_kinds(both, TOKYO, at(23, 0, day=13), sent=set()) == [
        "checkin",
        "finances.bills",
        "habits",
    ]


def test_the_local_date_follows_the_users_timezone() -> None:
    # 23:30 UTC on the 13th is already the 14th in Tokyo (08:30): a 08:00 reminder is due.
    morning = prefs(times={"habits": "08:00"})
    assert due_kinds(morning, TOKYO, at(23, 30, day=13), sent=set()) == ["habits"]
    assert due_kinds(morning, "UTC", at(23, 30, day=13), sent=set()) == []
