import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import CTE, func, literal, or_, select, update
from sqlalchemy.orm import aliased, selectinload

from app.core.errors import NotFoundError
from app.models import Goal, GoalKind, GoalStatus, GoalStatusChange, GoalStep, ProgressEntry
from app.repositories.base import UserScopedRepo
from app.services.goal_tree import MAX_GOAL_DEPTH
from app.services.habits import Entry

# Recursive queries stop here even if the data were ever corrupted into a cycle.
_RECURSION_LIMIT = MAX_GOAL_DEPTH + 1


class GoalRepo(UserScopedRepo[Goal]):
    model = Goal
    label = "Goal"

    def get_with_steps(self, goal_id: uuid.UUID) -> Goal:
        goal = self.db.scalar(
            self._select()
            .where(Goal.id == goal_id)
            .options(selectinload(Goal.steps))
            .execution_options(populate_existing=True)  # never serve a stale steps collection
        )
        if goal is None:
            raise NotFoundError("Goal not found")
        return goal

    def list_filtered(
        self,
        group_id: uuid.UUID | None = None,
        status: GoalStatus | None = None,
        kind: GoalKind | None = None,
    ) -> list[Goal]:
        stmt = self._select().options(selectinload(Goal.steps))
        if group_id is not None:
            stmt = stmt.where(Goal.group_id == group_id)
        if status is not None:
            stmt = stmt.where(Goal.status == status)
        if kind is not None:
            stmt = stmt.where(Goal.kind == kind)
        stmt = stmt.order_by(Goal.sort_order, Goal.priority, Goal.created_at)
        return list(self.db.scalars(stmt))

    def recent_entries(self, goal_id: uuid.UUID, limit: int = 30) -> list[ProgressEntry]:
        stmt = (
            select(ProgressEntry)
            .where(ProgressEntry.user_id == self.user_id, ProgressEntry.goal_id == goal_id)
            .order_by(ProgressEntry.entry_date.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt))

    def list_for_groups(self, group_ids: Sequence[uuid.UUID]) -> list[Goal]:
        stmt = (
            self._select()
            .where(Goal.group_id.in_(group_ids))
            .options(selectinload(Goal.steps))
            .order_by(Goal.sort_order, Goal.priority, Goal.created_at)
        )
        return list(self.db.scalars(stmt))

    def list_overlapping(
        self, group_ids: Sequence[uuid.UUID], start: date, end: date
    ) -> list[Goal]:
        """Goals in the groups that may touch [start, end]. A superset: the calendar service
        makes the exact cut, since open-ended spans and overdue tails depend on today."""
        since = datetime.combine(start - timedelta(days=1), time.min, tzinfo=UTC)  # tz slack
        stmt = (
            self._select()
            .where(Goal.group_id.in_(group_ids), Goal.start_date <= end)
            .where(
                or_(
                    Goal.deadline.is_(None),
                    Goal.deadline >= start,
                    Goal.status == GoalStatus.ACTIVE,  # an overdue tail can reach the range
                    Goal.completed_at >= since,
                )
            )
            .options(selectinload(Goal.steps))
            .order_by(Goal.start_date, Goal.priority, Goal.created_at)
        )
        return list(self.db.scalars(stmt))

    def entries_by_goal(self, goal_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[Entry]]:
        """All progress entries for the given goals in one query (no N+1)."""
        out: dict[uuid.UUID, list[Entry]] = defaultdict(list)
        if not goal_ids:
            return out
        rows = self.db.execute(
            select(ProgressEntry.goal_id, ProgressEntry.entry_date, ProgressEntry.value)
            .where(ProgressEntry.user_id == self.user_id, ProgressEntry.goal_id.in_(goal_ids))
            .order_by(ProgressEntry.entry_date)
        )
        for goal_id, entry_date, value in rows:
            out[goal_id].append((entry_date, value))
        return out

    # --- tree (subtasks) -------------------------------------------------------------------

    def _subtree(self, goal_id: uuid.UUID) -> CTE:
        """The goal and all its descendants, each with its depth below the goal."""
        tree = (
            select(Goal.id, literal(0).label("depth"))
            .where(Goal.user_id == self.user_id, Goal.id == goal_id)
            .cte("subtree", recursive=True)
        )
        child = aliased(Goal)
        return tree.union_all(
            select(child.id, tree.c.depth + 1).where(
                child.parent_goal_id == tree.c.id,
                child.user_id == self.user_id,
                tree.c.depth < _RECURSION_LIMIT,
            )
        )

    def subtree_ids(self, goal_id: uuid.UUID) -> set[uuid.UUID]:
        tree = self._subtree(goal_id)
        return set(self.db.scalars(select(tree.c.id)))

    def subtree_height(self, goal_id: uuid.UUID) -> int:
        """0 for a goal without subtasks."""
        tree = self._subtree(goal_id)
        return self.db.scalar(select(func.coalesce(func.max(tree.c.depth), 0))) or 0

    def descendants(self, goal_ids: Sequence[uuid.UUID]) -> list[Goal]:
        """Every subtask below the given goals, at any depth, with steps (one query)."""
        if not goal_ids:
            return []
        tree = (
            select(Goal.id, literal(0).label("depth"))
            .where(Goal.user_id == self.user_id, Goal.parent_goal_id.in_(list(goal_ids)))
            .cte("descendants", recursive=True)
        )
        child = aliased(Goal)
        tree = tree.union_all(
            select(child.id, tree.c.depth + 1).where(
                child.parent_goal_id == tree.c.id,
                child.user_id == self.user_id,
                tree.c.depth < _RECURSION_LIMIT,
            )
        )
        stmt = select(Goal).where(Goal.id.in_(select(tree.c.id))).options(selectinload(Goal.steps))
        return list(self.db.scalars(stmt))

    def status_history(self, goal_id: uuid.UUID, limit: int = 50) -> list[GoalStatusChange]:
        stmt = (
            select(GoalStatusChange)
            .where(GoalStatusChange.user_id == self.user_id, GoalStatusChange.goal_id == goal_id)
            .order_by(GoalStatusChange.created_at.desc(), GoalStatusChange.id.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt))

    def ancestors(self, goal_id: uuid.UUID) -> list[Goal]:
        """From the root down to the direct parent; empty for a goal directly in its group."""
        up = (
            select(Goal.id, Goal.parent_goal_id, literal(0).label("level"))
            .where(Goal.user_id == self.user_id, Goal.id == goal_id)
            .cte("ancestors", recursive=True)
        )
        parent = aliased(Goal)
        up = up.union_all(
            select(parent.id, parent.parent_goal_id, up.c.level + 1).where(
                parent.id == up.c.parent_goal_id,
                parent.user_id == self.user_id,
                up.c.level < _RECURSION_LIMIT,
            )
        )
        stmt = (
            select(Goal)
            .join(up, Goal.id == up.c.id)
            .where(up.c.level > 0)
            .order_by(up.c.level.desc())
        )
        return list(self.db.scalars(stmt))

    def depth_of(self, goal_id: uuid.UUID) -> int:
        return len(self.ancestors(goal_id))

    def children(self, goal_id: uuid.UUID) -> list[Goal]:
        stmt = (
            self._select()
            .where(Goal.parent_goal_id == goal_id)
            .options(selectinload(Goal.steps))
            .order_by(Goal.sort_order, Goal.priority, Goal.created_at)
        )
        return list(self.db.scalars(stmt))

    def lock(self, goal_ids: Iterable[uuid.UUID]) -> None:
        """Row-lock goals before re-parenting so concurrent moves cannot build a cycle.
        Locking in id order keeps two such requests from deadlocking."""
        ids = sorted(set(goal_ids))
        self.db.execute(
            select(Goal.id)
            .where(Goal.user_id == self.user_id, Goal.id.in_(ids))
            .order_by(Goal.id)
            .with_for_update()
        )

    def move_subtree(self, goal_id: uuid.UUID, group_id: uuid.UUID) -> None:
        """Subtasks always live in their parent's group, so the whole subtree moves together."""
        self.db.execute(
            update(Goal)
            .where(Goal.user_id == self.user_id, Goal.id.in_(self.subtree_ids(goal_id)))
            .values(group_id=group_id)
            .execution_options(synchronize_session="fetch")
        )


class StepRepo(UserScopedRepo[GoalStep]):
    model = GoalStep
    label = "Step"

    def get_for_goal(self, goal_id: uuid.UUID, step_id: uuid.UUID) -> GoalStep:
        step = self.db.scalar(
            self._select().where(GoalStep.id == step_id, GoalStep.goal_id == goal_id)
        )
        if step is None:
            raise NotFoundError("Step not found")
        return step

    def next_sort_order(self, goal_id: uuid.UUID) -> int:
        current = self.db.scalar(
            select(func.max(GoalStep.sort_order)).where(GoalStep.goal_id == goal_id)
        )
        return 0 if current is None else current + 1
