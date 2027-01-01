"""Everything the globe draws for a period: trips as routes, and where goals are pinned/done."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import overload
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DbDep, UserDep
from app.core.dates import user_today
from app.models import Goal
from app.models.goal import GoalStatus
from modules.travelling.models import PlaceColumns, TrvGoalPlace
from modules.travelling.schemas import (
    TrvGlobeOut,
    TrvGlobeStopOut,
    TrvGlobeTripOut,
    TrvGoalPlaceOut,
    TrvTopPlaceOut,
)
from modules.travelling.services.periods import Period, window_range
from modules.travelling.services.trips import list_trips, place_out, trip_status

router = APIRouter(prefix="/travelling", tags=["travelling"])

TOP_PLACES = 10


@overload
def _point(row: PlaceColumns) -> TrvGlobeStopOut: ...
@overload
def _point(row: None) -> None: ...
def _point(row: PlaceColumns | None) -> TrvGlobeStopOut | None:
    if row is None:
        return None
    return TrvGlobeStopOut(name=row.place_name, lat=float(row.lat), lon=float(row.lon))


def _within(day: date, start: date | None, end: date | None) -> bool:
    return (start is None or day >= start) and (end is None or day <= end)


@router.get("/globe", response_model=TrvGlobeOut)
def get_globe(db: DbDep, user: UserDep, window: Period = "all") -> TrvGlobeOut:
    today = user_today(user.timezone)
    tz = ZoneInfo(user.timezone)
    start, end = window_range(window, today)

    trips = [
        TrvGlobeTripOut(
            id=t.id,
            title=t.title,
            start_date=t.start_date,
            end_date=t.end_date,
            status=trip_status(t, today),
            departure=_point(t.end("departure")),
            stops=[_point(s) for s in t.stops],
            destination=_point(t.end("destination")),
        )
        for t in list_trips(db, user.id, start, end)
    ]

    rows = db.execute(
        select(TrvGoalPlace, Goal.status, Goal.completed_at)
        .join(Goal, Goal.id == TrvGoalPlace.goal_id)
        .where(TrvGoalPlace.user_id == user.id, Goal.user_id == user.id)
        .order_by(TrvGoalPlace.created_at, TrvGoalPlace.goal_id)
    ).all()
    groups: dict[tuple[str, Decimal, Decimal], list[tuple[TrvGoalPlace, bool]]] = defaultdict(list)
    for place, status, completed_at in rows:
        done = status == GoalStatus.COMPLETED and (
            window == "all"
            or (
                completed_at is not None and _within(completed_at.astimezone(tz).date(), start, end)
            )
        )
        key = (place.place_name, round(place.lat, 3), round(place.lon, 3))
        groups[key].append((place, done))

    goal_places = [
        TrvGoalPlaceOut(
            place=place_out(members[0][0]),
            goals=len(members),
            completed=sum(done for _, done in members),
        )
        for members in groups.values()
    ]
    top = sorted(
        (p for p in goal_places if p.completed), key=lambda p: (-p.completed, p.place.name)
    )
    return TrvGlobeOut(
        trips=trips,
        goal_places=goal_places,
        top_places=[
            TrvTopPlaceOut(
                name=p.place.name, country_code=p.place.country_code, completed=p.completed
            )
            for p in top[:TOP_PLACES]
        ],
    )
