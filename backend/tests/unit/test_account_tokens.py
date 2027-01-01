"""Single-use account tokens (sign-up, verify, reset, email change, OAuth link).

Only a SHA-256 of the token is stored; a token works once, for one purpose, until it expires,
and a newer token for the same purpose and address replaces older ones.
"""

import hashlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import EmailToken, EmailTokenPurpose, User
from app.services import account_tokens
from tests.factories import make_user

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
P = EmailTokenPurpose


def stored(db: Session) -> list[EmailToken]:
    return list(db.scalars(select(EmailToken)))


def test_only_the_hash_is_stored(db: Session) -> None:
    raw = account_tokens.issue(db, P.SIGNUP, "ada@example.com", payload={"n": 1}, now=NOW)
    (row,) = stored(db)
    assert len(raw) >= 40
    assert row.token_hash == hashlib.sha256(raw.encode()).hexdigest()
    assert raw not in (row.token_hash, str(row.payload))
    assert row.email == "ada@example.com"
    assert row.payload == {"n": 1}
    assert row.expires_at == NOW + timedelta(hours=24)


def test_lifetimes_depend_on_the_purpose(db: Session) -> None:
    account_tokens.issue(db, P.RESET_PASSWORD, "a@example.com", now=NOW)
    account_tokens.issue(db, P.OAUTH_LINK, "b@example.com", now=NOW)
    by_purpose = {t.purpose: t.expires_at for t in stored(db)}
    assert by_purpose[P.RESET_PASSWORD] == NOW + timedelta(hours=1)
    assert by_purpose[P.OAUTH_LINK] == NOW + timedelta(minutes=15)


def test_a_token_works_once(db: Session) -> None:
    raw = account_tokens.issue(db, P.SIGNUP, "ada@example.com", now=NOW)
    first = account_tokens.consume(db, raw, P.SIGNUP, now=NOW)
    assert first is not None
    assert first.used_at == NOW
    assert account_tokens.consume(db, raw, P.SIGNUP, now=NOW) is None


def test_a_token_works_only_for_its_purpose(db: Session) -> None:
    raw = account_tokens.issue(db, P.SIGNUP, "ada@example.com", now=NOW)
    assert account_tokens.consume(db, raw, P.RESET_PASSWORD, now=NOW) is None
    assert account_tokens.consume(db, raw, P.SIGNUP, now=NOW) is not None


def test_an_expired_token_fails(db: Session) -> None:
    raw = account_tokens.issue(db, P.RESET_PASSWORD, "ada@example.com", now=NOW)
    later = NOW + timedelta(hours=1)
    assert account_tokens.consume(db, raw, P.RESET_PASSWORD, now=later) is None


def test_unknown_or_empty_tokens_fail(db: Session) -> None:
    assert account_tokens.consume(db, "", P.SIGNUP, now=NOW) is None
    assert account_tokens.consume(db, "not-a-token", P.SIGNUP, now=NOW) is None


def test_a_newer_token_replaces_older_ones(db: Session) -> None:
    old = account_tokens.issue(db, P.SIGNUP, "ada@example.com", now=NOW)
    other = account_tokens.issue(db, P.SIGNUP, "someone@example.com", now=NOW)
    new = account_tokens.issue(db, P.SIGNUP, "ada@example.com", now=NOW)
    assert account_tokens.consume(db, old, P.SIGNUP, now=NOW) is None
    assert account_tokens.consume(db, other, P.SIGNUP, now=NOW) is not None
    assert account_tokens.consume(db, new, P.SIGNUP, now=NOW) is not None


def test_tokens_go_with_their_user(db: Session) -> None:
    user = make_user(db)
    account_tokens.issue(db, P.VERIFY_EMAIL, user.email, user_id=user.id, now=NOW)
    db.delete(user)
    db.flush()
    assert stored(db) == []


def test_users_start_at_session_version_zero_and_unverified(db: Session) -> None:
    user = User(email="new@example.com", password_hash=None, display_name="New")
    db.add(user)
    db.flush()
    db.refresh(user)
    assert user.token_version == 0
    assert user.email_verified_at is None
    assert user.password_hash is None
