"""Google and Apple sign-in: server-side authorization code flow with PKCE, state and nonce.

An email that matches an existing account is never linked silently: the user proves the
account with its password on /link-account first.
"""

import json
from collections.abc import Iterator
from typing import Any
from urllib.parse import urlencode

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import oauth
from app.core.config import get_settings
from app.core.security import SESSION_COOKIE
from app.models import OAuthIdentity, OAuthProvider, User
from app.repositories.users import UserRepo
from tests.factories import TEST_PASSWORD, make_user
from tests.oauth_fake import APPLE, APPLE_SIGNING_PEM, GOOGLE, FakeProvider
from tests.oauth_fake import transport as fake_transport


@pytest.fixture
def fakes(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, FakeProvider]]:
    s = get_settings()
    for name, value in {
        "google_client_id": GOOGLE["client_id"],
        "google_client_secret": "google-secret",
        "google_authorize_url": GOOGLE["authorize"],
        "google_token_url": GOOGLE["token"],
        "google_jwks_url": GOOGLE["jwks"],
        "google_issuer": GOOGLE["issuer"],
        "apple_client_id": APPLE["client_id"],
        "apple_team_id": "TEAM123456",
        "apple_key_id": "KEY1234567",
        "apple_private_key": APPLE_SIGNING_PEM,
        "apple_authorize_url": APPLE["authorize"],
        "apple_token_url": APPLE["token"],
        "apple_jwks_url": APPLE["jwks"],
        "apple_issuer": APPLE["issuer"],
    }.items():
        monkeypatch.setattr(s, name, value)
    providers = {"google": FakeProvider(GOOGLE), "apple": FakeProvider(APPLE)}
    oauth.set_http_client(httpx.Client(transport=fake_transport(*providers.values())))
    yield providers
    oauth.set_http_client(None)


def start(client: TestClient, provider: str, intent: str | None = None) -> dict[str, str]:
    url = f"/api/auth/oauth/{provider}/start" + (f"?intent={intent}" if intent else "")
    r = client.get(url, follow_redirects=False)
    assert r.status_code == 302, r.text
    return dict(httpx.URL(r.headers["location"]).params)


def google_sign_in(
    client: TestClient, fake: FakeProvider, intent: str | None = None, **claims: Any
) -> httpx.Response:
    q = start(client, "google", intent)
    fake.approve("code-1", q["code_challenge"], nonce=q["nonce"], **claims)
    return client.get(
        f"/api/auth/oauth/google/callback?code=code-1&state={q['state']}", follow_redirects=False
    )


def apple_sign_in(
    client: TestClient, fake: FakeProvider, user: dict[str, Any] | None = None, **claims: Any
) -> httpx.Response:
    q = start(client, "apple")
    fake.approve("code-a", q["code_challenge"], nonce=q["nonce"], **claims)
    form = {"code": "code-a", "state": q["state"]}
    if user is not None:
        form["user"] = json.dumps(user)
    return client.post(
        "/api/auth/oauth/apple/callback",
        content=urlencode(form),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )


def identities(db: Session) -> list[OAuthIdentity]:
    return list(db.scalars(select(OAuthIdentity)))


class TestStart:
    def test_redirects_to_the_provider_with_pkce(self, client: TestClient, fakes: Any) -> None:
        q = start(client, "google")
        assert q["client_id"] == GOOGLE["client_id"]
        assert q["redirect_uri"] == "http://localhost:5173/api/auth/oauth/google/callback"
        assert q["code_challenge_method"] == "S256"
        assert q["state"] and q["nonce"]
        assert "wayfarer_oauth" in client.cookies

    def test_apple_asks_for_a_form_post(self, client: TestClient, fakes: Any) -> None:
        q = start(client, "apple")
        assert q["response_mode"] == "form_post"
        assert q["scope"] == "name email"

    def test_a_disabled_provider_is_not_found(self, client: TestClient) -> None:
        assert client.get("/api/auth/oauth/google/start").status_code == 404
        assert client.get("/api/auth/oauth/github/start").status_code == 404

    def test_connecting_needs_a_session(self, client: TestClient, fakes: Any) -> None:
        r = client.get("/api/auth/oauth/google/start?intent=connect", follow_redirects=False)
        assert r.status_code == 401


