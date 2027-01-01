from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
import time_machine
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Cadence, GoalKind, GoalStatus, User
from tests.factories import make_artefact, make_checkin, make_entry, make_goal, make_group

NOV = {"from": "2026-11-01", "to": "2026-11-30"}
NOW = datetime(2026, 11, 7, 12, tzinfo=UTC)


@pytest.fixture(autouse=True)
def frozen_time() -> Iterator[None]:
    # Autouse: frozen before auth_client logs in, so the session token is not "from the future".
    with time_machine.travel(NOW, tick=False):
        yield


def test_calendar_places_goals_activity_habits_and_checkins(
    auth_client: TestClient, db: Session, user: User
) -> None:
    study = make_group(db, user, name="Study")
    course = make_goal(
        db, user, study, title="Course", start_date=date(2026, 10, 1), deadline=date(2026, 12, 15)
    )
    make_goal(
        db, user, study, title="Late", start_date=date(2026, 10, 1), deadline=date(2026, 11, 3)
    )
    make_goal(db, user, study, title="Open", start_date=date(2026, 10, 20))
    gym = make_goal(
        db,
        user,
        study,
        title="Gym",
        kind=GoalKind.HABIT,
        cadence=Cadence.WEEKLY,
        cadence_target=Decimal(3),
        start_date=date(2026, 10, 1),
    )
    make_goal(
        db,
        user,
        study,
        title="Spring",
        start_date=date(2026, 3, 1),
        deadline=date(2026, 4, 1),
        status=GoalStatus.COMPLETED,
        completed_at=datetime(2026, 4, 1, 9, tzinfo=UTC),
    )
    make_entry(db, course, date(2026, 11, 4), 3)
    make_entry(db, course, date(2026, 10, 30), 2)  # before the range
    make_entry(db, gym, date(2026, 11, 2), 1)
    make_checkin(db, user, date(2026, 11, 3), mood=4)

    r = auth_client.get("/api/calendar", params=NOV)
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["range_from"], body["range_to"], body["today"]) == (
        "2026-11-01",
        "2026-11-30",
        "2026-11-07",
    )
    goals = {g["title"]: g for g in body["goals"]}
    assert set(goals) == {"Course", "Late", "Open", "Gym"}
    assert goals["Course"]["span_end"] == "2026-12-15"
    assert goals["Course"]["progress"] == 0.5  # 5 of 10: entries before the range still count
    assert goals["Late"]["overdue_days"] == 4
    assert goals["Open"]["open_ended"] is True
    assert goals["Open"]["span_end"] == "2026-11-07"
    assert [(a["date"], a["goal_id"]) for a in body["activity"]] == [
        ("2026-11-02", str(gym.id)),
        ("2026-11-04", str(course.id)),
    ]
    assert [(p["start"], p["done"], p["target"]) for p in body["habit_periods"]] == [
        ("2026-10-26", 0, 3),
        ("2026-11-02", 1, 3),
    ]
    assert body["checkin_dates"] == ["2026-11-03"]


def test_calendar_dates_completions_in_the_users_timezone(
    auth_client: TestClient, db: Session, user: User
) -> None:
    user.timezone = "Pacific/Auckland"  # UTC+13 in November
    db.flush()
    make_goal(
        db,
        user,
        title="Done",
        start_date=date(2026, 10, 1),
        status=GoalStatus.COMPLETED,
        completed_at=datetime(2026, 10, 31, 23, 30, tzinfo=UTC),  # Nov 1, 12:30 in Auckland
    )
    body = auth_client.get("/api/calendar", params=NOV).json()
    assert [(g["title"], g["completed_on"]) for g in body["goals"]] == [("Done", "2026-11-01")]
    assert body["today"] == "2026-11-08"


def test_calendar_lists_artefacts_written_in_range_by_local_date(
    auth_client: TestClient, db: Session, user: User
) -> None:
    user.timezone = "Pacific/Auckland"  # UTC+13 in November
    db.flush()
    goal = make_goal(db, user, start_date=date(2026, 10, 1))
    first = make_artefact(
        db, goal, title="Kickoff", created_at=datetime(2026, 10, 31, 23, 30, tzinfo=UTC)
    )  # Nov 1, 12:30 in Auckland
    loose = make_artefact(
        db, None, user, title="Loose", created_at=datetime(2026, 11, 7, 1, tzinfo=UTC)
    )
    make_artefact(db, goal, title="Too late", created_at=datetime(2026, 12, 3, tzinfo=UTC))
    make_artefact(db, goal, title="Too early", created_at=datetime(2026, 10, 30, 10, tzinfo=UTC))

    body = auth_client.get("/api/calendar", params=NOV).json()
    assert body["artefacts_created"] == [
        {
            "date": "2026-11-01",
            "artefact_id": str(first.id),
            "title": "Kickoff",
            "goal_id": str(goal.id),
        },
        {"date": "2026-11-07", "artefact_id": str(loose.id), "title": "Loose", "goal_id": None},
    ]


def test_calendar_leaves_out_archived_groups(
    auth_client: TestClient, db: Session, user: User
) -> None:
    archived = make_group(db, user, archived_at=datetime.now(UTC))
    make_goal(db, user, archived, start_date=date(2026, 11, 1), deadline=date(2026, 11, 20))
    assert auth_client.get("/api/calendar", params=NOV).json()["goals"] == []


def test_calendar_rejects_an_inverted_range(auth_client: TestClient) -> None:
    r = auth_client.get("/api/calendar", params={"from": "2026-11-30", "to": "2026-11-01"})
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"] == ["query", "from"]


def test_calendar_rejects_a_range_of_400_days_or_more(auth_client: TestClient) -> None:
    ok = auth_client.get("/api/calendar", params={"from": "2026-01-01", "to": "2027-02-04"})
    assert ok.status_code == 200  # 399 days apart
    r = auth_client.get("/api/calendar", params={"from": "2026-01-01", "to": "2027-02-05"})
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"] == ["query", "to"]


def test_calendar_requires_both_ends(auth_client: TestClient) -> None:
    assert auth_client.get("/api/calendar", params={"from": "2026-11-01"}).status_code == 422


def test_calendar_requires_a_session(client: TestClient) -> None:
    assert client.get("/api/calendar", params=NOV).status_code == 401
