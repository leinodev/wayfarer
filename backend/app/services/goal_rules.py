"""Kind-dependent goal validation shared by create and update. Pure: no database access."""

from datetime import date
from decimal import Decimal
from typing import Any

from app.core.errors import ValidationAppError, field_detail
from app.models import Cadence, GoalKind

MAX_TAGS = 10
MAX_TAG_LENGTH = 30
_MAX_DAYS_PER_PERIOD = {Cadence.DAILY: 1, Cadence.WEEKLY: 7, Cadence.MONTHLY: 31}
_REQUIRED = ("title", "kind", "priority")
# Fields that only make sense for one kind; cleared for the others so stale values never leak.
_KIND_FIELDS = {
    GoalKind.TARGET: {"target_value"},
    GoalKind.HABIT: {"cadence", "cadence_target", "min_daily_value"},
    GoalKind.MILESTONE: {"manual_progress"},
}


def _normalize_tags(tags: list[str] | None) -> list[str]:
    seen: list[str] = []
    for tag in tags or []:
        clean = tag.strip().lower()
        if clean and clean not in seen:
            seen.append(clean)
    return seen


def normalize_goal(data: dict[str, Any], today: date) -> dict[str, Any]:
    """Validate and normalize a full set of goal fields. Raises ValidationAppError with all
    field errors at once."""
    out = dict(data)
    errors = [field_detail(f, "This field is required") for f in _REQUIRED if out.get(f) is None]
    kind = out.get("kind")

    for other_kind, fields in _KIND_FIELDS.items():
        if other_kind != kind:
            for field in fields:
                out[field] = None

    if kind == GoalKind.TARGET:
        value = out.get("target_value")
        if value is None or value <= 0:
            errors.append(field_detail("target_value", "Set how much you want to reach"))
    elif kind == GoalKind.HABIT:
        cadence = out.get("cadence")
        if cadence is None:
            errors.append(field_detail("cadence", "Choose how often (daily, weekly or monthly)"))
        else:
            target = Decimal(1) if cadence == Cadence.DAILY else out.get("cadence_target")
            target = Decimal(1) if target is None else Decimal(target)
            limit = _MAX_DAYS_PER_PERIOD[cadence]
            if target != target.to_integral_value() or not 1 <= target <= limit:
                errors.append(
                    field_detail("cadence_target", f"Use a whole number from 1 to {limit}")
                )
            out["cadence_target"] = target

    out["start_date"] = out.get("start_date") or today
    deadline = out.get("deadline")
    if deadline is not None and deadline < out["start_date"]:
        errors.append(field_detail("deadline", "The deadline can't be before the start date"))

    tags = _normalize_tags(out.get("tags"))
    if len(tags) > MAX_TAGS or any(len(t) > MAX_TAG_LENGTH for t in tags):
        errors.append(
            field_detail("tags", f"Use up to {MAX_TAGS} tags of {MAX_TAG_LENGTH} characters")
        )
    out["tags"] = tags

    if errors:
        raise ValidationAppError("Invalid goal", details=errors)
    return out
