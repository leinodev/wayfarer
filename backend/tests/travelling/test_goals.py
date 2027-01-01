"""A goal's travel details: an optional place and the trips it is bound to (many-to-many)."""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from tests.factories import make_goal, make_user
from tests.travelling.factories import make_trip

LISBON = {
    "name": "Lisbon",
    "country_code": "PT",
    "lat": 38.71667,
    "lon": -9.13333,
    "geoname_id": 2267057,
}


def url(goal_id: Any) -> str:
    return f"/api/travelling/goals/{goal_id}"


def test_empty_by_default(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user)
    assert auth_client.get(url(goal.id)).json() == {"place": None, "trips": []}


def test_set_and_clear_place(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user)
    r = auth_client.put(url(goal.id), json={"place": LISBON, "trip_ids": []})
    assert r.status_code == 200, r.text
    assert r.json()["place"] == LISBON
    assert auth_client.get(url(goal.id)).json()["place"] == LISBON
    moved = LISBON | {"name": "Lisboa", "geoname_id": None}
    assert (
        auth_client.put(url(goal.id), json={"place": moved, "trip_ids": []}).json()["place"]
        == moved
    )
    assert (
        auth_client.put(url(goal.id), json={"place": None, "trip_ids": []}).json()["place"] is None
    )


def test_bind_trips_replaces_the_set(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user)
    a = make_trip(db, user, title="A")
    b = make_trip(db, user, title="B")
    r = auth_client.put(url(goal.id), json={"place": None, "trip_ids": [str(a.id), str(b.id)]})
    assert sorted(t["title"] for t in r.json()["trips"]) == ["A", "B"]
    r = auth_client.put(url(goal.id), json={"place": None, "trip_ids": [str(b.id)]})
    assert [t["title"] for t in r.json()["trips"]] == ["B"]
    # Same body twice is a no-op.
    r = auth_client.put(url(goal.id), json={"place": None, "trip_ids": [str(b.id)]})
    assert [t["title"] for t in r.json()["trips"]] == ["B"]
    trip = auth_client.get(f"/api/travelling/trips/{b.id}").json()
    assert [g["id"] for g in trip["goals"]] == [str(goal.id)]
    ref = r.json()["trips"][0]
    assert set(ref) == {"id", "title", "start_date", "end_date"}


def test_other_users_goal_is_not_found(auth_client: TestClient, db: Session) -> None:
    goal = make_goal(db, make_user(db))
    assert auth_client.get(url(goal.id)).status_code == 404
    assert auth_client.put(url(goal.id), json={"place": None, "trip_ids": []}).status_code == 404


def test_other_users_trip_is_rejected(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user)
    foreign = make_trip(db, make_user(db))
    r = auth_client.put(url(goal.id), json={"place": None, "trip_ids": [str(foreign.id)]})
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"] == ["body", "trip_ids"]
