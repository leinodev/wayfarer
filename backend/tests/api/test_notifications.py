"""Notification preferences, push subscriptions, one-click unsubscribe and the test send."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.push import FakePushSender
from app.models import NotificationPrefs, PushSubscription, User
from app.services.notifications import unsubscribe_token
from tests.emails import queued_emails
from tests.factories import make_user

SUB = {"endpoint": "https://push.example/device-1", "keys": {"p256dh": "BKey", "auth": "secret"}}
OFF = {"email": False, "push": False, "times": {}, "weekly_day": 6}


def test_preferences_default_to_off_with_suggested_times(auth_client: TestClient) -> None:
    body = auth_client.get("/api/notifications/prefs").json()
    assert body == {
        "email": False,
        "push": False,
        "times": {"checkin": "21:00", "weekly": "18:00"},
        "weekly_day": 6,
        "quiet_start": None,
        "quiet_end": None,
        "kinds": [
            {"kind": "checkin", "label": "Check-in reminder"},
            {"kind": "habits", "label": "Habits due today"},
            {"kind": "weekly", "label": "Weekly review email"},
        ],
    }


def test_save_preferences(auth_client: TestClient, db: Session, user: User) -> None:
    r = auth_client.put(
        "/api/notifications/prefs",
        json={
            "email": True,
            "push": False,
            "times": {"checkin": "20:30", "habits": "08:00"},
            "weekly_day": 0,
            "quiet_start": "22:00",
            "quiet_end": "07:00",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["times"] == {"checkin": "20:30", "habits": "08:00"}
    assert r.json()["quiet_start"] == "22:00"
    prefs = db.scalar(select(NotificationPrefs).where(NotificationPrefs.user_id == user.id))
    assert prefs is not None
    assert prefs.email
    assert prefs.weekly_day == 0


def test_preferences_are_validated(auth_client: TestClient) -> None:
    bad = [
        OFF | {"times": {"checkin": "25:00"}},
        OFF | {"times": {"unknown.kind": "08:00"}},
        OFF | {"weekly_day": 7},
        OFF | {"quiet_start": "22:00"},  # both or neither
    ]
    for body in bad:
        assert auth_client.put("/api/notifications/prefs", json=body).status_code == 422, body


def test_email_reminders_need_a_confirmed_address(
    auth_client: TestClient, db: Session, user: User
) -> None:
    user.email_verified_at = None
    db.flush()
    r = auth_client.put("/api/notifications/prefs", json=OFF | {"email": True})
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"][-1] == "email"


def test_push_needs_a_subscribed_device(auth_client: TestClient) -> None:
    body = OFF | {"push": True}
    r = auth_client.put("/api/notifications/prefs", json=body)
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"][-1] == "push"
    assert auth_client.post("/api/notifications/push-subscriptions", json=SUB).status_code == 204
    assert auth_client.put("/api/notifications/prefs", json=body).status_code == 200


def test_push_subscriptions_upsert_and_delete(
    auth_client: TestClient, db: Session, user: User
) -> None:
    assert auth_client.post("/api/notifications/push-subscriptions", json=SUB).status_code == 204
    renewed = SUB | {"keys": {"p256dh": "BNew", "auth": "new"}}
    r = auth_client.post("/api/notifications/push-subscriptions", json=renewed)
    assert r.status_code == 204
    [sub] = db.scalars(select(PushSubscription))
    assert sub.user_id == user.id
    assert sub.p256dh == "BNew"

    r = auth_client.request(
        "DELETE", "/api/notifications/push-subscriptions", json={"endpoint": SUB["endpoint"]}
    )
    assert r.status_code == 204
    assert list(db.scalars(select(PushSubscription))) == []


def test_push_endpoints_must_be_https(auth_client: TestClient) -> None:
    bad = SUB | {"endpoint": "http://push.example/x"}
    assert auth_client.post("/api/notifications/push-subscriptions", json=bad).status_code == 422


def test_deleting_only_touches_your_own_devices(auth_client: TestClient, db: Session) -> None:
    other = make_user(db)
    db.add(PushSubscription(user_id=other.id, endpoint=SUB["endpoint"], p256dh="k", auth="a"))
    db.flush()
    r = auth_client.request(
        "DELETE", "/api/notifications/push-subscriptions", json={"endpoint": SUB["endpoint"]}
    )
    assert r.status_code == 204
    assert db.scalar(select(PushSubscription.user_id)) == other.id


def test_one_click_unsubscribe_needs_no_session(client: TestClient, db: Session) -> None:
    user = make_user(db)
    db.add(NotificationPrefs(user_id=user.id, email=True, push=False, times={}, weekly_day=6))
    db.flush()
    token = unsubscribe_token(user.id)

    # Link scanners follow GETs: those must change nothing.
    assert client.get(f"/api/notifications/unsubscribe?token={token}").status_code == 405
    r = client.post(
        f"/api/notifications/unsubscribe?token={token}",
        content="List-Unsubscribe=One-Click",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert r.status_code == 200
    prefs = db.scalar(select(NotificationPrefs).where(NotificationPrefs.user_id == user.id))
    assert prefs is not None
    assert prefs.email is False


def test_unsubscribe_rejects_bad_tokens(client: TestClient) -> None:
    r = client.post("/api/notifications/unsubscribe?token=nope")
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_token"


def test_send_a_test_notification(
    auth_client: TestClient, db: Session, pushes: FakePushSender
) -> None:
    auth_client.post("/api/notifications/push-subscriptions", json=SUB)
    r = auth_client.post("/api/notifications/test")
    assert r.status_code == 200
    assert r.json() == {"push": 1, "email": True}
    assert [m.title for _, m in pushes.sent] == ["Notifications work"]
    [email] = queued_emails(db)
    assert email["template"] == "reminder"
    assert email["stream"] == "broadcast"


def test_notifications_need_a_session(client: TestClient) -> None:
    assert client.get("/api/notifications/prefs").status_code == 401
