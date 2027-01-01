import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from statistics import fmean

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DbDep, UserDep
from app.core.dates import user_today
from app.models import OPEN_STATUSES, GoalGroup, GoalStatus, User
from app.repositories.goals import GoalRepo
from app.repositories.groups import GroupRepo
from app.schemas.group import GroupIn, GroupOut, GroupUpdate, ReorderIn
from app.services.progress import GoalSnapshot, compute_progress

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/groups", tags=["groups"])

_COUNTED = OPEN_STATUSES


def with_stats(db: Session, user: User, groups: Sequence[GoalGroup]) -> list[GroupOut]:
    """Attach goal_count (active + paused) and avg_progress (active only) to each group."""
    goal_repo = GoalRepo(db, user.id)
    goals = [g for g in goal_repo.list_for_groups([g.id for g in groups]) if g.status in _COUNTED]
    active = [g for g in goals if g.status == GoalStatus.ACTIVE]
    entries = goal_repo.entries_by_goal([g.id for g in active])
    today = user_today(user.timezone)

    counts: dict[uuid.UUID, int] = {}
    progress: dict[uuid.UUID, list[float]] = {}
    for goal in goals:
        counts[goal.group_id] = counts.get(goal.group_id, 0) + 1
    for goal in active:
        value = compute_progress(GoalSnapshot.from_model(goal), entries.get(goal.id, []), today)
        progress.setdefault(goal.group_id, []).append(value)

    return [
        GroupOut.model_validate(group).model_copy(
            update={
                "goal_count": counts.get(group.id, 0),
                "avg_progress": fmean(progress[group.id]) if group.id in progress else None,
            }
        )
        for group in groups
    ]


@router.get("", response_model=list[GroupOut])
def list_groups(db: DbDep, user: UserDep, include_archived: bool = False) -> list[GroupOut]:
    return with_stats(db, user, GroupRepo(db, user.id).list_all(include_archived))


@router.post("", response_model=GroupOut, status_code=201)
def create_group(payload: GroupIn, db: DbDep, user: UserDep) -> GroupOut:
    repo = GroupRepo(db, user.id)
    group = repo.add(GoalGroup(**payload.model_dump(), sort_order=repo.next_sort_order()))
    logger.info("group_created", extra={"group_id": str(group.id)})
    return with_stats(db, user, [group])[0]


@router.post("/reorder", response_model=list[GroupOut])
def reorder_groups(payload: ReorderIn, db: DbDep, user: UserDep) -> list[GroupOut]:
    repo = GroupRepo(db, user.id)
    for index, group in enumerate(repo.get_many(payload.ids)):
        group.sort_order = index
    db.flush()
    return with_stats(db, user, repo.list_all())


@router.get("/{group_id}", response_model=GroupOut)
def get_group(group_id: uuid.UUID, db: DbDep, user: UserDep) -> GroupOut:
    return with_stats(db, user, [GroupRepo(db, user.id).get(group_id)])[0]


@router.patch("/{group_id}", response_model=GroupOut)
def update_group(group_id: uuid.UUID, payload: GroupUpdate, db: DbDep, user: UserDep) -> GroupOut:
    group = GroupRepo(db, user.id).get(group_id)
    changes = payload.model_dump(exclude_unset=True)
    archived = changes.pop("archived", None)
    if archived is not None:
        group.archived_at = datetime.now(UTC) if archived else None
    for field, value in changes.items():
        if value is not None or field == "description":
            setattr(group, field, value)
    db.flush()
    return with_stats(db, user, [group])[0]


@router.delete("/{group_id}", status_code=204)
def delete_group(group_id: uuid.UUID, db: DbDep, user: UserDep) -> None:
    repo = GroupRepo(db, user.id)
    repo.delete(repo.get(group_id))
    logger.info("group_deleted", extra={"group_id": str(group_id)})
