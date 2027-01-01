"""Demo trips and goal places, and gc of rows whose owner or goal no longer exists."""

from datetime import date

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import Goal, User
from modules.travelling.models import TrvGoalPlace, TrvStop, TrvTrip, TrvTripGoal
from modules.travelling.repositories import purge_orphans
from modules.travelling.seed import seed
from tests.factories import make_goal, make_user
from tests.travelling.factories import make_goal_place, make_trip

TODAY = date(2026, 11, 20)


def count(db: Session, model: type, user: User) -> int:
    return db.scalar(select(func.count()).select_from(model).where(model.user_id == user.id)) or 0


def test_seed_creates_demo_trips(db: Session, user: User) -> None:
    visa = make_goal(db, user, title="Get my visa done")
    seed(db, user, TODAY)
    trips = db.scalars(select(TrvTrip).where(TrvTrip.user_id == user.id)).all()
    assert len(trips) == 3
    assert sum(t.start_date > TODAY for t in trips) == 1
    assert all(t.end_date >= t.start_date for t in trips)
    assert count(db, TrvStop, user) >= 5
    assert count(db, TrvTripGoal, user) >= 1
    place = db.get(TrvGoalPlace, visa.id)
    assert place is not None


def test_seed_twice_is_stable(db: Session, user: User) -> None:
    make_goal(db, user, title="Get my visa done")
    seed(db, user, TODAY)
    seed(db, user, TODAY)
    assert count(db, TrvTrip, user) == 3
    assert count(db, TrvGoalPlace, user) == 1


def test_seed_without_demo_goals(db: Session, user: User) -> None:
    seed(db, user, TODAY)
    assert count(db, TrvTrip, user) == 3
    assert count(db, TrvTripGoal, user) == 0
    assert count(db, TrvGoalPlace, user) == 0


def test_purge_orphans_removes_rows_of_deleted_users_and_goals(db: Session) -> None:
    gone, kept = make_user(db), make_user(db)
    for owner in (gone, kept):
        goal = make_goal(db, owner)
        make_trip(db, owner, goal_ids=[goal.id])
        make_goal_place(db, owner, goal.id)
    lost_goal = make_goal(db, kept)
    make_trip(db, kept, goal_ids=[lost_goal.id])
    make_goal_place(db, kept, lost_goal.id)
    db.execute(delete(Goal).where(Goal.id == lost_goal.id))
    db.delete(gone)
    db.flush()

    assert purge_orphans(db) > 0
    for model in (TrvTrip, TrvStop, TrvTripGoal, TrvGoalPlace):
        assert set(db.scalars(select(model.user_id))) == {kept.id}, model.__tablename__
    assert lost_goal.id not in set(db.scalars(select(TrvTripGoal.goal_id)))
    assert db.get(TrvGoalPlace, lost_goal.id) is None
    assert count(db, TrvTrip, kept) == 2
