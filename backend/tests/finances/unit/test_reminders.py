"""Which expense occurrences show on Today, and the status of every calendar occurrence."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from modules.finances.models import FinItem, Frequency, ItemKind, MarkStatus
from modules.finances.services.reminders import due_reminders, occurrence_status

DUE = date(2026, 6, 15)


def item(**kw: Any) -> FinItem:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        "kind": ItemKind.EXPENSE,
        "title": "Rent",
        "amount": Decimal("900"),
        "currency": "EUR",
        "frequency": Frequency.ONCE,
        "start_date": DUE,
        "end_date": None,
        "reminder_days": [10, 5, 3],
        "archived_at": None,
    }
    return FinItem(**(defaults | kw))


def days_shown(
    it: FinItem, marks: dict[tuple[uuid.UUID, date], MarkStatus] | None = None
) -> list[int]:
    """Offsets from the due date (today - due) on which the item shows a reminder."""
    shown = []
    for offset in range(-70, 40):
        today = DUE + timedelta(days=offset)
        if due_reminders([it], marks or {}, today):
            shown.append(offset)
    return shown


def test_advance_days_due_day_and_thirty_overdue_days() -> None:
    assert days_shown(item()) == [-10, -5, -3, *range(0, 31)]


def test_reminder_reports_days_until_due() -> None:
    [r] = due_reminders([item()], {}, DUE - timedelta(days=5))
    assert (r.occurs_on, r.days) == (DUE, 5)
    [r] = due_reminders([item()], {}, DUE + timedelta(days=2))
    assert r.days == -2


@pytest.mark.parametrize("status", list(MarkStatus))
def test_marked_occurrences_are_hidden(status: MarkStatus) -> None:
    it = item()
    assert days_shown(it, {(it.id, DUE): status}) == []


def test_incomes_and_archived_items_never_remind() -> None:
    assert days_shown(item(kind=ItemKind.INCOME)) == []
    assert days_shown(item(archived_at=datetime(2026, 1, 1, tzinfo=UTC))) == []


def test_recurring_items_remind_for_each_occurrence_in_order() -> None:
    it = item(frequency=Frequency.WEEKLY, start_date=date(2026, 6, 1), reminder_days=[1])
    reminders = due_reminders([it], {}, date(2026, 6, 14))
    # Overdue first (oldest first), then due today, then tomorrow's.
    assert [r.occurs_on for r in reminders] == [
        date(2026, 6, 1),
        date(2026, 6, 8),
        date(2026, 6, 15),
    ]
    assert [r.days for r in reminders] == [-13, -6, 1]


def test_order_across_items() -> None:
    later = item(title="Later", start_date=date(2026, 6, 20), reminder_days=[5])
    today = item(title="Today", start_date=date(2026, 6, 15))
    late = item(title="Late", start_date=date(2026, 6, 10))
    titles = [r.title for r in due_reminders([later, today, late], {}, date(2026, 6, 15))]
    assert titles == ["Late", "Today", "Later"]


@pytest.mark.parametrize(
    ("kind", "occurs_on", "mark", "expected"),
    [
        (ItemKind.EXPENSE, date(2026, 6, 14), None, "overdue"),
        (ItemKind.EXPENSE, date(2026, 6, 15), None, "due"),
        (ItemKind.EXPENSE, date(2026, 6, 16), None, "upcoming"),
        (ItemKind.EXPENSE, date(2026, 6, 14), MarkStatus.PAID, "paid"),
        (ItemKind.EXPENSE, date(2026, 6, 16), MarkStatus.SKIPPED, "skipped"),
        (ItemKind.INCOME, date(2026, 6, 14), None, "upcoming"),
        (ItemKind.INCOME, date(2026, 6, 15), None, "due"),
        (ItemKind.INCOME, date(2026, 6, 14), MarkStatus.PAID, "paid"),
    ],
)
def test_occurrence_status(
    kind: ItemKind, occurs_on: date, mark: MarkStatus | None, expected: str
) -> None:
    assert occurrence_status(kind, occurs_on, date(2026, 6, 15), mark) == expected
