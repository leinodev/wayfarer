"""First run: templates, sample data, the reminder time, and the onboarded flag."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DailyCheckin, Goal, GoalGroup, NotificationPrefs, User

BLANK = {
    "areas": ["health"],
    "templates": [],
    "sample_data": False,
    "checkin_time": None,
    "email_reminder": False,
}


def fresh(db: Session, user: User) -> None:
    user.onboarded_at = None
    db.flush()


def test_new_accounts_have_not_onboarded(auth_client: TestClient, db: Session, user: User) -> None:
    fresh(db, user)
    assert auth_client.get("/api/users/me").json()["onboarded"] is False


def test_templates_are_listed_by_area(auth_client: TestClient) -> None:
    templates = auth_client.get("/api/onboarding/templates").json()
    sleep = next(t for t in templates if t["id"] == "sleep-better")
    assert sleep["area"] == "health"
    assert sleep["title"] == "Sleep better"
    assert sleep["goal_count"] >= 1
    assert {"id", "area", "title", "summary", "goal_count", "habit_count"} == set(sleep)


def test_completing_applies_templates_and_stores_the_reminder(
    auth_client: TestClient, db: Session, user: User
) -> None:
    fresh(db, user)
    body = BLANK | {
        "templates": ["sleep-better", "ship-side-project"],
        "checkin_time": "20:30",
        "email_reminder": True,
    }
    r = auth_client.post("/api/onboarding/complete", json=body)
    assert r.status_code == 200, r.text

    topics = {g.name for g in db.scalars(select(GoalGroup).where(GoalGroup.user_id == user.id))}
    assert len(topics) == 2
    goals = list(db.scalars(select(Goal).where(Goal.user_id == user.id)))
    assert any(g.parent_goal_id is not None for g in goals)  # subtasks come along
    first = r.json()["first_log"]
    assert 1 <= len(first) <= 3
    assert {f["id"] for f in first} <= {str(g.id) for g in goals}
    assert {"id", "title", "kind", "unit"} == set(first[0])

    prefs = db.scalar(select(NotificationPrefs).where(NotificationPrefs.user_id == user.id))
    assert prefs is not None
    assert prefs.times["checkin"] == "20:30"
    assert prefs.email is True
    assert auth_client.get("/api/users/me").json()["onboarded"] is True
    assert auth_client.post("/api/onboarding/complete", json=body).status_code == 409


def test_unconfirmed_addresses_store_the_time_without_email(
    auth_client: TestClient, db: Session, user: User
) -> None:
    fresh(db, user)
    user.email_verified_at = None
    db.flush()
    body = BLANK | {"checkin_time": "21:15", "email_reminder": True}
    assert auth_client.post("/api/onboarding/complete", json=body).status_code == 200
    prefs = db.scalar(select(NotificationPrefs).where(NotificationPrefs.user_id == user.id))
    assert prefs is not None
    assert (prefs.times["checkin"], prefs.email) == ("21:15", False)


def test_sample_data_from_the_welcome_flow(
    auth_client: TestClient, db: Session, user: User
) -> None:
    fresh(db, user)
    r = auth_client.post("/api/onboarding/complete", json=BLANK | {"sample_data": True})
    assert r.status_code == 200
    assert db.scalar(select(GoalGroup.is_demo).where(GoalGroup.user_id == user.id)) is True
    assert auth_client.get("/api/demo").json() == {"active": True}


def test_completion_is_validated(auth_client: TestClient, db: Session, user: User) -> None:
    fresh(db, user)
    bad = [
        BLANK | {"areas": []},
        BLANK | {"areas": ["health", "career", "mind", "creative"]},
        BLANK | {"areas": ["astrology"]},
        BLANK | {"templates": ["no-such-template"]},
        BLANK | {"checkin_time": "7pm"},
    ]
    for body in bad:
        assert auth_client.post("/api/onboarding/complete", json=body).status_code == 422, body


def test_skip_marks_onboarded_and_creates_nothing(
    auth_client: TestClient, db: Session, user: User
) -> None:
    fresh(db, user)
    assert auth_client.post("/api/onboarding/skip").status_code == 204
    assert db.scalar(select(GoalGroup.id).where(GoalGroup.user_id == user.id)) is None
    db.refresh(user)
    assert user.onboarded_at is not None


def test_demo_api_creates_and_removes(auth_client: TestClient, db: Session, user: User) -> None:
    assert auth_client.get("/api/demo").json() == {"active": False}
    assert auth_client.post("/api/demo").status_code == 201
    assert auth_client.post("/api/demo").status_code == 409
    assert auth_client.delete("/api/demo").status_code == 204
    assert auth_client.get("/api/demo").json() == {"active": False}
    assert db.scalar(select(DailyCheckin.id).where(DailyCheckin.user_id == user.id)) is None


def test_editing_a_sample_checkin_makes_it_yours(
    auth_client: TestClient, db: Session, user: User
) -> None:
    auth_client.post("/api/demo")
    sample = db.scalars(
        select(DailyCheckin).where(DailyCheckin.user_id == user.id, DailyCheckin.is_demo.is_(True))
    ).first()
    assert sample is not None
    day = sample.checkin_date.isoformat()
    r = auth_client.put(
        f"/api/checkins/{day}", json={"mood": 5, "energy": 4, "stress": 2, "productivity": 4}
    )
    assert r.status_code == 200, r.text
    auth_client.delete("/api/demo")
    kept = db.scalar(select(DailyCheckin).where(DailyCheckin.user_id == user.id))
    assert kept is not None
    assert kept.mood == 5


def test_insights_say_what_unlocks_when(auth_client: TestClient) -> None:
    body = auth_client.get("/api/insights").json()
    locked = {i["kind"]: i for i in body["locked"]}
    assert locked["correlation"]["unlocks_in_days"] == 14
    assert {"kind", "title", "reason", "needed", "have", "unlocks_in_days"} == set(
        locked["correlation"]
    )
