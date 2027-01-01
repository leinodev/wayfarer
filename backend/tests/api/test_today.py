from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
import time_machine
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Cadence, GoalKind, GoalStatus, LinkKind, User
from tests.factories import (
    make_checkin,
    make_entry,
    make_goal,
    make_group,
    make_link,
    make_step,
)

NOW = datetime(2026, 10, 14, 12, 0, tzinfo=UTC)  # Wednesday
TODAY = date(2026, 10, 14)


@pytest.fixture(autouse=True)
def frozen_time() -> Iterator[None]:
    with time_machine.travel(NOW, tick=False):
        yield


def titles(body: dict[str, Any]) -> list[str]:
    return [item["goal"]["title"] for item in body["items"]]


def test_empty_account(auth_client: TestClient) -> None:
    body = auth_client.get("/api/today").json()
    assert body == {
        "date": "2026-10-14",
        "checkin": None,
        "items": [],
        "summary": {"urgent": 0, "habits_due": 0, "habits_done": 0},
    }


def test_ranks_by_urgency_with_reasons(auth_client: TestClient, db: Session, user: User) -> None:
    internship = make_group(db, user, name="Internship", color="sky")
    visa = make_goal(
        db,
        user,
        internship,
        title="Get my visa done",
        kind=GoalKind.MILESTONE,
        priority=1,
        start_date=date(2026, 10, 1),
        deadline=date(2026, 10, 17),
    )
    for i, title in enumerate(["Book appointment", "Collect documents", "Pay fee"]):
        make_step(
            db,
            visa,
            title=title,
            sort_order=i,
            done_at=datetime(2026, 10, 13, 9, tzinfo=UTC) if i == 0 else None,
        )
    make_goal(db, user, internship, title="Someday reading", priority=4, start_date=TODAY)

    body = auth_client.get("/api/today").json()
    assert titles(body) == ["Get my visa done", "Someday reading"]
    top = body["items"][0]
    assert top["group"] == {"id": str(internship.id), "name": "Internship", "color": "sky"}
    assert top["state"] == "due_soon"
    assert top["reasons"][0] == {"text": "Due in 3 days", "tone": "warn"}
    assert top["next_step"]["title"] == "Collect documents"
    assert top["goal"]["progress_label"] == "1 / 3 steps"
    assert top["score"] > body["items"][1]["score"]
    assert body["summary"]["urgent"] == 1


def test_only_active_goals_in_visible_groups(
    auth_client: TestClient, db: Session, user: User
) -> None:
    visible = make_group(db, user, name="Visible")
    archived = make_group(db, user, name="Archived", archived_at=NOW)
    make_goal(db, user, visible, title="Active")
    for status in (GoalStatus.PAUSED, GoalStatus.COMPLETED, GoalStatus.CANCELLED):
        make_goal(db, user, visible, title=status.value, status=status)
    make_goal(db, user, archived, title="Hidden")
    reached = make_goal(db, user, visible, title="Reached", target_value=Decimal(2))
    make_entry(db, reached, date(2026, 10, 10), 2)
    assert titles(auth_client.get("/api/today").json()) == ["Active"]


def test_habits_report_the_period_and_finished_ones_sink(
    auth_client: TestClient, db: Session, user: User
) -> None:
    health = make_group(db, user, name="Health")
    workout = make_goal(
        db,
        user,
        health,
        title="Workout",
        kind=GoalKind.HABIT,
        cadence=Cadence.WEEKLY,
        cadence_target=Decimal(3),
        priority=1,
    )
    make_entries_on(db, workout, date(2026, 10, 12), date(2026, 10, 13))
    meditate = make_goal(
        db,
        user,
        health,
        title="Meditate",
        kind=GoalKind.HABIT,
        cadence=Cadence.WEEKLY,
        cadence_target=Decimal(1),
        priority=1,
    )
    make_entries_on(db, meditate, date(2026, 10, 12))
    make_goal(db, user, health, title="Low target", priority=4, start_date=TODAY)
    make_entry(db, workout, TODAY, 40)

    body = auth_client.get("/api/today").json()
    assert titles(body)[-1] == "Meditate"
    by_title = {i["goal"]["title"]: i for i in body["items"]}
    assert by_title["Workout"]["state"] == "habit_done"  # 3 of 3 including today
    assert by_title["Workout"]["logged_today"] == 40
    assert by_title["Meditate"]["reasons"][0] == {"text": "Done for this week", "tone": "good"}
    assert body["summary"] == {"urgent": 0, "habits_due": 0, "habits_done": 2}


def make_entries_on(db: Session, goal: Any, *days: date) -> None:
    for d in days:
        make_entry(db, goal, d, 1)


def test_blocked_goals_name_their_blocker(auth_client: TestClient, db: Session, user: User) -> None:
    group = make_group(db, user)
    visa = make_goal(db, user, group, title="Get my visa done", kind=GoalKind.MILESTONE)
    flight = make_goal(db, user, group, title="Book flight")
    make_link(db, visa, flight, LinkKind.BLOCKS)
    item = next(
        i
        for i in auth_client.get("/api/today").json()["items"]
        if i["goal"]["title"] == "Book flight"
    )
    assert item["reasons"][0] == {"text": "Blocked by Get my visa done", "tone": "neutral"}

    visa.status = GoalStatus.COMPLETED
    db.flush()
    item = next(
        i
        for i in auth_client.get("/api/today").json()["items"]
        if i["goal"]["id"] == str(flight.id)
    )
    assert all(not r["text"].startswith("Blocked") for r in item["reasons"])


