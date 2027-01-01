"""Job queue, scheduler and worker.

Payloads carry ids only; failed jobs keep the error type, never the message.
"""

import logging
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import time_machine
from fastapi import APIRouter
from sqlalchemy import MetaData, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.modules import ModuleSpec
from app.jobs import queue
from app.jobs.registry import core_handlers, core_schedules, handlers_for, schedules_for
from app.jobs.types import Schedule
from app.jobs.worker import Worker, run_job, tick_schedules
from app.models import Job, JobSchedule, JobStatus

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)


def spec(**kwargs: Any) -> ModuleSpec:
    return ModuleSpec(
        id="finances", label="F", routers=[APIRouter()], metadata=MetaData(), **kwargs
    )


def jobs(db: Session) -> list[Job]:
    return list(db.scalars(select(Job).order_by(Job.run_at)))


class TestEnqueue:
    def test_enqueue_stores_a_queued_job(self, db: Session) -> None:
        job_id = queue.enqueue(db, "ops.heartbeat", {"user_id": "u1"}, now=NOW)
        job = db.get(Job, job_id)
        assert job is not None
        assert (job.status, job.attempts, job.payload) == (JobStatus.QUEUED, 0, {"user_id": "u1"})
        assert job.run_at == NOW

    def test_same_dedupe_key_queues_once(self, db: Session) -> None:
        first = queue.enqueue(db, "x", {}, dedupe_key="k", now=NOW)
        second = queue.enqueue(db, "x", {}, dedupe_key="k", now=NOW)
        assert first is not None and second is None
        assert len(jobs(db)) == 1

    def test_dedupe_key_is_free_again_once_the_job_is_done(self, db: Session) -> None:
        first = queue.enqueue(db, "x", {}, dedupe_key="k", now=NOW)
        job = db.get(Job, first)
        assert job is not None
        queue.complete(job, now=NOW)
        db.flush()
        assert queue.enqueue(db, "x", {}, dedupe_key="k", now=NOW) is not None


class TestClaim:
    def test_claims_due_jobs_oldest_first(self, db: Session) -> None:
        late = queue.enqueue(db, "x", {}, run_at=NOW - timedelta(minutes=1), now=NOW)
        early = queue.enqueue(db, "x", {}, run_at=NOW - timedelta(minutes=5), now=NOW)
        queue.enqueue(db, "x", {}, run_at=NOW + timedelta(minutes=5), now=NOW)
        claimed = queue.claim(db, limit=10, now=NOW)
        assert [j.id for j in claimed] == [early, late]
        assert all(j.status == JobStatus.RUNNING and j.attempts == 1 for j in claimed)
        assert all(j.locked_until == NOW + queue.LOCK_FOR for j in claimed)

    def test_respects_the_limit(self, db: Session) -> None:
        for _ in range(3):
            queue.enqueue(db, "x", {}, now=NOW)
        assert len(queue.claim(db, limit=2, now=NOW)) == 2

    def test_stale_running_jobs_go_back_to_the_queue(self, db: Session) -> None:
        queue.enqueue(db, "x", {}, now=NOW)
        [job] = queue.claim(db, limit=1, now=NOW)
        assert queue.requeue_stale(db, now=NOW + queue.LOCK_FOR - timedelta(seconds=1)) == 0
        assert queue.requeue_stale(db, now=NOW + queue.LOCK_FOR + timedelta(seconds=1)) == 1
        db.refresh(job)
        assert job.status == JobStatus.QUEUED and job.locked_until is None


class BoomError(Exception):
    pass


def boom(db: Session, payload: Mapping[str, Any]) -> None:
    raise BoomError("secret user text must never be stored")


