import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
import time_machine

from app.core.config import get_settings
from app.core.errors import AuthError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
    verify_password_or_dummy,
)


def test_password_hash_round_trip() -> None:
    hashed = hash_password("correct-horse-battery")
    assert hashed.startswith("$argon2")
    assert verify_password("correct-horse-battery", hashed)
    assert not verify_password("wrong-password", hashed)


def test_verify_or_dummy_is_false_without_a_hash() -> None:
    assert verify_password_or_dummy("anything-at-all", None) is False


def test_token_round_trip() -> None:
    user_id = uuid.uuid4()
    assert decode_access_token(create_access_token(user_id)) == user_id


def test_tampered_token_is_rejected() -> None:
    token = create_access_token(uuid.uuid4())
    forged = jwt.encode(
        jwt.decode(token, options={"verify_signature": False}),
        "some-other-secret-that-is-long-enough!!",
        algorithm="HS256",
    )
    with pytest.raises(AuthError):
        decode_access_token(forged)


def test_expired_token_is_rejected() -> None:
    issued = datetime(2026, 1, 1, tzinfo=UTC)
    token = create_access_token(uuid.uuid4(), now=issued)
    later = issued + timedelta(days=get_settings().jwt_expire_days, minutes=1)
    with time_machine.travel(later, tick=False), pytest.raises(AuthError):
        decode_access_token(token)


@pytest.mark.parametrize("token", ["", "not-a-jwt", "a.b.c"])
def test_garbage_token_is_rejected(token: str) -> None:
    with pytest.raises(AuthError):
        decode_access_token(token)


def test_token_without_uuid_subject_is_rejected() -> None:
    now = datetime.now(UTC)
    token = jwt.encode(
        {"sub": "not-a-uuid", "iat": now, "exp": now + timedelta(hours=1)},
        get_settings().jwt_secret,
        algorithm="HS256",
    )
    with pytest.raises(AuthError):
        decode_access_token(token)
