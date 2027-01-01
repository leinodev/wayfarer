"""Goal statuses with reasons and history, automatic blocking by `blocks` links, and progress
rolled up from subtasks."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Goal, GoalGroup, GoalKind, GoalStatus, LinkKind, User
from tests.factories import make_goal, make_group, make_link


@pytest.fixture
def group(db: Session, user: User) -> GoalGroup:
    return make_group(db, user, name="Work")


def goal(db: Session, user: User, group: GoalGroup, title: str, **kw: Any) -> Goal:
    return make_goal(db, user, group, title=title, kind=GoalKind.MILESTONE, **kw)


def get(client: TestClient, g: Goal) -> Any:
    r = client.get(f"/api/goals/{g.id}")
    assert r.status_code == 200, r.text
    return r.json()


def patch(client: TestClient, g: Goal, **body: Any) -> Any:
    return client.patch(f"/api/goals/{g.id}", json=body)


def block(client: TestClient, blocker: Goal, blocked: Goal) -> str:
    r = client.post(
        f"/api/goals/{blocker.id}/links",
        json={"target_goal_id": str(blocked.id), "kind": "blocks"},
    )
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def error(r: Any) -> tuple[str, str]:
    assert r.status_code == 422, r.text
    detail = r.json()["error"]["details"][0]
    return detail["loc"][-1], detail["msg"]


# --- statuses, reasons, history -----------------------------------------------------------------


class TestStatuses:
    @pytest.mark.parametrize("status", ["blocked", "cancelled", "failed"])
    def test_blocking_cancelling_or_failing_needs_a_reason(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup, status: str
    ) -> None:
        g = goal(db, user, group, "Launch")
        assert error(patch(auth_client, g, status=status)) == ("status_comment", "Say why")
        assert error(patch(auth_client, g, status=status, status_comment="   "))[0] == (
            "status_comment"
        )
        r = patch(auth_client, g, status=status, status_comment="Vendor dropped")
        assert r.status_code == 200, r.text
        out = r.json()
        assert (out["status"], out["status_note"], out["blocked_by_links"]) == (
            status,
            "Vendor dropped",
            False,
        )
        [change] = out["status_history"]
        assert change | {"created_at": None, "id": None} == {
            "id": None,
            "created_at": None,
            "from_status": "active",
            "to_status": status,
            "comment": "Vendor dropped",
            "automatic": False,
        }

    def test_other_changes_take_an_optional_reason(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        g = goal(db, user, group, "Launch")
        assert patch(auth_client, g, status="paused").json()["status_note"] is None
        out = patch(auth_client, g, status="completed", status_comment="Shipped").json()
        assert (out["status"], out["status_note"]) == ("completed", "Shipped")
        assert out["completed_at"] is not None
        out = patch(auth_client, g, status="active").json()
        assert out["completed_at"] is None
        assert [c["to_status"] for c in out["status_history"]] == ["active", "completed", "paused"]

    def test_a_reason_is_at_most_500_characters(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        g = goal(db, user, group, "Launch")
        r = patch(auth_client, g, status="failed", status_comment="x" * 501)
        assert error(r)[0] == "status_comment"

    def test_a_new_reason_on_the_same_status_is_kept(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        g = goal(db, user, group, "Launch")
        patch(auth_client, g, status="blocked", status_comment="Waiting for landlord")
        out = patch(auth_client, g, status="blocked", status_comment="Landlord replied, now bank")
        assert out.json()["status_note"] == "Landlord replied, now bank"
        assert len(out.json()["status_history"]) == 2

    def test_abandoned_is_gone(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        g = goal(db, user, group, "Launch")
        assert patch(auth_client, g, status="abandoned").status_code == 422


# --- automatic blocking -------------------------------------------------------------------------


class TestBlocking:
    def test_a_blocks_link_blocks_the_goal(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        visa, trip = goal(db, user, group, "Get visa"), goal(db, user, group, "Trip")
        block(auth_client, visa, trip)
        out = get(auth_client, trip)
        assert (out["status"], out["status_note"], out["blocked_by_links"]) == (
            "blocked",
            "Blocked by Get visa",
            True,
        )
        assert out["status_history"][0]["automatic"] is True

    @pytest.mark.parametrize("how", ["complete", "cancel", "fail", "unlink", "delete"])
    def test_it_comes_back_when_the_blocker_is_gone(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup, how: str
    ) -> None:
        visa = goal(db, user, group, "Get visa")
        trip = goal(db, user, group, "Trip", status=GoalStatus.PAUSED)
        link_id = block(auth_client, visa, trip)
        assert get(auth_client, trip)["status"] == "blocked"
        if how == "complete":
            patch(auth_client, visa, status="completed")
        elif how == "cancel":
            patch(auth_client, visa, status="cancelled", status_comment="Not needed")
        elif how == "fail":
            patch(auth_client, visa, status="failed", status_comment="Refused")
        elif how == "unlink":
            assert auth_client.delete(f"/api/goals/{trip.id}/links/{link_id}").status_code == 204
        else:
            assert auth_client.delete(f"/api/goals/{visa.id}").status_code == 204
        out = get(auth_client, trip)
        assert (out["status"], out["status_note"], out["blocked_by_links"]) == (
            "paused",
            "No longer blocked",
            False,
        )
        assert [c["automatic"] for c in out["status_history"][:2]] == [True, True]

    def test_reopening_a_blocker_blocks_again(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        visa, trip = goal(db, user, group, "Get visa"), goal(db, user, group, "Trip")
        block(auth_client, visa, trip)
        patch(auth_client, visa, status="completed")
        assert get(auth_client, trip)["status"] == "active"
        patch(auth_client, visa, status="active")
        assert get(auth_client, trip)["status"] == "blocked"

    def test_two_blockers_keep_it_blocked_until_both_close(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        visa = goal(db, user, group, "Get visa", priority=1)
        money = goal(db, user, group, "Save money", priority=2)
        trip = goal(db, user, group, "Trip")
        block(auth_client, visa, trip)
        block(auth_client, money, trip)
        assert get(auth_client, trip)["status_note"] == "Blocked by Get visa and 1 more"
        patch(auth_client, visa, status="completed")
        out = get(auth_client, trip)
        assert (out["status"], out["status_note"]) == ("blocked", "Blocked by Save money")
        patch(auth_client, money, status="completed")
        assert get(auth_client, trip)["status"] == "active"

    def test_it_cannot_be_reopened_while_still_blocked(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        visa, trip = goal(db, user, group, "Get visa"), goal(db, user, group, "Trip")
        block(auth_client, visa, trip)
        assert error(patch(auth_client, trip, status="active")) == (
            "status",
            "Still blocked by Get visa",
        )
        assert error(patch(auth_client, trip, status="paused"))[0] == "status"

    def test_it_can_still_be_closed_and_then_stays_closed(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        visa, trip = goal(db, user, group, "Get visa"), goal(db, user, group, "Trip")
        block(auth_client, visa, trip)
        out = patch(auth_client, trip, status="cancelled", status_comment="Plans changed").json()
        assert (out["status"], out["blocked_by_links"]) == ("cancelled", False)
        patch(auth_client, visa, status="completed")
        patch(auth_client, visa, status="active")
        assert get(auth_client, trip)["status"] == "cancelled"

    def test_a_manual_block_is_never_lifted_automatically(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        visa, trip = goal(db, user, group, "Get visa"), goal(db, user, group, "Trip")
        patch(auth_client, trip, status="blocked", status_comment="Waiting for passport photos")
        link_id = block(auth_client, visa, trip)
        patch(auth_client, visa, status="completed")
        auth_client.delete(f"/api/goals/{trip.id}/links/{link_id}")
        out = get(auth_client, trip)
        assert (out["status"], out["status_note"]) == ("blocked", "Waiting for passport photos")

    def test_a_closed_goal_is_not_blocked_by_a_new_link(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        visa = goal(db, user, group, "Get visa")
        trip = goal(db, user, group, "Trip", status=GoalStatus.COMPLETED)
        block(auth_client, visa, trip)
        assert get(auth_client, trip)["status"] == "completed"

    def test_other_kinds_of_link_do_not_block(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a, b = goal(db, user, group, "A"), goal(db, user, group, "B")
        r = auth_client.post(
            f"/api/goals/{a.id}/links", json={"target_goal_id": str(b.id), "kind": "leads_to"}
        )
        assert r.status_code == 201
        assert get(auth_client, b)["status"] == "active"

    def test_sync_only_sees_the_users_own_goals(
        self, auth_client: TestClient, db: Session, user: User, other_user: User, group: GoalGroup
    ) -> None:
        mine = goal(db, user, group, "Mine")
        theirs = make_goal(db, other_user, title="Theirs", kind=GoalKind.MILESTONE)
        make_link(db, theirs, mine, LinkKind.BLOCKS)  # planted directly, never through the API
        visa = goal(db, user, group, "Get visa")
        block(auth_client, visa, mine)
        patch(auth_client, visa, status="completed")
        assert get(auth_client, mine)["status"] == "active"


# --- progress from subtasks ---------------------------------------------------------------------


def test_a_parent_shows_the_average_of_its_subtasks(
    auth_client: TestClient, db: Session, user: User, group: GoalGroup
) -> None:
    a = goal(db, user, group, "Ship app", manual_progress=90)
    kids = [goal(db, user, group, f"A{i}", parent_goal_id=a.id) for i in (1, 2, 3)]
    patch(auth_client, kids[1], manual_progress=30)
    out = get(auth_client, a)
    assert out["progress"] == pytest.approx(0.1)
    assert (out["progress_source"], out["subtasks_counted"], out["own_progress"]) == (
        "subtasks",
        3,
        pytest.approx(0.9),
    )
    assert out["progress_label"] == "From 3 subtasks"
    assert out["expected_progress"] is None and out["pace_gap"] is None

    patch(auth_client, kids[2], status="completed")
    assert get(auth_client, a)["progress"] == pytest.approx(1.3 / 3)
    listed = {g["id"]: g for g in auth_client.get("/api/goals").json()}
    assert listed[str(a.id)]["progress"] == pytest.approx(1.3 / 3)

    patch(auth_client, kids[1], status="failed", status_comment="Vendor dropped")
    assert get(auth_client, a)["progress"] == pytest.approx(0.5)


def test_progress_rolls_up_through_nested_subtasks(
    auth_client: TestClient, db: Session, user: User, group: GoalGroup
) -> None:
    a = goal(db, user, group, "A")
    a1 = goal(db, user, group, "A1", parent_goal_id=a.id)
    goal(db, user, group, "A2", parent_goal_id=a.id)
    goal(db, user, group, "A11", parent_goal_id=a1.id, status=GoalStatus.COMPLETED)
    goal(db, user, group, "A12", parent_goal_id=a1.id)
    detail = get(auth_client, a)
    assert detail["progress"] == pytest.approx(0.25)
    [child_a1] = [c for c in detail["children"] if c["title"] == "A1"]
    assert child_a1["progress"] == pytest.approx(0.5)


def test_a_goal_without_subtasks_keeps_its_own_progress(
    auth_client: TestClient, db: Session, user: User, group: GoalGroup
) -> None:
    g = goal(db, user, group, "Solo", manual_progress=40)
    out = get(auth_client, g)
    assert (out["progress"], out["progress_source"], out["subtasks_counted"]) == (0.4, "own", 0)


# --- cancelling a goal cancels its open subtasks -------------------------------------------------


class TestCancelCascade:
    def test_cancelling_a_goal_cancels_its_open_subtasks_at_any_depth(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = goal(db, user, group, "Ship app")
        a1 = goal(db, user, group, "A1", parent_goal_id=a.id)
        a2 = goal(db, user, group, "A2", parent_goal_id=a.id, status=GoalStatus.PAUSED)
        done = goal(db, user, group, "A3", parent_goal_id=a.id, status=GoalStatus.COMPLETED)
        a11 = goal(db, user, group, "A11", parent_goal_id=a1.id)
        under_done = goal(db, user, group, "A31", parent_goal_id=done.id)
        r = patch(auth_client, a, status="cancelled", status_comment="Plans changed")
        assert r.status_code == 200, r.text
        for g in (a1, a2, a11, under_done):
            out = get(auth_client, g)
            assert (out["status"], out["status_note"]) == (
                "cancelled",
                "Cancelled with Ship app: Plans changed",
            ), g.title
            assert out["status_history"][0]["automatic"] is True
        assert get(auth_client, done)["status"] == "completed"

    def test_reopening_brings_back_what_the_cancel_took(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = goal(db, user, group, "Ship app")
        a1 = goal(db, user, group, "A1", parent_goal_id=a.id)
        a2 = goal(db, user, group, "A2", parent_goal_id=a.id, status=GoalStatus.PAUSED)
        mine = goal(db, user, group, "A3", parent_goal_id=a.id)
        patch(auth_client, mine, status="cancelled", status_comment="Not needed")
        patch(auth_client, a, status="cancelled", status_comment="Plans changed")
        patch(auth_client, a, status="active")
        assert get(auth_client, a1)["status"] == "active"
        assert get(auth_client, a2)["status"] == "paused"
        out = get(auth_client, a1)
        assert out["status_note"] is None
        assert out["status_history"][0]["comment"] == "Reopened with Ship app"
        assert get(auth_client, mine)["status"] == "cancelled"  # cancelled by hand, stays

    def test_a_subtask_changed_by_hand_meanwhile_is_left_alone(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = goal(db, user, group, "Ship app")
        a1 = goal(db, user, group, "A1", parent_goal_id=a.id)
        patch(auth_client, a, status="cancelled", status_comment="Plans changed")
        patch(auth_client, a1, status="failed", status_comment="Tried anyway")
        patch(auth_client, a, status="active")
        assert get(auth_client, a1)["status"] == "failed"

    def test_a_link_blocked_subtask_comes_back_blocked(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = goal(db, user, group, "Ship app")
        a1 = goal(db, user, group, "A1", parent_goal_id=a.id)
        visa = goal(db, user, group, "Get visa")
        block(auth_client, visa, a1)
        patch(auth_client, a, status="cancelled", status_comment="Plans changed")
        assert get(auth_client, a1)["status"] == "cancelled"
        patch(auth_client, a, status="active")
        out = get(auth_client, a1)
        assert (out["status"], out["status_note"]) == ("blocked", "Blocked by Get visa")

    def test_cancelled_subtasks_stop_blocking_their_goals(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = goal(db, user, group, "Ship app")
        a1 = goal(db, user, group, "A1", parent_goal_id=a.id)
        other = goal(db, user, group, "Launch party")
        block(auth_client, a1, other)
        assert get(auth_client, other)["status"] == "blocked"
        patch(auth_client, a, status="cancelled", status_comment="Plans changed")
        assert get(auth_client, other)["status"] == "active"


# --- every status passes down to the open subtasks ------------------------------------------------


class TestInheritedStatuses:
    @pytest.mark.parametrize(
        ("status", "comment", "note"),
        [
            ("paused", None, "Paused with Ship app"),
            ("blocked", "Waiting on the bank", "Blocked with Ship app: Waiting on the bank"),
            ("completed", None, "Completed with Ship app"),
            ("failed", "Missed the window", "Failed with Ship app: Missed the window"),
        ],
    )
    def test_subtasks_take_the_goals_status_and_come_back_when_it_is_active(
        self,
        auth_client: TestClient,
        db: Session,
        user: User,
        group: GoalGroup,
        status: str,
        comment: str | None,
        note: str,
    ) -> None:
        a = goal(db, user, group, "Ship app")
        a1 = goal(db, user, group, "A1", parent_goal_id=a.id)
        a2 = goal(db, user, group, "A2", parent_goal_id=a.id, status=GoalStatus.PAUSED)
        a11 = goal(db, user, group, "A11", parent_goal_id=a1.id)
        done = goal(db, user, group, "A3", parent_goal_id=a.id, status=GoalStatus.COMPLETED)
        body = {"status": status} | ({"status_comment": comment} if comment else {})
        assert patch(auth_client, a, **body).status_code == 200
        for g in (a1, a2, a11):
            out = get(auth_client, g)
            assert (out["status"], out["status_note"]) == (status, note), g.title
            assert out["status_history"][0]["automatic"] is True
        assert get(auth_client, done)["status"] == "completed"

        patch(auth_client, a, status="active")
        assert get(auth_client, a1)["status"] == "active"
        assert get(auth_client, a2)["status"] == "paused"
        assert get(auth_client, a11)["status"] == "active"
        assert get(auth_client, done)["status"] == "completed"

    def test_subtasks_follow_the_goal_from_one_status_to_the_next(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = goal(db, user, group, "Ship app")
        a1 = goal(db, user, group, "A1", parent_goal_id=a.id)
        a2 = goal(db, user, group, "A2", parent_goal_id=a.id, status=GoalStatus.PAUSED)
        patch(auth_client, a, status="paused")
        patch(auth_client, a, status="cancelled", status_comment="Plans changed")
        assert get(auth_client, a1)["status_note"] == "Cancelled with Ship app: Plans changed"
        patch(auth_client, a, status="failed", status_comment="Too late")
        assert [get(auth_client, g)["status"] for g in (a1, a2)] == ["failed", "failed"]
        patch(auth_client, a, status="active")
        assert [get(auth_client, g)["status"] for g in (a1, a2)] == ["active", "paused"]

    def test_completing_a_goal_completes_its_open_subtasks(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = goal(db, user, group, "Ship app")
        a1 = goal(db, user, group, "A1", parent_goal_id=a.id)
        patch(auth_client, a, status="completed")
        out = get(auth_client, a1)
        assert out["status"] == "completed" and out["completed_at"] is not None
        assert get(auth_client, a)["progress"] == 1.0

    def test_a_goal_blocked_by_a_link_blocks_its_subtasks_until_the_blocker_is_done(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = goal(db, user, group, "Ship app")
        a1 = goal(db, user, group, "A1", parent_goal_id=a.id)
        a2 = goal(db, user, group, "A2", parent_goal_id=a.id, status=GoalStatus.PAUSED)
        visa = goal(db, user, group, "Get visa")
        block(auth_client, visa, a)
        out = get(auth_client, a1)
        assert (out["status"], out["status_note"]) == (
            "blocked",
            "Blocked with Ship app: Blocked by Get visa",
        )
        assert get(auth_client, a2)["status"] == "blocked"
        patch(auth_client, visa, status="completed")
        assert get(auth_client, a)["status"] == "active"
        assert [get(auth_client, g)["status"] for g in (a1, a2)] == ["active", "paused"]

    def test_a_subtask_with_its_own_blocker_is_blocked_again_when_it_comes_back(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = goal(db, user, group, "Ship app")
        a1 = goal(db, user, group, "A1", parent_goal_id=a.id)
        visa = goal(db, user, group, "Get visa")
        block(auth_client, visa, a1)
        patch(auth_client, a, status="paused")
        assert get(auth_client, a1)["status_note"] == "Paused with Ship app"
        patch(auth_client, a, status="active")
        out = get(auth_client, a1)
        assert (out["status"], out["status_note"]) == ("blocked", "Blocked by Get visa")
        patch(auth_client, visa, status="completed")
        assert get(auth_client, a1)["status"] == "active"

    def test_nested_statuses_come_back_level_by_level(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = goal(db, user, group, "Ship app")
        x = goal(db, user, group, "Backend", parent_goal_id=a.id)
        x1 = goal(db, user, group, "API", parent_goal_id=x.id)
        patch(auth_client, x, status="paused")
        assert get(auth_client, x1)["status_note"] == "Paused with Backend"
        patch(auth_client, a, status="cancelled", status_comment="Plans changed")
        assert [get(auth_client, g)["status"] for g in (x, x1)] == ["cancelled", "cancelled"]
        patch(auth_client, a, status="active")
        assert get(auth_client, x)["status"] == "paused"
        out = get(auth_client, x1)
        assert (out["status"], out["status_note"]) == ("paused", "Paused with Backend")
        patch(auth_client, x, status="active")
        assert get(auth_client, x1)["status"] == "active"

    def test_a_subtask_closed_under_a_closed_subtask_stays_as_it_is(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = goal(db, user, group, "Ship app")
        x = goal(db, user, group, "Backend", parent_goal_id=a.id)
        x1 = goal(db, user, group, "API", parent_goal_id=x.id)
        patch(auth_client, x, status="completed")
        assert get(auth_client, x1)["status"] == "completed"
        patch(auth_client, a, status="cancelled", status_comment="Plans changed")
        assert [get(auth_client, g)["status"] for g in (x, x1)] == ["completed", "completed"]

    def test_a_subtask_gets_its_own_reason_back(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = goal(db, user, group, "Ship app")
        a1 = goal(db, user, group, "A1", parent_goal_id=a.id)
        patch(auth_client, a1, status="blocked", status_comment="Waiting on the bank")
        patch(auth_client, a, status="cancelled", status_comment="Plans changed")
        patch(auth_client, a, status="active")
        out = get(auth_client, a1)
        assert (out["status"], out["status_note"]) == ("blocked", "Waiting on the bank")
