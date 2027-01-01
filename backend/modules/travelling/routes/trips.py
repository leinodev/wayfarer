"""Trips: ordered stops with optional dates, bound to any number of goals."""

import logging
import uuid
from collections.abc import Sequence
from datetime import date

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DbDep, UserDep
from app.core.dates import user_today
from app.core.errors import field_error
from app.models import User
from app.schemas.link import GoalRef
from modules.travelling.models import TrvTrip
from modules.travelling.repositories import TrvTripRepo
from modules.travelling.schemas import TrvStopOut, TrvTripIn, TrvTripOut, TrvTripUpdate
from modules.travelling.services.periods import Period, window_range
from modules.travelling.services.trips import (
    check_dates,
    end_out,
    goals_by_id,
    list_trips,
    owned_goal_ids,
    place_out,
    replace_goals,
    replace_stops,
    set_end,
    trip_status,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/travelling", tags=["travelling"])


def _check_goals(db: Session, user: User, ids: Sequence[uuid.UUID]) -> None:
    if set(ids) - owned_goal_ids(db, user.id, ids):
        raise field_error("Invalid trip", "goal_ids", "Goal not found")


def _out_many(db: Session, user: User, trips: Sequence[TrvTrip]) -> list[TrvTripOut]:
    today = user_today(user.timezone)
    goals = goals_by_id(db, user.id, (link.goal_id for t in trips for link in t.goal_links))
    out = []
    for trip in trips:
        refs = [goals[link.goal_id] for link in trip.goal_links if link.goal_id in goals]
        out.append(
            TrvTripOut(
                id=trip.id,
                title=trip.title,
                notes=trip.notes,
                start_date=trip.start_date,
                end_date=trip.end_date,
                status=trip_status(trip, today),
                departure=end_out(trip, "departure"),
                destination=end_out(trip, "destination"),
                stops=[
                    TrvStopOut(
                        id=s.id,
                        position=s.position,
                        place=place_out(s),
                        arrive_on=s.arrive_on,
                        depart_on=s.depart_on,
                    )
                    for s in trip.stops
                ],
                goals=[GoalRef.model_validate(g) for g in sorted(refs, key=lambda g: g.title)],
                created_at=trip.created_at,
                updated_at=trip.updated_at,
            )
        )
    return out


def _one(db: Session, user: User, trip: TrvTrip) -> TrvTripOut:
    db.refresh(trip)
    return _out_many(db, user, [trip])[0]


@router.get("/trips", response_model=list[TrvTripOut])
def list_trips_route(db: DbDep, user: UserDep, window: Period = "all") -> list[TrvTripOut]:
    start, end = window_range(window, user_today(user.timezone))
    return _out_many(db, user, list_trips(db, user.id, start, end))


@router.post("/trips", response_model=TrvTripOut, status_code=201)
def create_trip(body: TrvTripIn, db: DbDep, user: UserDep) -> TrvTripOut:
    check_dates(body.start_date, body.end_date, ((s.arrive_on, s.depart_on) for s in body.stops))
    _check_goals(db, user, body.goal_ids)
    trip = TrvTripRepo(db, user.id).add(
        TrvTrip(
            title=body.title, notes=body.notes, start_date=body.start_date, end_date=body.end_date
        )
    )
    replace_stops(db, trip, body.stops)
    set_end(db, trip, "departure", body.departure)
    set_end(db, trip, "destination", body.destination)
    replace_goals(db, trip, body.goal_ids)
    logger.info(
        "trv_trip_created",
        extra={"trip_id": str(trip.id), "stops": len(body.stops), "goals": len(body.goal_ids)},
    )
    return _one(db, user, trip)


@router.get("/trips/{trip_id}", response_model=TrvTripOut)
def get_trip(trip_id: uuid.UUID, db: DbDep, user: UserDep) -> TrvTripOut:
    return _out_many(db, user, [TrvTripRepo(db, user.id).get(trip_id)])[0]


@router.patch("/trips/{trip_id}", response_model=TrvTripOut)
def update_trip(trip_id: uuid.UUID, body: TrvTripUpdate, db: DbDep, user: UserDep) -> TrvTripOut:
    trip = TrvTripRepo(db, user.id).get(trip_id)
    start: date = body.start_date or trip.start_date
    end: date = body.end_date or trip.end_date
    stop_dates = (
        [(s.arrive_on, s.depart_on) for s in body.stops]
        if body.stops is not None
        else [(s.arrive_on, s.depart_on) for s in trip.stops]
    )
    check_dates(start, end, stop_dates)
    if body.goal_ids is not None:
        _check_goals(db, user, body.goal_ids)
    fields = body.model_dump(exclude_unset=True, include={"title", "notes"})
    if "title" in fields and fields["title"] is None:
        raise field_error("Invalid trip", "title", "A trip needs a title")
    for key, value in fields.items():
        setattr(trip, key, value)
    trip.start_date, trip.end_date = start, end
    if body.stops is not None:
        replace_stops(db, trip, body.stops)
    for role in ("departure", "destination"):
        if role in body.model_fields_set:
            set_end(db, trip, role, getattr(body, role))
    if body.goal_ids is not None:
        replace_goals(db, trip, body.goal_ids)
    db.flush()
    logger.info("trv_trip_updated", extra={"trip_id": str(trip.id)})
    return _one(db, user, trip)


@router.delete("/trips/{trip_id}", status_code=204)
def delete_trip(trip_id: uuid.UUID, db: DbDep, user: UserDep) -> None:
    repo = TrvTripRepo(db, user.id)
    repo.delete(repo.get(trip_id))
    db.expire_all()
    logger.info("trv_trip_deleted", extra={"trip_id": str(trip_id)})
