"""Demo trips for the demo account: two past routes, one upcoming, and a goal pinned to a place."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Goal, User
from modules.travelling.models import TrvGoalPlace, TrvStop, TrvTrip, TrvTripGoal

Place = tuple[str, str, str, str, int]
LISBON: Place = ("Lisbon", "PT", "38.71667", "-9.13333", 2267057)
PORTO: Place = ("Porto", "PT", "41.14961", "-8.61099", 2735943)
MADRID: Place = ("Madrid", "ES", "40.41650", "-3.70256", 3117735)
SEVILLA: Place = ("Sevilla", "ES", "37.38283", "-5.97317", 2510911)
GRANADA: Place = ("Granada", "ES", "37.18817", "-3.60667", 2517117)
BERLIN: Place = ("Berlin", "DE", "52.52437", "13.41053", 2950159)


def _columns(place: Place) -> dict[str, Any]:
    name, cc, lat, lon, geoname_id = place
    return {
        "place_name": name,
        "country_code": cc,
        "lat": Decimal(lat),
        "lon": Decimal(lon),
        "geoname_id": geoname_id,
    }


def _clear(db: Session, user: User) -> None:
    for model in (TrvTripGoal, TrvGoalPlace, TrvTrip):
        db.execute(delete(model).where(model.user_id == user.id))
    db.flush()


def seed(db: Session, user: User, today: date) -> None:
    _clear(db, user)

    def goal_id(title: str) -> Any:
        return db.scalar(select(Goal.id).where(Goal.user_id == user.id, Goal.title == title))

    def trip(title: str, start: int, days: int, stops: list[Place], goals: list[str]) -> None:
        t = TrvTrip(
            user_id=user.id,
            title=title,
            start_date=today + timedelta(days=start),
            end_date=today + timedelta(days=start + days),
        )
        db.add(t)
        db.flush()
        for i, place in enumerate(stops):
            db.add(TrvStop(user_id=user.id, trip_id=t.id, position=i, **_columns(place)))
        for title_ in goals:
            if (gid := goal_id(title_)) is not None:
                db.add(TrvTripGoal(user_id=user.id, trip_id=t.id, goal_id=gid))
        db.flush()

    trip("Lisbon and Porto", -200, 7, [LISBON, PORTO], [])
    trip("Andalusia by train", -60, 5, [MADRID, SEVILLA, GRANADA], [])
    trip("Visa appointment", 21, 3, [LISBON, BERLIN], ["Get my visa done"])

    if (visa := goal_id("Get my visa done")) is not None:
        db.add(TrvGoalPlace(user_id=user.id, goal_id=visa, **_columns(BERLIN)))
    db.flush()
