"""A trip's departure and final destination: the legs before the first stop and after the last."""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from modules.travelling.models import TrvTripEnd
from tests.factories import make_user
from tests.travelling.factories import make_trip
from tests.travelling.test_trips import API, LISBON, body, create, locs

MILAN = {
    "name": "Milan",
    "country_code": "IT",
    "lat": 45.46427,
    "lon": 9.18951,
    "geoname_id": 3173435,
}
DUBAI = {"name": "Dubai", "country_code": "AE", "lat": 25.07725, "lon": 55.30927}


def dubai_trip(client: TestClient, **kw: Any) -> dict[str, Any]:
    return create(
        client,
        title="Dubai",
        stops=[{"place": DUBAI}],
        departure=MILAN,
        destination=MILAN,
        **kw,
    )


def test_trip_without_ends_has_none(auth_client: TestClient) -> None:
    trip = create(auth_client)
    assert trip["departure"] is None
    assert trip["destination"] is None


def test_round_trip_keeps_departure_and_destination(auth_client: TestClient) -> None:
    trip = dubai_trip(auth_client)
    assert trip["departure"] == MILAN
    assert trip["destination"] == MILAN
    assert [s["place"]["name"] for s in trip["stops"]] == ["Dubai"]
    assert auth_client.get(f"{API}/{trip['id']}").json() == trip


def test_one_way_trip_ends_elsewhere(auth_client: TestClient) -> None:
    trip = create(auth_client, departure=MILAN, destination=LISBON | {"name": "Lisboa"})
    assert trip["departure"]["name"] == "Milan"
    assert trip["destination"]["name"] == "Lisboa"


def test_update_replaces_clears_or_keeps_ends(auth_client: TestClient) -> None:
    trip = dubai_trip(auth_client)
    url = f"{API}/{trip['id']}"
    kept = auth_client.patch(url, json={"title": "Dubai again"}).json()
    assert kept["departure"] == MILAN and kept["destination"] == MILAN
    moved = auth_client.patch(url, json={"destination": LISBON}).json()
    assert moved["departure"] == MILAN
    assert moved["destination"] == LISBON
    cleared = auth_client.patch(url, json={"departure": None}).json()
    assert cleared["departure"] is None
    assert cleared["destination"] == LISBON


def test_ends_are_validated_like_places(auth_client: TestClient) -> None:
    r = auth_client.post(API, json=body(departure=MILAN | {"lat": 91}))
    assert ["body", "departure", "lat"] in locs(r)
    r = auth_client.post(API, json=body(destination=MILAN | {"name": " "}))
    assert ["body", "destination", "name"] in locs(r)


def test_ends_belong_to_the_trip_and_go_with_it(
    auth_client: TestClient, db: Session, user: User
) -> None:
    trip = dubai_trip(auth_client)
    rows = db.scalars(select(TrvTripEnd)).all()
    assert sorted(r.role for r in rows) == ["departure", "destination"]
    assert {r.user_id for r in rows} == {user.id}
    assert auth_client.delete(f"{API}/{trip['id']}").status_code == 204
    assert db.scalars(select(TrvTripEnd)).all() == []


def test_other_users_cannot_change_ends(auth_client: TestClient, db: Session) -> None:
    theirs = make_trip(db, make_user(db))
    r = auth_client.patch(f"{API}/{theirs.id}", json={"departure": MILAN})
    assert r.status_code == 404
    assert db.scalars(select(TrvTripEnd)).all() == []


def test_globe_draws_the_ends(auth_client: TestClient) -> None:
    dubai_trip(auth_client)
    [trip] = auth_client.get("/api/travelling/globe").json()["trips"]
    assert trip["departure"] == {"name": "Milan", "lat": 45.46427, "lon": 9.18951}
    assert trip["destination"] == {"name": "Milan", "lat": 45.46427, "lon": 9.18951}
    assert [s["name"] for s in trip["stops"]] == ["Dubai"]
