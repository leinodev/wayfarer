import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import SESSION_COOKIE
from app.models import User
from tests.factories import TEST_PASSWORD, make_user


def test_login_sets_session_cookie(client: TestClient, db: Session) -> None:
    user = make_user(db, email="ana@example.com")
    r = client.post("/api/auth/login", json={"email": "ANA@example.com", "password": TEST_PASSWORD})
    assert r.status_code == 200
    assert r.json()["id"] == str(user.id)
    assert client.get("/api/users/me").status_code == 200


@pytest.mark.parametrize(
    ("email", "password"),
    [("ana@example.com", "wrong-password-123"), ("nobody@example.com", TEST_PASSWORD)],
)
def test_login_failure_does_not_reveal_which_part_was_wrong(
    client: TestClient, db: Session, email: str, password: str
) -> None:
    make_user(db, email="ana@example.com")
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 401
    assert r.json()["error"]["message"] == "Invalid email or password"
    assert SESSION_COOKIE not in r.headers.get("set-cookie", "")


def test_login_accepts_any_stored_email(client: TestClient, db: Session) -> None:
    """Format rules belong to registration. Login only looks the address up, so an account
    whose email a stricter validator would now reject (e.g. a reserved domain) can still sign in."""
    user = make_user(db, email="legacy@wayfarer.local")
    r = client.post(
        "/api/auth/login", json={"email": " Legacy@Wayfarer.local ", "password": TEST_PASSWORD}
    )
    assert r.status_code == 200, r.text
    assert r.json()["id"] == str(user.id)


def test_login_with_a_malformed_email_is_a_plain_auth_failure(client: TestClient) -> None:
    r = client.post("/api/auth/login", json={"email": "not-an-email", "password": "x"})
    assert r.status_code == 401
    assert r.json()["error"]["message"] == "Invalid email or password"


def test_login_email_length_is_bounded(client: TestClient) -> None:
    r = client.post("/api/auth/login", json={"email": "a" * 400 + "@example.com", "password": "x"})
    assert r.status_code == 422


def test_accounts_without_a_password_fail_like_a_wrong_password(
    client: TestClient, db: Session
) -> None:
    user = make_user(db, email="google-only@example.com")
    user.password_hash = None
    db.flush()
    r = client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
    assert r.status_code == 401
    assert r.json()["error"]["message"] == "Invalid email or password"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("email", "not-an-email"),
        ("timezone", "Mars/Olympus"),
        ("display_name", "   "),
    ],
)
def test_register_validates_input(client: TestClient, field: str, value: str) -> None:
    payload = {"email": "ada@example.com", "display_name": "Ada", "timezone": "UTC"}
    r = client.post("/api/auth/register", json=payload | {field: value})
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"][-1] == field


def test_inactive_user_cannot_log_in_or_use_session(
    auth_client: TestClient, user: User, db: Session
) -> None:
    user.is_active = False
    db.flush()
    assert auth_client.get("/api/users/me").status_code == 401
    r = auth_client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
    assert r.status_code == 401


def test_logout_clears_session(auth_client: TestClient) -> None:
    r = auth_client.post("/api/auth/logout")
    assert r.status_code == 204
    assert auth_client.get("/api/users/me").status_code == 401


def test_me_requires_session(client: TestClient) -> None:
    r = client.get("/api/users/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"


def test_forged_cookie_is_rejected(client: TestClient) -> None:
    client.cookies.set(SESSION_COOKIE, "forged.token.value")
    assert client.get("/api/users/me").status_code == 401


def test_session_for_deleted_user_is_rejected(
    auth_client: TestClient, user: User, db: Session
) -> None:
    db.delete(user)
    db.flush()
    assert auth_client.get("/api/users/me").status_code == 401


def test_state_changing_request_requires_json(client: TestClient) -> None:
    r = client.post(
        "/api/auth/login",
        content="email=a@b.c&password=x",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert r.status_code == 415
    assert r.json()["error"]["code"] == "unsupported_media_type"
