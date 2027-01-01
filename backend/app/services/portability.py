"""Everything one user owns, as JSON-ready rows: export, import (with new ids) and deletion.

A table is "owned" when it has a `user_id` column; that holds for every core and module table
that stores user data (module tables keep no foreign key to `users`, but still name the owner).
The same helpers work on core's metadata and on each module's, which is what the module hooks
(`ModuleSpec.export`, `import_rows`, `delete_user`) call.
"""

import re
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import (
    ARRAY,
    JSON,
    Column,
    CursorResult,
    MetaData,
    Table,
    Uuid,
    delete,
    insert,
    inspect,
    select,
    update,
)
from sqlalchemy import Enum as SaEnum
from sqlalchemy.orm import Session
from sqlalchemy.types import TypeEngine

from app.core.config import get_settings
from app.db.base import Base
from app.models import LinkKind, User, ordered_ends

if TYPE_CHECKING:
    from app.core.modules import ModuleSpec

FORMAT = "wayfarer-export"
VERSION = 1

#: Owned in the database sense, but not the user's content: sign-in, tokens, job bookkeeping.
CORE_SKIP = frozenset(
    {
        "users",
        "email_tokens",
        "oauth_identities",
        "jobs",
        "job_schedules",
        "rate_limit_hits",
        "data_exports",
        "data_imports",
        # Bound to one browser: a restored account subscribes its devices again.
        "push_subscriptions",
        "notification_log",
        # The hosting account's Stripe link, not the user's content; billing_events and
        # billing_counters are not per user.
        "subscriptions",
        "billing_events",
        "billing_counters",
        "invite_codes",
    }
)

Rows = list[dict[str, Any]]
Tables = Mapping[str, Rows]

UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


