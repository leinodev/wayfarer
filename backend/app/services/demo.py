"""Sample data: goals, habits, notes and months of history with planted patterns.

Used two ways:
  * `create_demo` gives any account one clearly labelled "Sample" topic with 90 days of history,
    so Insights, the dashboard and the graph show real cards on day one. `remove_demo` takes it
    all away again. Safe in production: it only adds rows for that user.
  * `scripts/seed_demo.py` builds the development demo account from the same generators.

The planted patterns (what the insight tests expect):
  * Workout is skipped on Fridays, and had a 9-day gap ending 20 days ago
  * productivity is higher the day after a workout
  * mood follows sleep
  * "Apply to internships" runs behind its deadline; the visa milestone is at risk
  * "Read the internship handbook" has been neglected for 25 days
"""

import logging
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

import numpy as np
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.models import (
    Artefact,
    Cadence,
    DailyCheckin,
    Effort,
    Goal,
    GoalGroup,
    GoalKind,
    GoalLink,
    GoalStatus,
    GoalStep,
    LinkKind,
    ProgressEntry,
    User,
    ordered_ends,
)
from app.repositories.artefacts import ArtefactRefRepo, ArtefactRepo
from app.repositories.groups import GroupRepo
from app.services.wikilinks import extract_wikilinks

logger = logging.getLogger(__name__)

SEED = 7
DEMO_DAYS = 90
DEMO_TOPIC = "Sample: student life"
TOPIC_KEYS = ("internship", "health", "study")


class DemoExistsError(ConflictError):
    code = "demo_exists"


def _clip_rating(x: float) -> int:
    return int(min(5, max(1, round(x))))


# Five notes across three goals. Portfolio supports Applications, so the graph derives edges
# between their notes; three [[links]] resolve and [[Interview prep]] waits to be written.
DEMO_ARTEFACTS: list[tuple[str, str, int, str]] = [
    (
        "course",
        "Course syllabus",
        40,
        "# ML course syllabus\n\n- Week 1-4: foundations\n- Week 5-8: deep learning\n"
        "- Week 9-12: **capstone**\n\nThe capstone becomes the portfolio project.",
    ),
    (
        "portfolio",
        "Portfolio brief",
        12,
        "## What it should show\n\nOne end-to-end project built on the [[Course syllabus]]"
        " capstone, deployed, with a short write-up.\n\n"
        "Send it with every entry in the [[Application tracker]].",
    ),
    (
        "portfolio",
        "Portfolio checklist",
        5,
        "Following the [[Portfolio brief]]:\n\n- [x] Pick the dataset\n- [x] Train a baseline\n"
        "- [ ] Deploy the demo\n- [ ] Write the README",
    ),
    (
        "apps",
        "Application tracker",
        3,
        "| Company | Status |\n|---|---|\n| Acme | Applied |\n| Globex | Interview |\n\n"
        "Next: [[Interview prep]].",
    ),
    (
        "apps",
        "Cover letter draft",
        1,
        "Dear hiring team,\n\nI'm finishing a machine learning course and building a portfolio"
        " project that...",
    ),
]


def _seed_artefacts(db: Session, user: User, goals: dict[str, Goal], today: date) -> None:
    def written(days_ago: int) -> datetime:
        return datetime.combine(today - timedelta(days=days_ago), time(19), UTC)

    artefacts = [
        Artefact(
            user_id=user.id,
            goal_id=goals[goal_key].id,
            title=title,
            body=body,
            created_at=written(days_ago),
            updated_at=written(days_ago),
        )
        for goal_key, title, days_ago, body in DEMO_ARTEFACTS
    ]
    db.add_all(artefacts)
    db.flush()
    repo, refs = ArtefactRepo(db, user.id), ArtefactRefRepo(db, user.id)
    for artefact in artefacts:
        links = extract_wikilinks(artefact.body)
        refs.replace_for(artefact, links, repo.ids_by_keys([link.key for link in links]))


