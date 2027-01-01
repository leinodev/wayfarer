"""Rules for goal statuses. Pure: no database access."""

from app.models import OPEN_STATUSES, GoalStatus

MAX_COMMENT = 500
_NEEDS_REASON = frozenset({GoalStatus.BLOCKED, GoalStatus.CANCELLED, GoalStatus.FAILED})


def needs_comment(status: GoalStatus) -> bool:
    """Blocking, cancelling or failing a goal by hand needs a reason."""
    return status in _NEEDS_REASON


def is_open_blocker(status: GoalStatus) -> bool:
    """A goal blocks the goals it's linked to until it is completed, cancelled or failed."""
    return status in OPEN_STATUSES


def block_reason(titles: list[str]) -> str:
    """`titles` are the open blockers, most important first."""
    first = titles[0]
    return f"Blocked by {first}" + (f" and {len(titles) - 1} more" if len(titles) > 1 else "")


def clean_comment(comment: str | None) -> str | None:
    text = (comment or "").strip()
    return text or None
