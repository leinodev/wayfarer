"""Pluggable modules: optional features that live outside `app/` and are switched on by config.

Core never imports module code directly; it knows each module only by an import path string.
A module that fails to import is logged and skipped, so a broken module cannot stop Wayfarer.

    uv run python -m app.core.modules migrate            # upgrade every enabled module
    uv run python -m app.core.modules downgrade finances # drop one module's tables
    uv run python -m app.core.modules gc                 # delete rows of users that no longer exist
"""

import importlib
import logging
import sys
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from fastapi import APIRouter
from sqlalchemy import MetaData
from sqlalchemy.orm import Session

from app.core.reminders import ReminderKind
from app.jobs.types import JobHandler, Schedule
from app.models import User

if TYPE_CHECKING:
    from app.services.portability import Remap

logger = logging.getLogger(__name__)

#: Table name -> rows as JSON-ready dicts (see app.services.portability).
ExportedTables = dict[str, list[dict[str, Any]]]


@dataclass(frozen=True)
class EntityRef:
    """Something one module shows another: an id, a title and, for dated things, a span."""

    id: uuid.UUID
    title: str
    start: date | None = None
    end: date | None = None


class EntityProvider(Protocol):
    """How a module lets others list and look up its entities, scoped to one user."""

    def list(self, db: Session, user_id: uuid.UUID) -> list[EntityRef]: ...

    def get(
        self, db: Session, user_id: uuid.UUID, ids: Iterable[uuid.UUID]
    ) -> dict[uuid.UUID, EntityRef]: ...


@dataclass(frozen=True)
class ModuleSpec:
    id: str
    label: str
    #: Mounted under /api.
    routers: Sequence[APIRouter]
    #: The module's own tables; never Base.metadata, so core migrations can't see them.
    metadata: MetaData
    migrations_ini: Path | None = None
    seed: Callable[[Session, User, date], None] | None = None
    #: Delete rows whose owner no longer exists (modules keep no foreign keys to core).
    gc: Callable[[Session], int] | None = None
    #: Entities other modules may reference, by kind "<module id>.<entity>" (app.core.entities).
    entities: Mapping[str, EntityProvider] = field(default_factory=dict)
    #: Background job handlers, by kind; registered as "<module id>.<kind>" (app.jobs).
    jobs: Mapping[str, JobHandler] = field(default_factory=dict)
    #: Recurring jobs; each kind must be in `jobs`.
    schedules: Sequence[Schedule] = ()
    #: Reminder kinds, by kind; offered in notification settings as "<module id>.<kind>".
    reminders: Mapping[str, ReminderKind] = field(default_factory=dict)
    #: Data rights. `export` returns the user's rows per table; `import_rows` inserts a file's
    #: rows through the shared id remap and returns counts; `delete_user` removes every row
    #: of the user (it runs even while the module is switched off) and returns how many.
    export: Callable[[Session, uuid.UUID], ExportedTables] | None = None
    import_rows: (
        Callable[[Session, uuid.UUID, Mapping[str, list[dict[str, Any]]], "Remap"], dict[str, int]]
        | None
    ) = None
    delete_user: Callable[[Session, uuid.UUID], int] | None = None


#: Module id -> import path of a Python module exposing `SPEC: ModuleSpec`.
KNOWN_MODULES: dict[str, str] = {
    "finances": "modules.finances.module",
    "travelling": "modules.travelling.module",
}


def load_modules(ids: Iterable[str]) -> list[ModuleSpec]:
    loaded: list[ModuleSpec] = []
    for module_id in dict.fromkeys(ids):
        path = KNOWN_MODULES.get(module_id)
        if path is None:
            logger.warning("module_unknown", extra={"module_id": module_id})
            continue
        try:
            spec = importlib.import_module(path).SPEC
        except Exception:
            logger.exception("module_load_failed", extra={"module_id": module_id})
            continue
        loaded.append(spec)
    return loaded


def main(argv: Sequence[str]) -> int:
    from alembic.config import Config

    from alembic import command
    from app.core.config import get_settings
    from app.db.session import SessionLocal

    usage = "usage: python -m app.core.modules {migrate | downgrade <id> | gc}"
    if not argv or argv[0] not in {"migrate", "downgrade", "gc"}:
        print(usage)  # noqa: T201
        return 2
    action = argv[0]
    if action == "downgrade":
        if len(argv) != 2:
            print(usage)  # noqa: T201
            return 2
        specs = load_modules([argv[1]])
    else:
        specs = load_modules(get_settings().module_list)
    for spec in specs:
        if action != "gc" and spec.migrations_ini is not None:
            config = Config(str(spec.migrations_ini))
            if action == "migrate":
                command.upgrade(config, "head")
            else:
                command.downgrade(config, "base")
        elif action == "gc" and spec.gc is not None:
            with SessionLocal() as db:
                removed = spec.gc(db)
                db.commit()
            logger.info("module_gc", extra={"module_id": spec.id, "rows": removed})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
