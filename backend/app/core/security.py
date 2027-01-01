import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import TYPE_CHECKING

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.errors import AuthError

if TYPE_CHECKING:
    from app.models import User

SESSION_COOKIE = "wayfarer_session"
_ALGORITHM = "HS256"
_password_hash = PasswordHash.recommended()  # argon2id


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return _password_hash.verify(password, hashed)


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return hash_password("dummy-password-for-timing-equalization")


def verify_password_or_dummy(password: str, hashed: str | None) -> bool:
    """Spend the same hashing time whether or not the account exists."""
    if hashed is None:
        verify_password(password, _dummy_hash())
        return False
    return verify_password(password, hashed)


@dataclass(frozen=True)
class SessionClaims:
    user_id: uuid.UUID
    #: The user's token_version when the session started; 0 for tokens from before versions.
    version: int


def create_access_token(
    user_id: uuid.UUID, now: datetime | None = None, *, version: int = 0
) -> str:
    settings = get_settings()
    issued = now or datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "ver": version,
        "iat": issued,
        "exp": issued + timedelta(days=settings.jwt_expire_days),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=_ALGORITHM)


def decode_session(token: str) -> SessionClaims:
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[_ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
        version = payload.get("ver", 0)
        if not isinstance(version, int) or isinstance(version, bool):
            raise ValueError("bad session version")
        return SessionClaims(uuid.UUID(payload["sub"]), version)
    except (jwt.PyJWTError, ValueError) as exc:
        raise AuthError("Not authenticated") from exc


def decode_access_token(token: str) -> uuid.UUID:
    return decode_session(token).user_id


def bump_sessions(user: "User") -> None:
    """End every session of `user`: tokens carrying the old version stop working."""
    user.token_version += 1
