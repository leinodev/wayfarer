"""Session versions: every session carries the user's token_version, so bumping it ends them."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import SESSION_COOKIE, bump_sessions, create_access_token, decode_session
from app.models import User


def as_session(client: TestClient, token: str) -> TestClient:
    client.cookies.set(SESSION_COOKIE, token)
    return client


def test_tokens_carry_the_session_version() -> None:
    user_id = uuid.uuid4()
    session = decode_session(create_access_token(user_id, version=3))
    assert session.user_id == user_id
    assert session.version == 3


def test_a_token_from_before_versions_counts_as_version_zero(
    client: TestClient, user: User
) -> None:
    issued = datetime.now(UTC)
    legacy = jwt.encode(
        {"sub": str(user.id), "iat": issued, "exp": issued + timedelta(days=1)},
        get_settings().jwt_secret,
        algorithm="HS256",
    )
    assert decode_session(legacy).version == 0
    assert as_session(client, legacy).get("/api/users/me").status_code == 200


def test_bumping_the_version_ends_existing_sessions(
    client: TestClient, user: User, db: Session
) -> None:
    old = create_access_token(user.id, version=user.token_version)
    assert as_session(client, old).get("/api/users/me").status_code == 200

    bump_sessions(user)
    db.flush()

    assert as_session(client, old).get("/api/users/me").status_code == 401
    fresh = create_access_token(user.id, version=user.token_version)
    assert as_session(client, fresh).get("/api/users/me").status_code == 200


def test_login_issues_a_token_at_the_current_version(
    client: TestClient, user: User, db: Session
) -> None:
    from tests.factories import TEST_PASSWORD

    bump_sessions(user)
    bump_sessions(user)
    db.flush()
    r = client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
    assert r.status_code == 200
    assert decode_session(client.cookies[SESSION_COOKIE]).version == 2


def test_sign_out_everywhere_ends_every_session(client: TestClient, user: User) -> None:
    from tests.factories import TEST_PASSWORD

    login = {"email": user.email, "password": TEST_PASSWORD}
    client.post("/api/auth/login", json=login)
    other_browser = client.cookies[SESSION_COOKIE]
    client.cookies.clear()
    client.post("/api/auth/login", json=login)

    r = client.post("/api/auth/sessions/revoke")

    assert r.status_code == 204
    assert client.get("/api/users/me").status_code == 401
    assert as_session(client, other_browser).get("/api/users/me").status_code == 401


def test_sign_out_everywhere_needs_a_session(client: TestClient) -> None:
    assert client.post("/api/auth/sessions/revoke").status_code == 401


def test_changing_the_password_keeps_this_session_and_ends_the_others(
    client: TestClient, user: User
) -> None:
    from tests.factories import TEST_PASSWORD

    login = {"email": user.email, "password": TEST_PASSWORD}
    client.post("/api/auth/login", json=login)
    other_browser = client.cookies[SESSION_COOKIE]
    client.cookies.clear()
    client.post("/api/auth/login", json=login)

    r = client.post(
        "/api/users/me/password",
        json={"current_password": TEST_PASSWORD, "new_password": "brand-new-password-1"},
    )

    assert r.status_code == 204
    assert client.get("/api/users/me").status_code == 200
    assert as_session(client, other_browser).get("/api/users/me").status_code == 401