class ImportFileError(Exception):
    """The file isn't a Wayfarer export this version can read. `code` goes to the user."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def owned_tables(metadata: MetaData, skip: Iterable[str] = ()) -> list[Table]:
    """Tables holding user data, parents before children."""
    skipped = set(skip)
    return [t for t in metadata.sorted_tables if "user_id" in t.c and t.name not in skipped]


# --- export ---------------------------------------------------------------------------------


def encode(value: Any) -> Any:
    """A database value as JSON: ids and decimals as strings, dates in ISO 8601."""
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, list | tuple):
        return [encode(v) for v in value]
    if isinstance(value, dict):
        return {str(k): encode(v) for k, v in value.items()}
    raise TypeError(f"cannot export {type(value).__name__}")


def export_rows(
    db: Session, metadata: MetaData, user_id: uuid.UUID, skip: Iterable[str] = ()
) -> dict[str, Rows]:
    out: dict[str, Rows] = {}
    for table in owned_tables(metadata, skip):
        query = select(table).where(table.c.user_id == user_id).order_by(*table.primary_key)
        out[table.name] = [
            {k: encode(v) for k, v in row.items()} for row in db.execute(query).mappings()
        ]
    return out


def build_document(db: Session, user: User, specs: Sequence["ModuleSpec"]) -> dict[str, Any]:
    """The contents of `wayfarer.json`."""
    return {
        "format": FORMAT,
        "version": VERSION,
        "exported_at": datetime.now(UTC).isoformat(),
        "app_version": get_settings().app_version,
        "account": {
            "id": str(user.id),
            "email": user.email,
            "display_name": user.display_name,
            "timezone": user.timezone,
        },
        "core": export_rows(db, Base.metadata, user.id, CORE_SKIP),
        "modules": {s.id: s.export(db, user.id) for s in specs if s.export is not None},
    }


# --- import ---------------------------------------------------------------------------------


@dataclass
class Remap:
    """Old id -> new id for every row in the file, plus the old owner -> the importer.

    Id columns are rewritten through the map; an id that isn't in it points outside the file
    (maybe at someone else's rows), so it is cleared, or the row is dropped if it can't be.
    Ids inside text and JSON (wikilinks, storage keys, entity refs) are rewritten too.
    """

    new_user: uuid.UUID
    ids: dict[str, str] = field(default_factory=dict)

    @classmethod
    def for_user(cls, old_user: object, new_user: uuid.UUID) -> "Remap":
        remap = cls(new_user)
        if isinstance(old_user, str) and UUID_RE.fullmatch(old_user):
            remap.ids[old_user.lower()] = str(new_user)
        return remap

    def collect(self, metadata: MetaData, tables: Tables, skip: Iterable[str] = ()) -> None:
        for table in owned_tables(metadata, skip):
            if "id" not in table.c or not isinstance(table.c.id.type, Uuid):
                continue
            for row in tables.get(table.name) or []:
                old = row.get("id") if isinstance(row, dict) else None
                if isinstance(old, str) and UUID_RE.fullmatch(old):
                    self.ids.setdefault(old.lower(), str(uuid.uuid4()))

    def ref(self, value: object) -> str | None:
        return self.ids.get(value.lower()) if isinstance(value, str) else None

    def deep(self, value: Any) -> Any:
        if isinstance(value, str):
            return UUID_RE.sub(lambda m: self.ids.get(m.group(0).lower(), m.group(0)), value)
        if isinstance(value, list):
            return [self.deep(v) for v in value]
        if isinstance(value, dict):
            return {k: self.deep(v) for k, v in value.items()}
        return value


def _decode_type(type_: TypeEngine[Any], value: Any) -> Any:
    if isinstance(type_, SaEnum):
        return type_.enum_class(value) if type_.enum_class is not None else value
    try:
        py = type_.python_type
    except NotImplementedError:
        return value
    if py is datetime:
        return datetime.fromisoformat(value)
    if py is date:
        return date.fromisoformat(value)
    if py is uuid.UUID:
        return uuid.UUID(value)
    if py is Decimal:
        return Decimal(str(value))
    if py is bool:
        if not isinstance(value, bool):
            raise TypeError("expected a boolean")
        return value
    if py in (int, float, str):
        return py(value)
    return value


def decode(column: Column[Any], value: Any) -> Any:
    """A JSON value back into what the column stores."""
    if value is None or isinstance(column.type, JSON):
        return value
    if isinstance(column.type, ARRAY):
        if not isinstance(value, list):
            raise TypeError("expected a list")
        return [_decode_type(column.type.item_type, v) for v in value]
    return _decode_type(column.type, value)


def _rewrite(table: Table, row: object, remap: Remap) -> dict[str, Any] | None:
    """The row for the importer, or None when it can't exist without outside rows."""
    if not isinstance(row, dict):
        raise ImportFileError("invalid_file")
    out: dict[str, Any] = {}
    for column in table.c:
        if column.name == "user_id":
            out["user_id"] = remap.new_user
            continue
        if column.name not in row:
            continue
        value = row[column.name]
        if value is not None and isinstance(column.type, Uuid):
            value = remap.ref(value)
            if value is None:
                if column.nullable and not column.primary_key:
                    out[column.name] = None
                    continue
                return None
        elif value is not None:
            value = remap.deep(value)
        try:
            out[column.name] = decode(column, value)
        except (TypeError, ValueError) as exc:
            raise ImportFileError("invalid_file") from exc
    return out


def _order_link_ends(row: dict[str, Any]) -> dict[str, Any]:
    source, target = ordered_ends(
        row["source_goal_id"], row["target_goal_id"], LinkKind(row["kind"])
    )
    return row | {"source_goal_id": source, "target_goal_id": target}


#: Rules that depend on id order, which new ids can break.
_FIXUPS = {"goal_links": _order_link_ends}


def import_tables(
    db: Session,
    metadata: MetaData,
    tables: Tables,
    remap: Remap,
    skip: Iterable[str] = (),
) -> dict[str, int]:
    """Insert the file's rows for these tables. Returns rows inserted per owned table."""
    if not isinstance(tables, Mapping):
        raise ImportFileError("invalid_file")
    counts: dict[str, int] = {}
    for table in owned_tables(metadata, skip):
        rows = tables.get(table.name) or []
        if not isinstance(rows, list):
            raise ImportFileError("invalid_file")
        rewritten = [r for r in (_rewrite(table, row, remap) for row in rows) if r is not None]
        if (fixup := _FIXUPS.get(table.name)) is not None:
            rewritten = [fixup(r) for r in rewritten]
        # Rows that point at others in the same table (a goal's parent) go in without the link,
        # which is restored once every row exists.
        self_refs = [fk.parent.name for fk in table.foreign_keys if fk.column.table is table]
        later: list[tuple[Any, dict[str, Any]]] = []
        for row in rewritten:
            links = {name: row[name] for name in self_refs if row.get(name) is not None}
            if links:
                later.append((row["id"], links))
                row.update(dict.fromkeys(links))
        if rewritten:
            db.execute(insert(table), rewritten)
        for row_id, links in later:
            db.execute(update(table).where(table.c.id == row_id).values(**links))
        counts[table.name] = len(rewritten)
    return counts


@dataclass
class ImportResult:
    counts: dict[str, int]
    skipped: list[str]
    #: The id map used, for moving stored files to their new keys.
    remap: Remap


def import_document(
    db: Session, user: User, document: object, specs: Sequence["ModuleSpec"]
) -> ImportResult:
    """Load a parsed `wayfarer.json` into `user`'s (empty) account. Flushes; the caller commits."""
    if not isinstance(document, dict) or document.get("format") != FORMAT:
        raise ImportFileError("invalid_file")
    if document.get("version") != VERSION:
        raise ImportFileError("unsupported_version")
    core = document.get("core")
    modules = document.get("modules") or {}
    account = document.get("account") or {}
    if not isinstance(core, dict) or not isinstance(modules, dict) or not isinstance(account, dict):
        raise ImportFileError("invalid_file")

    enabled = [s for s in specs if s.import_rows is not None]
    remap = Remap.for_user(account.get("id"), user.id)
    remap.collect(Base.metadata, core, CORE_SKIP)
    for spec in enabled:
        module_tables = modules.get(spec.id) or {}
        if not isinstance(module_tables, dict):
            raise ImportFileError("invalid_file")
        remap.collect(spec.metadata, module_tables)

    counts = import_tables(db, Base.metadata, core, remap, CORE_SKIP)
    for spec in enabled:
        if spec.import_rows is not None:
            counts.update(spec.import_rows(db, user.id, modules.get(spec.id) or {}, remap))
    db.flush()
    known = {s.id for s in enabled}
    return ImportResult(counts, sorted(m for m in modules if m not in known), remap)


# --- deletion -------------------------------------------------------------------------------


def delete_owned(
    db: Session, metadata: MetaData, user_id: uuid.UUID, skip: Iterable[str] = ()
) -> int:
    """Delete the user's rows, children first. Tables that were never created are skipped."""
    existing = set(inspect(db.connection()).get_table_names())
    removed = 0
    for table in reversed(owned_tables(metadata, skip)):
        if table.name not in existing:
            continue
        result = cast(
            CursorResult[Any], db.execute(delete(table).where(table.c.user_id == user_id))
        )
        removed += result.rowcount
    return removed


def delete_module_data(db: Session, user_id: uuid.UUID, specs: Sequence["ModuleSpec"]) -> int:
    """Run every module's `delete_user` hook (core rows go with the user row, by cascade)."""
    return sum(s.delete_user(db, user_id) for s in specs if s.delete_user is not None)
