"""End-to-end proof that the analysis works: every pattern planted in the demo seed is found."""

from collections.abc import Iterator
from datetime import UTC, date, datetime

import pytest
import time_machine
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import SESSION_COOKIE
from app.models import Goal, GoalLink, User
from app.repositories.goals import GoalRepo
from app.services.insights.engine import generate_insights
from app.services.insights.frame import build_frame
from app.services.insights.types import Insight, InsightKind
from scripts.seed_demo import DEMO_EMAIL, DEMO_PASSWORD, seed_demo

TODAY = date(2026, 10, 14)


@pytest.fixture(autouse=True)
def frozen_time() -> Iterator[None]:
    with time_machine.travel(datetime(2026, 10, 14, 12, tzinfo=UTC), tick=False):
        yield


@pytest.fixture
def insights(db: Session) -> list[Insight]:
    user = seed_demo(db, TODAY)
    return generate_insights(build_frame(db, user, 90))


def find(insights: list[Insight], kind: InsightKind, *words: str) -> list[Insight]:
    return [i for i in insights if i.kind == kind and all(w in i.title + i.detail for w in words)]


def test_finds_the_friday_skip(insights: list[Insight]) -> None:
    assert find(insights, InsightKind.WEEKDAY, "Workout", "Fridays")


def test_finds_workout_lifting_next_day_productivity(insights: list[Insight]) -> None:
    hits = [
        i
        for i in find(insights, InsightKind.DRIVER, "Workout")
        if i.metric == "productivity" and i.evidence["lag"] == 1 and i.evidence["effect"] > 0
    ]
    assert hits


def test_finds_sleep_and_mood(insights: list[Insight]) -> None:
    assert [
        i
        for i in insights
        if i.kind == InsightKind.DRIVER
        and i.evidence.get("driver") == "checkin:sleep_hours"
        and i.metric == "mood"
    ]


def test_finds_the_workout_gap(insights: list[Insight]) -> None:
    assert find(insights, InsightKind.GAP, "Workout")


def test_flags_the_deadlines_at_risk(insights: list[Insight]) -> None:
    assert find(insights, InsightKind.FORECAST, "Get my visa done")
    assert find(insights, InsightKind.FORECAST, "Apply to internships")


def test_flags_the_neglected_goal(insights: list[Insight]) -> None:
    assert find(insights, InsightKind.NEGLECT, "Read the internship handbook")


def test_seed_is_idempotent(db: Session) -> None:
    seed_demo(db, TODAY)
    seed_demo(db, TODAY)
    assert db.scalar(select(func.count()).select_from(User).where(User.email == DEMO_EMAIL)) == 1


def test_refuses_to_seed_outside_dev(monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts.seed_demo import main

    monkeypatch.setenv("APP_ENV", "prod")
    with pytest.raises(SystemExit, match="APP_ENV must be 'dev'"):
        main()


def test_demo_user_can_sign_in(db: Session, client: TestClient) -> None:
    seed_demo(db, TODAY)
    r = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    assert r.json()["email"] == DEMO_EMAIL
    assert SESSION_COOKIE in client.cookies
    assert client.get("/api/users/me").json()["email"] == DEMO_EMAIL


def test_demo_has_subtasks_and_cross_group_links(db: Session) -> None:
    user = seed_demo(db, TODAY)
    repo = GoalRepo(db, user.id)
    deploy = db.scalar(select(Goal).where(Goal.user_id == user.id, Goal.title == "Deploy the demo"))
    assert deploy is not None
    assert [g.title for g in repo.ancestors(deploy.id)] == [
        "Finish the ML course",
        "Build a portfolio project",
    ]
    kinds = sorted(
        k.value for k in db.scalars(select(GoalLink.kind).where(GoalLink.user_id == user.id))
    )
    assert kinds == ["leads_to", "related", "supports", "supports"]


def test_demo_fills_the_calendar(db: Session, client: TestClient) -> None:
    """The demo shows every calendar state: overlaps, overdue, open-ended, crunch, done, habit."""
    seed_demo(db, TODAY)
    client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
    r = client.get("/api/calendar", params={"from": "2026-10-01", "to": "2026-10-31"})
    assert r.status_code == 200, r.text
    cal = r.json()
    goals = cal["goals"]

    def days(g: dict[str, str]) -> int:
        return (date.fromisoformat(g["span_end"]) - date.fromisoformat(g["span_start"])).days

    long_spans = [g for g in goals if days(g) >= 60]
    assert len(long_spans) >= 2
    assert any(g["status"] == "active" and g["overdue_days"] == 4 for g in goals)
    assert any(g["open_ended"] for g in goals)
    assert any(g["status"] == "completed" and g["completed_on"][:7] == "2026-10" for g in goals)
    deadlines_by_week: dict[int, int] = {}
    for g in goals:
        if g["deadline"]:
            week = date.fromisoformat(g["deadline"]).isocalendar().week
            deadlines_by_week[week] = deadlines_by_week.get(week, 0) + 1
    assert max(deadlines_by_week.values()) >= 3
    assert any(p["end"] > p["start"] for p in cal["habit_periods"])
