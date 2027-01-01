"""Single-use tokens for emailed links and OAuth linking.

The raw token goes into the link only; the database keeps its SHA-256. A token works once,
for one purpose, until it expires. Issuing a new one for the same purpose and address retires
the older ones, so only the latest link works.
"""

import hashlib
import secrets
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import EmailToken, EmailTokenPurpose

P = EmailTokenPurpose
TTL: dict[EmailTokenPurpose, timedelta] = {
    P.SIGNUP: timedelta(hours=24),
    P.VERIFY_EMAIL: timedelta(hours=24),
    P.CHANGE_EMAIL: timedelta(hours=24),
    P.RESET_PASSWORD: timedelta(hours=1),
    P.OAUTH_LINK: timedelta(minutes=15),
    P.CONFIRM_DELETION: timedelta(hours=1),
    #: Longer than any grace period; cancelling also needs the deletion to still be scheduled.
    P.CANCEL_DELETION: timedelta(days=30),
}


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def issue(
    db: Session,
    purpose: EmailTokenPurpose,
    email: str,
    *,
    user_id: uuid.UUID | None = None,
    payload: Mapping[str, Any] | None = None,
    now: datetime | None = None,
) -> str:
    now = now or datetime.now(UTC)
    db.execute(
        update(EmailToken)
        .where(
            EmailToken.purpose == purpose,
            EmailToken.email == email,
            EmailToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw = secrets.token_urlsafe(32)
    db.add(
        EmailToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=hash_token(raw),
            email=email,
            payload=dict(payload or {}),
            expires_at=now + TTL[purpose],
        )
    )
    db.flush()
    return raw


def peek(
    db: Session, raw: str, purpose: EmailTokenPurpose, now: datetime | None = None
) -> EmailToken | None:
    """Like consume, but leaves the token usable (for a page that needs to show its context)."""
    if not raw:
        return None
    now = now or datetime.now(UTC)
    token = db.scalar(select(EmailToken).where(EmailToken.token_hash == hash_token(raw)))
    if token is None or token.purpose != purpose or token.used_at is not None:
        return None
    return token if token.expires_at > now else None


def consume(
    db: Session, raw: str, purpose: EmailTokenPurpose, now: datetime | None = None
) -> EmailToken | None:
    """The token's row, marked used; None if it is unknown, used, expired or for another purpose."""
    if not raw:
        return None
    now = now or datetime.now(UTC)
    token = db.scalar(
        select(EmailToken).where(EmailToken.token_hash == hash_token(raw)).with_for_update()
    )
    if token is None or token.purpose != purpose or token.used_at is not None:
        return None
    if token.expires_at <= now:
        return None
    token.used_at = now
    db.flush()
    return token
