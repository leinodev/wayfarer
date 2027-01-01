"""Will targets and milestones make their deadlines at the current pace?"""

import math
from datetime import timedelta

from app.models import GoalKind, GoalStatus
from app.services.insights.frame import AnalysisFrame, GoalMeta
from app.services.insights.types import Insight, InsightKind, Severity, num, plural

#: Recent pace is measured over this many days (or the goal's age, if younger).
PACE_WINDOW = 14
#: A goal younger than this isn't called "stalled" yet.
STALL_MIN_AGE = 7
#: Missing a deadline this close is critical.
URGENT_DAYS = 7


def _insight(
    goal: GoalMeta, severity: Severity, title: str, detail: str, **evidence: object
) -> Insight:
    return Insight(
        id=f"forecast:{goal.id}:pace",
        kind=InsightKind.FORECAST,
        severity=severity,
        title=title,
        detail=detail,
        goal_ids=(goal.id,),
        evidence=dict(evidence),
    )


def _target(frame: AnalysisFrame, goal: GoalMeta) -> Insight | None:
    if goal.deadline is None or goal.target_value is None:
        return None
    today = frame.today
    entries = [(d, float(v)) for d, v in frame.entries[goal.id] if d <= today]
    total = sum(v for _, v in entries)
    target = float(goal.target_value)
    if total >= target:
        return None
    remaining = target - total
    unit = f" {goal.unit}" if goal.unit else ""
    days_left = (goal.deadline - today).days
    if days_left < 0:
        return _insight(
            goal,
            Severity.CRITICAL,
            f"{goal.title} is overdue",
            f"The deadline was {goal.deadline:%b %d}. "
            f"You're at {num(total)} of {num(target)}{unit}.",
            remaining=remaining,
            days_left=days_left,
        )
    age = (today - goal.start_date).days + 1
    window = min(PACE_WINDOW, max(age, 1))
    recent = sum(v for d, v in entries if d > today - timedelta(days=window))
    rate = recent / window
    required = remaining / max(days_left, 1)
    if rate == 0:
        if age < STALL_MIN_AGE:
            return None
        return _insight(
            goal,
            Severity.CRITICAL,
            f"No progress on {goal.title} in {plural(window, 'day')}",
            f"At this rate you won't reach {num(target)}{unit} by {goal.deadline:%b %d}. "
            f"Need {num(required)}/day from now.",
            rate=0,
            required=round(required, 2),
            remaining=remaining,
            days_left=days_left,
        )
    finish = today + timedelta(days=math.ceil(remaining / rate))
    evidence = {
        "rate": round(rate, 2),
        "required": round(required, 2),
        "remaining": remaining,
        "days_left": days_left,
        "projected_finish": finish.isoformat(),
    }
    if finish > goal.deadline:
        late = (finish - goal.deadline).days
        return _insight(
            goal,
            Severity.CRITICAL if days_left <= URGENT_DAYS else Severity.WARNING,
            f"{goal.title} will miss its deadline at this pace",
            f"At {num(rate)}/day you'd finish around {finish:%b %d}, {plural(late, 'day')} late. "
            f"Need {num(required)}/day to make {goal.deadline:%b %d}.",
            **evidence,
        )
    early = (goal.deadline - finish).days
    return _insight(
        goal,
        Severity.POSITIVE,
        f"{goal.title} is on track",
        f"At {num(rate)}/day you'll finish around {finish:%b %d}, "
        f"{plural(early, 'day')} before the deadline.",
        **evidence,
    )


def _milestone(frame: AnalysisFrame, goal: GoalMeta) -> Insight | None:
    if goal.deadline is None:
        return None
    done = len([d for d in frame.step_dates[goal.id] if d <= frame.today])
    remaining = goal.steps_total - done
    if remaining <= 0:
        return None
    days_left = (goal.deadline - frame.today).days
    if days_left < 0:
        return _insight(
            goal,
            Severity.CRITICAL,
            f"{goal.title} is overdue",
            f"The deadline was {goal.deadline:%b %d} and {plural(remaining, 'step')} are left.",
            remaining=remaining,
            days_left=days_left,
        )
    age = (frame.today - goal.start_date).days + 1
    rate = done / age
    if rate * max(days_left, 1) >= remaining:
        return None
    pace = (
        f"You've been finishing about one step every {plural(round(1 / rate), 'day')}."
        if rate
        else "No steps are done yet."
    )
    return _insight(
        goal,
        Severity.CRITICAL if days_left <= URGENT_DAYS else Severity.WARNING,
        f"{goal.title} needs a faster pace",
        f"{plural(remaining, 'step')} left with {plural(days_left, 'day')} to go. {pace}",
        remaining=remaining,
        days_left=days_left,
        rate=round(rate, 3),
    )


def analyze(frame: AnalysisFrame) -> list[Insight]:
    out = []
    for goal in frame.non_habits():
        if goal.status != GoalStatus.ACTIVE or goal.deadline is None:
            continue
        if goal.kind == GoalKind.TARGET and goal.target_value:
            insight = _target(frame, goal)
        elif goal.kind == GoalKind.MILESTONE and goal.steps_total:
            insight = _milestone(frame, goal)
        else:
            insight = None
        if insight:
            out.append(insight)
    return out
