"""Data rights hooks: the shared core helpers, run over this module's own tables."""

import uuid
from collections.abc import Mapping
from typing import Any

from sqlalchemy.orm import Session

from app.services.portability import Remap, delete_owned, export_rows, import_tables
from modules.finances.db import FinBase


def export(db: Session, user_id: uuid.UUID) -> dict[str, list[dict[str, Any]]]:
    return export_rows(db, FinBase.metadata, user_id)


def import_rows(
    db: Session, user_id: uuid.UUID, tables: Mapping[str, list[dict[str, Any]]], remap: Remap
) -> dict[str, int]:
    return import_tables(db, FinBase.metadata, tables, remap)


def delete_user(db: Session, user_id: uuid.UUID) -> int:
    return delete_owned(db, FinBase.metadata, user_id)
