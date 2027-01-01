"""Reminders end to end inside the backend: tick -> deliver -> email (broadcast) and push."""

import uuid
from datetime import UTC, date, datetime, time
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dates import user_today
from app.core.email import FakeSender
from app.core.email import deliver as deliver_email
from app.core.push import FakePushSender
from app.models import (
    GoalKind,
    Job,
    JobStatus,
    NotificationLog,
    NotificationPrefs,
    PushSubscription,
    User,
)
from app.services import notifications
from tests.emails import queued_emails
from tests.factories import make_checkin, make_goal, make_user

# Wednesday 14 October 2026, 12:00 UTC = 21:00 in Tokyo.
TOKYO_21 = datetime(2026, 10, 14, 12, 0, tzinfo=UTC)


def set_prefs(db: Session, user: User, **kw: Any) -> NotificationPrefs:
    values: dict[str, Any] = {
        "email": True,
        "push": False,
        "times": {"checkin": "21:00"},
        "weekly_day": 6,
    }
    prefs = NotificationPrefs(user_id=user.id, **(values | kw))
    db.add(prefs)
    db.flush()
    return prefs


def subscribe(
    db: Session, user: User, endpoint: str = "https://push.example/abc"
) -> PushSubscription:
    sub = PushSubscription(user_id=user.id, endpoint=endpoint, p256dh="key", auth="secret")
    db.add(sub)
    db.flush()
    return sub


def deliver_jobs(db: Session) -> list[dict[str, Any]]:
    jobs = db.scalars(
        select(Job).where(Job.kind == "notifications.deliver", Job.status == JobStatus.QUEUED)
    )
    return [dict(j.payload) for j in jobs]


def today_payload(user: User, kind: str) -> dict[str, str]:
    local = user_today(user.timezone).isoformat()
    return {"user_id": str(user.id), "kind": kind, "local_date": local}


class TestTick:
    def test_queues_exactly_one_reminder_at_the_right_instant(self, db: Session) -> None:
        user = make_user(db, timezone="Asia/Tokyo")
        set_prefs(db, user)

        assert notifications.tick(db, now=datetime(2026, 10, 14, 11, 55, tzinfo=UTC)) == 0
        assert notifications.tick(db, now=TOKYO_21) == 1
        assert notifications.tick(db, now=datetime(2026, 10, 14, 12, 5, tzinfo=UTC)) == 0
        assert deliver_jobs(db) == [
            {"user_id": str(user.id), "kind": "checkin", "local_date": "2026-10-14"}
        ]

    def test_skips_users_with_every_channel_off(self, db: Session) -> None:
        set_prefs(db, make_user(db, timezone="Asia/Tokyo"), email=False, push=False)
        assert notifications.tick(db, now=TOKYO_21) == 0

    def test_skips_email_only_users_whose_address_is_unverified(self, db: Session) -> None:
        set_prefs(db, make_user(db, timezone="Asia/Tokyo", email_verified_at=None))
        assert notifications.tick(db, now=TOKYO_21) == 0

    def test_nothing_in_quiet_hours(self, db: Session) -> None:
        user = make_user(db, timezone="Asia/Tokyo")
        set_prefs(db, user, quiet_start=time(20, 0), quiet_end=time(7, 0))
        assert notifications.tick(db, now=TOKYO_21) == 0

    def test_forgets_old_dedupe_rows(self, db: Session) -> None:
        user = make_user(db)
        db.add(NotificationLog(user_id=user.id, kind="checkin", local_date=date(2026, 8, 1)))
        db.flush()
        notifications.tick(db, now=TOKYO_21)
        assert db.scalar(select(func.count()).select_from(NotificationLog)) == 0


