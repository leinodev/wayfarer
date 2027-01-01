"""Travelling publishes trips to other modules as the "travelling.trip" entity kind."""

from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.modules import EntityRef
from app.models import User
from modules.travelling.entities import TripEntities
from modules.travelling.module import SPEC
from tests.factories import make_user
from tests.travelling.factories import make_trip


def test_spec_publishes_trips() -> None:
    assert isinstance(SPEC.entities["travelling.trip"], TripEntities)


def test_list_is_the_users_trips_latest_first(db: Session, user: User) -> None:
    old = make_trip(db, user, title="Old", start_date=date(2025, 1, 1), end_date=date(2025, 1, 5))
    new = make_trip(db, user, title="New", start_date=date(2026, 6, 1), end_date=date(2026, 6, 9))
    make_trip(db, make_user(db), title="Theirs")
    refs = TripEntities().list(db, user.id)
    assert [r.id for r in refs] == [new.id, old.id]
    assert refs[0] == EntityRef(
        id=new.id, title="New", start=date(2026, 6, 1), end=date(2026, 6, 9)
    )


def test_list_is_capped(db: Session, user: User) -> None:
    for i in range(3):
        make_trip(db, user, start_date=date(2026, 1, 1) + timedelta(days=i))
    assert len(TripEntities(limit=2).list(db, user.id)) == 2


def test_get_returns_only_the_users_existing_trips(db: Session, user: User) -> None:
    mine = make_trip(db, user, title="Mine")
    theirs = make_trip(db, make_user(db))
    gone = make_trip(db, user)
    db.delete(gone)
    db.flush()
    found = TripEntities().get(db, user.id, [mine.id, theirs.id, gone.id])
    assert list(found) == [mine.id]
    assert found[mine.id].title == "Mine"
    assert TripEntities().get(db, user.id, []) == {}
