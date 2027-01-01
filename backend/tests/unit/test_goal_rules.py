from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from app.core.errors import ValidationAppError
from app.models import Cadence, GoalKind
from app.services.goal_rules import normalize_goal

TODAY = date(2026, 10, 14)


def base(**kw: Any) -> dict[str, Any]:
    return {"title": "Goal", "kind": GoalKind.MILESTONE, "priority": 3, "tags": []} | kw


def error_fields(data: dict[str, Any]) -> list[str]:
    with pytest.raises(ValidationAppError) as exc:
        normalize_goal(data, TODAY)
    details = exc.value.details
    assert isinstance(details, list)
    return [d["loc"][-1] for d in details]


def test_start_date_defaults_to_today() -> None:
    assert normalize_goal(base(), TODAY)["start_date"] == TODAY


def test_target_requires_positive_value() -> None:
    assert error_fields(base(kind=GoalKind.TARGET)) == ["target_value"]
    assert error_fields(base(kind=GoalKind.TARGET, target_value=Decimal(0))) == ["target_value"]


def test_target_clears_fields_of_other_kinds() -> None:
    out = normalize_goal(
        base(
            kind=GoalKind.TARGET,
            target_value=Decimal(30),
            cadence=Cadence.WEEKLY,
            cadence_target=Decimal(3),
            manual_progress=40,
        ),
        TODAY,
    )
    assert (out["cadence"], out["cadence_target"], out["manual_progress"]) == (None, None, None)
    assert out["target_value"] == Decimal(30)


def test_habit_requires_cadence() -> None:
    assert error_fields(base(kind=GoalKind.HABIT)) == ["cadence"]


def test_daily_habit_target_is_always_one() -> None:
    out = normalize_goal(
        base(kind=GoalKind.HABIT, cadence=Cadence.DAILY, cadence_target=Decimal(5)), TODAY
    )
    assert out["cadence_target"] == Decimal(1)


def test_weekly_habit_defaults_to_once() -> None:
    out = normalize_goal(base(kind=GoalKind.HABIT, cadence=Cadence.WEEKLY), TODAY)
    assert out["cadence_target"] == Decimal(1)


@pytest.mark.parametrize(
    ("cadence", "target"),
    [
        (Cadence.WEEKLY, Decimal(8)),
        (Cadence.WEEKLY, Decimal("2.5")),
        (Cadence.MONTHLY, Decimal(32)),
        (Cadence.WEEKLY, Decimal(0)),
    ],
)
def test_habit_target_must_fit_the_period(cadence: Cadence, target: Decimal) -> None:
    data = base(kind=GoalKind.HABIT, cadence=cadence, cadence_target=target)
    assert error_fields(data) == ["cadence_target"]


def test_habit_clears_target_and_manual_progress() -> None:
    out = normalize_goal(
        base(
            kind=GoalKind.HABIT,
            cadence=Cadence.WEEKLY,
            cadence_target=Decimal(4),
            target_value=Decimal(10),
            manual_progress=20,
        ),
        TODAY,
    )
    assert out["target_value"] is None
    assert out["manual_progress"] is None


def test_milestone_keeps_manual_progress_and_clears_others() -> None:
    out = normalize_goal(
        base(manual_progress=35, target_value=Decimal(9), min_daily_value=Decimal(3)), TODAY
    )
    assert out["manual_progress"] == 35
    assert out["target_value"] is None
    assert out["min_daily_value"] is None


def test_deadline_cannot_precede_start() -> None:
    data = base(start_date=date(2026, 10, 10), deadline=date(2026, 10, 9))
    assert error_fields(data) == ["deadline"]


def test_tags_are_normalized() -> None:
    out = normalize_goal(base(tags=[" Career ", "career", "", "VISA"]), TODAY)
    assert out["tags"] == ["career", "visa"]


def test_too_many_or_too_long_tags_are_rejected() -> None:
    assert error_fields(base(tags=[f"t{i}" for i in range(11)])) == ["tags"]
    assert error_fields(base(tags=["x" * 31])) == ["tags"]


@pytest.mark.parametrize("field", ["title", "kind", "priority"])
def test_required_fields_cannot_be_cleared(field: str) -> None:
    assert error_fields(base(**{field: None})) == [field]


def test_all_errors_are_reported_together() -> None:
    data = base(kind=GoalKind.TARGET, start_date=date(2026, 10, 10), deadline=date(2026, 10, 1))
    assert sorted(error_fields(data)) == ["deadline", "target_value"]
