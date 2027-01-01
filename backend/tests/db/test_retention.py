"""Inactive accounts: warnings at 12 and 23 months, deletion scheduled at 24 (when enabled)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import User
from app.services import deletion, retention
from tests.emails import emails_to
from tests.factories import make_user

NOW = datetime(2027, 6, 1, 12, tzinfo=UTC)


def idle(db: Session, days: int) -> User:
    user = make_user(db)
    user.last_active_at = NOW - timedelta(days=days)
    db.flush()
    return user


@pytest.fixture
def enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "retention_enabled", True)


def test_authenticated_requests_refresh_activity_once_a_day(
    auth_client: TestClient, db: Session, user: User
) -> None:
    user.last_active_at = datetime.now(UTC) - timedelta(days=2)
    user.inactivity_notice = 1
    db.flush()
    assert auth_client.get("/api/users/me").status_code == 200
    db.refresh(user)
    assert datetime.now(UTC) - user.last_active_at < timedelta(minutes=1)
    assert user.inactivity_notice == 0

    recent = user.last_active_at - timedelta(hours=3)
    user.last_active_at = recent
    db.flush()
    auth_client.get("/api/users/me")
    db.refresh(user)
    assert user.last_active_at == recent  # not rewritten on every request


def test_the_sweep_does_nothing_when_disabled(db: Session) -> None:
    idle(db, 800)
    assert retention.sweep(db, now=NOW) == 0


def test_warnings_then_scheduled_deletion(db: Session, enabled: None) -> None:
    fresh = idle(db, 100)
    first = idle(db, 365)
    second = idle(db, 700)
    last = idle(db, 730)

    retention.sweep(db, now=NOW)

    assert emails_to(db, fresh.email) == []
    warned = emails_to(db, first.email)
    assert [e["template"] for e in warned] == ["inactivity_warning"]
    assert warned[0]["params"]["days_left"] == "365"
    assert first.inactivity_notice == 1
    # Skipping straight to the second warning sends one email, not two.
    assert [e["template"] for e in emails_to(db, second.email)] == ["inactivity_warning"]
    assert second.inactivity_notice == 2
    assert last.purge_after is not None
    assert emails_to(db, last.email)[-1]["template"] == "deletion_scheduled"

    retention.sweep(db, now=NOW + timedelta(hours=1))
    assert len(emails_to(db, first.email)) == 1
    assert len(emails_to(db, last.email)) == 1


def test_already_scheduled_accounts_are_left_alone(db: Session, enabled: None) -> None:
    user = idle(db, 800)
    deletion.schedule(db, user, now=NOW)
    before = len(emails_to(db, user.email))
    retention.sweep(db, now=NOW)
    assert len(emails_to(db, user.email)) == before
