"""Sample data: a per-user demo topic with 90 days of history, removable without a trace."""

from datetime import UTC, date, datetime, timedelta

import pytest
import time_machine
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Artefact, DailyCheckin, Goal, GoalGroup, ProgressEntry
from app.services import demo
from app.services.insights.engine import generate_insights
from app.services.insights.frame import build_frame
from app.services.insights.types import InsightKind
from tests.factories import make_checkin, make_goal, make_group, make_user

TODAY = date(2026, 10, 14)


@pytest.fixture(autouse=True)
def frozen_time():  # type: ignore[no-untyped-def]
    with time_machine.travel(datetime(2026, 10, 14, 12, tzinfo=UTC), tick=False):
        yield


def count(db: Session, model: type, **where: object) -> int:
    stmt = select(func.count()).select_from(model)
    for column, value in where.items():
        stmt = stmt.where(getattr(model, column) == value)
    return db.scalar(stmt) or 0


def test_creates_one_labelled_topic_with_ninety_days_of_history(db: Session) -> None:
    user = make_user(db)
    demo.create_demo(db, user, TODAY)

    [topic] = db.scalars(select(GoalGroup).where(GoalGroup.user_id == user.id))
    assert topic.is_demo
    assert topic.name.startswith("Sample")
    goals = list(db.scalars(select(Goal).where(Goal.group_id == topic.id)))
    assert len(goals) >= 8
    first = db.scalar(
        select(func.min(ProgressEntry.entry_date)).where(ProgressEntry.user_id == user.id)
    )
    assert first == TODAY - timedelta(days=90)
    assert count(db, DailyCheckin, user_id=user.id, is_demo=True) > 60
    assert count(db, Artefact, user_id=user.id) == 5
    assert demo.has_demo(db, user)


def test_sample_data_makes_insights_show_a_significant_correlation(db: Session) -> None:
    user = make_user(db)
    demo.create_demo(db, user, TODAY)
    kinds = {i.kind for i in generate_insights(build_frame(db, user, 90))}
    assert kinds & {InsightKind.DRIVER, InsightKind.CORRELATION}


def test_only_one_demo_at_a_time(db: Session) -> None:
    user = make_user(db)
    demo.create_demo(db, user, TODAY)
    with pytest.raises(demo.DemoExistsError):
        demo.create_demo(db, user, TODAY)


def test_never_overwrites_the_users_own_checkins(db: Session) -> None:
    user = make_user(db)
    mine = make_checkin(
        db, user, TODAY - timedelta(days=3), mood=1, energy=1, stress=5, productivity=1
    )
    demo.create_demo(db, user, TODAY)
    db.refresh(mine)
    assert (mine.mood, mine.is_demo) == (1, False)
    assert count(db, DailyCheckin, user_id=user.id, checkin_date=TODAY) == 0  # today stays free


def test_removal_leaves_no_demo_rows_and_keeps_the_users_own(db: Session) -> None:
    user = make_user(db)
    own_topic = make_group(db, user, name="Mine")
    own_goal = make_goal(db, user, own_topic, title="My own goal")
    own_checkin = make_checkin(db, user, TODAY - timedelta(days=200), mood=3)
    demo.create_demo(db, user, TODAY)

    removed = demo.remove_demo(db, user)

    assert removed["goals"] >= 8
    assert count(db, GoalGroup, user_id=user.id, is_demo=True) == 0
    assert count(db, DailyCheckin, user_id=user.id, is_demo=True) == 0
    assert count(db, Artefact, user_id=user.id) == 0
    assert list(db.scalars(select(Goal.id).where(Goal.user_id == user.id))) == [own_goal.id]
    assert db.get(DailyCheckin, own_checkin.id) is not None
    assert not demo.has_demo(db, user)


def test_other_users_are_untouched(db: Session) -> None:
    a, b = make_user(db), make_user(db)
    demo.create_demo(db, a, TODAY)
    demo.create_demo(db, b, TODAY)
    demo.remove_demo(db, a)
    assert demo.has_demo(db, b)
    assert count(db, DailyCheckin, user_id=b.id, is_demo=True) > 60
