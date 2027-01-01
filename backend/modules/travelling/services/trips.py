"""Trip queries and rules shared by the trip, goal and globe routes."""

import uuid
from collections.abc import Iterable, Sequence
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ValidationAppError
from app.models import Goal
from modules.travelling.models import (
    EndRole,
    PlaceColumns,
    TrvStop,
    TrvTrip,
    TrvTripEnd,
    TrvTripGoal,
)
from modules.travelling.schemas import PlaceIn, PlaceOut, TripStatus, TrvStopIn


def trip_status(trip: TrvTrip, today: date) -> TripStatus:
    if trip.start_date > today:
        return "upcoming"
    if trip.end_date < today:
        return "past"
    return "current"


def place_out(row: PlaceColumns) -> PlaceOut:
    return PlaceOut(
        name=row.place_name,
        country_code=row.country_code,
        lat=float(row.lat),
        lon=float(row.lon),
        geoname_id=row.geoname_id,
    )


def place_columns(place: PlaceIn) -> dict[str, Any]:
    return {
        "place_name": place.name,
        "country_code": place.country_code,
        "lat": place.lat,
        "lon": place.lon,
        "geoname_id": place.geoname_id,
    }


def list_trips(
    db: Session, user_id: uuid.UUID, start: date | None, end: date | None
) -> Sequence[TrvTrip]:
    """The user's trips overlapping [start, end] (either side open), earliest first."""
    query = (
        select(TrvTrip)
        .where(TrvTrip.user_id == user_id)
        .options(
            selectinload(TrvTrip.stops),
            selectinload(TrvTrip.goal_links),
            selectinload(TrvTrip.ends),
        )
        .order_by(TrvTrip.start_date, TrvTrip.created_at, TrvTrip.id)
    )
    if start is not None:
        query = query.where(TrvTrip.end_date >= start)
    if end is not None:
        query = query.where(TrvTrip.start_date <= end)
    return db.scalars(query).all()


def _detail(loc: list[str | int], msg: str) -> dict[str, Any]:
    return {"loc": ["body", *loc], "msg": msg, "type": "value_error"}


def check_dates(start: date, end: date, stops: Iterable[tuple[date | None, date | None]]) -> None:
    """Trip dates in order and every stop date inside them; 422 with one detail per field."""
    if end < start:
        raise ValidationAppError(
            "Invalid trip", details=[_detail(["end_date"], "The trip can't end before it starts")]
        )
    errors = []
    for i, (arrive, depart) in enumerate(stops):
        outside = [
            key
            for key, value in (("arrive_on", arrive), ("depart_on", depart))
            if value is not None and not start <= value <= end
        ]
        errors += [_detail(["stops", i, key], "Must be within the trip's dates") for key in outside]
        if arrive and depart and depart < arrive and "depart_on" not in outside:
            errors.append(_detail(["stops", i, "depart_on"], "Can't leave before arriving"))
    if errors:
        raise ValidationAppError("Invalid trip", details=errors)


def replace_stops(db: Session, trip: TrvTrip, stops: Sequence[TrvStopIn]) -> None:
    trip.stops.clear()
    db.flush()  # free the (trip, position) slots before reusing them
    trip.stops.extend(
        TrvStop(
            user_id=trip.user_id,
            position=i,
            arrive_on=stop.arrive_on,
            depart_on=stop.depart_on,
            **place_columns(stop.place),
        )
        for i, stop in enumerate(stops)
    )
    db.flush()


def set_end(db: Session, trip: TrvTrip, role: EndRole, place: PlaceIn | None) -> None:
    """Replace (or with None, remove) the trip's departure or final destination."""
    trip.ends[:] = [e for e in trip.ends if e.role != role]
    db.flush()
    if place is not None:
        trip.ends.append(TrvTripEnd(user_id=trip.user_id, role=role, **place_columns(place)))
        db.flush()


def end_out(trip: TrvTrip, role: EndRole) -> PlaceOut | None:
    row = trip.end(role)
    return place_out(row) if row else None


def owned_goal_ids(db: Session, user_id: uuid.UUID, ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    wanted = set(ids)
    if not wanted:
        return set()
    return set(db.scalars(select(Goal.id).where(Goal.user_id == user_id, Goal.id.in_(wanted))))


def replace_goals(db: Session, trip: TrvTrip, goal_ids: Iterable[uuid.UUID]) -> None:
    wanted = set(goal_ids)
    trip.goal_links[:] = [link for link in trip.goal_links if link.goal_id in wanted]
    have = {link.goal_id for link in trip.goal_links}
    trip.goal_links.extend(
        TrvTripGoal(user_id=trip.user_id, goal_id=goal_id) for goal_id in sorted(wanted - have)
    )
    db.flush()


def goals_by_id(db: Session, user_id: uuid.UUID, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Goal]:
    """Existing goals among `ids` (rows of deleted goals are simply skipped)."""
    wanted = set(ids)
    if not wanted:
        return {}
    goals = db.scalars(select(Goal).where(Goal.user_id == user_id, Goal.id.in_(wanted)))
    return {g.id: g for g in goals}
