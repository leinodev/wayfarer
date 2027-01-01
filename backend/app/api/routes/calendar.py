from datetime import date, datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query

from app.api.deps import DbDep, UserDep, calendar_range
from app.api.routes.goals import goal_outs
from app.core.dates import user_today
from app.models import Goal
from app.repositories.artefacts import ArtefactRepo
from app.repositories.checkins import CheckinRepo
from app.repositories.goals import GoalRepo
from app.repositories.groups import GroupRepo
from app.schemas.calendar import ArtefactCreatedOut, CalendarOut
from app.schemas.goal import GoalOut
from app.services.calendar import CalendarGoalData, build_calendar

router = APIRouter(tags=["calendar"])

FromQuery = Annotated[date, Query(alias="from")]
ToQuery = Annotated[date, Query(alias="to")]


def _data(goal: Goal, out: GoalOut, tz: ZoneInfo) -> CalendarGoalData:
    return CalendarGoalData(
        id=goal.id,
        title=goal.title,
        group_id=goal.group_id,
        parent_goal_id=goal.parent_goal_id,
        kind=goal.kind,
        status=goal.status,
        priority=goal.priority,
        tags=list(goal.tags),
        start_date=goal.start_date,
        deadline=goal.deadline,
        completed_on=goal.completed_at.astimezone(tz).date() if goal.completed_at else None,
        progress=out.progress,
        expected_progress=out.expected_progress,
        pace_gap=out.pace_gap,
        progress_label=out.progress_label,
        unit=goal.unit,
        cadence=goal.cadence,
        cadence_target=goal.cadence_target,
        min_daily_value=goal.min_daily_value,
    )


@router.get("/calendar", response_model=CalendarOut)
def get_calendar(db: DbDep, user: UserDep, start: FromQuery, end: ToQuery) -> CalendarOut:
    start, end = calendar_range(start, end)
    tz = ZoneInfo(user.timezone)
    groups = GroupRepo(db, user.id).list_all()  # archived groups stay off the calendar
    repo = GoalRepo(db, user.id)
    goals = repo.list_overlapping([g.id for g in groups], start, end)
    entries = repo.entries_by_goal([g.id for g in goals])
    outs = {o.id: o for o in goal_outs(db, user, goals, entries)}
    checkins = [c.checkin_date for c in CheckinRepo(db, user.id).list_range(start, end)]
    # Local midnight to local midnight, so each note lands on the day the user wrote it.
    written = ArtefactRepo(db, user.id).created_between(
        datetime.combine(start, time.min, tz),
        datetime.combine(end + timedelta(days=1), time.min, tz),
    )
    return build_calendar(
        [_data(g, outs[g.id], tz) for g in goals],
        entries,
        checkins,
        start,
        end,
        user_today(user.timezone),
        artefacts_created=[
            ArtefactCreatedOut(
                date=a.created_at.astimezone(tz).date(),
                artefact_id=a.id,
                title=a.title,
                goal_id=a.goal_id,
            )
            for a in written
        ],
    )
