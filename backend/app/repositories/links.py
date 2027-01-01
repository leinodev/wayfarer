import uuid
from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import or_, select

from app.core.errors import NotFoundError
from app.models import GoalLink, LinkKind, ordered_ends
from app.repositories.base import UserScopedRepo


class LinkRepo(UserScopedRepo[GoalLink]):
    model = GoalLink
    label = "Link"

    def add(self, obj: GoalLink) -> GoalLink:
        obj.source_goal_id, obj.target_goal_id = ordered_ends(
            obj.source_goal_id, obj.target_goal_id, obj.kind
        )
        return super().add(obj)

    def path_exists(self, start: uuid.UUID, end: uuid.UUID, kind: LinkKind) -> bool:
        """Whether `start` reaches `end` by following `kind` links forwards (one query)."""
        rows = self.db.execute(
            select(GoalLink.source_goal_id, GoalLink.target_goal_id).where(
                GoalLink.user_id == self.user_id, GoalLink.kind == kind
            )
        )
        forward: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
        for source_id, target_id in rows:
            forward[source_id].append(target_id)
        seen, queue = {start}, [start]
        while queue:
            for nxt in forward[queue.pop()]:
                if nxt == end:
                    return True
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        return False

    def for_goal(self, goal_id: uuid.UUID) -> list[GoalLink]:
        """Every link that touches the goal, at either end."""
        stmt = (
            self._select()
            .where(or_(GoalLink.source_goal_id == goal_id, GoalLink.target_goal_id == goal_id))
            .order_by(GoalLink.created_at)
        )
        return list(self.db.scalars(stmt))

    def get_for_goal(self, goal_id: uuid.UUID, link_id: uuid.UUID) -> GoalLink:
        link = self.db.scalar(
            self._select().where(
                GoalLink.id == link_id,
                or_(GoalLink.source_goal_id == goal_id, GoalLink.target_goal_id == goal_id),
            )
        )
        if link is None:
            raise NotFoundError("Link not found")
        return link

    def find(self, source_id: uuid.UUID, target_id: uuid.UUID, kind: LinkKind) -> GoalLink | None:
        return self.db.scalar(
            self._select().where(
                GoalLink.source_goal_id == source_id,
                GoalLink.target_goal_id == target_id,
                GoalLink.kind == kind,
            )
        )

    def list_all(self) -> list[GoalLink]:
        return list(self.db.scalars(self._select().order_by(GoalLink.created_at)))

    def blocked_targets(self, source_id: uuid.UUID) -> list[uuid.UUID]:
        """The goals that `source_id` blocks."""
        return list(
            self.db.scalars(
                select(GoalLink.target_goal_id).where(
                    GoalLink.user_id == self.user_id,
                    GoalLink.source_goal_id == source_id,
                    GoalLink.kind == LinkKind.BLOCKS,
                )
            )
        )

    def blockers_by_goal(self, goal_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[uuid.UUID]]:
        """For each goal, the goals that block it (one query)."""
        out: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
        if not goal_ids:
            return out
        rows = self.db.execute(
            select(GoalLink.target_goal_id, GoalLink.source_goal_id).where(
                GoalLink.user_id == self.user_id,
                GoalLink.kind == LinkKind.BLOCKS,
                GoalLink.target_goal_id.in_(goal_ids),
            )
        )
        for target_id, source_id in rows:
            out[target_id].append(source_id)
        return out
