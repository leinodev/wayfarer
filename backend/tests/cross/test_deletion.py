"""Delete my account: re-authentication, a 7-day grace period, cancelling, then the purge."""

import io
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cli import main as cli
from app.core.email import FakeSender
from app.core.modules import KNOWN_MODULES, load_modules
from app.db.base import Base
from app.models import ArtefactFileStatus, Goal, User
from app.services import deletion
from scripts.seed_demo import seed_demo, seed_modules
from tests.emails import emails_to, token_in
from tests.factories import TEST_PASSWORD, make_artefact, make_artefact_file, make_goal, make_user
from tests.fakes import FakeStorage

TODAY = date(2026, 12, 1)


def login(client: TestClient, user: User) -> None:
    r = client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
    assert r.status_code == 200, r.text


def test_deletion_needs_the_password(client: TestClient, db: Session, user: User) -> None:
    login(client, user)
    r = client.post("/api/users/me/deletion", json={"password": "wrong-password-1"})
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"] == ["body", "password"]
    db.refresh(user)
    assert user.purge_after is None


def test_scheduling_signs_out_everywhere_and_emails_a_cancel_link(
    client: TestClient, db: Session, user: User
) -> None:
    login(client, user)
    version = user.token_version
    r = client.post("/api/users/me/deletion", json={"password": TEST_PASSWORD})
    assert r.status_code == 202, r.text
    assert r.json()["status"] == "scheduled"
    db.refresh(user)
    assert user.purge_after is not None
    left = user.purge_after - datetime.now(UTC)
    assert timedelta(days=6, hours=23) < left <= timedelta(days=7)
    assert user.token_version == version + 1
    assert client.get("/api/users/me").status_code == 401

    email = emails_to(db, user.email)[-1]
    assert email["template"] == "deletion_scheduled"
    assert "/cancel-deletion#token=" in email["params"]["link"]


def test_signing_in_during_the_grace_period_shows_the_date(
    client: TestClient, db: Session, user: User
) -> None:
    deletion.schedule(db, user)
    login(client, user)
    me = client.get("/api/users/me").json()
    assert me["deletion_scheduled_for"] is not None


def test_the_emailed_link_cancels_once(client: TestClient, db: Session, user: User) -> None:
    deletion.schedule(db, user)
    token = token_in(emails_to(db, user.email)[-1])
    r = client.post("/api/auth/deletion/cancel", json={"token": token})
    assert r.status_code == 200
    db.refresh(user)
    assert user.purge_after is None
    assert emails_to(db, user.email)[-1]["template"] == "deletion_cancelled"
    again = client.post("/api/auth/deletion/cancel", json={"token": token})
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "link_expired"


def test_cancel_from_settings(client: TestClient, db: Session, user: User) -> None:
    deletion.schedule(db, user)
    login(client, user)
    r = client.delete("/api/users/me/deletion")
    assert r.status_code == 200
    assert r.json()["deletion_scheduled_for"] is None


def test_accounts_without_a_password_confirm_by_email(client: TestClient, db: Session) -> None:
    user = make_user(db)
    login(client, user)
    user.password_hash = None
    db.flush()
    r = client.post("/api/users/me/deletion", json={})
    assert r.status_code == 202
    assert r.json()["status"] == "confirm_sent"
    db.refresh(user)
    assert user.purge_after is None

    email = emails_to(db, user.email)[-1]
    assert email["template"] == "deletion_confirm"
    confirmed = client.post("/api/auth/deletion/confirm", json={"token": token_in(email)})
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "scheduled"
    db.refresh(user)
    assert user.purge_after is not None


# --- the purge -------------------------------------------------------------------------------


@pytest.fixture
def doomed(db: Session, storage: FakeStorage) -> User:
    user = seed_demo(db, TODAY)
    seed_modules(db, user, TODAY, ["finances", "travelling"])
    goal = db.scalars(select(Goal).where(Goal.user_id == user.id)).first()
    f = make_artefact_file(db, make_artefact(db, goal, user), status=ArtefactFileStatus.READY)
    storage.put(f.storage_key, 1, "text/plain", data=b"x")
    storage.put(f"users/{user.id}/exports/old.zip", 2, "application/zip", data=b"PK")
    db.flush()
    return user


def rows_with(db: Session, user_id: object) -> dict[str, int]:
    left: dict[str, int] = {}
    for md in [Base.metadata, *(s.metadata for s in load_modules(KNOWN_MODULES))]:
        for table in md.sorted_tables:
            if "user_id" in table.c:
                n = db.scalar(select(func.count()).where(table.c.user_id == user_id)) or 0
                if n:
                    left[table.name] = n
    return left


def test_the_purge_leaves_nothing_behind(
    db: Session, doomed: User, storage: FakeStorage, outbox: FakeSender
) -> None:
    survivor = make_user(db)
    make_goal(db, survivor)
    storage.put(f"users/{survivor.id}/artefacts/a/b", 1, "text/plain")
    waiting = make_user(db)
    deletion.schedule(db, waiting)

    uid, email = doomed.id, doomed.email
    doomed.purge_after = datetime.now(UTC) - timedelta(minutes=1)
    db.flush()
    assert rows_with(db, uid)  # plenty before

    purged = deletion.purge_due(db, deletion.purge_specs(), storage, outbox)

    assert purged == 1
    assert db.get(User, uid) is None
    assert rows_with(db, uid) == {}
    assert storage.list_keys(f"users/{uid}/") == []
    assert storage.list_keys(f"users/{survivor.id}/") == [f"users/{survivor.id}/artefacts/a/b"]
    assert rows_with(db, survivor.id) == {"goal_groups": 1, "goals": 1}
    assert db.get(User, waiting.id) is not None  # its grace period isn't over
    assert emails_to(db, email)[-1]["template"] == "account_deleted"
    assert outbox.unsuppressed == [email]


def test_the_purge_reaches_modules_that_are_switched_off() -> None:
    assert {s.id for s in deletion.purge_specs()} == set(KNOWN_MODULES)


def test_operators_can_purge_now(db: Session, storage: FakeStorage) -> None:
    user = make_user(db, email="gone@example.com")
    make_goal(db, user)
    argv = ["purge-user", "--email", "gone@example.com"]
    assert cli(argv, stdin=io.StringIO(""), db=db, storage=storage) == 2  # needs --yes
    assert cli([*argv, "--yes"], stdin=io.StringIO(""), db=db, storage=storage) == 0
    assert db.get(User, user.id) is None
    assert cli([*argv, "--yes"], stdin=io.StringIO(""), db=db, storage=storage) == 1
