"""The globe: trips in the period as routes, plus where goals are pinned and completed."""

from datetime import UTC, date, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.dates import user_today
from app.models import User
from app.models.goal import GoalStatus
from tests.factories import make_goal, make_user
from tests.travelling.factories import BERLIN, LISBON, make_goal_place, make_trip

API = "/api/travelling/globe"


def done(db: Session, user: User, when: datetime, **kw: object):  # type: ignore[no-untyped-def]
    return make_goal(db, user, status=GoalStatus.COMPLETED, completed_at=when, **kw)


def test_trips_as_routes(auth_client: TestClient, db: Session, user: User) -> None:
    today = user_today(user.timezone)
    make_trip(
        db,
        user,
        title="Portugal",
        start_date=today + timedelta(days=3),
        end_date=today + timedelta(days=5),
    )
    out = auth_client.get(API).json()
    [trip] = out["trips"]
    assert trip["title"] == "Portugal"
    assert trip["status"] == "upcoming"
    assert [s["name"] for s in trip["stops"]] == ["Lisbon", "Porto"]
    assert trip["stops"][0]["lat"] == 38.71667
    assert set(trip) == {
        "id",
        "title",
        "start_date",
        "end_date",
        "status",
        "departure",
        "stops",
        "destination",
    }
    assert trip["departure"] is None and trip["destination"] is None
    assert auth_client.get(API, params={"window": "past_week"}).json()["trips"] == []


def test_goal_places_and_top_places(auth_client: TestClient, db: Session, user: User) -> None:
    now = datetime.now(UTC)
    for _ in range(2):
        make_goal_place(db, user, done(db, user, now).id, LISBON)
    make_goal_place(db, user, make_goal(db, user).id, LISBON)
    make_goal_place(db, user, done(db, user, now).id, BERLIN)
    make_goal_place(db, user, make_goal(db, user).id, BERLIN)
    make_goal_place(db, user, make_goal(db, user).id, BERLIN)
    out = auth_client.get(API).json()
    places = {p["place"]["name"]: (p["goals"], p["completed"]) for p in out["goal_places"]}
    assert places == {"Lisbon": (3, 2), "Berlin": (3, 1)}
    assert out["top_places"] == [
        {"name": "Lisbon", "country_code": "PT", "completed": 2},
        {"name": "Berlin", "country_code": "DE", "completed": 1},
    ]


def test_window_counts_completions_inside_it(
    auth_client: TestClient, db: Session, user: User
) -> None:
    long_ago = datetime(2020, 1, 1, tzinfo=UTC)
    make_goal_place(db, user, done(db, user, long_ago).id, LISBON)
    make_goal_place(db, user, done(db, user, datetime.now(UTC)).id, LISBON)
    out = auth_client.get(API, params={"window": "past_1m"}).json()
    [place] = out["goal_places"]
    assert (place["goals"], place["completed"]) == (2, 1)


def test_no_completions_means_no_top_place(
    auth_client: TestClient, db: Session, user: User
) -> None:
    make_goal_place(db, user, make_goal(db, user).id, LISBON)
    assert auth_client.get(API).json()["top_places"] == []


def test_deleted_goals_and_other_users_are_ignored(
    auth_client: TestClient, db: Session, user: User
) -> None:
    goal = done(db, user, datetime.now(UTC))
    make_goal_place(db, user, goal.id, LISBON)
    stranger = make_user(db)
    make_goal_place(db, stranger, done(db, stranger, datetime.now(UTC)).id, LISBON)
    make_trip(db, stranger, start_date=date(2026, 1, 1), end_date=date(2026, 1, 2))
    assert auth_client.delete(f"/api/goals/{goal.id}").status_code == 204
    out = auth_client.get(API).json()
    assert out == {"trips": [], "goal_places": [], "top_places": []}
