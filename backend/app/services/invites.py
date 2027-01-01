"""Invite codes for the closed beta (INVITE_ONLY=true).

Codes look like WAYF-K7PX-3MQD: 31 characters without 0/O/1/I/L, so they survive being read
aloud or copied by hand. Only a SHA-256 of the normalized code is stored. A code is checked
when someone registers and used up only when the account is actually made (the emailed link
is opened), so a typo in the address doesn't burn it.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import InviteCode

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
PREFIX = "WAYF"
MAX_BATCH = 1000


class InviteUsedUpError(AppError):
    status_code, code = 422, "invite_used_up"


def _normalize(code: str) -> str:
    return "".join(code.split()).replace("-", "").upper()


def _hash(code: str) -> str:
    return hashlib.sha256(_normalize(code).encode()).hexdigest()


def _new_code() -> str:
    body = "".join(secrets.choice(ALPHABET) for _ in range(8))
    return f"{PREFIX}-{body[:4]}-{body[4:]}"


def create(
    db: Session, count: int, uses: int = 1, note: str | None = None, days: int | None = None
) -> list[str]:
    """Make `count` codes, each good for `uses` accounts; returns the codes (shown once)."""
    if not 1 <= count <= MAX_BATCH or uses < 1:
        raise ValueError("count must be 1..1000 and uses at least 1")
    expires = datetime.now(UTC) + timedelta(days=days) if days else None
    codes: list[str] = []
    while len(codes) < count:
        code = _new_code()
        if code not in codes:
            codes.append(code)
    db.add_all(
        InviteCode(code_hash=_hash(c), note=note, max_uses=uses, expires_at=expires) for c in codes
    )
    db.flush()
    return codes


def find_valid(db: Session, code: str | None, now: datetime | None = None) -> InviteCode | None:
    if not code or len(code) > 64:
        return None
    invite = db.scalar(select(InviteCode).where(InviteCode.code_hash == _hash(code)))
    if invite is None or invite.uses >= invite.max_uses:
        return None
    if invite.expires_at is not None and invite.expires_at <= (now or datetime.now(UTC)):
        return None
    return invite


def consume(db: Session, invite_id: uuid.UUID) -> None:
    """Use the code once, under a row lock (two sign-ups can't share its last use)."""
    invite = db.scalar(select(InviteCode).where(InviteCode.id == invite_id).with_for_update())
    if invite is None or invite.uses >= invite.max_uses:
        raise InviteUsedUpError("That invite code has been used up. Ask for a new one.")
    invite.uses += 1
    db.flush()


def summary(db: Session) -> list[dict[str, Any]]:
    """Every code's label and usage, never the code."""
    rows = db.scalars(select(InviteCode).order_by(InviteCode.created_at, InviteCode.note))
    return [
        {
            "note": r.note,
            "uses": r.uses,
            "max_uses": r.max_uses,
            "expires_at": r.expires_at,
            "created_at": r.created_at,
        }
        for r in rows
    ]