def plant_history(
    db: Session,
    user: User,
    today: date,
    topics: Mapping[str, GoalGroup],
    days: int,
    *,
    demo: bool = False,
    seed: int = SEED,
) -> None:
    """Create the sample goals in `topics` (keys: internship, health, study) with `days` of
    history up to today. With `demo`, check-ins are flagged and only fill past days that have
    none. Flushes only; the caller commits."""
    rng = np.random.default_rng(seed)
    start = today - timedelta(days=days)
    own_checkins = (
        set(db.scalars(select(DailyCheckin.checkin_date).where(DailyCheckin.user_id == user.id)))
        if demo
        else set()
    )

    def goal(**kw: Any) -> Goal:
        g = Goal(user_id=user.id, **kw)
        db.add(g)
        db.flush()
        return g

    def at(day: date) -> datetime:
        return datetime.combine(day, time(18), tzinfo=UTC)

    visa = goal(
        group_id=topics["internship"].id,
        title="Get my visa done",
        kind=GoalKind.MILESTONE,
        priority=1,
        why="No visa, no internship in January.",
        start_date=today - timedelta(days=45),
        deadline=today + timedelta(days=10),
        tags=["paperwork"],
    )
    steps = [
        "Book embassy appointment",
        "Collect documents",
        "Pay visa fee",
        "Attend interview",
        "Collect passport",
    ]
    for i, title in enumerate(steps):
        done = at(today - timedelta(days=35 - 10 * i)) if i < 2 else None
        db.add(GoalStep(user_id=user.id, goal_id=visa.id, title=title, sort_order=i, done_at=done))

    apps = goal(
        group_id=topics["internship"].id,
        title="Apply to internships",
        kind=GoalKind.TARGET,
        priority=2,
        target_value=Decimal(30),
        unit="applications",
        start_date=today - timedelta(days=30),
        deadline=today + timedelta(days=10),
        effort=Effort.M,
    )
    handbook = goal(
        group_id=topics["internship"].id,
        title="Read the internship handbook",
        kind=GoalKind.TARGET,
        priority=4,
        target_value=Decimal(5),
        unit="chapters",
        start_date=today - timedelta(days=60),
    )
    workout = goal(
        group_id=topics["health"].id,
        title="Workout",
        kind=GoalKind.HABIT,
        priority=2,
        cadence=Cadence.WEEKLY,
        cadence_target=Decimal(4),
        min_daily_value=Decimal(20),
        unit="minutes",
        start_date=start,
        why="Energy for everything else.",
    )
    sleep_habit = goal(
        group_id=topics["health"].id,
        title="Sleep 7+ hours",
        kind=GoalKind.HABIT,
        priority=3,
        cadence=Cadence.DAILY,
        cadence_target=Decimal(1),
        min_daily_value=Decimal(7),
        unit="hours",
        start_date=start,
    )
    reading = goal(
        group_id=topics["study"].id,
        title="Read 20 minutes",
        kind=GoalKind.HABIT,
        priority=3,
        cadence=Cadence.DAILY,
        cadence_target=Decimal(1),
        start_date=start,
    )
    course = goal(
        group_id=topics["study"].id,
        title="Finish the ML course",
        kind=GoalKind.TARGET,
        priority=3,
        target_value=Decimal(12),
        unit="modules",
        start_date=today - timedelta(days=60),
        deadline=today + timedelta(days=40),
    )

    # Subtasks and links (no progress entries, so the planted insight patterns stay intact).
    portfolio = goal(
        group_id=topics["study"].id,
        parent_goal_id=course.id,
        title="Build a portfolio project",
        kind=GoalKind.MILESTONE,
        priority=2,
        start_date=today - timedelta(days=5),
        deadline=today + timedelta(days=30),
    )
    for i, title in enumerate(["Pick a dataset", "Train a baseline", "Write it up"]):
        done = at(today - timedelta(days=2)) if i == 0 else None
        db.add(
            GoalStep(user_id=user.id, goal_id=portfolio.id, title=title, sort_order=i, done_at=done)
        )
    goal(
        group_id=topics["study"].id,
        parent_goal_id=portfolio.id,
        title="Deploy the demo",
        kind=GoalKind.MILESTONE,
        priority=3,
        start_date=today - timedelta(days=5),
    )

    # Calendar states: an overdue goal, a third deadline in the visa/applications week
    # (a crunch week), and a goal completed this month. No progress entries, so the
    # planted insight patterns stay intact.
    goal(
        group_id=topics["internship"].id,
        title="Send the reference letters",
        kind=GoalKind.MILESTONE,
        priority=2,
        start_date=today - timedelta(days=20),
        deadline=today - timedelta(days=4),
        tags=["paperwork"],
    )
    crunch = today + timedelta(days=10)
    goal(
        group_id=topics["study"].id,
        title="Submit the course assignment",
        kind=GoalKind.MILESTONE,
        priority=2,
        start_date=today - timedelta(days=14),
        deadline=crunch - timedelta(days=crunch.weekday()),
        tags=["ml"],
    )
    goal(
        group_id=topics["health"].id,
        title="Book a health check-up",
        kind=GoalKind.MILESTONE,
        priority=3,
        status=GoalStatus.COMPLETED,
        start_date=today - timedelta(days=12),
        deadline=today + timedelta(days=5),
        completed_at=at(max(today.replace(day=1), today - timedelta(days=3))),
    )

    def link(source: Goal, target: Goal, kind: LinkKind) -> None:
        source_id, target_id = ordered_ends(source.id, target.id, kind)
        db.add(
            GoalLink(user_id=user.id, source_goal_id=source_id, target_goal_id=target_id, kind=kind)
        )

    link(portfolio, apps, LinkKind.SUPPORTS)
    link(sleep_habit, workout, LinkKind.SUPPORTS)
    link(visa, apps, LinkKind.LEADS_TO)
    link(reading, handbook, LinkKind.RELATED)

    def log(g: Goal, day: date, value: float, note: str | None = None) -> None:
        db.add(
            ProgressEntry(
                user_id=user.id, goal_id=g.id, entry_date=day, value=Decimal(str(value)), note=note
            )
        )

    db.add(
        ProgressEntry(
            user_id=user.id,
            goal_id=handbook.id,
            entry_date=today - timedelta(days=25),
            value=Decimal(1),
        )
    )

    gap = {today - timedelta(days=20 + i) for i in range(9)}
    worked: set[date] = set()
    chance: Callable[[float], bool] = lambda p: bool(rng.random() < p)  # noqa: E731

    day = start
    while day <= today:
        if day not in gap and day.weekday() != 4 and chance(0.75):
            worked.add(day)
            log(workout, day, int(rng.integers(25, 75)))
        sleep = float(np.clip(rng.normal(7.1, 0.9), 4.5, 9.5))
        log(sleep_habit, day, round(sleep, 1))
        if chance(0.72):
            log(reading, day, 1)
        if day >= apps.start_date and chance(0.4):
            log(apps, day, 1)
        if day >= course.start_date and chance(0.17):
            log(course, day, 1)
        if chance(0.85):
            productivity = (
                2.8 + (1.2 if day - timedelta(days=1) in worked else 0) + rng.normal(0, 0.7)
            )
            checkin = DailyCheckin(
                user_id=user.id,
                checkin_date=day,
                mood=_clip_rating(sleep - 4.1 + rng.normal(0, 0.6)),
                energy=_clip_rating(3 + rng.normal(0, 0.9)),
                stress=_clip_rating(3 + rng.normal(0, 0.9)),
                productivity=_clip_rating(productivity),
                sleep_hours=Decimal(str(round(sleep, 1))),
                is_demo=demo,
            )
            # Sample data never touches a day the user checked in, nor today.
            if not demo or (day < today and day not in own_checkins):
                db.add(checkin)
        day += timedelta(days=1)
    _seed_artefacts(db, user, {"course": course, "portfolio": portfolio, "apps": apps}, today)
    db.flush()


