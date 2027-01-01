"""The worker loop: tick schedules, take back stale jobs, claim, run each in its own transaction."""

import logging
import threading
from collections.abc import Mapping, Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, sessionmaker

from app.core.monitoring import report_job_failure
from app.jobs.queue import claim, complete, enqueue, fail, requeue_stale, utcnow
from app.jobs.types import JobHandler, Schedule
from app.models.ops import Job, JobSchedule, JobStatus

logger = logging.getLogger("wayfarer.jobs")


def tick_schedules(db: Session, schedules: Sequence[Schedule], now: datetime | None = None) -> int:
    """Queue every due schedule once and move it on. Returns how many were due."""
    if not schedules:
        return 0
    now = now or utcnow()
    by_kind = {s.kind: s for s in schedules}
    db.execute(
        pg_insert(JobSchedule)
        .values([{"kind": kind, "next_run_at": now} for kind in by_kind])
        .on_conflict_do_nothing(index_elements=[JobSchedule.kind])
    )
    due = db.scalars(
        select(JobSchedule)
        .where(JobSchedule.kind.in_(by_kind), JobSchedule.next_run_at <= now)
        .with_for_update(skip_locked=True)
    ).all()
    for row in due:
        enqueue(db, row.kind, {}, dedupe_key=f"schedule:{row.kind}", now=now)
        row.next_run_at = now + by_kind[row.kind].every
    db.flush()
    return len(due)


def run_job(
    db: Session,
    job: Job,
    handlers: Mapping[str, JobHandler],
    max_attempts: int,
    now: datetime | None = None,
) -> bool:
    """Run one claimed job. Its handler's writes roll back if it raises; never raises itself."""
    extra = {"job_id": str(job.id), "kind": job.kind, "attempts": job.attempts}
    handler = handlers.get(job.kind)
    if handler is None:
        return _failed(job, "UnknownJob", max_attempts, now, extra)
    logger.info("job_started", extra=extra)
    try:
        with db.begin_nested():
            handler(db, job.payload)
    except Exception as exc:
        gave_up = _failed(job, type(exc).__name__, max_attempts, now, extra)
        if job.status == JobStatus.FAILED:
            report_job_failure(exc, job_id=str(job.id), kind=job.kind)
        return gave_up
    complete(job, now)
    logger.info("job_done", extra=extra)
    return True


def _failed(
    job: Job, error_type: str, max_attempts: int, now: datetime | None, extra: dict[str, object]
) -> bool:
    fail(job, error_type, max_attempts, now)
    logger.warning(
        "job_failed", extra={**extra, "error_type": error_type, "status": job.status.value}
    )
    return False


class Worker:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        handlers: Mapping[str, JobHandler],
        schedules: Sequence[Schedule],
        poll_seconds: float,
        max_attempts: int,
        batch: int = 10,
    ):
        self.session_factory = session_factory
        self.handlers = handlers
        self.schedules = schedules
        self.poll_seconds = poll_seconds
        self.max_attempts = max_attempts
        self.batch = batch
        self._stopping = threading.Event()

    def stop(self) -> None:
        """Finish the current batch, then leave run_forever (wired to SIGTERM)."""
        self._stopping.set()

    def run_once(self) -> int:
        """One pass. Returns how many jobs ran."""
        with self.session_factory() as db:
            tick_schedules(db, self.schedules)
            requeue_stale(db)
            ids = [job.id for job in claim(db, self.batch)]
            db.commit()
        for job_id in ids:
            with self.session_factory() as db:
                job = db.get(Job, job_id)
                if job is not None:
                    run_job(db, job, self.handlers, self.max_attempts)
                db.commit()
        return len(ids)

    def run_forever(self) -> None:
        while not self._stopping.is_set():
            try:
                ran = self.run_once()
            except Exception as exc:  # a database hiccup must not kill the worker
                logger.error("worker_pass_failed", extra={"error_type": type(exc).__name__})
                ran = 0
            if ran == 0:
                self._stopping.wait(self.poll_seconds)
