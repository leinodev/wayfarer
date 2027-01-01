from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
import time_machine
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Cadence, GoalKind, User
from tests.factories import make_checkin, make_entry, make_goal, make_group, make_step

NOW = datetime(2026, 10, 14, 12, 0, tzinfo=UTC)
TODAY = date(2026, 10, 14)


@pytest.fixture(autouse=True)
def frozen_time() -> Iterator[None]:
    with time_machine.travel(NOW, tick=False):
        yield


def test_empty_dashboard(auth_client: TestClient) -> None:
    body = auth_client.get("/api/dashboard").json()
    assert body["window_days"] == 90
    assert body["summary"]["active_goals"] == 0
    assert len(body["activity"]) == 90
    assert body["habits"] == []
    assert body["weekday"] is None
    assert body["correlations"] == {"labels": [], "matrix": [], "n": []}
    assert len(body["checkins"]) == 90


def test_dashboard_with_data(auth_client: TestClient, db: Session, user: User) -> None:
    group = make_group(db, user)
    run = make_goal(
        db,
        user,
        group,
        title="Run",
        kind=GoalKind.HABIT,
        cadence=Cadence.DAILY,
        cadence_target=Decimal(1),
        start_date=TODAY - timedelta(days=40),
    )
    for i in range(1, 30):
        if i % 3:
            make_entry(db, run, TODAY - timedelta(days=i), 1)
    for i in range(30):
        make_checkin(
            db, user, TODAY - timedelta(days=i), mood=3 + i % 2, sleep_hours=Decimal("7.0")
        )

    body = auth_client.get("/api/dashboard", params={"days": "30"}).json()
    assert body["window_days"] == 30
    assert body["summary"]["active_goals"] == 1
    assert body["summary"]["checkin_streak"] == 30
    assert body["habits"][0]["title"] == "Run"
    assert len(body["weekday"]) == 7
    assert "Run" in body["correlations"]["labels"]
    last = body["checkins"][-1]
    assert last["date"] == "2026-10-14" and last["mood"] == 3


def test_group_filter_and_validation(
    auth_client: TestClient, db: Session, user: User, other_user: User
) -> None:
    a, b = make_group(db, user, name="A"), make_group(db, user, name="B")
    make_goal(db, user, a, title="in A")
    make_goal(db, user, b, title="in B")
    assert (
        auth_client.get("/api/dashboard", params={"group_id": str(a.id)}).json()["summary"][
            "active_goals"
        ]
        == 1
    )
    assert auth_client.get("/api/dashboard", params={"days": "45"}).status_code == 422
    foreign = make_group(db, other_user)
    assert (
        auth_client.get("/api/dashboard", params={"group_id": str(foreign.id)}).status_code == 404
    )


def test_burnup(auth_client: TestClient, db: Session, user: User, other_user: User) -> None:
    goal = make_goal(
        db,
        user,
        target_value=Decimal(10),
        unit="applications",
        start_date=TODAY - timedelta(days=4),
        deadline=TODAY + timedelta(days=5),
    )
    make_entry(db, goal, TODAY - timedelta(days=1), 3)
    body = auth_client.get(f"/api/dashboard/burnup/{goal.id}").json()
    assert body["kind"] == "target"
    assert (body["unit"], body["target"], body["deadline"]) == ("applications", 10, "2026-10-19")
    assert body["points"][4] == {
        "date": "2026-10-14",
        "actual": 3,
        "ideal": pytest.approx(4.444, abs=0.01),
    }
    assert body["points"][-1]["actual"] is None

    visa = make_goal(db, user, kind=GoalKind.MILESTONE, start_date=TODAY - timedelta(days=1))
    make_step(db, visa, done_at=NOW)
    make_step(db, visa)
    steps = auth_client.get(f"/api/dashboard/burnup/{visa.id}").json()
    assert steps["target"] == 2
    assert steps["points"][-1]["actual"] == 1

    habit = make_goal(
        db, user, kind=GoalKind.HABIT, cadence=Cadence.DAILY, cadence_target=Decimal(1)
    )
    assert auth_client.get(f"/api/dashboard/burnup/{habit.id}").status_code == 422
    foreign = make_goal(db, other_user)
    assert auth_client.get(f"/api/dashboard/burnup/{foreign.id}").status_code == 404


def test_requires_auth(client: TestClient) -> None:
    assert client.get("/api/dashboard").status_code == 401
