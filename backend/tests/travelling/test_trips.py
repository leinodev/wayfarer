"""Trips: multi-stop routes with dates, bound to goals (many-to-many), filtered by period."""

from datetime import date, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.dates import user_today
from app.models import User
from tests.factories import make_goal, make_user
from tests.travelling.factories import make_trip

API = "/api/travelling/trips"

LISBON = {
    "name": "Lisbon",
    "country_code": "PT",
    "lat": 38.71667,
    "lon": -9.13333,
    "geoname_id": 2267057,
}
PORTO = {"name": "Porto", "country_code": "PT", "lat": 41.14961, "lon": -8.61099}


def body(**kw: Any) -> dict[str, Any]:
    return {
        "title": "Portugal",
        "start_date": "2026-05-03",
        "end_date": "2026-05-09",
        "stops": [{"place": LISBON, "arrive_on": "2026-05-03"}, {"place": PORTO}],
    } | kw


def create(client: TestClient, **kw: Any) -> dict[str, Any]:
    r = client.post(API, json=body(**kw))
    assert r.status_code == 201, r.text
    return r.json()


def locs(r: Any) -> list[list[Any]]:
    assert r.status_code == 422, r.text
    return [d["loc"] for d in r.json()["error"]["details"]]


def test_create_returns_the_route(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user, title="Learn Portuguese")
    trip = create(auth_client, goal_ids=[str(goal.id)], notes="Surf")
    assert trip["title"] == "Portugal"
    assert trip["notes"] == "Surf"
    assert [s["place"]["name"] for s in trip["stops"]] == ["Lisbon", "Porto"]
    assert [s["position"] for s in trip["stops"]] == [0, 1]
    assert trip["stops"][0]["place"] == LISBON
    assert trip["stops"][0]["arrive_on"] == "2026-05-03"
    assert trip["stops"][1]["place"]["geoname_id"] is None
    assert [g["title"] for g in trip["goals"]] == ["Learn Portuguese"]
    assert trip["status"] == "past"
    assert auth_client.get(f"{API}/{trip['id']}").json() == trip


def test_single_stop_is_allowed(auth_client: TestClient) -> None:
    trip = create(auth_client, stops=[{"place": LISBON}])
    assert len(trip["stops"]) == 1


def test_stop_count_limits(auth_client: TestClient) -> None:
    assert locs(auth_client.post(API, json=body(stops=[]))) == [["body", "stops"]]
    many = [{"place": LISBON}] * 31
    assert locs(auth_client.post(API, json=body(stops=many))) == [["body", "stops"]]


def test_coordinates_are_bounded(auth_client: TestClient) -> None:
    bad = body(stops=[{"place": LISBON | {"lat": 91}}, {"place": PORTO | {"lon": 180.5}}])
    assert locs(auth_client.post(API, json=bad)) == [
        ["body", "stops", 0, "place", "lat"],
        ["body", "stops", 1, "place", "lon"],
    ]


def test_country_code_shape(auth_client: TestClient) -> None:
    bad = body(stops=[{"place": LISBON | {"country_code": "Portugal"}}])
    assert locs(auth_client.post(API, json=bad)) == [["body", "stops", 0, "place", "country_code"]]


def test_end_before_start(auth_client: TestClient) -> None:
    r = auth_client.post(API, json=body(start_date="2026-05-09", end_date="2026-05-03"))
    assert locs(r) == [["body", "end_date"]]


def test_stop_dates_inside_the_trip(auth_client: TestClient) -> None:
    stops = [
        {"place": LISBON, "arrive_on": "2026-05-01"},
        {"place": PORTO, "arrive_on": "2026-05-06", "depart_on": "2026-05-05"},
    ]
    assert locs(auth_client.post(API, json=body(stops=stops))) == [
        ["body", "stops", 0, "arrive_on"],
        ["body", "stops", 1, "depart_on"],
    ]


def test_patch_rechecks_dates_against_stored_values(auth_client: TestClient) -> None:
    trip = create(auth_client)
    r = auth_client.patch(f"{API}/{trip['id']}", json={"end_date": "2026-05-02"})
    assert locs(r) == [["body", "end_date"]]
    r = auth_client.patch(f"{API}/{trip['id']}", json={"start_date": "2026-05-04"})
    assert locs(r) == [["body", "stops", 0, "arrive_on"]]


