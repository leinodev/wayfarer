import logging
import uuid
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import DbDep, UserDep, query_range, require_not_future
from app.core.dates import user_today
from app.core.errors import NotFoundError, ValidationAppError
from app.models import Goal, GoalKind, ProgressEntry, User
from app.repositories.goals import GoalRepo
from app.repositories.progress import ProgressRepo
from app.schemas.progress import EntryIn, EntryOut, EntryWriteOut, IncrementIn
from app.services.progress import GoalSnapshot, summarize

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/goals/{goal_id}/entries", tags=["progress"])

#: How far before a goal's start date backfilling is still accepted.
BACKFILL_LIMIT = timedelta(days=365)

FromQuery = Annotated[date | None, Query(alias="from")]
ToQuery = Annotated[date | None, Query(alias="to")]


def _goal_for_write(db: Session, user: User, goal_id: uuid.UUID, day: date) -> Goal:
    goal = GoalRepo(db, user.id).get_with_steps(goal_id)
    require_not_future(day, user, "entry_date")
    if day < goal.start_date - BACKFILL_LIMIT:
        raise ValidationAppError(
            "Invalid request",
            details=[
                {
                    "loc": ["path", "entry_date"],
                    "msg": "That's more than a year before this goal started",
                    "type": "value_error",
                }
            ],
        )
    return goal


def _write_out(db: Session, user: User, goal: Goal, entry: ProgressEntry) -> EntryWriteOut:
    entries = GoalRepo(db, user.id).entries_by_goal([goal.id]).get(goal.id, [])
    summary = summarize(GoalSnapshot.from_model(goal), entries, user_today(user.timezone))
    return EntryWriteOut(
        entry_date=entry.entry_date,
        value=float(entry.value),
        note=entry.note,
        progress=summary.progress,
        progress_label=summary.label,
        target_reached=goal.kind == GoalKind.TARGET and summary.progress >= 1,
    )


@router.get("", response_model=list[EntryOut])
def list_entries(
    goal_id: uuid.UUID,
    db: DbDep,
    user: UserDep,
    start: FromQuery = None,
    end: ToQuery = None,
) -> list[ProgressEntry]:
    GoalRepo(db, user.id).get(goal_id)
    first, last = query_range(start, end, user)
    return ProgressRepo(db, user.id).list_range(goal_id, first, last)


@router.put(
    "/{entry_date}",
    response_model=EntryWriteOut,
    responses={204: {"description": "Value 0 removed the day's entry"}},
)
def set_entry(
    goal_id: uuid.UUID, entry_date: date, payload: EntryIn, db: DbDep, user: UserDep
) -> EntryWriteOut | Response:
    goal = _goal_for_write(db, user, goal_id, entry_date)
    repo = ProgressRepo(db, user.id)
    if payload.value == 0:
        repo.delete_on(goal.id, entry_date)
        return Response(status_code=204)
    entry = repo.upsert(goal.id, entry_date, payload.value, payload.note)
    logger.info("progress_logged", extra={"goal_id": str(goal.id), "entry_date": str(entry_date)})
    return _write_out(db, user, goal, entry)


@router.post(
    "/{entry_date}/increment",
    response_model=EntryWriteOut,
    responses={204: {"description": "The day ended at 0 and was removed"}},
)
def increment_entry(
    goal_id: uuid.UUID, entry_date: date, payload: IncrementIn, db: DbDep, user: UserDep
) -> EntryWriteOut | Response:
    goal = _goal_for_write(db, user, goal_id, entry_date)
    entry = ProgressRepo(db, user.id).increment(goal.id, entry_date, payload.delta, payload.note)
    if entry is None:
        return Response(status_code=204)
    logger.info("progress_logged", extra={"goal_id": str(goal.id), "entry_date": str(entry_date)})
    return _write_out(db, user, goal, entry)


@router.delete("/{entry_date}", status_code=204)
def delete_entry(goal_id: uuid.UUID, entry_date: date, db: DbDep, user: UserDep) -> None:
    GoalRepo(db, user.id).get(goal_id)
    if not ProgressRepo(db, user.id).delete_on(goal_id, entry_date):
        raise NotFoundError("Entry not found")
