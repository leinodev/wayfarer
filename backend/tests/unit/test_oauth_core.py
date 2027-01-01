"""OAuth building blocks: provider config, PKCE, id_token checks, Apple's client secret."""

import time
from collections.abc import Iterator

import httpx
import jwt
import pytest

from app.core import oauth
from app.core.config import Settings
from tests.oauth_fake import APPLE, APPLE_SIGNING_KEY, APPLE_SIGNING_PEM, GOOGLE, FakeProvider
from tests.oauth_fake import transport as fake_transport


def settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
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
    }
    return Settings(**(values | overrides))  # type: ignore[arg-type]


@pytest.fixture
def google() -> Iterator[FakeProvider]:
    fake = FakeProvider(GOOGLE)
    oauth.set_http_client(httpx.Client(transport=fake_transport(fake)))
    yield fake
    oauth.set_http_client(None)


def test_providers_are_enabled_by_their_client_id() -> None:
    assert sorted(oauth.providers(settings())) == ["apple", "google"]
    assert sorted(oauth.providers(settings(apple_client_id=""))) == ["google"]
    assert oauth.providers(Settings()) == {}


def test_apple_posts_the_answer_back_and_google_redirects() -> None:
    p = oauth.providers(settings())
    assert p["apple"].response_mode == "form_post"
    assert p["google"].response_mode is None
    assert p["google"].scopes == "openid email profile"
    assert p["apple"].scopes == "name email"


def test_pkce_challenge_is_the_s256_of_the_verifier() -> None:
    # RFC 7636 appendix B
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert oauth.pkce_challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_the_authorize_url_carries_state_nonce_and_challenge() -> None:
    provider = oauth.providers(settings())["google"]
    url = httpx.URL(
        oauth.authorize_url(provider, "https://app.test/cb", state="s1", nonce="n1", challenge="c1")
    )
    assert str(url).startswith(GOOGLE["authorize"] + "?")
    assert dict(url.params) == {
        "response_type": "code",
        "client_id": GOOGLE["client_id"],
        "redirect_uri": "https://app.test/cb",
        "scope": "openid email profile",
        "state": "s1",
        "nonce": "n1",
        "code_challenge": "c1",
        "code_challenge_method": "S256",
    }


class TestIdToken:
    def provider(self) -> oauth.Provider:
        return oauth.providers(settings())["google"]

    def test_a_valid_token_gives_the_identity(self, google: FakeProvider) -> None:
        token = google.id_token(
            sub="g-123", email="Ada@Gmail.com", email_verified=True, nonce="n1", name="Ada K"
        )
        claims = oauth.verify_id_token(self.provider(), token, "n1")
        assert claims == oauth.IdClaims(
            subject="g-123", email="ada@gmail.com", email_verified=True, name="Ada K"
        )

    @pytest.mark.parametrize(
        "bad",
        [
            {"nonce": "other"},
            {"aud": "someone-else"},
            {"iss": "https://evil.test"},
            {"exp": int(time.time()) - 60},
        ],
    )
    def test_a_token_meant_for_something_else_is_refused(
        self, google: FakeProvider, bad: dict[str, object]
    ) -> None:
        token = google.id_token(**({"sub": "g-1", "email": "a@b.test", "nonce": "n1"} | bad))
        with pytest.raises(oauth.OAuthError):
            oauth.verify_id_token(self.provider(), token, "n1")

    def test_a_token_signed_with_another_key_is_refused(self, google: FakeProvider) -> None:
        forged = jwt.encode(
            {
                "iss": GOOGLE["issuer"],
                "aud": GOOGLE["client_id"],
                "sub": "x",
                "nonce": "n1",
                "exp": int(time.time()) + 60,
            },
            "not-the-key-" * 4,
            algorithm="HS256",
            headers={"kid": google.kid},
        )
        with pytest.raises(oauth.OAuthError):
            oauth.verify_id_token(self.provider(), forged, "n1")

    def test_apple_sends_email_verified_as_a_string(self, google: FakeProvider) -> None:
        token = google.id_token(
            sub="a-1", email="x@privaterelay.appleid.com", email_verified="true", nonce="n1"
        )
        assert oauth.verify_id_token(self.provider(), token, "n1").email_verified is True


def test_apples_client_secret_is_an_es256_jwt_signed_with_the_team_key() -> None:
    secret = oauth.apple_client_secret(settings())
    header = jwt.get_unverified_header(secret)
    assert header["alg"] == "ES256"
    assert header["kid"] == "KEY1234567"
    claims = jwt.decode(
        secret,
        APPLE_SIGNING_KEY.public_key(),
        algorithms=["ES256"],
        audience="https://appleid.apple.com",
    )
    assert claims["iss"] == "TEAM123456"
    assert claims["sub"] == APPLE["client_id"]
    assert claims["exp"] - claims["iat"] <= 3600


def test_apples_key_can_be_one_line_with_escaped_newlines() -> None:
    """Env files hold one line per value, so the .p8 PEM arrives with literal \\n."""
    one_line = APPLE_SIGNING_PEM.strip().replace("\n", "\\n")
    secret = oauth.apple_client_secret(settings(apple_private_key=one_line, apple_key_id="K2"))
    claims = jwt.decode(
        secret,
        APPLE_SIGNING_KEY.public_key(),
        algorithms=["ES256"],
        audience="https://appleid.apple.com",
    )
    assert claims["iss"] == "TEAM123456"
