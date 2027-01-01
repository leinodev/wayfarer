"""Creating goals: one path for the API and for templates, so every rule applies to both."""

import logging
import uuid

from sqlalchemy.orm import Session

from app.billing import service as billing
from app.core.dates import user_today
from app.models import Goal, GoalStep, User
from app.repositories.goals import GoalRepo
from app.repositories.groups import GroupRepo
from app.schemas.goal import GoalIn
from app.services.goal_rules import normalize_goal
from app.services.goal_tree import check_depth, parent_error

logger = logging.getLogger(__name__)


def check_parent(
    repo: GoalRepo, goal: Goal | None, parent_id: uuid.UUID, group_id: uuid.UUID
) -> None:
    """A parent must be the user's, in the same group, outside the goal's own subtree and
    shallow enough. Callers lock the rows first."""
    if goal is not None and parent_id == goal.id:
        raise parent_error("A goal can't be its own subtask")
    parent = repo.get(parent_id)
    if parent.group_id != group_id:
        raise parent_error("A subtask must be in the same group as its parent")
    height = 0
    if goal is not None:
        if parent_id in repo.subtree_ids(goal.id):
            raise parent_error("That goal is one of this goal's subtasks")
        height = repo.subtree_height(goal.id)
    check_depth(repo.depth_of(parent_id), height)


def create_goal(db: Session, user: User, payload: GoalIn) -> Goal:
    repo = GoalRepo(db, user.id)
    group = GroupRepo(db, user.id).get(payload.group_id)
    if payload.parent_goal_id is None and not group.is_demo:
        billing.require_goal_slot(db, user)
    if payload.parent_goal_id is not None:
        repo.lock([payload.parent_goal_id])
        check_parent(repo, None, payload.parent_goal_id, payload.group_id)
    data = normalize_goal(payload.model_dump(exclude={"steps"}), user_today(user.timezone))
    steps = [
        GoalStep(user_id=user.id, title=title, sort_order=i)
        for i, title in enumerate(payload.steps)
    ]
    goal = repo.add(Goal(**data, steps=steps))
    logger.info("goal_created", extra={"goal_id": str(goal.id), "kind": goal.kind.value})
    return goal
