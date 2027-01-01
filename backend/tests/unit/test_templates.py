"""Goal templates ship as data files; every one must load and pass the normal goal rules."""

import uuid

from app.onboarding.templates import AREAS, TemplateGoal, load_templates
from app.schemas.goal import GoalIn


def _walk(goals: list[TemplateGoal]) -> list[TemplateGoal]:
    out: list[TemplateGoal] = []
    for goal in goals:
        out += [goal, *_walk(goal.children)]
    return out


def test_the_curated_set_loads() -> None:
    templates = load_templates()
    ids = [t.id for t in templates]
    assert len(ids) == len(set(ids)) >= 8
    assert {"half-marathon", "sleep-better", "learn-a-language", "ship-side-project"} <= set(ids)
    assert {t.area for t in templates} == set(AREAS)


def test_every_template_goal_is_a_valid_goal() -> None:
    for template in load_templates():
        goals = _walk(template.goals)
        assert goals, template.id
        for goal in goals:
            GoalIn(group_id=uuid.uuid4(), **goal.goal_fields())  # raises if invalid


def test_templates_have_a_habit_or_a_target_to_log_on_day_one() -> None:
    for template in load_templates():
        kinds = {g.kind for g in _walk(template.goals)}
        assert kinds & {"habit", "target"}, template.id
