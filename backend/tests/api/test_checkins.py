from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import pytest
import time_machine
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from tests.factories import make_checkin

NOW = datetime(2026, 10, 14, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def frozen_time() -> Iterator[None]:
    with time_machine.travel(NOW, tick=False):
        yield


def test_put_creates_and_get_reads(auth_client: TestClient) -> None:
    body = {
        "mood": 4,
        "energy": 3,
        "stress": 2,
        "productivity": 5,
        "sleep_hours": 7.5,
        "note": "Gym day",
    }
    r = auth_client.put("/api/checkins/2026-10-14", json=body)
    assert r.status_code == 200, r.text
    assert r.json() == {"checkin_date": "2026-10-14", **body}
    assert auth_client.get("/api/checkins/2026-10-14").json()["mood"] == 4


def test_put_replaces_the_whole_checkin(auth_client: TestClient) -> None:
    auth_client.put("/api/checkins/2026-10-14", json={"mood": 4, "energy": 3})
    r = auth_client.put("/api/checkins/2026-10-14", json={"mood": 2})
    assert (r.json()["mood"], r.json()["energy"]) == (2, None)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"mood": None},
        {"mood": 0},
        {"energy": 6},
        {"sleep_hours": 25},
        {"sleep_hours": -1},
        {"note": "x" * 2001},
        {"productivity": 2.5},
    ],
)
def test_validates(auth_client: TestClient, body: dict[str, Any]) -> None:
    assert auth_client.put("/api/checkins/2026-10-14", json=body).status_code == 422


def test_note_alone_is_a_valid_checkin(auth_client: TestClient) -> None:
    assert (
        auth_client.put("/api/checkins/2026-10-14", json={"note": "Travel day"}).status_code == 200
    )


def test_cannot_check_in_for_the_future(auth_client: TestClient) -> None:
    r = auth_client.put("/api/checkins/2026-10-15", json={"mood": 3})
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"] == ["path", "checkin_date"]


def test_missing_day_is_404(auth_client: TestClient) -> None:
    assert auth_client.get("/api/checkins/2026-10-01").status_code == 404


def test_list_is_chronological_within_range(
    auth_client: TestClient, db: Session, user: User
) -> None:
    for d in (date(2026, 6, 1), date(2026, 10, 2), date(2026, 10, 1)):
        make_checkin(db, user, d, mood=3)
    default = auth_client.get("/api/checkins").json()
    assert [c["checkin_date"] for c in default] == ["2026-10-01", "2026-10-02"]
    ranged = auth_client.get(
        "/api/checkins", params={"from": "2026-06-01", "to": "2026-06-30"}
    ).json()
    assert [c["checkin_date"] for c in ranged] == ["2026-06-01"]


def test_delete(auth_client: TestClient, db: Session, user: User) -> None:
    make_checkin(db, user, date(2026, 10, 14), mood=3)
    assert auth_client.delete("/api/checkins/2026-10-14").status_code == 204
    assert auth_client.delete("/api/checkins/2026-10-14").status_code == 404