class TestGoogleCallback:
    def test_a_new_person_gets_an_account(
        self, client: TestClient, fakes: dict[str, FakeProvider], db: Session
    ) -> None:
        r = google_sign_in(
            client,
            fakes["google"],
            sub="g-1",
            email="New@Gmail.com",
            email_verified=True,
            name="New Person",
        )
        assert r.status_code == 302
        assert r.headers["location"] == "/today"
        me = client.get("/api/users/me").json()
        assert me["email"] == "new@gmail.com"
        assert me["display_name"] == "New Person"
        assert me["email_verified"] is True
        assert me["has_password"] is False
        (identity,) = identities(db)
        assert (identity.provider, identity.subject) == (OAuthProvider.GOOGLE, "g-1")
        token_request = fakes["google"].token_requests[0]
        assert token_request["client_secret"] == "google-secret"
        assert token_request["grant_type"] == "authorization_code"

    def test_an_unverified_google_email_makes_an_unverified_account(
        self, client: TestClient, fakes: dict[str, FakeProvider]
    ) -> None:
        google_sign_in(
            client, fakes["google"], sub="g-2", email="x@example.com", email_verified=False
        )
        assert client.get("/api/users/me").json()["email_verified"] is False

    def test_a_linked_identity_signs_in(
        self, client: TestClient, fakes: dict[str, FakeProvider], db: Session, user: User
    ) -> None:
        db.add(OAuthIdentity(user_id=user.id, provider=OAuthProvider.GOOGLE, subject="g-9"))
        db.flush()
        r = google_sign_in(
            client, fakes["google"], sub="g-9", email="changed@gmail.com", email_verified=True
        )
        assert r.headers["location"] == "/today"
        assert client.get("/api/users/me").json()["id"] == str(user.id)

    def test_a_matching_email_asks_for_the_password_instead_of_linking(
        self, client: TestClient, fakes: dict[str, FakeProvider], db: Session, user: User
    ) -> None:
        r = google_sign_in(
            client, fakes["google"], sub="g-3", email=user.email, email_verified=True
        )
        assert r.status_code == 302
        assert r.headers["location"].startswith("/link-account#token=")
        assert SESSION_COOKIE not in client.cookies
        assert identities(db) == []

        token = r.headers["location"].split("#token=")[1]
        info = client.post("/api/auth/oauth/link/info", json={"token": token})
        assert info.json() == {"provider": "google", "email": user.email, "has_password": True}

        wrong = client.post(
            "/api/auth/oauth/link", json={"token": token, "password": "nope-nope-1"}
        )
        assert wrong.status_code == 401
        assert identities(db) == []

        ok = client.post("/api/auth/oauth/link", json={"token": token, "password": TEST_PASSWORD})
        assert ok.status_code == 200, ok.text
        assert ok.json()["id"] == str(user.id)
        assert client.get("/api/users/me").status_code == 200
        (identity,) = identities(db)
        assert identity.user_id == user.id
        again = client.post(
            "/api/auth/oauth/link", json={"token": token, "password": TEST_PASSWORD}
        )
        assert again.status_code == 400

    def test_a_state_mismatch_fails(
        self, client: TestClient, fakes: dict[str, FakeProvider], db: Session
    ) -> None:
        q = start(client, "google")
        fakes["google"].approve(
            "code-1", q["code_challenge"], nonce=q["nonce"], sub="g", email="a@b.test"
        )
        r = client.get(
            "/api/auth/oauth/google/callback?code=code-1&state=forged", follow_redirects=False
        )
        assert r.headers["location"] == "/login?error=oauth"
        assert UserRepo(db).get_by_email("a@b.test") is None

    def test_a_callback_without_the_state_cookie_fails(
        self, client: TestClient, fakes: dict[str, FakeProvider]
    ) -> None:
        q = start(client, "google")
        client.cookies.clear()
        r = client.get(
            f"/api/auth/oauth/google/callback?code=c&state={q['state']}", follow_redirects=False
        )
        assert r.headers["location"] == "/login?error=oauth"

    def test_the_provider_reporting_an_error_fails(self, client: TestClient, fakes: Any) -> None:
        q = start(client, "google")
        r = client.get(
            f"/api/auth/oauth/google/callback?error=access_denied&state={q['state']}",
            follow_redirects=False,
        )
        assert r.headers["location"] == "/login?error=oauth"

    def test_a_rejected_code_fails(self, client: TestClient, fakes: Any) -> None:
        q = start(client, "google")
        r = client.get(
            f"/api/auth/oauth/google/callback?code=never-approved&state={q['state']}",
            follow_redirects=False,
        )
        assert r.headers["location"] == "/login?error=oauth"


