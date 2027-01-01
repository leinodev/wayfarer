from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from tests.factories import TEST_PASSWORD


def test_me_returns_current_user(auth_client: TestClient, user: User) -> None:
    body = auth_client.get("/api/users/me").json()
    assert body == {
        "id": str(user.id),
        "email": user.email,
        "display_name": user.display_name,
        "timezone": "UTC",
        "email_verified": True,
        "has_password": True,
        "deletion_scheduled_for": None,
        "created_at": body.get("created_at"),
        "onboarded": True,
    }
    # When the account was made: the web app offers installing it after a few days.
    assert datetime.fromisoformat(body["created_at"]) == user.created_at


def test_update_profile(auth_client: TestClient) -> None:
    r = auth_client.patch(
        "/api/users/me", json={"display_name": "  New Name ", "timezone": "Asia/Tokyo"}
    )
    assert r.status_code == 200
    assert r.json()["display_name"] == "New Name"
    assert r.json()["timezone"] == "Asia/Tokyo"


def test_update_profile_rejects_invalid_timezone(auth_client: TestClient) -> None:
    r = auth_client.patch("/api/users/me", json={"timezone": "Nowhere/Land"})
    assert r.status_code == 422


def test_partial_update_keeps_other_fields(auth_client: TestClient, user: User) -> None:
    r = auth_client.patch("/api/users/me", json={"timezone": "Europe/Paris"})
    assert r.json()["display_name"] == user.display_name


def test_change_password(auth_client: TestClient, user: User) -> None:
    r = auth_client.post(
        "/api/users/me/password",
        json={"current_password": TEST_PASSWORD, "new_password": "brand-new-password-1"},
    )
    assert r.status_code == 204
    auth_client.post("/api/auth/logout")
    old = auth_client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
    assert old.status_code == 401
    new = auth_client.post(
        "/api/auth/login", json={"email": user.email, "password": "brand-new-password-1"}
    )
    assert new.status_code == 200


def test_change_password_requires_current_password(auth_client: TestClient) -> None:
    r = auth_client.post(
        "/api/users/me/password",
        json={"current_password": "not-my-password", "new_password": "brand-new-password-1"},
    )
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"] == ["body", "current_password"]


def test_a_password_can_be_set_without_one(
    auth_client: TestClient, user: User, db: Session
) -> None:
    user.password_hash = None
    db.flush()
    assert auth_client.get("/api/users/me").json()["has_password"] is False
    r = auth_client.post("/api/users/me/password", json={"new_password": "first-password-1"})
    assert r.status_code == 204
    assert auth_client.get("/api/users/me").json()["has_password"] is True


def test_changing_needs_the_current_password_when_there_is_one(auth_client: TestClient) -> None:
    r = auth_client.post("/api/users/me/password", json={"new_password": "brand-new-password-1"})
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"] == ["body", "current_password"]
