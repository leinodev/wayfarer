import logging
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import DbDep, UserDep
from app.api.routes.links import link_outs
from app.billing import service as billing
from app.core.dates import user_today
from app.core.errors import field_error
from app.models import OPEN_STATUSES, Goal, GoalKind, GoalStatus, GoalStep, User
from app.repositories.artefacts import ArtefactRepo
from app.repositories.goals import GoalRepo, StepRepo
from app.repositories.groups import GroupRepo
from app.repositories.links import LinkRepo
from app.schemas.goal import (
    GOAL_FIELDS,
    GoalDetailOut,
    GoalIn,
    GoalOut,
    GoalUpdate,
    StatusChangeOut,
    StepIn,
    StepOut,
    StepUpdate,
)
from app.schemas.link import GoalRef
from app.schemas.progress import EntryOut
from app.services.blocking import apply_status, open_blocker_titles, sync_blocked
from app.services.goal_rules import normalize_goal
from app.services.goal_status import block_reason, clean_comment, needs_comment
from app.services.goals import check_parent
from app.services.goals import create_goal as create_goal_service
from app.services.habits import Entry
from app.services.progress import GoalSnapshot, compute_progress, rollup, summarize

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/goals", tags=["goals"])


def goal_outs(
    db: Session,
    user: User,
    goals: Sequence[Goal],
    entries: Mapping[uuid.UUID, list[Entry]] | None = None,
) -> list[GoalOut]:
    """Serialize goals with computed progress; a goal with subtasks shows their average.
    Subtasks and entries are loaded in a fixed number of queries (entries unless given)."""
    if not goals:
        return []
    repo = GoalRepo(db, user.id)
    below = [
        d for d in repo.descendants([g.id for g in goals]) if d.id not in {g.id for g in goals}
    ]
    tree = {g.id: g for g in [*goals, *below]}
    missing = [gid for gid in tree if entries is None or gid not in entries]
    all_entries: dict[uuid.UUID, list[Entry]] = dict(entries or {})
    if missing:
        all_entries |= repo.entries_by_goal(missing)
    today = user_today(user.timezone)
    own = {
        gid: compute_progress(GoalSnapshot.from_model(g), all_entries.get(gid, []), today)
        for gid, g in tree.items()
    }
    children: dict[uuid.UUID, list[uuid.UUID]] = {}
    for g in tree.values():
        if g.parent_goal_id in tree:
            children.setdefault(g.parent_goal_id, []).append(g.id)
    rolled = rollup(
        own, {gid: g.status for gid, g in tree.items()}, children, [g.id for g in goals]
    )

    out = []
    for goal in goals:
        snapshot = GoalSnapshot.from_model(goal)
        s = summarize(snapshot, all_entries.get(goal.id, []), today)
        r = rolled[goal.id]
        from_subtasks = r.source == "subtasks"
        n = r.counted
        out.append(
            GoalOut.model_validate(goal).model_copy(
                update={
                    "progress": r.progress,
                    "progress_label": f"From {n} subtask{'s' if n != 1 else ''}"
                    if from_subtasks
                    else s.label,
                    "expected_progress": None if from_subtasks else s.expected,
                    "pace_gap": None if from_subtasks else s.pace_gap,
                    "steps_done": snapshot.steps_done,
                    "steps_total": snapshot.steps_total,
                    "last_entry_date": s.last_entry_date,
                    "progress_source": r.source,
                    "own_progress": own[goal.id],
                    "subtasks_counted": n,
                }
            )
        )
    return out


def goal_detail(db: Session, user: User, goal: Goal) -> GoalDetailOut:
    repo = GoalRepo(db, user.id)
    base = goal_outs(db, user, [goal])[0]
    return GoalDetailOut(
        **base.model_dump(),
        steps=[StepOut.model_validate(s) for s in goal.steps],
        recent_entries=[EntryOut.model_validate(e) for e in repo.recent_entries(goal.id)],
        ancestors=[GoalRef.model_validate(a) for a in repo.ancestors(goal.id)],
        children=goal_outs(db, user, repo.children(goal.id)),
        links=link_outs(db, user, goal.id),
        artefact_count=ArtefactRepo(db, user.id).count_for_goal(goal.id),
        status_history=[StatusChangeOut.model_validate(c) for c in repo.status_history(goal.id)],
    )


@router.get("", response_model=list[GoalOut])
def list_goals(
    db: DbDep,
    user: UserDep,
    group_id: uuid.UUID | None = None,
    status: GoalStatus | None = None,
    kind: GoalKind | None = None,
) -> list[GoalOut]:
    goals = GoalRepo(db, user.id).list_filtered(group_id, status, kind)
    return goal_outs(db, user, goals)


@router.post("", response_model=GoalDetailOut, status_code=201)
def create_goal(payload: GoalIn, db: DbDep, user: UserDep) -> GoalDetailOut:
    return goal_detail(db, user, create_goal_service(db, user, payload))


@router.get("/{goal_id}", response_model=GoalDetailOut)
def get_goal(goal_id: uuid.UUID, db: DbDep, user: UserDep) -> GoalDetailOut:
    return goal_detail(db, user, GoalRepo(db, user.id).get_with_steps(goal_id))


