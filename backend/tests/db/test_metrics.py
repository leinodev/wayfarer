from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app.models import DailyCheckin, Subscription, User
from app.services import metrics
from tests.factories import make_goal, make_user

MONDAY = date(2026, 11, 2)  # the cohort week
TODAY = date(2026, 12, 28)  # 8 weeks later, also a Monday (reports below span 10 weeks)


def at(day: date, hour: int = 12) -> datetime:
    return datetime.combine(day, time(hour), UTC)


def signed_up(db: Session, day: date, hour: int = 9) -> User:
    user = make_user(db)
    user.created_at = at(day, hour)
    db.flush()
    return user


def active(db: Session, user: User, when: datetime) -> None:
    db.add(DailyCheckin(user_id=user.id, checkin_date=when.date(), mood=3, created_at=when))
    db.flush()


def row(rows: list[metrics.WeekRow], week: date) -> metrics.WeekRow:
    [found] = [r for r in rows if r.week_start == week]
    return found


def test_one_row_per_week_oldest_first(db: Session) -> None:
    rows = metrics.weekly(db, weeks=8, today=TODAY)
    assert [r.week_start for r in rows] == [TODAY - timedelta(weeks=7 - i) for i in range(8)]
    assert all(r.signups == 0 for r in rows)


def test_activation_retention_and_conversion(db: Session) -> None:
    activated = signed_up(db, MONDAY)
    active(db, activated, at(MONDAY, 20))  # same day: activated
    active(db, activated, at(MONDAY + timedelta(days=9)))  # week 1
    active(db, activated, at(MONDAY + timedelta(days=30)))  # week 4

    late = signed_up(db, MONDAY + timedelta(days=2))
    active(db, late, at(MONDAY + timedelta(days=4)))  # 2 days later: not activated
    db.add(Subscription(user_id=late.id, plan="plus_yearly", status="active"))

    signed_up(db, MONDAY + timedelta(days=6), hour=23)  # never came back
    signed_up(db, MONDAY - timedelta(days=1))  # the week before

    r = row(metrics.weekly(db, weeks=10, today=TODAY), MONDAY)
    assert (r.signups, r.activated, r.retained_w1, r.retained_w4, r.paid) == (3, 1, 1, 1, 1)
    assert row(metrics.weekly(db, weeks=10, today=TODAY), MONDAY - timedelta(weeks=1)).signups == 1


def test_progress_entries_count_as_activity(db: Session) -> None:
    user = signed_up(db, MONDAY)
    goal = make_goal(db, user)
    from tests.factories import make_entry

    make_entry(db, goal, MONDAY, created_at=at(MONDAY, 10))
    assert row(metrics.weekly(db, weeks=10, today=TODAY), MONDAY).activated == 1


def test_retention_is_unknown_until_it_can_be_measured(db: Session) -> None:
    week = TODAY - timedelta(weeks=2)
    signed_up(db, week)
    r = row(metrics.weekly(db, weeks=10, today=TODAY), week)
    assert r.signups == 1
    assert r.retained_w1 is None  # the last sign-ups of that week haven't had 14 days yet
    assert r.retained_w4 is None
    current = row(metrics.weekly(db, weeks=10, today=TODAY), TODAY)
    assert (current.retained_w1, current.retained_w4) == (None, None)


def test_churn_counts_plus_plans_that_ended_that_week(db: Session) -> None:
    user = signed_up(db, MONDAY - timedelta(weeks=3))
    db.add(
        Subscription(
            user_id=user.id,
            plan="plus_monthly",
            status="canceled",
            last_event_at=at(MONDAY + timedelta(days=3)),
        )
    )
    db.flush()
    rows = metrics.weekly(db, weeks=10, today=TODAY)
    assert row(rows, MONDAY).churned == 1
    assert sum(r.churned for r in rows) == 1
