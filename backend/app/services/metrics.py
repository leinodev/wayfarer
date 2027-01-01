"""Product metrics from the app database: the numbers that say whether Wayfarer works.

One row per sign-up week (Monday to Sunday, UTC), oldest first. Counts only, never who:

- signups: accounts created that week
- activated: of those, accounts that logged progress or checked in within 24 hours
- retained_w1 / retained_w4: accounts active on days 7-13 / 28-34 after signing up; None until
  every account in the week has had that window
- paid: accounts from that week on a paying Plus plan or a founder seat today
- churned: Plus subscriptions that ended that week (any sign-up week)

"Active" means a progress entry or a check-in was saved (their created_at, not the day they
are about), so back-filling an old day still counts as coming back.
"""

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import Select, and_, exists, func, or_, select
from sqlalchemy.orm import Session

from app.billing.plans import PAYING_STATUSES
from app.models import DailyCheckin, ProgressEntry, Subscription, User

W1 = (7, 14)
W4 = (28, 35)


@dataclass(frozen=True)
class WeekRow:
    week_start: date
    signups: int
    activated: int
    retained_w1: int | None
    retained_w4: int | None
    paid: int
    churned: int

    def as_dict(self) -> dict[str, Any]:
        row = asdict(self)
        row["week_start"] = self.week_start.isoformat()
        return row


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time(), UTC)


def _active_between(start_days: int, end_days: int) -> Any:
    """A correlated EXISTS: the user saved something between created_at + start and + end."""
    lo = User.created_at + timedelta(days=start_days)
    hi = User.created_at + timedelta(days=end_days)

    def saved(model: type[ProgressEntry] | type[DailyCheckin]) -> Any:
        return exists().where(
            model.user_id == User.id, model.created_at >= lo, model.created_at < hi
        )

    return or_(saved(ProgressEntry), saved(DailyCheckin))


def _count(db: Session, stmt: Select[Any]) -> int:
    return int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)


def _retained(
    db: Session, cohort: Select[Any], window: tuple[int, int], last_signup: date, today: date
) -> int | None:
    """None until every account in the week has had the whole window."""
    if today < last_signup + timedelta(days=window[1]):
        return None
    return _count(db, cohort.where(_active_between(*window)))


def weekly(db: Session, weeks: int = 8, today: date | None = None) -> list[WeekRow]:
    today = today or datetime.now(UTC).date()
    this_monday = today - timedelta(days=today.weekday())
    rows = []
    for i in range(weeks - 1, -1, -1):
        start = this_monday - timedelta(weeks=i)
        lo, hi = _midnight(start), _midnight(start + timedelta(days=7))
        cohort = select(User.id).where(User.created_at >= lo, User.created_at < hi)
        last_signup_day = start + timedelta(days=6)

        paid = cohort.join(Subscription, Subscription.user_id == User.id).where(
            or_(
                and_(
                    Subscription.plan.in_(("plus_monthly", "plus_yearly")),
                    Subscription.status.in_(PAYING_STATUSES),
                ),
                and_(Subscription.plan == "founder_lifetime", Subscription.status == "active"),
            )
        )
        churned = select(Subscription.id).where(
            Subscription.plan.in_(("plus_monthly", "plus_yearly")),
            Subscription.status == "canceled",
            Subscription.last_event_at >= lo,
            Subscription.last_event_at < hi,
        )
        rows.append(
            WeekRow(
                week_start=start,
                signups=_count(db, cohort),
                activated=_count(db, cohort.where(_active_between(0, 1))),
                retained_w1=_retained(db, cohort, W1, last_signup_day, today),
                retained_w4=_retained(db, cohort, W4, last_signup_day, today),
                paid=_count(db, paid),
                churned=_count(db, churned),
            )
        )
    return rows


def format_table(rows: list[WeekRow]) -> str:
    def pct(part: int | None, whole: int) -> str:
        if part is None:
            return "-"
        return f"{part} ({round(100 * part / whole)}%)" if whole else str(part)

    header = (
        f"{'week':<12}{'signups':>9}{'activated':>14}{'week 1':>14}{'week 4':>14}"
        f"{'paid':>12}{'churned':>9}"
    )
    lines = [header]
    for r in rows:
        lines.append(
            f"{r.week_start.isoformat():<12}{r.signups:>9}{pct(r.activated, r.signups):>14}"
            f"{pct(r.retained_w1, r.signups):>14}{pct(r.retained_w4, r.signups):>14}"
            f"{pct(r.paid, r.signups):>12}{r.churned:>9}"
        )
    return "\n".join(lines)