def test_patch_replaces_stops_and_goals(auth_client: TestClient, db: Session, user: User) -> None:
    a, b = make_goal(db, user, title="A"), make_goal(db, user, title="B")
    trip = create(auth_client, goal_ids=[str(a.id)])
    r = auth_client.patch(
        f"{API}/{trip['id']}",
        json={"title": "Porto only", "stops": [{"place": PORTO}], "goal_ids": [str(b.id)]},
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["title"] == "Porto only"
    assert [s["place"]["name"] for s in out["stops"]] == ["Porto"]
    assert [g["title"] for g in out["goals"]] == ["B"]
    # Omitted fields are kept.
    r = auth_client.patch(f"{API}/{trip['id']}", json={"notes": "x"})
    assert [s["place"]["name"] for s in r.json()["stops"]] == ["Porto"]
    assert [g["title"] for g in r.json()["goals"]] == ["B"]


def test_unknown_or_foreign_goal(auth_client: TestClient, db: Session) -> None:
    stranger = make_user(db)
    foreign = make_goal(db, stranger)
    r = auth_client.post(API, json=body(goal_ids=[str(foreign.id)]))
    assert locs(r) == [["body", "goal_ids"]]


def test_other_users_trip_is_not_found(auth_client: TestClient, db: Session) -> None:
    trip = make_trip(db, make_user(db))
    assert auth_client.get(f"{API}/{trip.id}").status_code == 404
    assert auth_client.patch(f"{API}/{trip.id}", json={"title": "x"}).status_code == 404
    assert auth_client.delete(f"{API}/{trip.id}").status_code == 404
    assert auth_client.get(API).json() == []


def test_delete(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user)
    trip = create(auth_client, goal_ids=[str(goal.id)])
    assert auth_client.delete(f"{API}/{trip['id']}").status_code == 204
    assert auth_client.get(f"{API}/{trip['id']}").status_code == 404
    assert auth_client.get(f"/api/goals/{goal.id}").status_code == 200


def test_deleted_goal_drops_out(auth_client: TestClient, db: Session, user: User) -> None:
    goal = make_goal(db, user)
    trip = create(auth_client, goal_ids=[str(goal.id)])
    assert auth_client.delete(f"/api/goals/{goal.id}").status_code == 204
    assert auth_client.get(f"{API}/{trip['id']}").json()["goals"] == []


def test_list_filters_by_period(auth_client: TestClient, db: Session, user: User) -> None:
    today = user_today(user.timezone)
    day = timedelta(days=1)
    make_trip(db, user, title="ended", start_date=today - 3 * day, end_date=today)
    make_trip(db, user, title="soon", start_date=today + day, end_date=today + 4 * day)
    make_trip(db, user, title="old", start_date=today - 400 * day, end_date=today - 390 * day)
    make_trip(db, user, title="now", start_date=today - day, end_date=today + day)

    def titles(window: str) -> list[str]:
        r = auth_client.get(API, params={"window": window})
        assert r.status_code == 200, r.text
        return sorted(t["title"] for t in r.json())

    assert titles("past_week") == ["ended", "now"]
    assert titles("next_week") == ["ended", "now", "soon"]
    assert titles("all") == ["ended", "now", "old", "soon"]
    assert titles("past_year") == ["ended", "now"]
    statuses = {t["title"]: t["status"] for t in auth_client.get(API).json()}
    assert statuses == {"ended": "current", "soon": "upcoming", "old": "past", "now": "current"}
    assert auth_client.get(API, params={"window": "forever"}).status_code == 422


def test_list_is_sorted_by_start(auth_client: TestClient, db: Session, user: User) -> None:
    make_trip(db, user, title="b", start_date=date(2026, 6, 1), end_date=date(2026, 6, 2))
    make_trip(db, user, title="a", start_date=date(2026, 1, 1), end_date=date(2026, 1, 2))
    assert [t["title"] for t in auth_client.get(API).json()] == ["a", "b"]
