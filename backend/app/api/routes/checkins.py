import logging
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DbDep, UserDep, query_range, require_not_future
from app.core.errors import NotFoundError
from app.models import DailyCheckin
from app.repositories.checkins import CheckinRepo
from app.schemas.checkin import CheckinIn, CheckinOut

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/checkins", tags=["checkins"])


@router.get("", response_model=list[CheckinOut])
def list_checkins(
    db: DbDep,
    user: UserDep,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> list[DailyCheckin]:
    first, last = query_range(start, end, user)
    return CheckinRepo(db, user.id).list_range(first, last)


@router.get("/{checkin_date}", response_model=CheckinOut)
def get_checkin(checkin_date: date, db: DbDep, user: UserDep) -> DailyCheckin:
    checkin = CheckinRepo(db, user.id).get_on(checkin_date)
    if checkin is None:
        raise NotFoundError("No check-in for that day")
    return checkin


@router.put("/{checkin_date}", response_model=CheckinOut)
def put_checkin(checkin_date: date, payload: CheckinIn, db: DbDep, user: UserDep) -> DailyCheckin:
    require_not_future(checkin_date, user, "checkin_date")
    # Saving a sample day makes it the user's own: removing the sample data keeps it.
    checkin = CheckinRepo(db, user.id).upsert(
        checkin_date, payload.model_dump() | {"is_demo": False}
    )
    logger.info("checkin_saved", extra={"checkin_date": str(checkin_date)})
    return checkin


@router.delete("/{checkin_date}", status_code=204)
def delete_checkin(checkin_date: date, db: DbDep, user: UserDep) -> None:
    if not CheckinRepo(db, user.id).delete_on(checkin_date):
        raise NotFoundError("No check-in for that day")
