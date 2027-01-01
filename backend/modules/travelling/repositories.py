"""Travelling data access. Repositories only flush; the request dependency commits."""

from typing import Any, cast

from sqlalchemy import CursorResult, delete, exists, select
from sqlalchemy.orm import Session

from app.models import Goal, User
from app.repositories.base import UserScopedRepo
from modules.travelling.db import TrvBase
from modules.travelling.models import TrvGoalPlace, TrvTrip, TrvTripGoal


class TrvTripRepo(UserScopedRepo[TrvTrip]):
    model, label = TrvTrip, "Trip"


def _rowcount(result: Any) -> int:
    return cast(CursorResult[Any], result).rowcount


def purge_orphans(db: Session) -> int:
    """Delete rows whose owner, or whose goal, no longer exists. Returns the number removed.

    The module keeps no foreign key to core, so nothing cascades when a user or goal goes away.
    """
    users = User.__table__
    removed = 0
    for table in reversed(TrvBase.metadata.sorted_tables):  # children before parents
        orphaned = ~exists(select(users.c.id).where(users.c.id == table.c.user_id))
        removed += _rowcount(db.execute(delete(table).where(orphaned)))
    for model in (TrvTripGoal, TrvGoalPlace):
        gone = ~exists(select(Goal.id).where(Goal.id == model.goal_id))
        removed += _rowcount(db.execute(delete(model).where(gone)))
    db.flush()
    return removed
