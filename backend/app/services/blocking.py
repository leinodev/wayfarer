"""Status changes with their history, passed down to subtasks, and automatic blocking by
`blocks` links."""

import logging
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OPEN_STATUSES, Goal, GoalStatus, GoalStatusChange
from app.repositories.goals import GoalRepo
from app.repositories.links import LinkRepo
from app.services.goal_status import block_reason, is_open_blocker

logger = logging.getLogger(__name__)

UNBLOCKED_NOTE = "No longer blocked"
_BLOCKABLE = frozenset({GoalStatus.ACTIVE, GoalStatus.PAUSED})


def set_status(
    db: Session, goal: Goal, to: GoalStatus, comment: str | None, *, automatic: bool = False
) -> None:
    """Change the status (or only its reason) and record it in the goal's history."""
    if to == goal.status and comment == goal.status_note:
        return
    now = datetime.now(UTC)
    db.add(
        GoalStatusChange(
            # The clock, not the transaction's start: one request can record two changes.
            created_at=now,
            user_id=goal.user_id,
            goal_id=goal.id,
            from_status=goal.status,
            to_status=to,
            comment=comment,
            automatic=automatic,
        )
    )
    if to != goal.status:
        logger.info(
            "goal_status_changed",
            extra={
                "goal_id": str(goal.id),
                "from": goal.status.value,
                "status": to.value,
                "automatic": automatic,
            },
        )
        goal.completed_at = now if to == GoalStatus.COMPLETED else None
    goal.status = to
    goal.status_note = comment


def open_blocker_titles(db: Session, user_id: uuid.UUID, goal_id: uuid.UUID) -> list[str]:
    return open_blockers(db, user_id, [goal_id]).get(goal_id, [])


def open_blockers(
    db: Session, user_id: uuid.UUID, goal_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[str]]:
    """For each goal, the titles of its open blockers, most important first (two queries)."""
    blockers = LinkRepo(db, user_id).blockers_by_goal(goal_ids)
    ids = {b for bs in blockers.values() for b in bs}
    if not ids:
        return {}
    rows = db.execute(
        select(Goal.id, Goal.title, Goal.priority, Goal.status).where(
            Goal.user_id == user_id, Goal.id.in_(ids)
        )
    ).all()
    found = {r.id: r for r in rows if is_open_blocker(r.status)}
    out: dict[uuid.UUID, list[str]] = {}
    for goal_id, blocker_ids in blockers.items():
        open_ = sorted(
            (found[b] for b in blocker_ids if b in found), key=lambda r: (r.priority, r.title)
        )
        if open_:
            out[goal_id] = [r.title for r in open_]
    return out


def sync_blocked(db: Session, user_id: uuid.UUID, goal_ids: Iterable[uuid.UUID]) -> None:
    """Block or unblock goals so their status matches their open `blocks` links. Idempotent."""
    ids = list(dict.fromkeys(goal_ids))
    if not ids:
        return
    db.flush()
    goals = db.scalars(select(Goal).where(Goal.user_id == user_id, Goal.id.in_(ids))).all()
    blockers = open_blockers(db, user_id, [g.id for g in goals])
    follow_up: list[uuid.UUID] = []
    for goal in goals:
        titles = blockers.get(goal.id)
        if titles:
            reason = block_reason(titles)
            if goal.blocked_by_links:
                goal.status_note = reason  # the blocker list changed; not a status change
            # A subtask holding its goal's status follows the goal, not its own links.
            elif goal.status in _BLOCKABLE and goal.inherited_from is None:
                goal.resume_status = goal.status
                goal.blocked_by_links = True
                follow_up += apply_status(db, user_id, goal, GoalStatus.BLOCKED, reason, True)
        elif goal.blocked_by_links:
            resume = goal.resume_status or GoalStatus.ACTIVE
            goal.blocked_by_links, goal.resume_status = False, None
            follow_up += apply_status(db, user_id, goal, resume, UNBLOCKED_NOTE, True)
    db.flush()
    # Subtasks that came back may have open blockers of their own.
    if follow_up:
        sync_blocked(db, user_id, follow_up)


def apply_status(
    db: Session,
    user_id: uuid.UUID,
    goal: Goal,
    to: GoalStatus,
    comment: str | None,
    automatic: bool = False,
) -> list[uuid.UUID]:
    """Set a goal's status and pass it down to its subtasks; returns the subtasks changed."""
    if to == goal.status and comment == goal.status_note:
        return []
    set_status(db, goal, to, comment, automatic=automatic)
    return pass_down(db, user_id, goal)


def _top_down(goal: Goal, subs: list[Goal]) -> list[Goal]:
    by_parent: dict[uuid.UUID | None, list[Goal]] = {}
    for sub in subs:
        by_parent.setdefault(sub.parent_goal_id, []).append(sub)
    out, level = [], [goal.id]
    while level:
        nxt = [s for parent in level for s in by_parent.get(parent, [])]
        out += nxt
        level = [s.id for s in nxt]
    return out


def pass_down(db: Session, user_id: uuid.UUID, goal: Goal) -> list[uuid.UUID]:
    """Subtasks take their goal's status, and return to their own when it is active again.

    A subtask takes it when it is open, or when it holds the status of a subtask that takes
    it (the outermost goal wins). Closed subtasks, and those changed by hand, keep theirs.
    """
    subs = _top_down(goal, list(GoalRepo(db, user_id).descendants([goal.id])))
    changed: list[uuid.UUID] = []
    if goal.status == GoalStatus.ACTIVE:
        back = [s for s in subs if s.inherited_from == goal.id]
        for sub in back:
            resume, note = sub.resume_status or GoalStatus.ACTIVE, sub.resume_note
            sub.resume_status, sub.resume_note, sub.inherited_from = None, None, None
            # The history says why; the subtask gets its own reason back.
            set_status(db, sub, resume, f"Reopened with {goal.title}", automatic=True)
            sub.status_note = note
            changed.append(sub.id)
        # A subtask that comes back paused or closed hands its own status down again.
        for sub in back:
            if sub.status != GoalStatus.ACTIVE:
                changed += pass_down(db, user_id, sub)
        return changed

    label = goal.status.value.capitalize()
    note = f"{label} with {goal.title}" + (f": {goal.status_note}" if goal.status_note else "")
    owners = {goal.id}
    for sub in subs:
        if sub.inherited_from in owners:
            pass  # already holds this goal's status (or a subtask's that now takes it)
        elif sub.inherited_from is None and sub.status in OPEN_STATUSES:
            # A goal blocked by links returns as it was before the block; the sync re-blocks it.
            blocked = sub.blocked_by_links
            sub.resume_status = (sub.resume_status or GoalStatus.ACTIVE) if blocked else sub.status
            sub.resume_note = None if blocked else sub.status_note
            sub.blocked_by_links = False
        else:
            continue
        sub.inherited_from = goal.id
        owners.add(sub.id)
        set_status(db, sub, goal.status, note, automatic=True)
        changed.append(sub.id)
    return changed
