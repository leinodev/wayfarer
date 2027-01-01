"""Test data builders. Every helper flushes so ids and server defaults are populated."""

import itertools
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.models import (
    Artefact,
    ArtefactFile,
    ArtefactFileStatus,
    Cadence,
    DailyCheckin,
    Goal,
    GoalGroup,
    GoalKind,
    GoalLink,
    GoalStep,
    LinkKind,
    ProgressEntry,
    User,
    ordered_ends,
)

_seq = itertools.count(1)
TEST_PASSWORD = "correct-horse-battery"  # noqa: S105


def make_user(db: Session, **kw: Any) -> User:
    n = next(_seq)
    password = kw.pop("password", TEST_PASSWORD)
    from app.core.security import hash_password

    user = User(
        email=kw.pop("email", f"user{n}@example.com"),
        password_hash=hash_password(password),
        display_name=kw.pop("display_name", f"User {n}"),
        timezone=kw.pop("timezone", "UTC"),
        email_verified_at=kw.pop("email_verified_at", datetime.now(UTC)),
        # Test accounts stand for people past the welcome flow unless a test says otherwise.
        onboarded_at=kw.pop("onboarded_at", datetime.now(UTC)),
        **kw,
    )
    db.add(user)
    db.flush()
    return user


def make_group(db: Session, user: User, **kw: Any) -> GoalGroup:
    group = GoalGroup(user_id=user.id, name=kw.pop("name", f"Group {next(_seq)}"), **kw)
    db.add(group)
    db.flush()
    return group


def make_goal(db: Session, user: User, group: GoalGroup | None = None, **kw: Any) -> Goal:
    group = group or make_group(db, user)
    kind = kw.pop("kind", GoalKind.TARGET)
    defaults: dict[str, Any] = {"start_date": date(2026, 1, 1), "priority": 3}
    if kind == GoalKind.TARGET:
        defaults["target_value"] = Decimal(10)
    if kind == GoalKind.HABIT:
        defaults |= {"cadence": Cadence.DAILY, "cadence_target": Decimal(1)}
    goal = Goal(
        user_id=user.id,
        group_id=group.id,
        title=kw.pop("title", f"Goal {next(_seq)}"),
        kind=kind,
        **(defaults | kw),
    )
    db.add(goal)
    db.flush()
    return goal


def make_step(db: Session, goal: Goal, **kw: Any) -> GoalStep:
    step = GoalStep(
        user_id=goal.user_id,
        goal_id=goal.id,
        title=kw.pop("title", f"Step {next(_seq)}"),
        sort_order=kw.pop("sort_order", 0),
        **kw,
    )
    db.add(step)
    db.flush()
    return step


def make_link(
    db: Session, source: Goal, target: Goal, kind: LinkKind = LinkKind.RELATED
) -> GoalLink:
    """`source` --kind--> `target`. A `related` link is stored once, in id order."""
    source_id, target_id = ordered_ends(source.id, target.id, kind)
    link = GoalLink(
        user_id=source.user_id, source_goal_id=source_id, target_goal_id=target_id, kind=kind
    )
    db.add(link)
    db.flush()
    return link


def make_entry(
    db: Session, goal: Goal, entry_date: date, value: float = 1, **kw: Any
) -> ProgressEntry:
    entry = ProgressEntry(
        user_id=goal.user_id,
        goal_id=goal.id,
        entry_date=entry_date,
        value=Decimal(str(value)),
        **kw,
    )
    db.add(entry)
    db.flush()
    return entry


def make_entries(db: Session, goal: Goal, values: dict[date, float]) -> list[ProgressEntry]:
    return [make_entry(db, goal, d, v) for d, v in values.items()]


def make_checkin(db: Session, user: User, checkin_date: date, **kw: Any) -> DailyCheckin:
    checkin = DailyCheckin(user_id=user.id, checkin_date=checkin_date, **kw)
    db.add(checkin)
    db.flush()
    return checkin


def make_artefact(db: Session, goal: Goal | None, user: User | None = None, **kw: Any) -> Artefact:
    """An artefact on `goal`; pass `user` (and goal=None) for an unattached one."""
    owner_id = user.id if user else goal.user_id if goal else None
    assert owner_id is not None, "give a goal or a user"
    artefact = Artefact(
        user_id=owner_id,
        goal_id=goal.id if goal else None,
        title=kw.pop("title", f"Note {uuid.uuid4().hex[:6]}"),
        **kw,
    )
    db.add(artefact)
    db.flush()
    return artefact


def make_artefact_file(db: Session, artefact: Artefact, **kw: Any) -> ArtefactFile:
    file_id = uuid.uuid4()
    f = ArtefactFile(
        id=file_id,
        user_id=artefact.user_id,
        artefact_id=artefact.id,
        storage_key=f"users/{artefact.user_id}/artefacts/{artefact.id}/{file_id}",
        filename=kw.pop("filename", "notes.pdf"),
        content_type=kw.pop("content_type", "application/pdf"),
        size_bytes=kw.pop("size_bytes", 1234),
        status=kw.pop("status", ArtefactFileStatus.READY),
        **kw,
    )
    db.add(f)
    db.flush()
    return f
