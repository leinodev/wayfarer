"""Paid/skipped marks on occurrences, the calendar layer, and Today's reminders."""

import logging
import uuid
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import or_, select

from app.api.deps import DbDep, UserDep, calendar_range
from app.core.errors import ValidationAppError
from modules.finances.deps import FinSettingsDep, FxDep
from modules.finances.models import FinItem, FinOccurrenceMark
from modules.finances.repositories import FinItemRepo
from modules.finances.schemas import (
    FinCalendarEntryOut,
    FinOccurrenceIn,
    FinOccurrenceOut,
    FinReminderOut,
)
from modules.finances.services.recurrence import occurrences
from modules.finances.services.reminders import (
    LOOKAHEAD_DAYS,
    OVERDUE_DAYS,
    due_reminders,
    occurrence_status,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/finances", tags=["finances"])

FromQuery = Annotated[date, Query(alias="from")]
ToQuery = Annotated[date, Query(alias="to")]


def _active_items(db: DbDep, user: UserDep, lo: date, hi: date) -> list[FinItem]:
    return list(
        db.scalars(
            select(FinItem).where(
                FinItem.user_id == user.id,
                FinItem.archived_at.is_(None),
                FinItem.start_date <= hi,
                or_(FinItem.end_date.is_(None), FinItem.end_date >= lo),
            )
        )
    )


def _marks(
    db: DbDep, items: list[FinItem], lo: date, hi: date
) -> dict[tuple[uuid.UUID, date], FinOccurrenceMark]:
    if not items:
        return {}
    rows = db.scalars(
        select(FinOccurrenceMark).where(
            FinOccurrenceMark.item_id.in_([i.id for i in items]),
            FinOccurrenceMark.occurs_on.between(lo, hi),
        )
    )
    return {(m.item_id, m.occurs_on): m for m in rows}


@router.put("/items/{item_id}/occurrences/{occurs_on}", response_model=FinOccurrenceOut)
def mark_occurrence(
    item_id: uuid.UUID, occurs_on: date, body: FinOccurrenceIn, db: DbDep, user: UserDep
) -> FinOccurrenceOut:
    item = FinItemRepo(db, user.id).get(item_id)
    if not occurrences(item.frequency, item.start_date, item.end_date, occurs_on, occurs_on):
        detail = {
            "loc": ["path", "occurs_on"],
            "msg": "This item is not due on that day",
            "type": "value_error",
        }
        raise ValidationAppError("Invalid occurrence", details=[detail])
    mark = db.scalar(
        select(FinOccurrenceMark).where(
            FinOccurrenceMark.item_id == item.id, FinOccurrenceMark.occurs_on == occurs_on
        )
    )
    if mark is None:
        mark = FinOccurrenceMark(user_id=user.id, item_id=item.id, occurs_on=occurs_on)
        db.add(mark)
    mark.status, mark.actual_amount = body.status, body.actual_amount
    db.flush()
    logger.info("fin_occurrence_marked", extra={"item_id": str(item.id)})
    return FinOccurrenceOut.model_validate(mark)


@router.delete("/items/{item_id}/occurrences/{occurs_on}", status_code=204)
def unmark_occurrence(item_id: uuid.UUID, occurs_on: date, db: DbDep, user: UserDep) -> None:
    item = FinItemRepo(db, user.id).get(item_id)
    mark = db.scalar(
        select(FinOccurrenceMark).where(
            FinOccurrenceMark.item_id == item.id, FinOccurrenceMark.occurs_on == occurs_on
        )
    )
    if mark is not None:
        db.delete(mark)
        db.flush()


@router.get("/calendar", response_model=list[FinCalendarEntryOut])
def get_calendar(
    db: DbDep,
    user: UserDep,
    settings: FinSettingsDep,
    fx: FxDep,
    start: FromQuery,
    end: ToQuery,
) -> list[FinCalendarEntryOut]:
    lo, hi = calendar_range(start, end)
    items = _active_items(db, user, lo, hi)
    marks = _marks(db, items, lo, hi)
    base = settings.base_currency
    fx.prepare(lo, hi, {i.currency for i in items} | {base})
    out = []
    for item in items:
        for day in occurrences(item.frequency, item.start_date, item.end_date, lo, hi):
            mark = marks.get((item.id, day))
            amount = mark.actual_amount if mark and mark.actual_amount else item.amount
            out.append(
                FinCalendarEntryOut(
                    date=day,
                    item_id=item.id,
                    kind=item.kind,
                    title=item.title,
                    amount=amount,
                    currency=item.currency,
                    amount_base=fx.convert(amount, item.currency, base, day),
                    status=occurrence_status(
                        item.kind, day, fx.today, mark.status if mark else None
                    ),
                )
            )
    return sorted(out, key=lambda e: (e.date, e.title.lower()))


@router.get("/reminders", response_model=list[FinReminderOut])
def get_reminders(
    db: DbDep, user: UserDep, settings: FinSettingsDep, fx: FxDep
) -> list[FinReminderOut]:
    today = fx.today
    lo, hi = today - timedelta(days=OVERDUE_DAYS), today + timedelta(days=LOOKAHEAD_DAYS)
    items = _active_items(db, user, lo, hi)
    marks = {key: mark.status for key, mark in _marks(db, items, lo, hi).items()}
    reminders = due_reminders(items, marks, today)
    base = settings.base_currency
    fx.prepare(today, today, {r.currency for r in reminders} | {base})
    return [
        FinReminderOut(
            item_id=r.item_id,
            title=r.title,
            amount=r.amount,
            currency=r.currency,
            amount_base=fx.convert(r.amount, r.currency, base, today),
            occurs_on=r.occurs_on,
            days=r.days,
        )
        for r in reminders
    ]
