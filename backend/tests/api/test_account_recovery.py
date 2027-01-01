"""Email verification and password reset by emailed link.

`forgot` answers 202 whether or not the address has an account; a reset ends every session
and signs the user in again at the new session version.
"""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import SESSION_COOKIE
from app.models import User
from tests.emails import emails_to, queued_emails, token_in
from tests.factories import TEST_PASSWORD, make_user

NEW_PASSWORD = "brand-new-password-1"


def forgot(client: TestClient, email: str) -> Any:
    return client.post("/api/auth/password/forgot", json={"email": email})


def reset(client: TestClient, token: str, password: str = NEW_PASSWORD) -> Any:
    return client.post("/api/auth/password/reset", json={"token": token, "password": password})


class TestForgot:
    def test_answers_the_same_whether_or_not_the_account_exists(
        self, client: TestClient, db: Session
    ) -> None:
        make_user(db, email="ana@example.com")
        known = forgot(client, "ANA@example.com ")
        unknown = forgot(client, "nobody@example.com")
        assert known.status_code == unknown.status_code == 202
        assert known.json() == unknown.json() == {"status": "sent"}
        (sent,) = queued_emails(db)
        assert sent["to"] == "ana@example.com"
        assert sent["template"] == "reset"
        assert sent["params"]["link"].startswith("http://localhost:5173/reset-password#token=")

    def test_inactive_accounts_get_nothing(self, client: TestClient, db: Session) -> None:
        make_user(db, email="gone@example.com", is_active=False)
        assert forgot(client, "gone@example.com").status_code == 202
        assert queued_emails(db) == []

    def test_is_rate_limited(self, client: TestClient) -> None:
        for _ in range(5):
            assert forgot(client, "ana@example.com").status_code == 202
        assert forgot(client, "ana@example.com").status_code == 429


class TestReset:
    def test_sets_the_password_ends_sessions_and_signs_in(
        self, auth_client: TestClient, user: User, db: Session
    ) -> None:
        old_cookie = auth_client.cookies[SESSION_COOKIE]
        forgot(auth_client, user.email)
        token = token_in(emails_to(db, user.email)[0])

        r = reset(auth_client, token)

        assert r.status_code == 200, r.text
        assert r.json()["id"] == str(user.id)
        assert auth_client.get("/api/users/me").status_code == 200
        auth_client.cookies.set(SESSION_COOKIE, old_cookie)
        assert auth_client.get("/api/users/me").status_code == 401
        login = auth_client.post(
            "/api/auth/login", json={"email": user.email, "password": NEW_PASSWORD}
        )
        assert login.status_code == 200

    def test_also_proves_the_address(self, client: TestClient, db: Session) -> None:
        user = make_user(db, email="ana@example.com", email_verified_at=None)
        forgot(client, user.email)
        assert reset(client, token_in(queued_emails(db)[0])).json()["email_verified"] is True

    def test_a_link_works_once(self, client: TestClient, user: User, db: Session) -> None:
        forgot(client, user.email)
        token = token_in(queued_emails(db)[0])
        assert reset(client, token).status_code == 200
        assert reset(client, token, "another-password-2").status_code == 400

    def test_a_link_is_void_after_an_email_change(
        self, client: TestClient, user: User, db: Session
    ) -> None:
        forgot(client, user.email)
        token = token_in(queued_emails(db)[0])
        user.email = "moved@example.com"
        db.flush()
        assert reset(client, token).status_code == 400

    def test_checks_the_new_password(self, client: TestClient, user: User, db: Session) -> None:
        forgot(client, user.email)
        r = reset(client, token_in(queued_emails(db)[0]), "short")
        assert r.status_code == 422


class TestVerify:
    def test_resend_sends_a_link_to_an_unverified_account(
        self, client: TestClient, db: Session
    ) -> None:
        user = make_user(db, email="new@example.com", email_verified_at=None)
        client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
        r = client.post("/api/auth/verify/resend")
        assert r.status_code == 202
        (sent,) = queued_emails(db)
        assert sent["template"] == "verify"
        assert sent["params"]["link"].startswith("http://localhost:5173/verify-email#token=")

    def test_resend_does_nothing_for_a_verified_account(
        self, auth_client: TestClient, db: Session
    ) -> None:
        assert auth_client.post("/api/auth/verify/resend").status_code == 202
        assert queued_emails(db) == []

    def test_resend_needs_a_session(self, client: TestClient) -> None:
        assert client.post("/api/auth/verify/resend").status_code == 401

    def test_the_link_verifies_even_in_another_browser(
        self, client: TestClient, db: Session
    ) -> None:
        user = make_user(db, email="new@example.com", email_verified_at=None)
        client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
        client.post("/api/auth/verify/resend")
        token = token_in(queued_emails(db)[0])
        client.post("/api/auth/logout")

        r = client.post("/api/auth/verify", json={"token": token})

        assert r.status_code == 200
        assert r.json() == {"status": "verified"}
        db.refresh(user)
        assert user.email_verified_at is not None
        assert client.post("/api/auth/verify", json={"token": token}).status_code == 400

    def test_a_link_for_an_old_address_fails(self, client: TestClient, db: Session) -> None:
        user = make_user(db, email="new@example.com", email_verified_at=None)
        client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
        client.post("/api/auth/verify/resend")
        token = token_in(queued_emails(db)[0])
        user.email = "other@example.com"
        db.flush()
        assert client.post("/api/auth/verify", json={"token": token}).status_code == 400
        db.refresh(user)
        assert user.email_verified_at is None
