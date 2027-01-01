"""Goal templates: JSON files in ./templates, validated on load, applied through the goal service.

A template is one topic with goals, habits and subtasks. Dates are relative to the day it is
applied ("start_in_days", "deadline_in_days") so a template never goes stale.
"""

import json
from datetime import timedelta
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.dates import user_today
from app.models import Goal, GoalGroup, User
from app.repositories.groups import GroupRepo
from app.schemas.goal import GoalIn
from app.schemas.group import GroupColor
from app.services.goals import create_goal

Area = Literal["health", "learning", "career", "mind", "creative"]
AREAS: tuple[str, ...] = ("health", "learning", "career", "mind", "creative")
TEMPLATE_DIR = Path(__file__).parent / "templates"


class TemplateGoal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    kind: Literal["target", "habit", "milestone"]
    description: str | None = None
    why: str | None = None
    priority: int = 3
    effort: str | None = None
    unit: str | None = None
    target_value: Decimal | None = None
    cadence: Literal["daily", "weekly", "monthly"] | None = None
    cadence_target: Decimal | None = None
    min_daily_value: Decimal | None = None
    tags: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    start_in_days: int = 0
    deadline_in_days: int | None = None
    children: list["TemplateGoal"] = Field(default_factory=list)

    def goal_fields(self) -> dict[str, Any]:
        """The GoalIn fields, without ids or dates."""
        return self.model_dump(
            exclude={"children", "start_in_days", "deadline_in_days"}, exclude_none=True
        )


class TemplateTopic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    color: GroupColor = "green"
    icon: str = "target"
    description: str | None = None


class TemplateFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    area: Area
    title: str
    summary: str
    topic: TemplateTopic
    goals: list[TemplateGoal] = Field(min_length=1)

    def all_goals(self) -> list[TemplateGoal]:
        out: list[TemplateGoal] = []
        stack = list(reversed(self.goals))
        while stack:
            goal = stack.pop()
            out.append(goal)
            stack.extend(reversed(goal.children))
        return out


@cache
def load_templates() -> tuple[TemplateFile, ...]:
    files = sorted(TEMPLATE_DIR.glob("*.json"))
    return tuple(TemplateFile.model_validate(json.loads(f.read_text())) for f in files)


def template_by_id(template_id: str) -> TemplateFile | None:
    return next((t for t in load_templates() if t.id == template_id), None)


def apply_template(db: Session, user: User, template: TemplateFile) -> list[Goal]:
    """Create the template's topic and goals for the user, through the normal services."""
    today = user_today(user.timezone)
    groups = GroupRepo(db, user.id)
    topic = groups.add(
        GoalGroup(
            name=template.topic.name,
            description=template.topic.description,
            color=template.topic.color,
            icon=template.topic.icon,
            sort_order=groups.next_sort_order(),
        )
    )
    created: list[Goal] = []

    def make(goal: TemplateGoal, parent: Goal | None, order: int) -> None:
        deadline = today + timedelta(days=goal.deadline_in_days) if goal.deadline_in_days else None
        payload = GoalIn(
            group_id=topic.id,
            parent_goal_id=parent.id if parent else None,
            start_date=today + timedelta(days=goal.start_in_days),
            deadline=deadline,
            sort_order=order,
            **goal.goal_fields(),
        )
        made = create_goal(db, user, payload)
        created.append(made)
        for i, child in enumerate(goal.children):
            make(child, made, i)

    for i, goal in enumerate(template.goals):
        make(goal, None, i)
    return created
