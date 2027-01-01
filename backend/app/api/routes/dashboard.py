import uuid
from zoneinfo import ZoneInfo

from fastapi import APIRouter

from app.api.deps import DbDep, UserDep
from app.core.dates import user_today
from app.core.errors import ValidationAppError
from app.models import GoalKind
from app.repositories.goals import GoalRepo
from app.repositories.groups import GroupRepo
from app.schemas.dashboard import BurnupOut, CorrelationMatrix, DashboardOut
from app.schemas.insight import WindowDays
from app.services import dashboard
from app.services.insights.correlations import correlation_matrix
from app.services.insights.frame import build_frame

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardOut)
def get_dashboard(
    db: DbDep, user: UserDep, days: WindowDays = 90, group_id: uuid.UUID | None = None
) -> DashboardOut:
    if group_id is not None:
        GroupRepo(db, user.id).get(group_id)
    frame = build_frame(db, user, days, group_id)
    labels, matrix, counts = correlation_matrix(frame)
    return DashboardOut.model_validate(
        {
            "window_days": days,
            "summary": dashboard.summary(frame),
            "activity": dashboard.activity(frame),
            "habits": dashboard.habit_periods(frame),
            "weekday": dashboard.weekday_profile(frame),
            "correlations": CorrelationMatrix(labels=labels, matrix=matrix, n=counts),
            "checkins": dashboard.checkin_series(frame),
        }
    )


@router.get("/burnup/{goal_id}", response_model=BurnupOut)
def get_burnup(goal_id: uuid.UUID, db: DbDep, user: UserDep) -> BurnupOut:
    repo = GoalRepo(db, user.id)
    goal = repo.get_with_steps(goal_id)
    if goal.kind == GoalKind.HABIT:
        raise ValidationAppError(
            "Invalid request",
            details=[
                {
                    "loc": ["path", "goal_id"],
                    "msg": "Burn-up charts are for targets and milestones",
                    "type": "value_error",
                }
            ],
        )
    tz = ZoneInfo(user.timezone)
    steps = [s.done_at.astimezone(tz).date() for s in goal.steps if s.done_at]
    total = len(goal.steps) if goal.kind == GoalKind.MILESTONE else float(goal.target_value or 0)
    return BurnupOut.model_validate(
        {
            "goal_id": goal.id,
            "kind": goal.kind,
            "unit": "steps" if goal.kind == GoalKind.MILESTONE else goal.unit,
            "target": total,
            "deadline": goal.deadline,
            "points": dashboard.burnup(
                kind=goal.kind,
                start=goal.start_date,
                deadline=goal.deadline,
                target=goal.target_value,
                entries=repo.entries_by_goal([goal.id]).get(goal.id, []),
                step_dates=steps,
                steps_total=len(goal.steps),
                today=user_today(user.timezone),
            ),
        }
    )
