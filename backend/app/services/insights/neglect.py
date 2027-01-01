"""Active goals that nobody has touched in a while."""

from app.models import GoalKind, GoalStatus
from app.services.insights.frame import AnalysisFrame
from app.services.insights.types import Insight, InsightKind, Severity

WARN_DAYS = 10
CRITICAL_DAYS = 21
#: Only high-priority goals (1-2) escalate to critical.
CRITICAL_MAX_PRIORITY = 2


def analyze(frame: AnalysisFrame) -> list[Insight]:
    out = []
    for goal in frame.non_habits():
        if goal.status != GoalStatus.ACTIVE:
            continue
        entries = [(d, v) for d, v in frame.entries[goal.id] if d <= frame.today]
        steps = [d for d in frame.step_dates[goal.id] if d <= frame.today]
        if (
            goal.kind == GoalKind.TARGET
            and goal.target_value
            and sum(v for _, v in entries) >= goal.target_value
        ):
            continue
        if goal.kind == GoalKind.MILESTONE and goal.steps_total and len(steps) >= goal.steps_total:
            continue
        last = max([d for d, v in entries if v > 0] + steps, default=None)
        idle = (frame.today - (last or goal.start_date)).days
        if idle < WARN_DAYS:
            continue
        critical = idle >= CRITICAL_DAYS and goal.priority <= CRITICAL_MAX_PRIORITY
        since = f"since {last:%b %d}" if last else "since you created it"
        out.append(
            Insight(
                id=f"neglect:{goal.id}:idle",
                kind=InsightKind.NEGLECT,
                severity=Severity.CRITICAL if critical else Severity.WARNING,
                title=f"{goal.title}: untouched for {idle} days",
                detail=(
                    f"Nothing logged {since}. Take one small step, or pause the goal if it's "
                    "not a priority right now."
                ),
                goal_ids=(goal.id,),
                evidence={"idle_days": idle, "last_activity": last.isoformat() if last else None},
            )
        )
    return out
