"""Google and Apple sign-in routes (see app.core.oauth for the protocol side).

Every outcome is a redirect into the web app. A Google or Apple account whose email matches an
existing Wayfarer account is never linked silently: the browser goes to /link-account, where
the person proves the account with its password.
"""

import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from urllib.parse import parse_qs

import jwt
from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import DbDep, get_current_user
from app.api.routes.auth import set_session_cookie
from app.core import oauth
from app.core.config import get_settings
from app.core.errors import AuthError, NotFoundError
from app.core.security import verify_password_or_dummy
from app.models import EmailTokenPurpose, OAuthIdentity, OAuthProvider, User
from app.repositories.users import UserRepo
from app.schemas.auth import LinkAccountIn, LinkInfoOut, TokenIn, UserOut
from app.services import account_tokens, accounts

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth/oauth", tags=["auth"])

STATE_COOKIE = "wayfarer_oauth"
STATE_PATH = "/api/auth/oauth"
STATE_AUDIENCE = "wayfarer-oauth-state"
STATE_TTL = timedelta(minutes=10)
FAILED = "/login?error=oauth"


def _provider(provider_id: str) -> oauth.Provider:
    provider = oauth.providers(get_settings()).get(provider_id)
    if provider is None:
        raise NotFoundError("Unknown sign-in provider")
    return provider


def _redirect_uri(provider_id: str) -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/api/auth/oauth/{provider_id}/callback"


def _set_state(response: RedirectResponse, state: dict[str, Any]) -> None:
    settings = get_settings()
    token = jwt.encode(
        state | {"aud": STATE_AUDIENCE, "exp": datetime.now(UTC) + STATE_TTL},
        settings.jwt_secret,
        algorithm="HS256",
    )
    # Apple answers with a cross-site POST, which drops SameSite=Lax cookies.
    response.set_cookie(
        STATE_COOKIE,
        token,
        max_age=int(STATE_TTL.total_seconds()),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="none" if settings.cookie_secure else "lax",
        path=STATE_PATH,
    )


def _read_state(request: Request) -> dict[str, Any]:
    token = request.cookies.get(STATE_COOKIE)
    if not token:
        raise oauth.OAuthError("no_state_cookie")
    try:
        return dict(
            jwt.decode(
                token, get_settings().jwt_secret, algorithms=["HS256"], audience=STATE_AUDIENCE
            )
        )
    except jwt.PyJWTError as exc:
        raise oauth.OAuthError("bad_state_cookie") from exc


@router.get("/{provider_id}/start", status_code=302)
def start(
    provider_id: str,
    request: Request,
    db: DbDep,
    intent: Literal["signin", "connect"] = "signin",
) -> RedirectResponse:
    """Send the browser to the provider. `connect` adds the account to the signed-in user."""
    provider = _provider(provider_id)
    user_id = str(get_current_user(request, db).id) if intent == "connect" else None
    state, nonce, verifier = oauth.new_secret(), oauth.new_secret(), oauth.new_secret()
    url = oauth.authorize_url(
        provider,
        _redirect_uri(provider.id),
        state=state,
        nonce=nonce,
        challenge=oauth.pkce_challenge(verifier),
    )
    response = RedirectResponse(url, status_code=302)
    _set_state(
        response,
        {"p": provider.id, "s": state, "n": nonce, "v": verifier, "i": intent, "u": user_id},
    )
    return response


