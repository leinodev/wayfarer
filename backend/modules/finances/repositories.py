"""Finance data access. Repositories only flush; the request dependency commits."""

import uuid
from collections.abc import Iterable
from typing import Any, cast

from sqlalchemy import CursorResult, delete, exists, select
from sqlalchemy.dialects.postgresql import array
from sqlalchemy.orm import Session

from app.models import User
from app.repositories.base import UserScopedRepo
from modules.finances.db import FinBase
from modules.finances.models import (
    FinAsset,
    FinAssetValuation,
    FinCategory,
    FinItem,
    FinLink,
    FinOccurrenceMark,
)


class FinItemRepo(UserScopedRepo[FinItem]):
    model, label = FinItem, "Item"


class FinCategoryRepo(UserScopedRepo[FinCategory]):
    model, label = FinCategory, "Category"


class FinLinkRepo(UserScopedRepo[FinLink]):
    model, label = FinLink, "Connection"


class FinAssetRepo(UserScopedRepo[FinAsset]):
    model, label = FinAsset, "Asset"


class FinValuationRepo(UserScopedRepo[FinAssetValuation]):
    model, label = FinAssetValuation, "Valuation"


class FinMarkRepo(UserScopedRepo[FinOccurrenceMark]):
    model, label = FinOccurrenceMark, "Occurrence"


def strip_field_values(db: Session, user_id: uuid.UUID, field_ids: Iterable[uuid.UUID]) -> int:
    """Remove the values of these (deleted or unassigned) fields from the user's items."""
    keys = [str(f) for f in field_ids]
    if not keys:
        return 0
    items = db.scalars(
        select(FinItem).where(FinItem.user_id == user_id, FinItem.field_values.has_any(array(keys)))
    ).all()
    for item in items:
        item.field_values = {k: v for k, v in item.field_values.items() if k not in keys}
    db.flush()
    return len(items)


def purge_orphans(db: Session) -> int:
    """Delete finance rows whose owner no longer exists. Returns the number of rows removed.

    The module keeps no foreign key to `users`, so nothing cascades when a user goes away.
    """
    users = User.__table__
    removed = 0
    for table in reversed(FinBase.metadata.sorted_tables):  # children before parents
        if "user_id" not in table.c:
            continue
        orphaned = ~exists(select(users.c.id).where(users.c.id == table.c.user_id))
        result = cast(CursorResult[Any], db.execute(delete(table).where(orphaned)))
        removed += result.rowcount
    db.flush()
    return removed
