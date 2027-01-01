"""Travelling test data builders. Every helper flushes so ids and server defaults are populated."""

import itertools
import uuid
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.models import User
from modules.travelling.models import TrvGoalPlace, TrvStop, TrvTrip, TrvTripGoal

_seq = itertools.count(1)

LISBON = ("Lisbon", "PT", Decimal("38.71667"), Decimal("-9.13333"))
PORTO = ("Porto", "PT", Decimal("41.14961"), Decimal("-8.61099"))
BERLIN = ("Berlin", "DE", Decimal("52.52437"), Decimal("13.41053"))


def make_trip(
    db: Session,
    user: User,
    *,
    stops: Sequence[tuple[str, str | None, Decimal, Decimal]] = (LISBON, PORTO),
    goal_ids: Sequence[uuid.UUID] = (),
    **kw: Any,
) -> TrvTrip:
    trip = TrvTrip(
        user_id=user.id,
        title=kw.pop("title", f"Trip {next(_seq)}"),
        start_date=kw.pop("start_date", date(2026, 5, 3)),
        end_date=kw.pop("end_date", date(2026, 5, 9)),
        **kw,
    )
    db.add(trip)
    db.flush()
    for i, (name, cc, lat, lon) in enumerate(stops):
        db.add(
            TrvStop(
                user_id=user.id,
                trip_id=trip.id,
                position=i,
                place_name=name,
                country_code=cc,
                lat=lat,
                lon=lon,
            )
        )
    for goal_id in goal_ids:
        db.add(TrvTripGoal(user_id=user.id, trip_id=trip.id, goal_id=goal_id))
    db.flush()
    db.refresh(trip)
    return trip


def make_goal_place(
    db: Session,
    user: User,
    goal_id: uuid.UUID,
    place: tuple[str, str | None, Decimal, Decimal] = LISBON,
) -> TrvGoalPlace:
    name, cc, lat, lon = place
    row = TrvGoalPlace(
        user_id=user.id, goal_id=goal_id, place_name=name, country_code=cc, lat=lat, lon=lon
    )
    db.add(row)
    db.flush()
    return row