class TestRunJob:
    def test_success_marks_done(self, db: Session) -> None:
        seen: list[Mapping[str, Any]] = []
        queue.enqueue(db, "x", {"goal_id": "g1"}, now=NOW)
        [job] = queue.claim(db, limit=1, now=NOW)
        assert run_job(db, job, {"x": lambda _db, p: seen.append(p)}, max_attempts=5, now=NOW)
        assert seen == [{"goal_id": "g1"}]
        assert job.status == JobStatus.DONE and job.finished_at == NOW

    def test_failure_backs_off_and_keeps_only_the_error_type(self, db: Session) -> None:
        queue.enqueue(db, "x", {}, now=NOW)
        [job] = queue.claim(db, limit=1, now=NOW)
        assert not run_job(db, job, {"x": boom}, max_attempts=5, now=NOW)
        assert job.status == JobStatus.QUEUED
        assert job.run_at == NOW + timedelta(seconds=60)
        assert job.last_error_type == "BoomError"

    def test_backoff_is_capped(self) -> None:
        assert queue.backoff(1) == timedelta(seconds=60)
        assert queue.backoff(3) == timedelta(seconds=240)
        assert queue.backoff(30) == timedelta(hours=6)

    def test_gives_up_after_max_attempts(self, db: Session) -> None:
        queue.enqueue(db, "x", {}, now=NOW)
        now = NOW
        for _ in range(3):
            [job] = queue.claim(db, limit=1, now=now)
            run_job(db, job, {"x": boom}, max_attempts=3, now=now)
            now = job.run_at
        assert job.status == JobStatus.FAILED
        assert job.attempts == 3 and job.finished_at is not None
        assert "secret" not in (job.last_error_type or "")

    def test_handler_work_is_rolled_back_when_it_fails(self, db: Session) -> None:
        def half_done(db: Session, payload: Mapping[str, Any]) -> None:
            queue.enqueue(db, "side.effect", {}, now=NOW)
            raise BoomError

        queue.enqueue(db, "x", {}, now=NOW)
        [job] = queue.claim(db, limit=1, now=NOW)
        run_job(db, job, {"x": half_done}, max_attempts=5, now=NOW)
        assert [j.kind for j in jobs(db)] == ["x"]

    def test_unknown_kind_fails_without_raising(
        self, db: Session, caplog: pytest.LogCaptureFixture
    ) -> None:
        queue.enqueue(db, "nope", {}, now=NOW)
        [job] = queue.claim(db, limit=1, now=NOW)
        with caplog.at_level(logging.INFO):
            assert not run_job(db, job, {}, max_attempts=1, now=NOW)
        assert job.status == JobStatus.FAILED and job.last_error_type == "UnknownJob"
        failed = [r for r in caplog.records if r.getMessage() == "job_failed"]
        assert failed and failed[0].__dict__["error_type"] == "UnknownJob"


class TestRegistry:
    def test_core_handlers_exist(self) -> None:
        assert {"ops.heartbeat", "ops.prune_rate_limits", "ops.prune_jobs"} <= set(core_handlers())

    def test_module_jobs_are_prefixed_with_the_module_id(self) -> None:
        def handler(db: Session, payload: Mapping[str, Any]) -> None:
            return None

        handlers = handlers_for([spec(jobs={"x": handler})])
        assert handlers["finances.x"] is handler
        assert "x" not in handlers

    def test_module_schedules_are_prefixed_too(self) -> None:
        schedules = schedules_for([spec(schedules=[Schedule("x", timedelta(hours=1))])])
        assert Schedule("finances.x", timedelta(hours=1)) in schedules
        assert set(core_schedules()) <= set(schedules)


class TestScheduler:
    def test_due_schedule_enqueues_once_and_advances(self, db: Session) -> None:
        every = timedelta(minutes=15)
        schedules = [Schedule("ops.prune_rate_limits", every)]
        tick_schedules(db, schedules, now=NOW)  # first sight: due now
        tick_schedules(db, schedules, now=NOW)  # not due again yet
        row = db.get(JobSchedule, "ops.prune_rate_limits")
        assert row is not None and row.next_run_at == NOW + every
        assert [j.kind for j in jobs(db)] == ["ops.prune_rate_limits"]

    def test_a_still_queued_scheduled_job_is_not_doubled(self, db: Session) -> None:
        schedules = [Schedule("ops.heartbeat", timedelta(minutes=1))]
        tick_schedules(db, schedules, now=NOW)
        tick_schedules(db, schedules, now=NOW + timedelta(minutes=2))
        assert len(jobs(db)) == 1


class TestWorker:
    def test_run_once_ticks_claims_and_runs(self, db: Session) -> None:
        factory = sessionmaker(bind=db.connection(), join_transaction_mode="create_savepoint")
        ran: list[str] = []
        worker = Worker(
            factory,
            handlers={"ops.heartbeat": lambda _db, _p: ran.append("beat")},
            schedules=[Schedule("ops.heartbeat", timedelta(minutes=1))],
            poll_seconds=0.01,
            max_attempts=5,
        )
        with time_machine.travel(NOW, tick=False):
            assert worker.run_once() == 1
        assert ran == ["beat"]
        assert queue.worker_last_seen(db) == NOW

    def test_worker_last_seen_is_none_before_any_heartbeat(self, db: Session) -> None:
        assert queue.worker_last_seen(db) is None

    def test_stop_ends_the_loop(self, db: Session) -> None:
        factory = sessionmaker(bind=db.connection(), join_transaction_mode="create_savepoint")
        worker = Worker(factory, handlers={}, schedules=[], poll_seconds=0.01, max_attempts=5)
        worker.stop()
        worker.run_forever()  # returns immediately


class TestCoreJobs:
    def test_prune_jobs_removes_old_finished_jobs(self, db: Session) -> None:
        old = queue.enqueue(db, "x", {}, now=NOW - timedelta(days=40))
        fresh = queue.enqueue(db, "x", {}, now=NOW)
        for job_id, at in ((old, NOW - timedelta(days=40)), (fresh, NOW)):
            job = db.get(Job, job_id)
            assert job is not None
            queue.complete(job, now=at)
        db.flush()
        assert queue.prune_finished(db, now=NOW) == 1
        assert [j.id for j in jobs(db)] == [fresh]

    def test_core_handlers_are_idempotent(self, db: Session) -> None:
        for handler in core_handlers().values():
            handler(db, {})
            handler(db, {})
