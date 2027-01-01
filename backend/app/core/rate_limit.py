"""Sliding-window limiters for failed logins.

`FailureLimiter` is in memory and per process: fine for dev, tests and a single worker.
`PgFailureLimiter` keeps hits in Postgres so every API process and instance shares them;
production requires it (see Settings).
"""

import hashlib
import hmac
import math
import threading
import time
from collections import deque
from collections.abc import Callable, Hashable
from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models.ops import RateLimitHit

MAX_FAILURES = 10
WINDOW_SECONDS = 15 * 60
#: Emailing endpoints count requests per hour.
EMAIL_WINDOW_SECONDS = 60 * 60
#: Hits older than this can't count towards any limit, so pruning may remove them.
LONGEST_WINDOW_SECONDS = max(WINDOW_SECONDS, EMAIL_WINDOW_SECONDS)


class Limiter(Protocol):
    def retry_after(self, key: Hashable) -> int | None: ...
    def record_failure(self, key: Hashable) -> None: ...
    def reset(self, key: Hashable) -> None: ...


def _utcnow() -> datetime:
    return datetime.now(UTC)


class FailureLimiter:
    def __init__(
        self,
        max_failures: int = MAX_FAILURES,
        window_seconds: float = WINDOW_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.max_failures = max_failures
        self.window = window_seconds
        self.clock = clock
        self._failures: dict[Hashable, deque[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: Hashable, now: float) -> deque[float]:
        hits = self._failures.setdefault(key, deque())
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        return hits

    def retry_after(self, key: Hashable) -> int | None:
        """Seconds until the key may try again, or None if it isn't locked out."""
        with self._lock:
            now = self.clock()
            hits = self._recent(key, now)
            if len(hits) < self.max_failures:
                return None
            return max(1, math.ceil(self.window - (now - hits[0])))

    def record_failure(self, key: Hashable) -> None:
        with self._lock:
            now = self.clock()
            self._recent(key, now).append(now)

    def reset(self, key: Hashable) -> None:
        with self._lock:
            self._failures.pop(key, None)


class PgFailureLimiter:
    """Shared limiter. Uses its own short sessions and commits them: a failed login raises,
    which rolls the request's transaction back, and the failure must still count."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        secret: str,
        max_failures: int = MAX_FAILURES,
        window_seconds: float = WINDOW_SECONDS,
        clock: Callable[[], datetime] = _utcnow,
    ):
        self.session_factory = session_factory
        self._secret = secret.encode()
        self.max_failures = max_failures
        self.window = timedelta(seconds=window_seconds)
        self.clock = clock

    def _hash(self, key: Hashable) -> str:
        return hmac.new(self._secret, repr(key).encode(), hashlib.sha256).hexdigest()

    def retry_after(self, key: Hashable) -> int | None:
        now = self.clock()
        with self.session_factory() as s:
            count, oldest = s.execute(
                select(func.count(), func.min(RateLimitHit.at)).where(
                    RateLimitHit.key_hash == self._hash(key), RateLimitHit.at > now - self.window
                )
            ).one()
        if count < self.max_failures or oldest is None:
            return None
        return max(1, math.ceil((self.window - (now - oldest)).total_seconds()))

    def record_failure(self, key: Hashable) -> None:
        with self.session_factory() as s:
            s.add(RateLimitHit(key_hash=self._hash(key), at=self.clock()))
            s.commit()

    def reset(self, key: Hashable) -> None:
        with self.session_factory() as s:
            s.execute(delete(RateLimitHit).where(RateLimitHit.key_hash == self._hash(key)))
            s.commit()


def prune_rate_limit_hits(
    db: Session, now: datetime | None = None, window_seconds: float = WINDOW_SECONDS
) -> int:
    """Delete hits that can no longer lock anyone out. Returns how many were removed."""
    cutoff = (now or _utcnow()) - timedelta(seconds=window_seconds)
    result = db.execute(delete(RateLimitHit).where(RateLimitHit.at <= cutoff))
    return int(getattr(result, "rowcount", 0) or 0)
