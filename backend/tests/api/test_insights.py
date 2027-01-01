from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import numpy as np
import pytest
import time_machine
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Cadence, GoalKind, GoalStatus, User
from app.services.insights.frame import build_frame
from tests.factories import make_checkin, make_entry, make_goal, make_group, make_step

NOW = datetime(2026, 10, 14, 12, 0, tzinfo=UTC)
TODAY = date(2026, 10, 14)


@pytest.fixture(autouse=True)
def frozen_time() -> Iterator[None]:
    with time_machine.travel(NOW, tick=False):
        yield


def friday_skipper(db: Session, user: User, group: object = None):  # type: ignore[no-untyped-def]
    group = group or make_group(db, user, name="Study")
    goal = make_goal(
        db,
        user,
        group,
        title="Reading",
        kind=GoalKind.HABIT,
        cadence=Cadence.DAILY,
        cadence_target=Decimal(1),
        start_date=TODAY - timedelta(days=89),
    )
    rng = np.random.default_rng(1)
    for i in range(1, 90):
        d = TODAY - timedelta(days=i)
        if d.weekday() != 4 and rng.random() < 0.85:
            make_entry(db, goal, d, 1)
    return goal


def test_empty_account(auth_client: TestClient) -> None:
    body = auth_client.get("/api/insights").json()
    assert {k: v for k, v in body.items() if k != "locked"} == {
        "window_days": 90,
        "logged_days": 0,
        "checkin_days": 0,
        "insights": [],
        "history_limit_days": None,  # billing off: never shortened
    }
    # A new account sees what unlocks when instead of nothing.
    assert [item["kind"] for item in body["locked"]] == ["correlation", "weekday", "trend"]


def test_finds_patterns_end_to_end(auth_client: TestClient, db: Session, user: User) -> None:
    goal = friday_skipper(db, user)
    for i in range(20):
        make_checkin(db, user, TODAY - timedelta(days=i), mood=3)
    body = auth_client.get("/api/insights").json()
    assert body["checkin_days"] == 20
    assert body["logged_days"] > 50
    weekday = next(i for i in body["insights"] if i["kind"] == "weekday")
    assert weekday["goal_ids"] == [str(goal.id)]
    assert weekday["severity"] == 3
    assert weekday["severity_label"] == "warning"
    assert "Fridays" in weekday["title"]
    assert weekday["chart"]["type"] == "weekday"
    assert weekday["evidence"]["p"] < 0.05


def test_filters_by_goal_and_group(auth_client: TestClient, db: Session, user: User) -> None:
    study = make_group(db, user, name="Study")
    friday_skipper(db, user, study)
    other = make_group(db, user, name="Other")
    idle = make_goal(db, user, other, title="Idle", start_date=TODAY - timedelta(days=30))

    by_goal = auth_client.get("/api/insights", params={"goal_id": str(idle.id)}).json()["insights"]
    assert [i["kind"] for i in by_goal] == ["neglect"]
    by_group = auth_client.get("/api/insights", params={"group_id": str(study.id)}).json()[
        "insights"
    ]
    assert all(str(idle.id) not in i["goal_ids"] for i in by_group)
    assert by_group


@pytest.mark.parametrize("days", [30, 90, 180, 365])
def test_supported_windows_are_accepted_from_the_query_string(
    auth_client: TestClient, days: int
) -> None:
    # Regression: the UI always sends ?days=N as a string; it must be coerced, not rejected.
    r = auth_client.get("/api/insights", params={"days": str(days)})
    assert r.status_code == 200, r.text
    assert r.json()["window_days"] == days


@pytest.mark.parametrize("days", [0, 45, 1000])
def test_window_must_be_a_supported_length(auth_client: TestClient, days: int) -> None:
    assert auth_client.get("/api/insights", params={"days": days}).status_code == 422


def test_other_users_ids_are_not_found(
    auth_client: TestClient, db: Session, other_user: User
) -> None:
    goal = make_goal(db, other_user)
    assert auth_client.get("/api/insights", params={"goal_id": str(goal.id)}).status_code == 404
    assert (
        auth_client.get("/api/insights", params={"group_id": str(goal.group_id)}).status_code == 404
    )


def test_requires_auth(client: TestClient) -> None:
    assert client.get("/api/insights").status_code == 401


def test_frame_from_database(db: Session, user: User) -> None:
    user.timezone = "Asia/Tokyo"
    visible = make_group(db, user, name="Visible")
    archived = make_group(db, user, name="Archived", archived_at=NOW)
    habit = make_goal(
        db,
        user,
        visible,
        kind=GoalKind.HABIT,
        cadence=Cadence.DAILY,
        cadence_target=Decimal(1),
        start_date=TODAY - timedelta(days=5),
    )
    make_entry(db, habit, TODAY - timedelta(days=1), 1)
    visa = make_goal(
        db,
        user,
        visible,
        kind=GoalKind.MILESTONE,
        status=GoalStatus.COMPLETED,
        start_date=TODAY - timedelta(days=20),
        completed_at=datetime(2026, 10, 10, 20, tzinfo=UTC),
    )  # Oct 11 in Tokyo
    make_step(db, visa, done_at=datetime(2026, 10, 9, 22, tzinfo=UTC))  # Oct 10 in Tokyo
    make_goal(db, user, archived, title="Hidden")
    make_checkin(db, user, TODAY, mood=4)

    frame = build_frame(db, user, 30)
    assert set(frame.goals) == {habit.id, visa.id}
    assert frame.goals[visa.id].completed_on == date(2026, 10, 11)
    assert frame.step_dates[visa.id] == [date(2026, 10, 10)]
    assert frame.done[habit.id].sum() == 1
    assert frame.meta["checkin_days"] == 1
