"""Today's bill reminders and the status of each calendar occurrence (pure functions)."""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from modules.finances.models import FinItem, ItemKind, MarkStatus
from modules.finances.services.recurrence import occurrences

OVERDUE_DAYS = 30
LOOKAHEAD_DAYS = 60

Status = Literal["paid", "skipped", "overdue", "due", "upcoming"]
Marks = Mapping[tuple[uuid.UUID, date], MarkStatus]


@dataclass(frozen=True)
class Reminder:
    item_id: uuid.UUID
    title: str
    amount: Decimal
    currency: str
    occurs_on: date
    #: Days until the due date: positive ahead of it, 0 on it, negative when overdue.
    days: int


def due_reminders(items: Iterable[FinItem], marks: Marks, today: date) -> list[Reminder]:
    """Unmarked expense occurrences to show today: on each advance day, on the day, and late.

    Ordered by due date, so overdue ones come first, then today's, then the soonest ahead.
    """
    lo, hi = today - timedelta(days=OVERDUE_DAYS), today + timedelta(days=LOOKAHEAD_DAYS)
    out: list[Reminder] = []
    for item in items:
        if item.kind != ItemKind.EXPENSE or item.archived_at is not None:
            continue
        advance = set(item.reminder_days or [])
        for day in occurrences(item.frequency, item.start_date, item.end_date, lo, hi):
            if (item.id, day) in marks:
                continue
            days = (day - today).days
            if days <= 0 or days in advance:
                out.append(Reminder(item.id, item.title, item.amount, item.currency, day, days))
    return sorted(out, key=lambda r: (r.occurs_on, r.title.lower()))


def occurrence_status(
    kind: ItemKind, occurs_on: date, today: date, mark: MarkStatus | None
) -> Status:
    if mark is not None:
        return "paid" if mark == MarkStatus.PAID else "skipped"
    if occurs_on == today:
        return "due"
    if occurs_on < today and kind == ItemKind.EXPENSE:
        return "overdue"
    return "upcoming"
