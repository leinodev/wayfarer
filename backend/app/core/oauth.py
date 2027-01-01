"""Sign in with Google and Apple: OpenID Connect authorization code flow, done on the server.

The browser is sent to the provider with `state` (ties the answer to this browser), `nonce`
(ties the id_token to this attempt) and a PKCE challenge (ties the code to this server). The
code is exchanged here, and the id_token's signature is checked against the provider's JWKS.
Never log codes, tokens or emails.
"""

import base64
import hashlib
import hmac
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt

from app.core.config import Settings

APPLE_AUDIENCE = "https://appleid.apple.com"
JWKS_TTL_SECONDS = 3600
APPLE_SECRET_TTL_SECONDS = 3600


class OAuthError(Exception):
    """The sign-in attempt can't be trusted or didn't complete. The message is safe to log."""


@dataclass(frozen=True)
class Provider:
    id: str
    client_id: str
    authorize_url: str
    token_url: str
    jwks_url: str
    issuer: str
    scopes: str
    #: "form_post" for Apple (the answer comes back as a cross-site POST).
    response_mode: str | None
    client_secret: Callable[[], str]


@dataclass(frozen=True)
class IdClaims:
    subject: str
    email: str | None
    email_verified: bool
    name: str | None


def providers(settings: Settings) -> dict[str, Provider]:
    """The enabled providers, Google first."""
    found: dict[str, Provider] = {}
    if settings.google_client_id:
        found["google"] = Provider(
            id="google",
            client_id=settings.google_client_id,
            authorize_url=settings.google_authorize_url,
            token_url=settings.google_token_url,
            jwks_url=settings.google_jwks_url,
            issuer=settings.google_issuer,
            scopes="openid email profile",
            response_mode=None,
            client_secret=lambda: settings.google_client_secret,
        )
    if settings.apple_client_id:
        found["apple"] = Provider(
            id="apple",
            client_id=settings.apple_client_id,
            authorize_url=settings.apple_authorize_url,
            token_url=settings.apple_token_url,
            jwks_url=settings.apple_jwks_url,
            issuer=settings.apple_issuer,
            scopes="name email",
            response_mode="form_post",
            client_secret=lambda: apple_client_secret(settings),
        )
    return found


# --- HTTP ---------------------------------------------------------------------------------

_http: httpx.Client | None = None


def _client() -> httpx.Client:
    global _http
    if _http is None:
        _http = httpx.Client(timeout=10)
    return _http


def set_http_client(client: httpx.Client | None) -> None:
    """Replace the HTTP client (tests); None goes back to a default one. Clears the caches."""
    global _http
    _http = client
    with _lock:
        _jwks.clear()
        _apple_secrets.clear()


# --- PKCE and the authorize URL -----------------------------------------------------------


def new_secret() -> str:
    return secrets.token_urlsafe(32)


def pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def authorize_url(
    provider: Provider, redirect_uri: str, *, state: str, nonce: str, challenge: str
) -> str:
    params = {
        "response_type": "code",
        "client_id": provider.client_id,
        "redirect_uri": redirect_uri,
        "scope": provider.scopes,
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if provider.response_mode:
        params["response_mode"] = provider.response_mode
    return f"{provider.authorize_url}?{urlencode(params)}"


# --- Code exchange and id_token checks ----------------------------------------------------


def exchange_code(provider: Provider, code: str, verifier: str, redirect_uri: str) -> str:
    """Trade the authorization code for an id_token."""
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": provider.client_id,
        "client_secret": provider.client_secret(),
        "code_verifier": verifier,
    }
    try:
        response = _client().post(provider.token_url, data=form)
    except httpx.HTTPError as exc:
        raise OAuthError(f"token_request_failed {type(exc).__name__}") from exc
    if response.status_code != 200:
        raise OAuthError(f"token_status={response.status_code}")
    id_token = response.json().get("id_token")
    if not isinstance(id_token, str):
        raise OAuthError("no_id_token")
    return id_token


_lock = threading.Lock()
_jwks: dict[str, tuple[float, jwt.PyJWKSet]] = {}


def _signing_key(provider: Provider, kid: str) -> Any:
    for refresh in (False, True):
        with _lock:
            cached = _jwks.get(provider.jwks_url)
        if refresh or cached is None or time.monotonic() - cached[0] > JWKS_TTL_SECONDS:
            try:
                response = _client().get(provider.jwks_url)
                response.raise_for_status()
                keyset = jwt.PyJWKSet.from_dict(response.json())
            except (httpx.HTTPError, jwt.PyJWTError, ValueError) as exc:
                raise OAuthError(f"jwks_unavailable {type(exc).__name__}") from exc
            cached = (time.monotonic(), keyset)
            with _lock:
                _jwks[provider.jwks_url] = cached
        for key in cached[1].keys:
            if key.key_id == kid:
                return key.key
    raise OAuthError("unknown_signing_key")


def verify_id_token(provider: Provider, id_token: str, nonce: str) -> IdClaims:
    try:
        kid = jwt.get_unverified_header(id_token).get("kid")
        if not isinstance(kid, str):
            raise OAuthError("no_key_id")
        claims = jwt.decode(
            id_token,
            _signing_key(provider, kid),
            algorithms=["RS256"],
            audience=provider.client_id,
            issuer=provider.issuer,
            options={"require": ["sub", "exp", "iss", "aud"]},
        )
    except jwt.PyJWTError as exc:
        raise OAuthError(f"bad_id_token {type(exc).__name__}") from exc
    if not hmac.compare_digest(str(claims.get("nonce", "")), nonce):
        raise OAuthError("nonce_mismatch")
    email = claims.get("email")
    name = claims.get("name")
    return IdClaims(
        subject=str(claims["sub"]),
        email=email.strip().lower() if isinstance(email, str) and email.strip() else None,
        # Apple sends "true"/"false" strings; Google sends booleans.
        email_verified=claims.get("email_verified") in (True, "true"),
        name=name.strip() if isinstance(name, str) and name.strip() else None,
    )


# --- Apple's client secret ----------------------------------------------------------------

_apple_secrets: dict[tuple[str, str], tuple[float, str]] = {}


def apple_client_secret(settings: Settings, now: float | None = None) -> str:
    """An ES256 JWT signed with the team's key; Apple uses it in place of a static secret."""
    key = (settings.apple_client_id, settings.apple_key_id)
    issued = now if now is not None else time.time()
    with _lock:
        cached = _apple_secrets.get(key)
    if cached and issued - cached[0] < APPLE_SECRET_TTL_SECONDS - 300:
        return cached[1]
    secret = jwt.encode(
        {
            "iss": settings.apple_team_id,
            "iat": int(issued),
            "exp": int(issued) + APPLE_SECRET_TTL_SECONDS,
            "aud": APPLE_AUDIENCE,
            "sub": settings.apple_client_id,
        },
        # Env files hold one line per value, so the PEM may arrive with literal "\n".
        settings.apple_private_key.replace("\\n", "\n"),
        algorithm="ES256",
        headers={"kid": settings.apple_key_id},
    )
    with _lock:
        _apple_secrets[key] = (issued, secret)
    return secret