def test_recent_step_counts_as_activity(auth_client: TestClient, db: Session, user: User) -> None:
    group = make_group(db, user)
    goal = make_goal(db, user, group, kind=GoalKind.MILESTONE, start_date=date(2026, 9, 1))
    make_step(db, goal, done_at=datetime(2026, 10, 12, 8, tzinfo=UTC))
    make_step(db, goal)
    reasons = auth_client.get("/api/today").json()["items"][0]["reasons"]
    assert all(not r["text"].startswith("Not touched") for r in reasons)


def test_sort_modes(auth_client: TestClient, db: Session, user: User) -> None:
    group = make_group(db, user)
    make_goal(
        db,
        user,
        group,
        title="low-overdue",
        priority=4,
        start_date=date(2026, 10, 1),
        deadline=date(2026, 10, 13),
    )
    make_goal(
        db,
        user,
        group,
        title="critical-far",
        priority=1,
        start_date=TODAY,
        deadline=date(2026, 12, 31),
    )
    make_goal(db, user, group, title="none", priority=3, start_date=TODAY)
    by_priority = titles(auth_client.get("/api/today", params={"sort": "priority"}).json())
    assert by_priority == ["critical-far", "none", "low-overdue"]
    by_deadline = titles(auth_client.get("/api/today", params={"sort": "deadline"}).json())
    assert by_deadline == ["low-overdue", "critical-far", "none"]
    assert auth_client.get("/api/today", params={"sort": "random"}).status_code == 422


def test_group_filter(auth_client: TestClient, db: Session, user: User, other_user: User) -> None:
    a, b = make_group(db, user, name="A"), make_group(db, user, name="B")
    make_goal(db, user, a, title="in A")
    make_goal(db, user, b, title="in B")
    assert titles(auth_client.get("/api/today", params={"group_id": str(a.id)}).json()) == ["in A"]
    foreign = make_group(db, other_user)
    assert auth_client.get("/api/today", params={"group_id": str(foreign.id)}).status_code == 404


def test_includes_todays_checkin(auth_client: TestClient, db: Session, user: User) -> None:
    make_checkin(db, user, TODAY, mood=4, productivity=3)
    make_checkin(db, user, date(2026, 10, 13), mood=1)
    checkin = auth_client.get("/api/today").json()["checkin"]
    assert (checkin["checkin_date"], checkin["mood"]) == ("2026-10-14", 4)


def test_requires_auth(client: TestClient) -> None:
    assert client.get("/api/today").status_code == 401


def test_multiple_blockers_are_summarised(auth_client: TestClient, db: Session, user: User) -> None:
    group = make_group(db, user)
    flight = make_goal(db, user, group, title="Book flight")
    visa = make_goal(db, user, group, title="Get my visa done", kind=GoalKind.MILESTONE, priority=1)
    money = make_goal(db, user, group, title="Save money", kind=GoalKind.MILESTONE, priority=2)
    make_link(db, money, flight, LinkKind.BLOCKS)
    make_link(db, visa, flight, LinkKind.BLOCKS)
    make_link(db, visa, money, LinkKind.SUPPORTS)  # other kinds never block
    items = {i["goal"]["title"]: i for i in auth_client.get("/api/today").json()["items"]}
    assert items["Book flight"]["reasons"][0]["text"] == "Blocked by Get my visa done and 1 more"
    assert all(not r["text"].startswith("Blocked") for r in items["Save money"]["reasons"])


def test_a_blocker_in_another_group_still_blocks_when_filtered(
    auth_client: TestClient, db: Session, user: User
) -> None:
    admin = make_group(db, user, name="Admin")
    internship = make_group(db, user, name="Internship")
    visa = make_goal(db, user, admin, title="Get visa", kind=GoalKind.MILESTONE)
    apply = make_goal(db, user, internship, title="Apply")
    make_link(db, visa, apply, LinkKind.BLOCKS)
    body = auth_client.get("/api/today", params={"group_id": str(internship.id)}).json()
    assert [i["goal"]["title"] for i in body["items"]] == ["Apply"]
    assert body["items"][0]["reasons"][0]["text"] == "Blocked by Get visa"


def test_goals_blocked_by_status_stay_on_today_lower_down(
    auth_client: TestClient, db: Session, user: User
) -> None:
    group = make_group(db, user)
    visa = make_goal(db, user, group, title="Get my visa done", kind=GoalKind.MILESTONE)
    flight = make_goal(db, user, group, title="Book flight", priority=1)
    r = auth_client.post(
        f"/api/goals/{visa.id}/links",
        json={"target_goal_id": str(flight.id), "kind": "blocks"},
    )
    assert r.status_code == 201
    items = auth_client.get("/api/today").json()["items"]
    [item] = [i for i in items if i["goal"]["title"] == "Book flight"]
    assert item["goal"]["status"] == "blocked"
    assert item["reasons"][0] == {"text": "Blocked by Get my visa done", "tone": "neutral"}
    assert items[-1]["goal"]["title"] == "Book flight"


def test_a_goal_blocked_by_hand_shows_its_reason(
    auth_client: TestClient, db: Session, user: User
) -> None:
    group = make_group(db, user)
    flat = make_goal(db, user, group, title="Rent a flat", kind=GoalKind.MILESTONE)
    r = auth_client.patch(
        f"/api/goals/{flat.id}", json={"status": "blocked", "status_comment": "Waiting for bank"}
    )
    assert r.status_code == 200, r.text
    [item] = auth_client.get("/api/today").json()["items"]
    assert item["reasons"][0] == {"text": "Blocked: Waiting for bank", "tone": "neutral"}