@router.patch("/{goal_id}", response_model=GoalDetailOut)
def update_goal(goal_id: uuid.UUID, payload: GoalUpdate, db: DbDep, user: UserDep) -> GoalDetailOut:
    repo = GoalRepo(db, user.id)
    goal = repo.get_with_steps(goal_id)
    changes = payload.model_dump(exclude_unset=True)
    status = changes.pop("status", None)
    comment = clean_comment(changes.pop("status_comment", None))
    if status is not None:
        _check_status(db, user, goal, status, comment)

    if "group_id" in changes:
        if changes["group_id"] is None:
            raise field_error("Invalid goal", "group_id", "Choose a group")
        GroupRepo(db, user.id).get(changes["group_id"])
    old_group, old_parent = goal.group_id, goal.parent_goal_id
    new_group = changes.get("group_id", old_group)
    new_parent = changes.get("parent_goal_id", old_parent)
    # Reopening a goal, or turning a subtask into a goal, takes an open-goal slot.
    was_counted = old_parent is None and goal.status in OPEN_STATUSES
    counted = new_parent is None and (status or goal.status) in OPEN_STATUSES
    if counted and not was_counted and not GroupRepo(db, user.id).get(new_group).is_demo:
        billing.require_goal_slot(db, user)
    if new_parent is not None and (new_parent != old_parent or new_group != old_group):
        repo.lock([goal.id, new_parent])
        check_parent(repo, goal, new_parent, new_group)

    merged = {field: getattr(goal, field) for field in GOAL_FIELDS} | changes
    for field, value in normalize_goal(merged, user_today(user.timezone)).items():
        setattr(goal, field, value)
    if new_group != old_group:
        db.flush()
        repo.move_subtree(goal.id, new_group)
    if new_parent != old_parent:
        logger.info(
            "goal_reparented",
            extra={
                "goal_id": str(goal.id),
                "parent_goal_id": str(new_parent) if new_parent else None,
            },
        )
    if status is not None:
        # A status set by hand is the user's call: links stop managing it, though an open
        # blocker blocks a goal reopened to active or paused again straight away.
        goal.blocked_by_links, goal.inherited_from = False, None
        goal.resume_status = goal.resume_note = None
        affected = [goal.id, *apply_status(db, user.id, goal, status, comment)]
        links = LinkRepo(db, user.id)
        sync_blocked(
            db, user.id, [*affected, *(t for g in affected for t in links.blocked_targets(g))]
        )
    db.flush()
    return goal_detail(db, user, goal)


def _check_status(
    db: Session, user: User, goal: Goal, status: GoalStatus, comment: str | None
) -> None:
    if needs_comment(status) and comment is None:
        raise field_error("Invalid goal", "status_comment", "Say why")
    if goal.blocked_by_links and status in (GoalStatus.ACTIVE, GoalStatus.PAUSED):
        titles = open_blocker_titles(db, user.id, goal.id)
        if titles:
            still = block_reason(titles).replace("Blocked", "Still blocked", 1)
            raise field_error("Invalid goal", "status", still)


@router.delete("/{goal_id}", status_code=204)
def delete_goal(goal_id: uuid.UUID, db: DbDep, user: UserDep) -> None:
    repo = GoalRepo(db, user.id)
    goal = repo.get(goal_id)
    children = repo.children(goal.id)
    for child in children:  # subtasks move up a level instead of disappearing
        child.parent_goal_id = goal.parent_goal_id
    blocked = LinkRepo(db, user.id).blocked_targets(goal.id)  # its links go with it
    db.flush()
    repo.delete(goal)
    sync_blocked(db, user.id, blocked)
    logger.info("goal_deleted", extra={"goal_id": str(goal_id), "children_moved": len(children)})


@router.post("/{goal_id}/steps", response_model=StepOut, status_code=201)
def add_step(goal_id: uuid.UUID, payload: StepIn, db: DbDep, user: UserDep) -> GoalStep:
    goal = GoalRepo(db, user.id).get(goal_id)
    repo = StepRepo(db, user.id)
    return repo.add(
        GoalStep(goal_id=goal.id, title=payload.title, sort_order=repo.next_sort_order(goal.id))
    )


@router.patch("/{goal_id}/steps/{step_id}", response_model=StepOut)
def update_step(
    goal_id: uuid.UUID, step_id: uuid.UUID, payload: StepUpdate, db: DbDep, user: UserDep
) -> GoalStep:
    step = StepRepo(db, user.id).get_for_goal(goal_id, step_id)
    if payload.title is not None:
        step.title = payload.title
    if payload.done is not None and payload.done != (step.done_at is not None):
        step.done_at = datetime.now(UTC) if payload.done else None
    db.flush()
    return step


@router.delete("/{goal_id}/steps/{step_id}", status_code=204)
def delete_step(goal_id: uuid.UUID, step_id: uuid.UUID, db: DbDep, user: UserDep) -> None:
    repo = StepRepo(db, user.id)
    repo.delete(repo.get_for_goal(goal_id, step_id))
