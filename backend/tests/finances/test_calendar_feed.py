"""Occurrence marks, the calendar feed and Today's reminders over HTTP."""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
import time_machine
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from tests.factories import make_user
from tests.finances.factories import make_income, make_item

API = "/api/finances"


@pytest.fixture(autouse=True)
def now() -> Iterator[None]:
    # 12:00 UTC on Friday 20 November 2026: already the 21st in Kiritimati (UTC+14).
    with time_machine.travel(datetime(2026, 11, 20, 12, tzinfo=UTC), tick=False):
        yield


def mark(client: TestClient, item_id: object, day: str, **body: object) -> object:
    return client.put(f"{API}/items/{item_id}/occurrences/{day}", json={"status": "paid"} | body)


def test_mark_paid_and_unmark(auth_client: TestClient, db: Session, user: User) -> None:
    rent = make_item(db, user, start_date=date(2026, 1, 15))
    r = mark(auth_client, rent.id, "2026-11-15", actual_amount="120.50")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "paid"
    assert Decimal(str(r.json()["actual_amount"])) == Decimal("120.50")
    r = mark(auth_client, rent.id, "2026-11-15", status="skipped")
    assert r.json()["status"] == "skipped"
    url = f"{API}/items/{rent.id}/occurrences/2026-11-15"
    assert auth_client.delete(url).status_code == 204


def test_only_real_occurrences_can_be_marked(
    auth_client: TestClient, db: Session, user: User
) -> None:
    rent = make_item(db, user, start_date=date(2026, 1, 15))
    r = mark(auth_client, rent.id, "2026-11-16")
    assert r.status_code == 422
    assert mark(auth_client, rent.id, "2026-11-15", status="lost").status_code == 422
    theirs = make_item(db, make_user(db), start_date=date(2026, 1, 15))
    assert mark(auth_client, theirs.id, "2026-11-15").status_code == 404


def test_calendar_range_is_limited(auth_client: TestClient) -> None:
    assert auth_client.get(f"{API}/calendar?from=2026-01-01&to=2027-06-01").status_code == 422
    assert auth_client.get(f"{API}/calendar?from=2026-02-01&to=2026-01-01").status_code == 422


def test_calendar_statuses(auth_client: TestClient, db: Session, user: User) -> None:
    rent = make_item(db, user, title="Rent", start_date=date(2026, 9, 18))
    make_income(db, user, title="Salary", start_date=date(2026, 9, 19))
    make_item(db, user, title="Old", start_date=date(2026, 9, 18), archived_at=datetime.now(UTC))
    assert mark(auth_client, rent.id, "2026-09-18").status_code == 200
    r = auth_client.get(f"{API}/calendar?from=2026-09-01&to=2026-12-31")
    assert r.status_code == 200
    got = [(e["date"], e["title"], e["status"]) for e in r.json()]
    assert got == [
        ("2026-09-18", "Rent", "paid"),
        ("2026-09-19", "Salary", "upcoming"),
        ("2026-10-18", "Rent", "overdue"),
        ("2026-10-19", "Salary", "upcoming"),
        ("2026-11-18", "Rent", "overdue"),
        ("2026-11-19", "Salary", "upcoming"),
        ("2026-12-18", "Rent", "upcoming"),
        ("2026-12-19", "Salary", "upcoming"),
    ]
    first = r.json()[0]
    assert first["item_id"] == str(rent.id) and first["kind"] == "expense"
    assert Decimal(str(first["amount_base"])) == Decimal("100.00")


def test_today_follows_the_users_timezone(auth_client: TestClient, db: Session, user: User) -> None:
    make_item(db, user, title="Phone", start_date=date(2026, 11, 21), frequency="once")
    url = f"{API}/calendar?from=2026-11-21&to=2026-11-21"
    assert auth_client.get(url).json()[0]["status"] == "upcoming"
    user.timezone = "Pacific/Kiritimati"
    db.flush()
    assert auth_client.get(url).json()[0]["status"] == "due"
    [reminder] = auth_client.get(f"{API}/reminders").json()
    assert reminder["days"] == 0


def test_reminders(auth_client: TestClient, db: Session, user: User) -> None:
    phone = make_item(
        db,
        user,
        title="Phone",
        start_date=date(2026, 11, 23),
        frequency="once",
        reminder_days=[3],
        amount=Decimal("40"),
    )
    late = make_item(db, user, title="Late", start_date=date(2026, 11, 18), frequency="once")
    make_income(db, user, title="Salary", start_date=date(2026, 11, 20), frequency="once")
    make_item(db, make_user(db), start_date=date(2026, 11, 20), frequency="once")
    got = auth_client.get(f"{API}/reminders").json()
    assert [(r["item_id"], r["days"]) for r in got] == [(str(late.id), -2), (str(phone.id), 3)]
    assert got[1]["title"] == "Phone" and got[1]["occurs_on"] == "2026-11-23"
    assert mark(auth_client, late.id, "2026-11-18").status_code == 200
    assert [r["item_id"] for r in auth_client.get(f"{API}/reminders").json()] == [str(phone.id)]
