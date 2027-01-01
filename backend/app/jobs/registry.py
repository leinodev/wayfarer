"""Which handler runs which job kind, and what runs on a schedule.

Built from the enabled ModuleSpecs, the same way routes are, so core never imports module
code. Module kinds are prefixed with the module id: `jobs={"x": h}` in finances is
"finances.x".
"""

from collections.abc import Iterable, Mapping
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from app.core.rate_limit import LONGEST_WINDOW_SECONDS, prune_rate_limit_hits
from app.jobs import queue
from app.jobs.types import JobHandler, Schedule

if TYPE_CHECKING:
    from app.core.modules import ModuleSpec
    from app.core.storage import Storage


def _heartbeat(db: Session, payload: Mapping[str, Any]) -> None:
    """Does nothing: its completion time is the worker's heartbeat (queue.worker_last_seen)."""


def _prune_rate_limits(db: Session, payload: Mapping[str, Any]) -> None:
    prune_rate_limit_hits(db, window_seconds=LONGEST_WINDOW_SECONDS)


def _prune_jobs(db: Session, payload: Mapping[str, Any]) -> None:
    queue.prune_finished(db)


def _send_email(db: Session, payload: Mapping[str, Any]) -> None:
    from app.core.email import deliver  # app.core.email imports the queue

    deliver(db, payload)


def _job_context() -> tuple[list["ModuleSpec"], "Storage"]:
    from app.core.config import get_settings
    from app.core.modules import load_modules
    from app.core.storage import get_job_storage

    return load_modules(get_settings().module_list), get_job_storage()


def _export(db: Session, payload: Mapping[str, Any]) -> None:
    if "export_id" not in payload:
        return
    from app.services import data_transfer

    specs, storage = _job_context()
    data_transfer.run_export(db, payload["export_id"], specs, storage)


def _import(db: Session, payload: Mapping[str, Any]) -> None:
    if "import_id" not in payload:
        return
    from app.services import data_transfer

    specs, storage = _job_context()
    data_transfer.run_import(db, payload["import_id"], specs, storage)


def _prune_exports(db: Session, payload: Mapping[str, Any]) -> None:
    from app.core.storage import get_job_storage
    from app.services import data_transfer

    data_transfer.prune_exports(db, get_job_storage())


def _purge_due(db: Session, payload: Mapping[str, Any]) -> None:
    from app.core.email import get_email_sender
    from app.core.storage import get_job_storage
    from app.services import deletion

    deletion.purge_due(db, deletion.purge_specs(), get_job_storage(), get_email_sender())


def _retention_sweep(db: Session, payload: Mapping[str, Any]) -> None:
    from app.services import retention

    retention.sweep(db)


def _notifications_tick(db: Session, payload: Mapping[str, Any]) -> None:
    from app.services import notifications

    notifications.tick(db)


def _notifications_deliver(db: Session, payload: Mapping[str, Any]) -> None:
    from app.services import notifications

    notifications.deliver(db, payload)


def core_handlers() -> dict[str, JobHandler]:
    return {
        "email.send": _send_email,
        queue.HEARTBEAT: _heartbeat,
        "ops.prune_rate_limits": _prune_rate_limits,
        "ops.prune_jobs": _prune_jobs,
        "data.export": _export,
        "data.import": _import,
        "data.prune_exports": _prune_exports,
        "accounts.purge_due": _purge_due,
        "retention.sweep": _retention_sweep,
        "notifications.tick": _notifications_tick,
        "notifications.deliver": _notifications_deliver,
    }


def core_schedules() -> list[Schedule]:
    return [
        Schedule(queue.HEARTBEAT, timedelta(minutes=1)),
        Schedule("ops.prune_rate_limits", timedelta(minutes=15)),
        Schedule("ops.prune_jobs", timedelta(days=1)),
        Schedule("data.prune_exports", timedelta(hours=1)),
        Schedule("accounts.purge_due", timedelta(hours=1)),
        Schedule("retention.sweep", timedelta(days=1)),
        Schedule("notifications.tick", timedelta(minutes=5)),
    ]


def handlers_for(specs: Iterable["ModuleSpec"]) -> dict[str, JobHandler]:
    handlers = core_handlers()
    for spec in specs:
        for kind, handler in spec.jobs.items():
            handlers[f"{spec.id}.{kind}"] = handler
    return handlers


def schedules_for(specs: Iterable["ModuleSpec"]) -> list[Schedule]:
    return [
        *core_schedules(),
        *(Schedule(f"{spec.id}.{s.kind}", s.every) for spec in specs for s in spec.schedules),
    ]