class TestDeliver:
    def test_checkin_reminder_by_email_on_the_broadcast_stream(
        self, db: Session, outbox: FakeSender
    ) -> None:
        user = make_user(db)
        set_prefs(db, user)
        notifications.deliver(db, today_payload(user, "checkin"))

        [email] = queued_emails(db)
        assert email["to"] == user.email
        assert email["template"] == "reminder"
        assert email["stream"] == "broadcast"
        assert email["params"]["heading"] == "Time for your check-in"
        assert email["params"]["link"].endswith("/checkin")

        deliver_email(db, email)
        [msg] = outbox.sent
        assert msg.stream == "broadcasts"
        headers = dict(msg.headers)
        assert headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
        assert headers["List-Unsubscribe"].startswith("<http")
        assert "/api/notifications/unsubscribe?token=" in headers["List-Unsubscribe"]

    def test_no_checkin_reminder_once_checked_in(self, db: Session) -> None:
        user = make_user(db)
        set_prefs(db, user)
        make_checkin(db, user, user_today("UTC"), mood=3, energy=3, stress=3, productivity=3)
        notifications.deliver(db, today_payload(user, "checkin"))
        assert queued_emails(db) == []

    def test_habits_reminder_names_habits_in_the_body_only(
        self, db: Session, pushes: FakePushSender
    ) -> None:
        user = make_user(db)
        set_prefs(db, user, push=True, times={"habits": "08:00"})
        subscribe(db, user)
        make_goal(
            db,
            user,
            title="Secret stretching",
            kind=GoalKind.HABIT,
            cadence="daily",
            cadence_target=1,
        )
        notifications.deliver(db, today_payload(user, "habits"))

        [email] = queued_emails(db)
        assert email["params"]["heading"] == "1 habit due today"
        assert "Secret stretching" in email["params"]["lines"]
        [(endpoint, msg)] = pushes.sent
        assert endpoint == "https://push.example/abc"
        assert msg.title == "1 habit due today"
        assert "Secret" not in msg.title + msg.body  # the lock screen shows these
        assert msg.url == "/today"

    def test_no_habits_reminder_when_nothing_is_due(
        self, db: Session, pushes: FakePushSender
    ) -> None:
        user = make_user(db)
        set_prefs(db, user, push=True)
        subscribe(db, user)
        notifications.deliver(db, today_payload(user, "habits"))
        assert queued_emails(db) == []
        assert pushes.sent == []

    def test_push_only_users_get_no_email(self, db: Session, pushes: FakePushSender) -> None:
        user = make_user(db)
        set_prefs(db, user, email=False, push=True)
        subscribe(db, user, "https://push.example/1")
        subscribe(db, user, "https://push.example/2")
        notifications.deliver(db, today_payload(user, "checkin"))
        assert queued_emails(db) == []
        assert sorted(e for e, _ in pushes.sent) == [
            "https://push.example/1",
            "https://push.example/2",
        ]

    def test_expired_push_subscriptions_are_removed(
        self, db: Session, pushes: FakePushSender
    ) -> None:
        user = make_user(db)
        set_prefs(db, user, email=False, push=True)
        subscribe(db, user, "https://push.example/gone")
        keep = subscribe(db, user, "https://push.example/ok")
        pushes.gone.add("https://push.example/gone")
        notifications.deliver(db, today_payload(user, "checkin"))
        assert list(db.scalars(select(PushSubscription.id))) == [keep.id]

    def test_weekly_review_lists_insights_with_their_evidence(self, db: Session) -> None:
        user = make_user(db)
        set_prefs(db, user, times={"weekly": "18:00"})
        make_goal(db, user, title="Write the thesis", kind=GoalKind.MILESTONE)  # long untouched
        notifications.deliver(db, today_payload(user, "weekly"))

        [email] = queued_emails(db)
        assert email["template"] == "weekly_review"
        assert "Write the thesis" in email["params"]["lines"]
        assert "Days idle" in email["params"]["lines"]  # the evidence behind the claim
        assert email["params"]["link"].endswith("/insights")

    def test_unknown_or_vanished_targets_are_ignored(self, db: Session) -> None:
        notifications.deliver(db, {})
        gone = {"user_id": str(uuid.uuid4()), "kind": "checkin", "local_date": "2026-10-14"}
        notifications.deliver(db, gone)
        user = make_user(db)
        set_prefs(db, user)
        notifications.deliver(db, today_payload(user, "nonsense"))
        assert queued_emails(db) == []


def test_unsubscribe_tokens_identify_one_user(db: Session) -> None:
    user = make_user(db)
    token = notifications.unsubscribe_token(user.id)
    assert notifications.user_for_unsubscribe(token) == user.id
    assert notifications.user_for_unsubscribe(token[:-2] + "xx") is None
    assert notifications.user_for_unsubscribe("garbage") is None
