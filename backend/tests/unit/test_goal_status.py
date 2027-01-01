import pytest

from app.models import CLOSED_STATUSES, OPEN_STATUSES, GoalStatus
from app.services.goal_status import block_reason, clean_comment, is_open_blocker, needs_comment


def test_the_six_statuses() -> None:
    assert [s.value for s in GoalStatus] == [
        "active", "paused", "blocked", "completed", "cancelled", "failed",
    ]  # fmt: skip
    assert {GoalStatus.ACTIVE, GoalStatus.PAUSED, GoalStatus.BLOCKED} == OPEN_STATUSES
    assert {GoalStatus.COMPLETED, GoalStatus.CANCELLED, GoalStatus.FAILED} == CLOSED_STATUSES


@pytest.mark.parametrize("status", list(GoalStatus))
def test_a_reason_is_needed_to_block_cancel_or_fail(status: GoalStatus) -> None:
    expected = status in {GoalStatus.BLOCKED, GoalStatus.CANCELLED, GoalStatus.FAILED}
    assert needs_comment(status) is expected


@pytest.mark.parametrize("status", list(GoalStatus))
def test_only_open_goals_block(status: GoalStatus) -> None:
    assert is_open_blocker(status) is (status in OPEN_STATUSES)


def test_block_reason_names_the_first_blocker() -> None:
    assert block_reason(["Get visa"]) == "Blocked by Get visa"
    assert block_reason(["Get visa", "Save money", "Book"]) == "Blocked by Get visa and 2 more"


def test_comments_are_trimmed_and_blank_means_none() -> None:
    assert clean_comment("  vendor dropped \n") == "vendor dropped"
    assert clean_comment("   ") is None
    assert clean_comment(None) is None
