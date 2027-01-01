"""Changing the account email: a link to the new address, a notice to the old one.

A taken address gets the same 202 (and a heads-up at that address) so the endpoint never
reveals which addresses have accounts.
"""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import SESSION_COOKIE
from app.models import User
from tests.emails import emails_to, queued_emails, token_in
from tests.factories import TEST_PASSWORD, make_user


def change(client: TestClient, new_email: str, password: str | None = TEST_PASSWORD) -> Any:
    body: dict[str, Any] = {"new_email": new_email}
    if password is not None:
        body["password"] = password
    return client.post("/api/users/me/email", json=body)


def confirm(client: TestClient, token: str) -> Any:
    return client.post("/api/auth/email/confirm", json={"token": token})


def test_sends_a_link_to_the_new_address_and_a_notice_to_the_old(
    auth_client: TestClient, user: User, db: Session
) -> None:
    old_email = user.email
    r = change(auth_client, " New@Example.com")
    assert r.status_code == 202
    assert r.json() == {"status": "sent"}
    db.refresh(user)
    assert user.email == old_email  # nothing changes until the new address confirms
    (link,) = emails_to(db, "new@example.com")
    assert link["template"] == "email_change"
    assert link["params"]["link"].startswith("http://localhost:5173/confirm-email#token=")
    (notice,) = emails_to(db, old_email)
    assert notice["template"] == "email_change_notice"
    assert notice["params"]["new_email"] == "new@example.com"
    assert "link" not in notice["params"]


def test_confirming_switches_the_address_and_ends_other_sessions(
    auth_client: TestClient, user: User, db: Session
) -> None:
    old_cookie = auth_client.cookies[SESSION_COOKIE]
    change(auth_client, "new@example.com")
    token = token_in(emails_to(db, "new@example.com")[0])
    auth_client.cookies.clear()  # the link may open in another browser

    r = confirm(auth_client, token)

    assert r.status_code == 200, r.text
    assert r.json()["email"] == "new@example.com"
    assert r.json()["email_verified"] is True
    assert auth_client.get("/api/users/me").status_code == 200
    auth_client.cookies.set(SESSION_COOKIE, old_cookie)
    assert auth_client.get("/api/users/me").status_code == 401
    assert confirm(auth_client, token).status_code == 400


def test_a_taken_address_gets_the_same_answer_and_no_link(
    auth_client: TestClient, user: User, db: Session
) -> None:
    make_user(db, email="taken@example.com", display_name="Taken")
    r = change(auth_client, "taken@example.com")
    assert r.status_code == 202
    assert r.json() == {"status": "sent"}
    (heads_up,) = emails_to(db, "taken@example.com")
    assert heads_up["template"] == "email_change_taken"
    assert "link" not in heads_up["params"]
    assert [e["template"] for e in emails_to(db, user.email)] == ["email_change_notice"]


def test_needs_the_current_password(auth_client: TestClient, db: Session) -> None:
    r = change(auth_client, "new@example.com", password="wrong-password-1")
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"] == ["body", "password"]
    assert change(auth_client, "new@example.com", password=None).status_code == 422
    assert queued_emails(db) == []


def test_the_current_address_is_refused(auth_client: TestClient, user: User) -> None:
    r = change(auth_client, user.email.upper())
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"] == ["body", "new_email"]


def test_an_address_taken_before_confirmation_expires_the_link(
    auth_client: TestClient, db: Session
) -> None:
    change(auth_client, "new@example.com")
    token = token_in(emails_to(db, "new@example.com")[0])
    make_user(db, email="new@example.com")
    assert confirm(auth_client, token).status_code == 400


def test_is_rate_limited(auth_client: TestClient) -> None:
    for n in range(5):
        assert change(auth_client, f"new{n}@example.com").status_code == 202
    assert change(auth_client, "new9@example.com").status_code == 429


def test_needs_a_session(client: TestClient) -> None:
    assert change(client, "new@example.com").status_code == 401
