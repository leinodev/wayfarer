"""Check-your-inbox sign-up.

Registration always answers 202 with the same body, so it never reveals whether an address
has an account. The account is created only when the emailed link is opened and a password is
chosen there, so nobody can pre-register someone else's address with a password they know.
"""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import SESSION_COOKIE
from app.models import User
from app.repositories.users import UserRepo
from tests.emails import emails_to, queued_emails, token_in
from tests.factories import make_user

NEW_PASSWORD = "a-very-good-password"


def register(client: TestClient, **overrides: Any) -> Any:
    payload = {
        "email": "Ada@Example.com ",
        "display_name": "Ada",
        "timezone": "Europe/Berlin",
    } | overrides
    return client.post("/api/auth/register", json=payload)


def complete(client: TestClient, token: str, password: str = NEW_PASSWORD) -> Any:
    return client.post("/api/auth/register/complete", json={"token": token, "password": password})


def test_register_sends_a_link_and_creates_nothing_yet(client: TestClient, db: Session) -> None:
    r = register(client)
    assert r.status_code == 202
    assert r.json() == {"status": "sent"}
    assert SESSION_COOKIE not in r.headers.get("set-cookie", "")
    assert UserRepo(db).get_by_email("ada@example.com") is None
    (sent,) = queued_emails(db)
    assert sent["to"] == "ada@example.com"
    assert sent["template"] == "signup"
    assert sent["params"]["name"] == "Ada"
    assert sent["params"]["link"].startswith("http://localhost:5173/signup#token=")


def test_register_answers_the_same_for_a_registered_address(
    client: TestClient, db: Session
) -> None:
    make_user(db, email="ada@example.com", display_name="Existing Ada")
    fresh = register(client, email="someone-new@example.com")
    taken = register(client)
    assert taken.status_code == fresh.status_code == 202
    assert taken.json() == fresh.json()
    assert taken.headers.get("set-cookie") is None
    (sent,) = emails_to(db, "ada@example.com")
    assert sent["template"] == "signup_existing"
    assert sent["params"]["name"] == "Existing Ada"
    assert sent["params"]["link"] == "http://localhost:5173/forgot-password"


def test_completing_creates_a_verified_account_and_signs_in(
    client: TestClient, db: Session
) -> None:
    register(client)
    (sent,) = queued_emails(db)
    r = complete(client, token_in(sent))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["email"] == "ada@example.com"
    assert body["display_name"] == "Ada"
    assert body["timezone"] == "Europe/Berlin"
    assert body["email_verified"] is True
    assert body["has_password"] is True
    assert "HttpOnly" in r.headers["set-cookie"]
    assert client.get("/api/users/me").json()["id"] == body["id"]
    assert (
        client.post(
            "/api/auth/login", json={"email": "ada@example.com", "password": NEW_PASSWORD}
        ).status_code
        == 200
    )


def test_a_link_works_once(client: TestClient, db: Session) -> None:
    register(client)
    token = token_in(queued_emails(db)[0])
    assert complete(client, token).status_code == 201
    again = complete(client, token)
    assert again.status_code == 400
    assert again.json()["error"]["message"] == (
        "This link has expired or has already been used. Ask for a new one."
    )


def test_only_the_latest_link_works(client: TestClient, db: Session) -> None:
    register(client)
    register(client)
    first, second = queued_emails(db)
    assert complete(client, token_in(first)).status_code == 400
    assert complete(client, token_in(second)).status_code == 201


def test_a_link_for_an_address_registered_meanwhile_has_expired(
    client: TestClient, db: Session
) -> None:
    register(client)
    token = token_in(queued_emails(db)[0])
    make_user(db, email="ada@example.com")
    r = complete(client, token)
    assert r.status_code == 400
    assert r.json()["error"]["message"].startswith("This link has expired")


def test_an_unknown_token_has_expired(client: TestClient) -> None:
    assert complete(client, "made-up-token").status_code == 400


def test_completing_checks_the_password(client: TestClient, db: Session) -> None:
    register(client)
    r = complete(client, token_in(queued_emails(db)[0]), password="short")
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"][-1] == "password"


def test_register_is_rate_limited_per_address(client: TestClient) -> None:
    for _ in range(5):
        assert register(client).status_code == 202
    r = register(client)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    assert register(client, email="other@example.com").status_code == 202


def test_new_accounts_never_reveal_their_password_hash(client: TestClient, db: Session) -> None:
    register(client)
    body = complete(client, token_in(queued_emails(db)[0])).json()
    assert "password_hash" not in body
    user = db.get(User, body["id"])
    assert user is not None
    assert user.email_verified_at is not None
