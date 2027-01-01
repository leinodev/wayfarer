"""Account flows that send email: sign-up, verification, password reset, email change.

Every emailing endpoint answers the same whatever the address, so none of them reveals which
addresses have accounts. Links carry the token in the URL fragment, which browsers never send
to servers, so tokens stay out of access logs and Referer headers.
"""

import uuid
from collections.abc import Hashable
from datetime import UTC, datetime

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.email import send_email
from app.core.errors import AppError, RateLimitError, field_error
from app.core.security import bump_sessions, hash_password
from app.models import EmailTokenPurpose, User
from app.repositories.users import UserRepo
from app.services import account_tokens, invites

P = EmailTokenPurpose
SENT = {"status": "sent"}


class LinkExpiredError(AppError):
    status_code, code = 400, "link_expired"

    def __init__(self) -> None:
        super().__init__("This link has expired or has already been used. Ask for a new one.")


def link(path: str, token: str | None = None) -> str:
    base = get_settings().public_base_url.rstrip("/")
    return f"{base}{path}" + (f"#token={token}" if token else "")


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def limit_email_requests(request: Request, scope: str, subject: Hashable) -> None:
    """Count one emailing request against the per-subject and per-IP hourly limits."""
    keys = [
        (request.app.state.address_limiter, ("email", scope, subject)),
        (request.app.state.ip_limiter, ("email-ip", client_ip(request))),
    ]
    for limiter, key in keys:
        wait = limiter.retry_after(key)
        if wait is not None:
            minutes = max(1, round(wait / 60))
            raise RateLimitError(
                f"Too many requests. Try again in about {minutes} min.",
                details={"retry_after": wait},
            )
    for limiter, key in keys:
        limiter.record_failure(key)


def start_signup(
    db: Session, email: str, display_name: str, timezone: str, invite_code: str | None = None
) -> None:
    payload: dict[str, str] = {"display_name": display_name, "timezone": timezone}
    if get_settings().invite_only:
        invite = invites.find_valid(db, invite_code)
        if invite is None:
            message = "That invite code isn't valid" if invite_code else "Enter your invite code"
            raise field_error("Invalid sign-up", "invite_code", message)
        payload["invite_id"] = str(invite.id)
    existing = UserRepo(db).get_by_email(email)
    if existing is not None:
        send_email(
            db,
            email,
            "signup_existing",
            {"name": existing.display_name, "link": link("/forgot-password")},
        )
        return
    raw = account_tokens.issue(db, P.SIGNUP, email, payload=payload)
    send_email(db, email, "signup", {"name": display_name, "link": link("/signup", raw)})


def complete_signup(db: Session, raw: str, password: str) -> User:
    token = account_tokens.consume(db, raw, P.SIGNUP)
    repo = UserRepo(db)
    if token is None or repo.get_by_email(token.email) is not None:
        raise LinkExpiredError()
    invite_id = token.payload.get("invite_id")
    if invite_id:
        # Used up only now that the account is made; raises if it ran out meanwhile.
        invites.consume(db, uuid.UUID(str(invite_id)))
    return repo.add(
        User(
            email=token.email,
            password_hash=hash_password(password),
            display_name=str(token.payload["display_name"]),
            timezone=str(token.payload.get("timezone") or "UTC"),
            email_verified_at=datetime.now(UTC),
        )
    )


def send_verification(db: Session, user: User) -> None:
    if user.email_verified:
        return
    raw = account_tokens.issue(db, P.VERIFY_EMAIL, user.email, user_id=user.id)
    send_email(
        db, user.email, "verify", {"name": user.display_name, "link": link("/verify-email", raw)}
    )


def verify_email(db: Session, raw: str) -> User:
    token = account_tokens.consume(db, raw, P.VERIFY_EMAIL)
    user = _token_user(db, token.user_id if token else None)
    if token is None or user is None or user.email != token.email:
        raise LinkExpiredError()
    user.email_verified_at = user.email_verified_at or datetime.now(UTC)
    return user


def start_password_reset(db: Session, email: str) -> None:
    user = UserRepo(db).get_by_email(email)
    if user is None or not user.is_active:
        return
    raw = account_tokens.issue(db, P.RESET_PASSWORD, user.email, user_id=user.id)
    send_email(
        db, user.email, "reset", {"name": user.display_name, "link": link("/reset-password", raw)}
    )


def reset_password(db: Session, raw: str, password: str) -> User:
    token = account_tokens.consume(db, raw, P.RESET_PASSWORD)
    user = _token_user(db, token.user_id if token else None)
    if token is None or user is None or not user.is_active or user.email != token.email:
        raise LinkExpiredError()
    user.password_hash = hash_password(password)
    user.email_verified_at = user.email_verified_at or datetime.now(UTC)
    bump_sessions(user)
    return user


def start_email_change(db: Session, user: User, new_email: str) -> None:
    owner = UserRepo(db).get_by_email(new_email)
    if owner is not None:
        send_email(db, new_email, "email_change_taken", {"name": owner.display_name})
    else:
        raw = account_tokens.issue(db, P.CHANGE_EMAIL, new_email, user_id=user.id)
        send_email(
            db,
            new_email,
            "email_change",
            {"name": user.display_name, "link": link("/confirm-email", raw)},
        )
    send_email(
        db, user.email, "email_change_notice", {"name": user.display_name, "new_email": new_email}
    )


def confirm_email_change(db: Session, raw: str) -> User:
    token = account_tokens.consume(db, raw, P.CHANGE_EMAIL)
    user = _token_user(db, token.user_id if token else None)
    if token is None or user is None or not user.is_active:
        raise LinkExpiredError()
    if UserRepo(db).get_by_email(token.email) is not None:
        raise LinkExpiredError()
    user.email = token.email
    user.email_verified_at = datetime.now(UTC)
    bump_sessions(user)
    db.flush()
    return user


def _token_user(db: Session, user_id: uuid.UUID | None) -> User | None:
    return UserRepo(db).get(user_id) if user_id is not None else None
