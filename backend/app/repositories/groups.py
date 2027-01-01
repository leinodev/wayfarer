import uuid
from collections.abc import Sequence

from sqlalchemy import func, select

from app.core.errors import NotFoundError
from app.models import GoalGroup
from app.repositories.base import UserScopedRepo


class GroupRepo(UserScopedRepo[GoalGroup]):
    model = GoalGroup
    label = "Group"

    def list_all(self, include_archived: bool = False) -> list[GoalGroup]:
        stmt = self._select().order_by(GoalGroup.sort_order, GoalGroup.created_at)
        if not include_archived:
            stmt = stmt.where(GoalGroup.archived_at.is_(None))
        return list(self.db.scalars(stmt))

    def next_sort_order(self) -> int:
        current = self.db.scalar(
            select(func.max(GoalGroup.sort_order)).where(GoalGroup.user_id == self.user_id)
        )
        return 0 if current is None else current + 1

    def get_many(self, ids: Sequence[uuid.UUID]) -> list[GoalGroup]:
        found = {g.id: g for g in self.db.scalars(self._select().where(GoalGroup.id.in_(ids)))}
        if len(found) != len(set(ids)):
            raise NotFoundError("Group not found")
        return [found[i] for i in ids]
