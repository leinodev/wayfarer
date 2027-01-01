"""The "Bills due" reminder this module adds to notification settings."""

import uuid
from datetime import date, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.reminders import ReminderContent, ReminderKind
from modules.finances.models import FinItem, FinOccurrenceMark
from modules.finances.services.reminders import LOOKAHEAD_DAYS, OVERDUE_DAYS, due_reminders


def _when(days: int) -> str:
    if days == 0:
        return "due today"
    if days < 0:
        return f"overdue by {-days} day{'' if days == -1 else 's'}"
    return f"due in {days} day{'' if days == 1 else 's'}"


def bills_due(db: Session, user_id: uuid.UUID, today: date) -> ReminderContent | None:
    lo, hi = today - timedelta(days=OVERDUE_DAYS), today + timedelta(days=LOOKAHEAD_DAYS)
    items = list(
        db.scalars(
            select(FinItem).where(
                FinItem.user_id == user_id,
                FinItem.archived_at.is_(None),
                FinItem.start_date <= hi,
                or_(FinItem.end_date.is_(None), FinItem.end_date >= lo),
            )
        )
    )
    if not items:
        return None
    marks = {
        (m.item_id, m.occurs_on): m.status
        for m in db.scalars(
            select(FinOccurrenceMark).where(
                FinOccurrenceMark.item_id.in_([i.id for i in items]),
                FinOccurrenceMark.occurs_on.between(lo, hi),
            )
        )
    }
    reminders = due_reminders(items, marks, today)
    if not reminders:
        return None
    n = len(reminders)
    noun = "bill" if n == 1 else "bills"
    return ReminderContent(
        heading=f"{n} {noun} due",
        intro=f"You have {n} {noun} to pay or mark as paid.",
        push_body="Open Wayfarer to mark them paid.",
        path="/finances",
        lines=tuple(f"{r.title}: {r.amount} {r.currency}, {_when(r.days)}" for r in reminders),
    )


REMINDERS = {"bills": ReminderKind(label="Bills due", build=bills_due)}
