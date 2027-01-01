from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
import time_machine
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Cadence, GoalKind, ProgressEntry, User
from tests.factories import make_entry, make_goal

NOW = datetime(2026, 10, 14, 12, 0, tzinfo=UTC)  # Wednesday


@pytest.fixture(autouse=True)
def frozen_time() -> Iterator[None]:
    with time_machine.travel(NOW, tick=False):
        yield


def entries_url(goal_id: object, day: str = "") -> str:
    return f"/api/goals/{goal_id}/entries" + (f"/{day}" if day else "")


class TestSetEntry:
    def test_creates_and_reports_progress(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        goal = make_goal(db, user, target_value=Decimal(10), unit="applications")
        r = auth_client.put(
            entries_url(goal.id, "2026-10-14"), json={"value": 3, "note": "LinkedIn"}
        )
        assert r.status_code == 200, r.text
        assert r.json() == {
            "entry_date": "2026-10-14",
            "value": 3,
            "note": "LinkedIn",
            "progress": 0.3,
            "progress_label": "3 / 10 applications",
            "target_reached": False,
        }

    def test_is_an_idempotent_upsert(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        goal = make_goal(db, user)
        url = entries_url(goal.id, "2026-10-13")
        auth_client.put(url, json={"value": 2, "note": "first"})
        r = auth_client.put(url, json={"value": 5})
        assert (r.json()["value"], r.json()["note"]) == (5, None)
        count = db.scalar(
            select(func.count()).select_from(ProgressEntry).where(ProgressEntry.goal_id == goal.id)
        )
        assert count == 1

    def test_zero_removes_the_day(self, auth_client: TestClient, db: Session, user: User) -> None:
        goal = make_goal(db, user)
        url = entries_url(goal.id, "2026-10-14")
        auth_client.put(url, json={"value": 2})
        assert auth_client.put(url, json={"value": 0}).status_code == 204
        assert auth_client.get(entries_url(goal.id)).json() == []

    def test_reports_reaching_the_target(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        goal = make_goal(db, user, target_value=Decimal(10))
        make_entry(db, goal, date(2026, 10, 1), 8)
        r = auth_client.put(entries_url(goal.id, "2026-10-14"), json={"value": 2})
        assert r.json()["target_reached"] is True
        assert r.json()["progress"] == 1

    def test_habit_progress_respects_minimum(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        goal = make_goal(
            db,
            user,
            kind=GoalKind.HABIT,
            cadence=Cadence.WEEKLY,
            cadence_target=Decimal(2),
            min_daily_value=Decimal(20),
            unit="minutes",
        )
        short = auth_client.put(entries_url(goal.id, "2026-10-12"), json={"value": 10}).json()
        assert short["progress_label"] == "0 / 2 this week"
        full = auth_client.put(entries_url(goal.id, "2026-10-13"), json={"value": 45}).json()
        assert full["progress_label"] == "1 / 2 this week"

    @pytest.mark.parametrize(
        "body", [{"value": -1}, {"value": "lots"}, {}, {"value": 1, "note": "x" * 2001}]
    )
    def test_validates_body(
        self, auth_client: TestClient, db: Session, user: User, body: dict[str, object]
    ) -> None:
        goal = make_goal(db, user)
        assert auth_client.put(entries_url(goal.id, "2026-10-14"), json=body).status_code == 422

    def test_cannot_log_the_future(self, auth_client: TestClient, db: Session, user: User) -> None:
        goal = make_goal(db, user)
        r = auth_client.put(entries_url(goal.id, "2026-10-15"), json={"value": 1})
        assert r.status_code == 422
        assert r.json()["error"]["details"][0]["loc"] == ["path", "entry_date"]

    def test_future_is_judged_in_the_users_timezone(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        user.timezone = "Asia/Tokyo"  # 12:00 UTC on the 14th is 21:00 in Tokyo
        db.flush()
        goal = make_goal(db, user)
        with time_machine.travel(datetime(2026, 10, 14, 16, 30, tzinfo=UTC), tick=False):
            # 01:30 on the 15th in Tokyo: the 15th is "today" there
            assert (
                auth_client.put(entries_url(goal.id, "2026-10-15"), json={"value": 1}).status_code
                == 200
            )
            assert (
                auth_client.put(entries_url(goal.id, "2026-10-16"), json={"value": 1}).status_code
                == 422
            )

    def test_cannot_log_long_before_the_goal_started(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        goal = make_goal(db, user, start_date=date(2026, 1, 1))
        assert (
            auth_client.put(entries_url(goal.id, "2024-12-31"), json={"value": 1}).status_code
            == 422
        )
        assert (
            auth_client.put(entries_url(goal.id, "2025-01-01"), json={"value": 1}).status_code
            == 200
        )


class TestIncrement:
    def test_adds_to_the_day(self, auth_client: TestClient, db: Session, user: User) -> None:
        goal = make_goal(db, user)
        url = entries_url(goal.id, "2026-10-14") + "/increment"
        assert auth_client.post(url, json={"delta": 1}).json()["value"] == 1
        r = auth_client.post(url, json={"delta": 2.5, "note": "evening"})
        assert (r.json()["value"], r.json()["note"]) == (3.5, "evening")
        assert auth_client.post(url, json={"delta": 1}).json()["note"] == "evening"  # note kept

    def test_undo_to_zero_removes_the_day(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        goal = make_goal(db, user)
        url = entries_url(goal.id, "2026-10-14") + "/increment"
        auth_client.post(url, json={"delta": 1})
        assert auth_client.post(url, json={"delta": -5}).status_code == 204
        assert auth_client.get(entries_url(goal.id)).json() == []

    def test_negative_on_empty_day_is_a_no_op(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        goal = make_goal(db, user)
        url = entries_url(goal.id, "2026-10-14") + "/increment"
        assert auth_client.post(url, json={"delta": -1}).status_code == 204

    def test_future_is_rejected(self, auth_client: TestClient, db: Session, user: User) -> None:
        goal = make_goal(db, user)
        url = entries_url(goal.id, "2026-10-20") + "/increment"
        assert auth_client.post(url, json={"delta": 1}).status_code == 422


class TestReadAndDelete:
    def test_lists_newest_first_within_range(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        goal = make_goal(db, user)
        for d in (date(2026, 6, 1), date(2026, 9, 1), date(2026, 10, 1), date(2026, 10, 10)):
            make_entry(db, goal, d, 1)
        default = auth_client.get(entries_url(goal.id)).json()  # last 90 days
        assert [e["entry_date"] for e in default] == ["2026-10-10", "2026-10-01", "2026-09-01"]
        ranged = auth_client.get(
            entries_url(goal.id), params={"from": "2026-10-01", "to": "2026-10-05"}
        ).json()
        assert [e["entry_date"] for e in ranged] == ["2026-10-01"]

    def test_rejects_inverted_range(self, auth_client: TestClient, db: Session, user: User) -> None:
        goal = make_goal(db, user)
        r = auth_client.get(entries_url(goal.id), params={"from": "2026-10-05", "to": "2026-10-01"})
        assert r.status_code == 422

    def test_delete(self, auth_client: TestClient, db: Session, user: User) -> None:
        goal = make_goal(db, user)
        make_entry(db, goal, date(2026, 10, 14), 1)
        assert auth_client.delete(entries_url(goal.id, "2026-10-14")).status_code == 204
        assert auth_client.delete(entries_url(goal.id, "2026-10-14")).status_code == 404

    def test_writes_refresh_goal_detail(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        goal = make_goal(db, user, target_value=Decimal(4))
        auth_client.put(entries_url(goal.id, "2026-10-14"), json={"value": 1, "note": "hi"})
        detail = auth_client.get(f"/api/goals/{goal.id}").json()
        assert detail["progress"] == 0.25
        assert detail["recent_entries"][0]["note"] == "hi"