@router.get("/google/callback", status_code=302)
def google_callback(
    request: Request,
    db: DbDep,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    return _finish(request, db, "google", code, state, error, None, status_code=302)


@router.post("/apple/callback", status_code=303)
async def apple_callback(request: Request, db: DbDep) -> RedirectResponse:
    """Apple posts a form (response_mode=form_post). Parsed by hand: no multipart library."""
    body = (await request.body()).decode(errors="replace")
    form = {k: v[0] for k, v in parse_qs(body, max_num_fields=10).items()}
    try:
        user_field = json.loads(form["user"]) if "user" in form else None
    except ValueError:
        user_field = None
    return _finish(
        request,
        db,
        "apple",
        form.get("code"),
        form.get("state"),
        form.get("error"),
        user_field if isinstance(user_field, dict) else None,
        status_code=303,
    )


def _apple_name(user_field: dict[str, Any] | None) -> str | None:
    """Apple sends the name once, on the first sign-in, outside the id_token."""
    name = (user_field or {}).get("name")
    if not isinstance(name, dict):
        return None
    parts = [name.get("firstName"), name.get("lastName")]
    full = " ".join(p.strip() for p in parts if isinstance(p, str) and p.strip())
    return full or None


def _finish(
    request: Request,
    db: Session,
    provider_id: str,
    code: str | None,
    state: str | None,
    error: str | None,
    apple_user: dict[str, Any] | None,
    *,
    status_code: int,
) -> RedirectResponse:
    try:
        provider = _provider(provider_id)
        saved = _read_state(request)
        if saved.get("p") != provider.id or not state or saved.get("s") != state:
            raise oauth.OAuthError("state_mismatch")
        if error or not code:
            raise oauth.OAuthError("provider_error")
        id_token = oauth.exchange_code(provider, code, str(saved["v"]), _redirect_uri(provider.id))
        claims = oauth.verify_id_token(provider, id_token, str(saved["n"]))
        target, user = _outcome(db, OAuthProvider(provider.id), claims, saved, apple_user)
    except oauth.OAuthError as exc:
        logger.warning("oauth_failed", extra={"provider": provider_id, "reason": str(exc)})
        target, user = FAILED, None
    response = RedirectResponse(target, status_code=status_code)
    response.delete_cookie(STATE_COOKIE, path=STATE_PATH)
    if user is not None:
        set_session_cookie(response, user)
    return response


def _outcome(
    db: Session,
    provider: OAuthProvider,
    claims: oauth.IdClaims,
    saved: dict[str, Any],
    apple_user: dict[str, Any] | None,
) -> tuple[str, User | None]:
    """Where to send the browser, and whom (if anyone) to sign in."""
    identity = db.scalar(
        select(OAuthIdentity).where(
            OAuthIdentity.provider == provider, OAuthIdentity.subject == claims.subject
        )
    )
    repo = UserRepo(db)

    if saved.get("i") == "connect":
        user = repo.get(uuid.UUID(str(saved["u"])))
        if user is None or not user.is_active:
            raise oauth.OAuthError("connect_user_gone")
        if identity is not None:
            if identity.user_id != user.id:
                return "/settings?error=already_linked", None
            return f"/settings?connected={provider.value}", None
        if not _link(db, user, provider, claims):
            return "/settings?error=already_connected", None
        logger.info("identity_linked", extra={"user_id": str(user.id), "provider": provider.value})
        return f"/settings?connected={provider.value}", None

    if identity is not None:
        user = repo.get(identity.user_id)
        if user is None or not user.is_active:
            raise oauth.OAuthError("identity_user_inactive")
        logger.info("oauth_signin", extra={"user_id": str(user.id), "provider": provider.value})
        return "/today", user

    if claims.email is None:
        raise oauth.OAuthError("no_email")
    existing = repo.get_by_email(claims.email)
    if existing is not None:
        raw = account_tokens.issue(
            db,
            EmailTokenPurpose.OAUTH_LINK,
            existing.email,
            user_id=existing.id,
            payload={"provider": provider.value, "subject": claims.subject, "email": claims.email},
        )
        return f"/link-account#token={raw}", None

    if get_settings().invite_only:
        # Closed beta: new accounts start with an invite code; Google/Apple connect afterwards.
        logger.info("oauth_signup_needs_invite", extra={"provider": provider.value})
        return "/login?error=invite_required", None
    name = claims.name or _apple_name(apple_user) or claims.email.split("@")[0] or "Wayfarer user"
    user = repo.add(
        User(
            email=claims.email,
            password_hash=None,
            display_name=name[:80],
            timezone="UTC",
            email_verified_at=datetime.now(UTC) if claims.email_verified else None,
        )
    )
    _link(db, user, provider, claims)
    logger.info("user_registered", extra={"user_id": str(user.id), "provider": provider.value})
    return "/today", user


def _link(db: Session, user: User, provider: OAuthProvider, claims: oauth.IdClaims) -> bool:
    """Connect the identity; False if the user already has one from this provider."""
    try:
        with db.begin_nested():
            db.add(
                OAuthIdentity(
                    user_id=user.id,
                    provider=provider,
                    subject=claims.subject,
                    email=claims.email,
                )
            )
    except IntegrityError:
        return False
    return True


@router.post("/link/info", response_model=LinkInfoOut)
def link_info(payload: TokenIn, db: DbDep) -> LinkInfoOut:
    token = account_tokens.peek(db, payload.token, EmailTokenPurpose.OAUTH_LINK)
    user = UserRepo(db).get(token.user_id) if token and token.user_id else None
    if token is None or user is None:
        raise accounts.LinkExpiredError()
    return LinkInfoOut(
        provider=str(token.payload["provider"]), email=user.email, has_password=user.has_password
    )


@router.post("/link", response_model=UserOut)
def link_account(payload: LinkAccountIn, request: Request, response: Response, db: DbDep) -> User:
    """Prove the existing account with its password, then connect the provider and sign in."""
    token = account_tokens.peek(db, payload.token, EmailTokenPurpose.OAUTH_LINK)
    user = UserRepo(db).get(token.user_id) if token and token.user_id else None
    if token is None or user is None or not user.is_active:
        raise accounts.LinkExpiredError()
    limiter = request.app.state.login_limiter
    key = (accounts.client_ip(request), user.email)
    if limiter.retry_after(key) is not None or not verify_password_or_dummy(
        payload.password, user.password_hash
    ):
        limiter.record_failure(key)
        logger.info("oauth_link_failed", extra={"user_id": str(user.id)})
        raise AuthError("Incorrect password")
    account_tokens.consume(db, payload.token, EmailTokenPurpose.OAUTH_LINK)
    provider = OAuthProvider(str(token.payload["provider"]))
    claims = oauth.IdClaims(
        subject=str(token.payload["subject"]),
        email=str(token.payload.get("email") or "") or None,
        email_verified=True,
        name=None,
    )
    if not _link(db, user, provider, claims):
        raise accounts.LinkExpiredError()
    limiter.reset(key)
    logger.info("identity_linked", extra={"user_id": str(user.id), "provider": provider.value})
    set_session_cookie(response, user)
    return user
