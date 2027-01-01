"""PgFailureLimiter commits through its own sessions, so these tests use real
connections and clean the table up afterwards instead of the savepoint fixture."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.rate_limit import PgFailureLimiter, prune_rate_limit_hits
from app.models import RateLimitHit

SECRET = "s" * 40
START = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def factory(engine: Engine) -> Iterator[sessionmaker[Session]]:
    make = sessionmaker(engine, expire_on_commit=False)
    yield make
    with make() as s:
        s.execute(delete(RateLimitHit))
        s.commit()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def limiter(factory: sessionmaker[Session], clock: Clock) -> PgFailureLimiter:
    return PgFailureLimiter(factory, SECRET, clock=clock)


KEY = ("203.0.113.7", "someone@example.com")


def test_under_the_limit_is_not_locked(limiter: PgFailureLimiter) -> None:
    for _ in range(9):
        limiter.record_failure(KEY)
    assert limiter.retry_after(KEY) is None


def test_ten_failures_lock_the_key(limiter: PgFailureLimiter, clock: Clock) -> None:
    for _ in range(10):
        limiter.record_failure(KEY)
        clock.now += timedelta(seconds=10)
    # oldest hit is 100 s old; the window is 15 min
    assert limiter.retry_after(KEY) == 15 * 60 - 100


def test_the_lock_ends_with_the_window(limiter: PgFailureLimiter, clock: Clock) -> None:
    for _ in range(10):
        limiter.record_failure(KEY)
    clock.now += timedelta(minutes=15)
    assert limiter.retry_after(KEY) is None


def test_reset_clears_only_that_key(limiter: PgFailureLimiter) -> None:
    other = ("203.0.113.7", "other@example.com")
    for _ in range(10):
        limiter.record_failure(KEY)
        limiter.record_failure(other)
    limiter.reset(KEY)
    assert limiter.retry_after(KEY) is None
    assert limiter.retry_after(other) is not None


def test_stores_only_a_keyed_hash(
    limiter: PgFailureLimiter, factory: sessionmaker[Session]
) -> None:
    limiter.record_failure(KEY)
    with factory() as s:
        stored = s.scalars(select(RateLimitHit.key_hash)).all()
    assert len(stored) == 1
    assert len(stored[0]) == 64
    assert "someone" not in stored[0] and "203.0.113.7" not in stored[0]


def test_two_limiters_share_the_lockout(factory: sessionmaker[Session], clock: Clock) -> None:
    first = PgFailureLimiter(factory, SECRET, clock=clock)
    second = PgFailureLimiter(factory, SECRET, clock=clock)
    for _ in range(10):
        first.record_failure(KEY)
    assert second.retry_after(KEY) is not None


def test_prune_deletes_hits_older_than_the_window(
    limiter: PgFailureLimiter, factory: sessionmaker[Session], clock: Clock
) -> None:
    limiter.record_failure(KEY)
    clock.now += timedelta(minutes=20)
    limiter.record_failure(KEY)
    with factory() as s:
        removed = prune_rate_limit_hits(s, now=clock.now)
        s.commit()
        left = s.scalar(select(func.count()).select_from(RateLimitHit))
    assert removed == 1
    assert left == 1


def test_the_scheduled_prune_keeps_hits_an_hourly_limit_still_counts(
    factory: sessionmaker[Session],
) -> None:
    """Email requests are limited per hour, so the prune job must not drop 20-minute-old hits."""
    from app.jobs.registry import core_handlers

    now = datetime.now(UTC)
    with factory() as s:
        s.add_all(
            [
                RateLimitHit(key_hash="a" * 64, at=now - timedelta(minutes=20)),
                RateLimitHit(key_hash="b" * 64, at=now - timedelta(hours=2)),
            ]
        )
        s.commit()
        core_handlers()["ops.prune_rate_limits"](s, {})
        s.commit()
        left = list(s.scalars(select(RateLimitHit.key_hash)))
    assert left == ["a" * 64]
