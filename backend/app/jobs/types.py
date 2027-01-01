"""Types shared by the job queue and ModuleSpec, kept apart so app.core.modules can import them."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session

#: Runs one job inside the worker's transaction. Gets the payload (ids only, never user
#: text). Must be idempotent: a job can run again after a crash or an expired lock.
JobHandler = Callable[[Session, Mapping[str, Any]], None]


@dataclass(frozen=True)
class Schedule:
    """Queue `kind` every `every`. Module schedules are prefixed with the module id."""

    kind: str
    every: timedelta
