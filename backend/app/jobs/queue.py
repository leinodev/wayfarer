"""The job queue: enqueue, claim (FOR UPDATE SKIP LOCKED), complete, fail with backoff."""

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.ops import Job, JobStatus

#: How long a claimed job may run before another worker may take it back.
LOCK_FOR = timedelta(minutes=5)
BASE_DELAY = timedelta(seconds=30)
MAX_DELAY = timedelta(hours=6)
KEEP_DONE = timedelta(days=7)
KEEP_FAILED = timedelta(days=30)
HEARTBEAT = "ops.heartbeat"
#: Must match the predicate of the partial unique index on jobs.dedupe_key.
ACTIVE_PREDICATE = text("status IN ('queued', 'running')")


def utcnow() -> datetime:
    return datetime.now(UTC)


def enqueue(
    db: Session,
    kind: str,
    payload: Mapping[str, Any],
    *,
    run_at: datetime | None = None,
    dedupe_key: str | None = None,
    now: datetime | None = None,
) -> uuid.UUID | None:
    """Queue a job. Returns its id, or None when a queued or running job has the same dedupe_key."""
    now = now or utcnow()
    stmt = (
        pg_insert(Job)
        .values(
            id=uuid.uuid4(),
            kind=kind,
            payload=dict(payload),
            status=JobStatus.QUEUED,
            attempts=0,
            run_at=run_at or now,
            dedupe_key=dedupe_key,
            created_at=now,
        )
        .on_conflict_do_nothing(index_elements=[Job.dedupe_key], index_where=ACTIVE_PREDICATE)
        .returning(Job.id)
    )
    return db.execute(stmt).scalar_one_or_none()


def claim(db: Session, limit: int, now: datetime | None = None) -> list[Job]:
    """Take up to `limit` due jobs, oldest first, skipping rows other workers have locked."""
    now = now or utcnow()
    jobs = list(
        db.scalars(
            select(Job)
            .where(Job.status == JobStatus.QUEUED, Job.run_at <= now)
            .order_by(Job.run_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    for job in jobs:
        job.status = JobStatus.RUNNING
        job.attempts += 1
        job.locked_until = now + LOCK_FOR
    db.flush()
    return jobs


def backoff(attempts: int) -> timedelta:
    delay: timedelta = BASE_DELAY * (2 ** min(attempts, 20))
    return min(delay, MAX_DELAY)


#: Kinds whose payload holds personal data (addresses, links): emptied once the job is done.
FORGET_PAYLOAD_PREFIXES = ("email.",)


def complete(job: Job, now: datetime | None = None) -> None:
    if job.kind.startswith(FORGET_PAYLOAD_PREFIXES):
        job.payload = {}
    job.status = JobStatus.DONE
    job.finished_at = now or utcnow()
    job.locked_until = None


def fail(job: Job, error_type: str, max_attempts: int, now: datetime | None = None) -> None:
    """Retry later with backoff, or give up after `max_attempts`. Stores the error type only."""
    now = now or utcnow()
    job.last_error_type = error_type[:200]
    job.locked_until = None
    if job.attempts >= max_attempts:
        job.status = JobStatus.FAILED
        job.finished_at = now
    else:
        job.status = JobStatus.QUEUED
        job.run_at = now + backoff(job.attempts)


def requeue_stale(db: Session, now: datetime | None = None) -> int:
    """Running jobs whose lock expired (their worker died) go back to the queue."""
    now = now or utcnow()
    result = db.execute(
        update(Job)
        .where(Job.status == JobStatus.RUNNING, Job.locked_until < now)
        .values(status=JobStatus.QUEUED, locked_until=None)
    )
    return int(getattr(result, "rowcount", 0) or 0)


def prune_finished(db: Session, now: datetime | None = None) -> int:
    now = now or utcnow()
    result = db.execute(
        delete(Job).where(
            or_(
                and_(Job.status == JobStatus.DONE, Job.finished_at < now - KEEP_DONE),
                and_(Job.status == JobStatus.FAILED, Job.finished_at < now - KEEP_FAILED),
            )
        )
    )
    return int(getattr(result, "rowcount", 0) or 0)


def worker_last_seen(db: Session) -> datetime | None:
    """When a worker last finished its heartbeat job, or None if none ever has."""
    return db.scalar(
        select(func.max(Job.finished_at)).where(Job.kind == HEARTBEAT, Job.status == JobStatus.DONE)
    )
