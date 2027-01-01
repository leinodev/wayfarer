"""Modules add reminder kinds through ModuleSpec.reminders; Finances reminds about bills."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.dates import user_today
from app.core.modules import load_modules
from app.core.push import FakePushSender
from app.models import NotificationPrefs, PushSubscription, User
from app.services import notifications
from tests.emails import queued_emails
from tests.finances.factories import make_item


def test_enabled_modules_offer_their_reminder_kinds(auth_client: TestClient) -> None:
    kinds = auth_client.get("/api/notifications/prefs").json()["kinds"]
    assert {"kind": "finances.bills", "label": "Bills due"} in kinds
    body = {"email": False, "push": False, "times": {"finances.bills": "09:00"}, "weekly_day": 6}
    assert auth_client.put("/api/notifications/prefs", json=body).status_code == 200


def test_bills_due_today_are_sent(db: Session, user: User, pushes: FakePushSender) -> None:
    today = user_today(user.timezone)
    make_item(db, user, title="Flat rent", start_date=today)  # monthly, first due today
    db.add(NotificationPrefs(user_id=user.id, email=True, push=True, times={}, weekly_day=6))
    db.add(
        PushSubscription(user_id=user.id, endpoint="https://push.example/x", p256dh="k", auth="a")
    )
    db.flush()

    payload = {"user_id": str(user.id), "kind": "finances.bills", "local_date": today.isoformat()}
    notifications.deliver(db, payload, specs=load_modules(["finances"]))

    [email] = queued_emails(db)
    assert email["params"]["heading"] == "1 bill due"
    assert "Flat rent" in email["params"]["lines"]
    assert email["params"]["link"].endswith("/finances")
    [(_, msg)] = pushes.sent
    assert "Flat rent" not in msg.title + msg.body


def test_module_kinds_are_unknown_while_the_module_is_off(db: Session, user: User) -> None:
    db.add(NotificationPrefs(user_id=user.id, email=True, push=False, times={}, weekly_day=6))
    db.flush()
    payload = {"user_id": str(user.id), "kind": "finances.bills", "local_date": "2026-10-14"}
    notifications.deliver(db, payload, specs=[])
    assert queued_emails(db) == []
