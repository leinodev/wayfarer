"""Database-level guarantees: the schema itself rejects invalid data."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Cadence,
    DailyCheckin,
    Goal,
    GoalGroup,
    GoalKind,
    GoalLink,
    GoalStatus,
    LinkKind,
    ProgressEntry,
)
from tests.factories import (
    make_checkin,
    make_entry,
    make_goal,
    make_group,
    make_link,
    make_step,
    make_user,
)


def assert_rejected(db: Session, obj: Any) -> None:
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(obj)
        db.flush()


def test_server_defaults_are_populated(db: Session) -> None:
    user = make_user(db)
    goal = make_goal(db, user)
    assert goal.id is not None
    assert goal.created_at is not None
    assert goal.status == GoalStatus.ACTIVE
    assert goal.tags == []
    assert user.is_active is True


def test_target_goal_requires_positive_target_value(db: Session) -> None:
    user = make_user(db)
    group = make_group(db, user)
    for bad in (None, Decimal(0)):
        assert_rejected(
            db,
            Goal(
                user_id=user.id,
                group_id=group.id,
                title="Apply",
                kind=GoalKind.TARGET,
                target_value=bad,
                start_date=date(2026, 1, 1),
            ),
        )


def test_habit_goal_requires_cadence(db: Session) -> None:
    user = make_user(db)
    group = make_group(db, user)
    assert_rejected(
        db,
        Goal(
            user_id=user.id,
            group_id=group.id,
            title="Workout",
            kind=GoalKind.HABIT,
            cadence=None,
            cadence_target=Decimal(1),
            start_date=date(2026, 1, 1),
        ),
    )


def test_deadline_cannot_precede_start(db: Session) -> None:
    user = make_user(db)
    group = make_group(db, user)
    assert_rejected(
        db,
        Goal(
            user_id=user.id,
            group_id=group.id,
            title="Visa",
            kind=GoalKind.MILESTONE,
            start_date=date(2026, 5, 1),
            deadline=date(2026, 4, 30),
        ),
    )


@pytest.mark.parametrize("priority", [0, 5])
def test_priority_must_be_1_to_4(db: Session, priority: int) -> None:
    user = make_user(db)
    group = make_group(db, user)
    assert_rejected(
        db,
        Goal(
            user_id=user.id,
            group_id=group.id,
            title="Visa",
            kind=GoalKind.MILESTONE,
            priority=priority,
            start_date=date(2026, 1, 1),
        ),
    )


def test_goal_cannot_be_its_own_parent(db: Session) -> None:
    user = make_user(db)
    goal = make_goal(db, user)
    goal.parent_goal_id = goal.id
    with pytest.raises(IntegrityError), db.begin_nested():
        db.flush()


def test_deleting_parent_detaches_children(db: Session) -> None:
    """Safety net: the API re-parents first, but the database never leaves a dangling parent."""
    user = make_user(db)
    parent = make_goal(db, user)
    child = make_goal(db, user, parent.group, parent_goal_id=parent.id)
    db.execute(delete(Goal).where(Goal.id == parent.id))
    db.expire_all()
    assert db.scalar(select(Goal.parent_goal_id).where(Goal.id == child.id)) is None


def test_link_cannot_point_to_itself(db: Session) -> None:
    user = make_user(db)
    goal = make_goal(db, user)
    assert_rejected(
        db,
        GoalLink(
            user_id=user.id, source_goal_id=goal.id, target_goal_id=goal.id, kind=LinkKind.BLOCKS
        ),
    )


def test_related_link_is_stored_in_id_order(db: Session) -> None:
    user = make_user(db)
    a, b = sorted((make_goal(db, user), make_goal(db, user)), key=lambda g: g.id)
    assert_rejected(
        db,
        GoalLink(user_id=user.id, source_goal_id=b.id, target_goal_id=a.id, kind=LinkKind.RELATED),
    )
    make_link(db, b, a, LinkKind.RELATED)  # the factory normalizes the order


def test_duplicate_link_is_rejected(db: Session) -> None:
    user = make_user(db)
    a, b = make_goal(db, user), make_goal(db, user)
    make_link(db, a, b, LinkKind.BLOCKS)
    make_link(db, a, b, LinkKind.SUPPORTS)  # a different kind is fine
    assert_rejected(
        db,
        GoalLink(user_id=user.id, source_goal_id=a.id, target_goal_id=b.id, kind=LinkKind.BLOCKS),
    )


def test_deleting_goal_cascades_its_links(db: Session) -> None:
    user = make_user(db)
    a, b = make_goal(db, user), make_goal(db, user)
    make_link(db, a, b, LinkKind.LEADS_TO)
    make_link(db, b, a, LinkKind.SUPPORTS)
    db.execute(delete(Goal).where(Goal.id == a.id))
    assert db.scalars(select(GoalLink)).all() == []


def test_group_names_are_unique_per_user(db: Session) -> None:
    alice, bob = make_user(db), make_user(db)
    make_group(db, alice, name="Health")
    make_group(db, bob, name="Health")  # another user may reuse the name
    assert_rejected(db, GoalGroup(user_id=alice.id, name="Health"))


def test_one_progress_entry_per_goal_per_day(db: Session) -> None:
    user = make_user(db)
    goal = make_goal(db, user)
    make_entry(db, goal, date(2026, 3, 1), 2)
    assert_rejected(
        db,
        ProgressEntry(
            user_id=user.id, goal_id=goal.id, entry_date=date(2026, 3, 1), value=Decimal(1)
        ),
    )


def test_progress_value_cannot_be_negative(db: Session) -> None:
    user = make_user(db)
    goal = make_goal(db, user)
    assert_rejected(
        db,
        ProgressEntry(
            user_id=user.id, goal_id=goal.id, entry_date=date(2026, 3, 2), value=Decimal(-1)
        ),
    )


@pytest.mark.parametrize(
    "field_value",
    [{"mood": 0}, {"energy": 6}, {"stress": 9}, {"productivity": -1}, {"sleep_hours": 25}],
)
def test_checkin_metrics_are_range_checked(db: Session, field_value: dict[str, int]) -> None:
    user = make_user(db)
    assert_rejected(db, DailyCheckin(user_id=user.id, checkin_date=date(2026, 3, 1), **field_value))


def test_one_checkin_per_user_per_day(db: Session) -> None:
    user = make_user(db)
    make_checkin(db, user, date(2026, 3, 1), mood=3)
    assert_rejected(db, DailyCheckin(user_id=user.id, checkin_date=date(2026, 3, 1), mood=4))


def test_deleting_user_cascades_to_owned_rows(db: Session) -> None:
    user = make_user(db)
    goal = make_goal(db, user, kind=GoalKind.HABIT, cadence=Cadence.WEEKLY)
    make_step(db, goal)
    make_entry(db, goal, date(2026, 3, 1))
    make_checkin(db, user, date(2026, 3, 1), mood=3)
    db.delete(user)
    db.flush()
    db.expunge_all()
    assert db.scalars(select(Goal)).all() == []
    assert db.scalars(select(ProgressEntry)).all() == []
    assert db.scalars(select(DailyCheckin)).all() == []