def has_demo(db: Session, user: User) -> bool:
    stmt = select(GoalGroup.id).where(GoalGroup.user_id == user.id, GoalGroup.is_demo.is_(True))
    return db.scalar(stmt.limit(1)) is not None


def create_demo(db: Session, user: User, today: date) -> GoalGroup:
    if has_demo(db, user):
        raise DemoExistsError("Sample data is already here")
    groups = GroupRepo(db, user.id)
    topic = groups.add(
        GoalGroup(
            name=DEMO_TOPIC,
            description="Sample data to explore Wayfarer. Remove it any time from Today.",
            color="slate",
            icon="sparkles",
            sort_order=groups.next_sort_order(),
            is_demo=True,
        )
    )
    plant_history(db, user, today, dict.fromkeys(TOPIC_KEYS, topic), DEMO_DAYS, demo=True)
    logger.info("demo_created", extra={"user_id": str(user.id)})
    return topic


def _count(result: object) -> int:
    return int(getattr(result, "rowcount", 0) or 0)


def remove_demo(db: Session, user: User) -> dict[str, int]:
    """Delete every sample row of the user. Returns how many of each were removed."""
    topics = select(GoalGroup.id).where(GoalGroup.user_id == user.id, GoalGroup.is_demo.is_(True))
    goals = select(Goal.id).where(Goal.user_id == user.id, Goal.group_id.in_(topics))
    goal_count = db.scalar(select(func.count()).select_from(goals.subquery())) or 0
    # Notes outlive their goal (SET NULL), so take the sample ones explicitly.
    notes = _count(
        db.execute(delete(Artefact).where(Artefact.user_id == user.id, Artefact.goal_id.in_(goals)))
    )
    # Goals, steps, progress and links go with their topic (ON DELETE CASCADE).
    db.execute(delete(GoalGroup).where(GoalGroup.id.in_(topics)))
    checkins = _count(
        db.execute(
            delete(DailyCheckin).where(
                DailyCheckin.user_id == user.id, DailyCheckin.is_demo.is_(True)
            )
        )
    )
    db.flush()
    db.expire_all()
    removed = {"goals": goal_count, "notes": notes, "checkins": checkins}
    logger.info("demo_removed", extra={"user_id": str(user.id), **removed})
    return removed
