"""Finances and Travelling together: incomes/expenses bound to trips, and what each trip cost."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from modules.finances.models import FinFxRate, FinItemTrip, FinOccurrenceMark, Frequency, MarkStatus
from tests.factories import TEST_PASSWORD, make_user
from tests.finances.factories import make_income, make_item
from tests.travelling.factories import make_trip

ITEMS = "/api/finances/items"
TRIPS = "/api/finances/trips"


def item_body(**kw: Any) -> dict[str, Any]:
    return {
        "kind": "expense",
        "title": "Hotel",
        "amount": "820.00",
        "currency": "EUR",
        "frequency": "once",
        "start_date": "2026-05-03",
    } | kw


def create_item(client: TestClient, **kw: Any) -> dict[str, Any]:
    r = client.post(ITEMS, json=item_body(**kw))
    assert r.status_code == 201, r.text
    return r.json()


def details(r: Any) -> list[tuple[str, str]]:
    assert r.status_code == 422, r.text
    return [(d["loc"][-1], d["msg"]) for d in r.json()["error"]["details"]]


# --- binding from the item side ---------------------------------------------------------------


def test_item_binds_to_trips_latest_last(auth_client: TestClient, db: Session, user: User) -> None:
    dubai = make_trip(
        db, user, title="Dubai", start_date=date(2026, 5, 3), end_date=date(2026, 5, 9)
    )
    lisbon = make_trip(
        db, user, title="Lisbon", start_date=date(2026, 2, 1), end_date=date(2026, 2, 4)
    )
    item = create_item(auth_client, trip_ids=[str(dubai.id), str(lisbon.id)])
    assert [t["title"] for t in item["trips"]] == ["Lisbon", "Dubai"]
    assert item["trips"][1] == {
        "id": str(dubai.id),
        "title": "Dubai",
        "start_date": "2026-05-03",
        "end_date": "2026-05-09",
    }
    assert auth_client.get(f"{ITEMS}/{item['id']}").json()["trips"] == item["trips"]


def test_patch_replaces_clears_or_keeps_trips(
    auth_client: TestClient, db: Session, user: User
) -> None:
    a, b = make_trip(db, user, title="A"), make_trip(db, user, title="B")
    item = create_item(auth_client, trip_ids=[str(a.id)])
    url = f"{ITEMS}/{item['id']}"
    assert [t["title"] for t in auth_client.patch(url, json={"title": "X"}).json()["trips"]] == [
        "A"
    ]
    moved = auth_client.patch(url, json={"trip_ids": [str(b.id)]}).json()
    assert [t["title"] for t in moved["trips"]] == ["B"]
    assert auth_client.patch(url, json={"trip_ids": []}).json()["trips"] == []


def test_foreign_or_unknown_trips_are_rejected(auth_client: TestClient, db: Session) -> None:
    theirs = make_trip(db, make_user(db))
    assert details(auth_client.post(ITEMS, json=item_body(trip_ids=[str(theirs.id)]))) == [
        ("trip_ids", "Trip not found")
    ]
    assert db.scalars(select(FinItemTrip)).all() == []


def test_deleted_trip_disappears_and_is_pruned(
    auth_client: TestClient, db: Session, user: User
) -> None:
    trip = make_trip(db, user)
    item = create_item(auth_client, trip_ids=[str(trip.id)])
    assert auth_client.delete(f"/api/travelling/trips/{trip.id}").status_code == 204
    assert auth_client.get(f"{ITEMS}/{item['id']}").json()["trips"] == []
    auth_client.patch(f"{ITEMS}/{item['id']}", json={"title": "Renamed"})
    assert db.scalars(select(FinItemTrip)).all() == []


def test_items_list_carries_trips(auth_client: TestClient, db: Session, user: User) -> None:
    trip = make_trip(db, user, title="Dubai")
    create_item(auth_client, trip_ids=[str(trip.id)])
    create_item(auth_client, title="Groceries")
    by_title = {i["title"]: i["trips"] for i in auth_client.get(ITEMS).json()}
    assert [t["title"] for t in by_title["Hotel"]] == ["Dubai"]
    assert by_title["Groceries"] == []


# --- binding from the trip side ---------------------------------------------------------------


def test_trip_options_are_the_users_trips(auth_client: TestClient, db: Session, user: User) -> None:
    make_trip(db, user, title="Old", start_date=date(2025, 1, 1), end_date=date(2025, 1, 2))
    make_trip(db, user, title="New", start_date=date(2026, 6, 1), end_date=date(2026, 6, 2))
    make_trip(db, make_user(db), title="Theirs")
    assert [t["title"] for t in auth_client.get(TRIPS).json()] == ["New", "Old"]


def test_trip_sets_its_items(auth_client: TestClient, db: Session, user: User) -> None:
    trip = make_trip(db, user, title="Dubai")
    hotel = make_item(db, user, title="Hotel", frequency=Frequency.ONCE)
    flights = make_item(db, user, title="Flights", frequency=Frequency.ONCE)
    url = f"{TRIPS}/{trip.id}/items"
    out = auth_client.put(url, json={"item_ids": [str(hotel.id), str(flights.id)]}).json()
    assert sorted(i["title"] for i in out["items"]) == ["Flights", "Hotel"]
    assert [t["title"] for t in auth_client.get(f"{ITEMS}/{hotel.id}").json()["trips"]] == ["Dubai"]
    out = auth_client.put(url, json={"item_ids": [str(flights.id)]}).json()
    assert [i["title"] for i in out["items"]] == ["Flights"]
    assert auth_client.get(f"{ITEMS}/{hotel.id}").json()["trips"] == []


def test_trip_side_keeps_other_trips_links(
    auth_client: TestClient, db: Session, user: User
) -> None:
    a, b = make_trip(db, user), make_trip(db, user)
    insurance = make_item(db, user, title="Insurance", frequency=Frequency.ONCE)
    auth_client.put(f"{TRIPS}/{a.id}/items", json={"item_ids": [str(insurance.id)]})
    auth_client.put(f"{TRIPS}/{b.id}/items", json={"item_ids": [str(insurance.id)]})
    auth_client.put(f"{TRIPS}/{a.id}/items", json={"item_ids": []})
    assert len(auth_client.get(f"{ITEMS}/{insurance.id}").json()["trips"]) == 1


def test_trip_side_checks_ownership(auth_client: TestClient, db: Session, user: User) -> None:
    mine = make_trip(db, user)
    theirs_trip = make_trip(db, make_user(db))
    theirs_item = make_item(db, make_user(db))
    r = auth_client.put(f"{TRIPS}/{mine.id}/items", json={"item_ids": [str(theirs_item.id)]})
    assert details(r) == [("item_ids", "Item not found")]
    assert (
        auth_client.put(f"{TRIPS}/{theirs_trip.id}/items", json={"item_ids": []}).status_code == 404
    )
    assert auth_client.get(f"{TRIPS}/{theirs_trip.id}/money").status_code == 404


# --- what a trip cost ---------------------------------------------------------------------------


def test_trip_money_totals(auth_client: TestClient, db: Session, user: User) -> None:
    trip = make_trip(db, user, start_date=date(2026, 5, 3), end_date=date(2026, 5, 12))
    once = dict(frequency=Frequency.ONCE)
    flights = make_item(db, user, amount=Decimal("420"), start_date=date(2026, 3, 1), **once)
    rent = make_item(db, user, amount=Decimal("100"), start_date=date(2026, 1, 5))  # monthly
    per_diem = make_income(
        db, user, amount=Decimal("50"), frequency=Frequency.WEEKLY, start_date=date(2026, 4, 27)
    )
    taxi = make_item(
        db, user, amount=Decimal("10"), frequency=Frequency.WEEKLY, start_date=date(2026, 5, 4)
    )
    db.add_all(
        [
            FinOccurrenceMark(
                user_id=user.id,
                item_id=taxi.id,
                occurs_on=date(2026, 5, 4),
                status=MarkStatus.SKIPPED,
            ),
            FinOccurrenceMark(
                user_id=user.id,
                item_id=taxi.id,
                occurs_on=date(2026, 5, 11),
                status=MarkStatus.PAID,
                actual_amount=Decimal("15"),
            ),
            FinFxRate(day=date(2026, 2, 27), quote="USD", rate=Decimal("1.25")),
        ]
    )
    tour = make_item(
        db, user, amount=Decimal("125"), currency="USD", start_date=date(2026, 3, 1), **once
    )
    visa = make_item(
        db, user, amount=Decimal("30"), currency="AED", start_date=date(2026, 3, 1), **once
    )
    db.flush()
    ids = [flights, rent, per_diem, taxi, tour, visa]
    out = auth_client.put(
        f"{TRIPS}/{trip.id}/items", json={"item_ids": [str(i.id) for i in ids]}
    ).json()
    assert out["base_currency"] == "EUR"
    assert out["spent"] == 420 + 100 + 15 + 100
    assert out["earned"] == 100
    assert out["missing_rates"] == 1
    by_id = {i["id"]: i for i in out["items"]}
    assert by_id[str(tour.id)]["amount_base"] == 100
    assert by_id[str(visa.id)]["amount_base"] is None
    assert by_id[str(per_diem.id)]["amount_base"] == 100
    assert by_id[str(per_diem.id)]["kind"] == "income"
    assert auth_client.get(f"{TRIPS}/{trip.id}/money").json() == out


def test_shared_item_counts_in_full_in_each_trip(
    auth_client: TestClient, db: Session, user: User
) -> None:
    a, b = make_trip(db, user), make_trip(db, user)
    insurance = make_item(db, user, amount=Decimal("90"), frequency=Frequency.ONCE)
    create = {"item_ids": [str(insurance.id)]}
    assert auth_client.put(f"{TRIPS}/{a.id}/items", json=create).json()["spent"] == 90
    assert auth_client.put(f"{TRIPS}/{b.id}/items", json=create).json()["spent"] == 90


def test_archived_items_still_count(auth_client: TestClient, db: Session, user: User) -> None:
    trip = make_trip(db, user)
    old = make_item(
        db, user, amount=Decimal("40"), frequency=Frequency.ONCE, archived_at=datetime.now(UTC)
    )
    out = auth_client.put(f"{TRIPS}/{trip.id}/items", json={"item_ids": [str(old.id)]}).json()
    assert out["spent"] == 40


def test_trip_without_items_costs_nothing(auth_client: TestClient, db: Session, user: User) -> None:
    trip = make_trip(db, user)
    out = auth_client.get(f"{TRIPS}/{trip.id}/money").json()
    assert (out["spent"], out["earned"], out["missing_rates"], out["items"]) == (0, 0, 0, [])


# --- one module alone ---------------------------------------------------------------------------


def login(client: TestClient, user: User) -> TestClient:
    r = client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
    assert r.status_code == 200, r.text
    return client


def test_finances_alone_has_no_trips(make_app, db: Session, user: User) -> None:  # type: ignore[no-untyped-def]
    trip = make_trip(db, user)
    with TestClient(make_app(["finances"])) as c:
        login(c, user)
        assert c.get(TRIPS).json() == []
        assert c.get(f"{TRIPS}/{trip.id}/money").status_code == 404
        r = c.post(ITEMS, json=item_body(trip_ids=[str(trip.id)]))
        assert details(r) == [("trip_ids", "Trips are not available")]
        item = c.post(ITEMS, json=item_body()).json()
        assert item["trips"] == []


def test_links_survive_travelling_being_off(make_app, db: Session, user: User) -> None:  # type: ignore[no-untyped-def]
    trip = make_trip(db, user)
    with TestClient(make_app(["finances", "travelling"])) as both:
        item = create_item(login(both, user), trip_ids=[str(trip.id)])
    with TestClient(make_app(["finances"])) as alone:
        login(alone, user)
        assert alone.get(f"{ITEMS}/{item['id']}").json()["trips"] == []
        alone.patch(f"{ITEMS}/{item['id']}", json={"title": "Renamed"})
    assert len(db.scalars(select(FinItemTrip)).all()) == 1
    with TestClient(make_app(["finances", "travelling"])) as again:
        assert len(login(again, user).get(f"{ITEMS}/{item['id']}").json()["trips"]) == 1