class TestApple:
    def test_first_sign_in_takes_the_name_and_relay_email(
        self, client: TestClient, fakes: dict[str, FakeProvider], db: Session
    ) -> None:
        r = apple_sign_in(
            client,
            fakes["apple"],
            user={"name": {"firstName": "Ada", "lastName": "T"}},
            sub="001234.apple",
            email="abc123@privaterelay.appleid.com",
            email_verified="true",
        )
        assert r.status_code == 303
        assert r.headers["location"] == "/today"
        me = client.get("/api/users/me").json()
        assert me["display_name"] == "Ada T"
        assert me["email"] == "abc123@privaterelay.appleid.com"
        assert me["email_verified"] is True
        request = fakes["apple"].token_requests[0]
        assert request["client_id"] == APPLE["client_id"]
        assert request["client_secret"].count(".") == 2  # an ES256 JWT

    def test_without_a_name_the_email_gives_one(
        self, client: TestClient, fakes: dict[str, FakeProvider]
    ) -> None:
        apple_sign_in(
            client, fakes["apple"], sub="002", email="ada.t@icloud.com", email_verified=True
        )
        assert client.get("/api/users/me").json()["display_name"] == "ada.t"


class TestConnect:
    def test_a_signed_in_user_connects_google_from_settings(
        self, auth_client: TestClient, fakes: dict[str, FakeProvider], db: Session, user: User
    ) -> None:
        r = google_sign_in(
            auth_client,
            fakes["google"],
            intent="connect",
            sub="g-5",
            email="other@gmail.com",
            email_verified=True,
        )
        assert r.headers["location"] == "/settings?connected=google"
        (identity,) = identities(db)
        assert identity.user_id == user.id
        listed = auth_client.get("/api/users/me/identities").json()
        assert [(i["provider"], i["email"]) for i in listed] == [("google", "other@gmail.com")]

    def test_an_identity_owned_by_someone_else_is_refused(
        self,
        auth_client: TestClient,
        fakes: dict[str, FakeProvider],
        db: Session,
        other_user: User,
    ) -> None:
        db.add(OAuthIdentity(user_id=other_user.id, provider=OAuthProvider.GOOGLE, subject="g-6"))
        db.flush()
        r = google_sign_in(
            auth_client,
            fakes["google"],
            intent="connect",
            sub="g-6",
            email="x@gmail.com",
            email_verified=True,
        )
        assert r.headers["location"] == "/settings?error=already_linked"

    def test_unlinking_works_while_another_way_to_sign_in_remains(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        db.add(OAuthIdentity(user_id=user.id, provider=OAuthProvider.GOOGLE, subject="g-7"))
        db.flush()
        assert auth_client.delete("/api/users/me/identities/google").status_code == 204
        assert identities(db) == []
        assert auth_client.delete("/api/users/me/identities/google").status_code == 404

    def test_the_last_way_to_sign_in_cannot_be_unlinked(
        self, auth_client: TestClient, db: Session, user: User
    ) -> None:
        db.add(OAuthIdentity(user_id=user.id, provider=OAuthProvider.APPLE, subject="a-7"))
        user.password_hash = None
        db.flush()
        r = auth_client.delete("/api/users/me/identities/apple")
        assert r.status_code == 409
        assert len(identities(db)) == 1


def test_meta_lists_the_enabled_providers(client: TestClient, fakes: Any) -> None:
    assert client.get("/api/meta").json()["sign_in_providers"] == ["google", "apple"]


def test_meta_lists_none_by_default(client: TestClient) -> None:
    assert client.get("/api/meta").json()["sign_in_providers"] == []


def test_the_apple_callback_alone_accepts_a_form(client: TestClient) -> None:
    r = client.post(
        "/api/auth/oauth/google/callback",
        content="code=x",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert r.status_code == 415


def test_link_with_an_unknown_token_has_expired(client: TestClient) -> None:
    r = client.post("/api/auth/oauth/link", json={"token": "nope", "password": "x"})
    assert r.status_code == 400
    assert client.post("/api/auth/oauth/link/info", json={"token": "nope"}).status_code == 400


def test_link_for_an_account_without_a_password_says_so(
    client: TestClient, fakes: dict[str, FakeProvider], db: Session
) -> None:
    owner = make_user(db, email="apple-only@example.com")
    owner.password_hash = None
    db.flush()
    r = google_sign_in(client, fakes["google"], sub="g-8", email=owner.email, email_verified=True)
    token = r.headers["location"].split("#token=")[1]
    info = client.post("/api/auth/oauth/link/info", json={"token": token}).json()
    assert info["has_password"] is False
