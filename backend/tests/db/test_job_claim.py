"""Two workers must never claim the same job (FOR UPDATE SKIP LOCKED), so this test uses two
real connections and cleans up after itself instead of the savepoint fixture."""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, delete
from sqlalchemy.orm import Session

from app.jobs import queue
from app.models import Job

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def clean(engine: Engine) -> Iterator[None]:
    yield
    with Session(engine) as s:
        s.execute(delete(Job))
        s.commit()


def test_concurrent_claims_are_disjoint(engine: Engine, clean: None) -> None:
    with Session(engine) as setup:
        for _ in range(3):
            queue.enqueue(setup, "x", {}, now=NOW)
        setup.commit()
    with Session(engine) as first, Session(engine) as second:
        mine = {j.id for j in queue.claim(first, limit=1, now=NOW)}  # row lock held, not committed
        theirs = {j.id for j in queue.claim(second, limit=3, now=NOW)}
        assert len(mine) == 1 and len(theirs) == 2
        assert mine.isdisjoint(theirs)
        first.commit()
        second.commit()
