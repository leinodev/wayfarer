import uuid

from fastapi import APIRouter

from app.api.deps import DbDep, UserDep
from app.billing import service as billing
from app.repositories.goals import GoalRepo
from app.repositories.groups import GroupRepo
from app.schemas.insight import InsightOut, InsightsOut, LockedInsightOut, WindowDays
from app.services.insights.engine import generate_insights
from app.services.insights.frame import build_frame
from app.services.insights.locked import locked_for

router = APIRouter(tags=["insights"])


@router.get("/insights", response_model=InsightsOut)
def get_insights(
    db: DbDep,
    user: UserDep,
    days: WindowDays = 90,
    group_id: uuid.UUID | None = None,
    goal_id: uuid.UUID | None = None,
) -> InsightsOut:
    if group_id is not None:
        GroupRepo(db, user.id).get(group_id)
    if goal_id is not None:
        GoalRepo(db, user.id).get(goal_id)
    window, limited = billing.history_cap(db, user, days)
    frame = build_frame(db, user, window, group_id)
    return InsightsOut(
        window_days=window,
        history_limit_days=limited,
        logged_days=frame.meta["logged_days"],
        checkin_days=frame.meta["checkin_days"],
        insights=[InsightOut.from_insight(i) for i in generate_insights(frame, goal_id)],
        locked=[LockedInsightOut.model_validate(item) for item in locked_for(frame)],
    )
