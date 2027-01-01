"""Rules for nesting goals (subtasks). Pure: no database access."""

from app.core.errors import ValidationAppError, field_error

#: A goal directly in its group is depth 0, so this allows five levels in total.
MAX_GOAL_DEPTH = 4


def parent_error(msg: str) -> ValidationAppError:
    return field_error("Invalid goal", "parent_goal_id", msg)


def check_depth(parent_depth: int, subtree_height: int) -> None:
    """A subtree `subtree_height` levels tall, placed under `parent_depth`, must fit the limit."""
    if parent_depth + 1 + subtree_height > MAX_GOAL_DEPTH:
        raise parent_error(f"Subtasks can be nested at most {MAX_GOAL_DEPTH + 1} levels deep")
