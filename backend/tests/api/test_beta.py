"""Closed beta: invite-only sign-up, the feedback link, and analytics settings in /meta."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import InviteCode
from app.services import invites
from tests.api.test_oauth import fakes, google_sign_in  # noqa: F401 (fixture)
from tests.api.test_signup import complete, register
from tests.emails import emails_to, token_in
from tests.factories import make_user


@pytest.fixture
def invite_only(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(get_settings(), "invite_only", True)
    yield


def uses(db: Session) -> list[int]:
    db.expire_all()
    return [row.uses for row in db.scalars(select(InviteCode))]


def field_error(r: Any) -> str:
    assert r.status_code == 422, r.text
    [detail] = r.json()["error"]["details"]
    assert detail["loc"] == ["body", "invite_code"]
    return str(detail["msg"])


class TestInviteOnly:
    def test_needs_a_code(self, client: TestClient, invite_only: None) -> None:
        assert "invite code" in field_error(register(client, email="a@example.com")).lower()

    def test_rejects_a_bad_code(self, client: TestClient, db: Session, invite_only: None) -> None:
        invites.create(db, count=1)
        msg = field_error(register(client, email="a@example.com", invite_code="WAYF-AAAA-AAAA"))
        assert msg == "That invite code isn't valid"

    def test_a_good_code_is_used_when_the_account_is_made(
        self, client: TestClient, db: Session, invite_only: None
    ) -> None:
        [code] = invites.create(db, count=1)
        assert (
            register(client, email="beta@example.com", invite_code=code.lower()).status_code == 202
        )
        assert uses(db) == [0]  # a typo in the address must not burn the code
        [email] = emails_to(db, "beta@example.com")
        assert complete(client, token_in(email)).status_code == 201
        assert uses(db) == [1]

    def test_used_up_before_the_link_was_opened(
        self, client: TestClient, db: Session, invite_only: None
    ) -> None:
        [code] = invites.create(db, count=1, uses=1)
        register(client, email="first@example.com", invite_code=code)
        register(client, email="second@example.com", invite_code=code)
        assert complete(client, token_in(emails_to(db, "first@example.com")[0])).status_code == 201
        client.cookies.clear()
        r = complete(client, token_in(emails_to(db, "second@example.com")[0]))
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "invite_used_up"

    def test_an_existing_address_uses_nothing(
        self, client: TestClient, db: Session, invite_only: None
    ) -> None:
        user = make_user(db)
        [code] = invites.create(db, count=1)
        assert register(client, email=user.email, invite_code=code).status_code == 202
        assert uses(db) == [0]

    def test_codes_are_ignored_when_the_beta_is_open(self, client: TestClient) -> None:
        assert register(client, email="open@example.com").status_code == 202
        assert (
            register(client, email="open2@example.com", invite_code="anything").status_code == 202
        )

    def test_google_cannot_make_new_accounts(
        self,
        client: TestClient,
        fakes: Any,  # noqa: F811
        invite_only: None,
    ) -> None:
        r = google_sign_in(
            client, fakes["google"], sub="g-new", email="new@gmail.com", email_verified=True
        )
        assert r.status_code == 302
        assert r.headers["location"] == "/login?error=invite_required"
        assert client.get("/api/users/me").status_code == 401

    def test_google_still_signs_in_existing_accounts(
        self,
        client: TestClient,
        db: Session,
        fakes: Any,  # noqa: F811
        invite_only: None,
    ) -> None:
        r = google_sign_in(
            client, fakes["google"], sub="g-old", email="old@gmail.com", email_verified=True
        )
        assert r.headers["location"] == "/login?error=invite_required"
        # Accounts made before (or with a code) connect Google and keep using it.
        from app.models import OAuthIdentity, OAuthProvider

        user = make_user(db, email="old@gmail.com")
        db.add(
            OAuthIdentity(
                user_id=user.id, provider=OAuthProvider.GOOGLE, subject="g-old", email=user.email
            )
        )
        db.flush()
        r = google_sign_in(
            client, fakes["google"], sub="g-old", email="old@gmail.com", email_verified=True
        )
        assert r.headers["location"] == "/today"


class TestMeta:
    def test_defaults(self, client: TestClient) -> None:
        body = client.get("/api/meta").json()
        assert body["invite_only"] is False
        assert body["feedback_url"] is None
        assert body["analytics"] is None

    def test_configured(self, client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
        s = get_settings()
        monkeypatch.setattr(s, "invite_only", True)
        monkeypatch.setattr(s, "feedback_url", "mailto:feedback@example.com")
        monkeypatch.setattr(s, "umami_script_url", "https://stats.example.com/script.js")
        monkeypatch.setattr(s, "umami_website_id", "0f8e2a5c-1111-4222-8333-944455556666")
        body = client.get("/api/meta").json()
        assert body["invite_only"] is True
        assert body["feedback_url"] == "mailto:feedback@example.com"
        assert body["analytics"] == {
            "script_url": "https://stats.example.com/script.js",
            "website_id": "0f8e2a5c-1111-4222-8333-944455556666",
        }
