import uuid
from datetime import date
from zoneinfo import ZoneInfo

from fastapi import APIRouter

from app.api.deps import DbDep, UserDep
from app.api.routes.goals import goal_outs
from app.core.dates import user_today
from app.models import Goal, GoalStatus
from app.repositories.checkins import CheckinRepo
from app.repositories.goals import GoalRepo
from app.repositories.groups import GroupRepo
from app.schemas.checkin import CheckinOut
from app.schemas.today import GroupBrief, ReasonOut, StepBrief, TodayItem, TodayOut, TodaySummary
from app.services.blocking import open_blockers
from app.services.habits import Entry
from app.services.prioritization import GoalContext, SortMode, score_goal, sort_key
from app.services.progress import GoalSnapshot

router = APIRouter(tags=["today"])


def _last_activity(goal: Goal, entries: list[Entry], tz: str) -> date | None:
    days = [d for d, _ in entries]
    days += [s.done_at.astimezone(ZoneInfo(tz)).date() for s in goal.steps if s.done_at]
    return max(days, default=None)


def _blocked_by(titles: list[str]) -> str | None:
    """Name the open blockers, most important first."""
    if not titles:
        return None
    return titles[0] if len(titles) == 1 else f"{titles[0]} and {len(titles) - 1} more"


@router.get("/today", response_model=TodayOut)
def get_today(
    db: DbDep, user: UserDep, sort: SortMode = "urgency", group_id: uuid.UUID | None = None
) -> TodayOut:
    today = user_today(user.timezone)
    group_repo = GroupRepo(db, user.id)
    groups = {g.id: g for g in group_repo.list_all()}  # archived groups are excluded
    if group_id is not None:
        group_repo.get(group_id)

    goal_repo = GoalRepo(db, user.id)
    # Active goals and blocked ones (ranked lower) are listed; a blocker may be in any group.
    listed = [
        g
        for g in goal_repo.list_for_groups(list(groups))
        if g.status in (GoalStatus.ACTIVE, GoalStatus.BLOCKED)
    ]
    goals = [g for g in listed if group_id is None or g.group_id == group_id]
    entries = goal_repo.entries_by_goal([g.id for g in goals])

    scored = []
    blockers = open_blockers(db, user.id, [g.id for g in goals])
    for goal in goals:
        goal_entries = entries.get(goal.id, [])
        ctx = GoalContext(
            snapshot=GoalSnapshot.from_model(goal),
            priority=goal.priority,
            effort=goal.effort,
            blocked_by=_blocked_by(blockers.get(goal.id, [])),
            blocked_note=goal.status_note if goal.status == GoalStatus.BLOCKED else None,
            last_activity=_last_activity(goal, goal_entries, user.timezone),
        )
        result = score_goal(ctx, goal_entries, today)
        if result is not None:
            scored.append((goal, ctx, result))
    scored.sort(key=lambda item: sort_key(sort, item[1], item[2]))

    outs = {o.id: o for o in goal_outs(db, user, [g for g, _, _ in scored], entries)}
    items = []
    for goal, _, result in scored:
        group = groups[goal.group_id]
        logged = next((v for d, v in entries.get(goal.id, []) if d == today), None)
        next_step = next((s for s in goal.steps if s.done_at is None), None)
        items.append(
            TodayItem(
                goal=outs[goal.id],
                group=GroupBrief.model_validate(group),
                score=round(result.score, 4),
                state=result.state,
                reasons=[ReasonOut(text=r.text, tone=r.tone) for r in result.reasons],
                logged_today=float(logged) if logged is not None else None,
                next_step=StepBrief.model_validate(next_step) if next_step else None,
            )
        )

    checkin = CheckinRepo(db, user.id).get_on(today)
    states = [r.state for _, _, r in scored]
    return TodayOut(
        date=today,
        checkin=CheckinOut.model_validate(checkin) if checkin else None,
        items=items,
        summary=TodaySummary(
            urgent=sum(s in ("overdue", "due_soon") for s in states),
            habits_due=states.count("habit_due"),
            habits_done=states.count("habit_done"),
        ),
    )
