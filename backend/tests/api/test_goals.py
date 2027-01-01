from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.dates import user_today
from app.models import Cadence, GoalGroup, GoalKind, GoalStatus, User
from app.services.goal_tree import MAX_GOAL_DEPTH
from tests.factories import make_entry, make_goal, make_group, make_step


@pytest.fixture
def group(db: Session, user: User) -> GoalGroup:
    return make_group(db, user, name="Internship")


def create(client: TestClient, group: GoalGroup, **kw: Any) -> Any:
    payload = {
        "group_id": str(group.id),
        "title": "Apply to internships",
        "kind": "target",
        "target_value": 30,
        "unit": "applications",
    } | kw
    return client.post("/api/goals", json=payload)


class TestCreate:
    def test_target_goal(self, auth_client: TestClient, group: GoalGroup, user: User) -> None:
        r = create(auth_client, group, priority=2, why="Land a summer role")
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["kind"] == "target"
        assert body["target_value"] == 30
        assert body["progress"] == 0
        assert body["progress_label"] == "0 / 30 applications"
        assert body["status"] == "active"
        assert body["start_date"] == user_today(user.timezone).isoformat()
        assert body["why"] == "Land a summer role"

    def test_milestone_with_initial_checklist(
        self, auth_client: TestClient, group: GoalGroup
    ) -> None:
        r = create(
            auth_client,
            group,
            title="Get my visa done",
            kind="milestone",
            target_value=None,
            steps=["Book appointment", "Collect documents", "Attend interview"],
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["progress_label"] == "0 / 3 steps"
        assert [s["title"] for s in body["steps"]] == [
            "Book appointment",
            "Collect documents",
            "Attend interview",
        ]

    def test_weekly_habit(self, auth_client: TestClient, group: GoalGroup) -> None:
        r = create(
            auth_client,
            group,
            title="Workout",
            kind="habit",
            target_value=None,
            cadence="weekly",
            cadence_target=4,
            unit="sessions",
        )
        assert r.status_code == 201, r.text
        assert r.json()["progress_label"] == "0 / 4 this week"
        assert r.json()["cadence_target"] == 4

    def test_kind_rules_return_field_errors(
        self, auth_client: TestClient, group: GoalGroup
    ) -> None:
        r = create(auth_client, group, target_value=None)
        assert r.status_code == 422
        assert r.json()["error"]["details"][0]["loc"] == ["body", "target_value"]

    def test_schema_validation(self, auth_client: TestClient, group: GoalGroup) -> None:
        assert create(auth_client, group, priority=7).status_code == 422
        assert create(auth_client, group, title="").status_code == 422

    def test_group_must_belong_to_user(
        self, auth_client: TestClient, db: Session, other_user: User
    ) -> None:
        assert create(auth_client, make_group(db, other_user)).status_code == 404


class TestRead:
    def test_list_with_filters_and_computed_progress(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        health = make_group(db, user, name="Health")
        apps = make_goal(db, user, group, title="Apply", start_date=date(2026, 1, 1))
        make_entry(db, apps, date(2026, 1, 2), 3)  # 3 / 10
        make_goal(
            db,
            user,
            health,
            title="Workout",
            kind=GoalKind.HABIT,
            cadence=Cadence.WEEKLY,
            cadence_target=4,
        )
        make_goal(db, user, group, title="Old", status=GoalStatus.CANCELLED)

        everything = auth_client.get("/api/goals").json()
        assert {g["title"] for g in everything} == {"Apply", "Workout", "Old"}
        in_group = auth_client.get("/api/goals", params={"group_id": str(group.id)}).json()
        assert {g["title"] for g in in_group} == {"Apply", "Old"}
        habits = auth_client.get("/api/goals", params={"kind": "habit"}).json()
        assert [g["title"] for g in habits] == ["Workout"]
        active = auth_client.get("/api/goals", params={"status": "active"}).json()
        assert {g["title"] for g in active} == {"Apply", "Workout"}
        apply = next(g for g in everything if g["title"] == "Apply")
        assert apply["progress"] == pytest.approx(0.3)
        assert apply["last_entry_date"] == "2026-01-02"

    def test_detail_includes_steps_and_recent_entries(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        goal = make_goal(db, user, group)
        make_step(db, goal, title="First", sort_order=0)
        for i in range(35):
            make_entry(db, goal, date(2026, 1, 1) + timedelta(days=i), 1, note=f"day {i}")
        body = auth_client.get(f"/api/goals/{goal.id}").json()
        assert [s["title"] for s in body["steps"]] == ["First"]
        assert body["steps"][0]["done"] is False
        assert len(body["recent_entries"]) == 30
        assert body["recent_entries"][0] == {
            "entry_date": "2026-02-04",
            "value": 1,
            "note": "day 34",
        }


class TestUpdate:
    def test_partial_update(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        goal = make_goal(db, user, group, deadline=date(2026, 12, 1))
        r = auth_client.patch(f"/api/goals/{goal.id}", json={"priority": 1, "deadline": None})
        assert r.status_code == 200, r.text
        assert (r.json()["priority"], r.json()["deadline"]) == (1, None)
        assert r.json()["title"] == goal.title

    def test_changing_kind_is_revalidated(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        goal = make_goal(db, user, group)
        r = auth_client.patch(f"/api/goals/{goal.id}", json={"kind": "habit"})
        assert r.status_code == 422
        assert r.json()["error"]["details"][0]["loc"] == ["body", "cadence"]
        r = auth_client.patch(f"/api/goals/{goal.id}", json={"kind": "habit", "cadence": "daily"})
        assert r.status_code == 200
        assert r.json()["target_value"] is None

    def test_completion_timestamps(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        goal = make_goal(db, user, group)
        done = auth_client.patch(f"/api/goals/{goal.id}", json={"status": "completed"}).json()
        assert done["completed_at"] is not None
        assert done["progress"] == 1
        again = auth_client.patch(f"/api/goals/{goal.id}", json={"status": "active"}).json()
        assert again["completed_at"] is None

    def test_move_to_another_group(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        goal = make_goal(db, user, group)
        other = make_group(db, user, name="Study")
        r = auth_client.patch(f"/api/goals/{goal.id}", json={"group_id": str(other.id)})
        assert r.json()["group_id"] == str(other.id)


def test_delete_goal(auth_client: TestClient, db: Session, user: User, group: GoalGroup) -> None:
    goal = make_goal(db, user, group)
    assert auth_client.delete(f"/api/goals/{goal.id}").status_code == 204
    assert auth_client.get(f"/api/goals/{goal.id}").status_code == 404


class TestSteps:
    def test_add_toggle_rename_delete(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        goal = make_goal(db, user, group, kind=GoalKind.MILESTONE)
        base = f"/api/goals/{goal.id}/steps"
        first = auth_client.post(base, json={"title": "Book appointment"})
        second = auth_client.post(base, json={"title": "Pay fee"})
        assert first.status_code == 201
        assert second.json()["sort_order"] > first.json()["sort_order"]

        step_url = f"{base}/{first.json()['id']}"
        toggled = auth_client.patch(step_url, json={"done": True}).json()
        assert toggled["done"] is True and toggled["done_at"] is not None
        assert auth_client.get(f"/api/goals/{goal.id}").json()["progress_label"] == "1 / 2 steps"

        renamed = auth_client.patch(step_url, json={"title": "Book embassy slot", "done": False})
        assert renamed.json()["title"] == "Book embassy slot"
        assert renamed.json()["done_at"] is None

        assert auth_client.delete(step_url).status_code == 204
        assert auth_client.get(f"/api/goals/{goal.id}").json()["steps_total"] == 1

    def test_step_must_belong_to_goal(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a, b = make_goal(db, user, group), make_goal(db, user, group)
        step = make_step(db, a)
        r = auth_client.patch(f"/api/goals/{b.id}/steps/{step.id}", json={"done": True})
        assert r.status_code == 404

    def test_step_title_is_required(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        goal = make_goal(db, user, group)
        assert (
            auth_client.post(f"/api/goals/{goal.id}/steps", json={"title": " "}).status_code == 422
        )


class TestHierarchy:
    """Subtasks are goals with a parent in the same group."""

    def test_create_subtask(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        parent = make_goal(db, user, group, title="Land the internship")
        r = create(auth_client, group, title="Apply", parent_goal_id=str(parent.id))
        assert r.status_code == 201, r.text
        assert r.json()["parent_goal_id"] == str(parent.id)
        detail = auth_client.get(f"/api/goals/{parent.id}").json()
        assert [c["title"] for c in detail["children"]] == ["Apply"]
        assert detail["children"][0]["progress_label"] == "0 / 30 applications"

    def test_detail_lists_ancestors_from_the_root(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = make_goal(db, user, group, title="A")
        b = make_goal(db, user, group, title="B", parent_goal_id=a.id)
        x = make_goal(db, user, group, title="X", parent_goal_id=b.id)
        body = auth_client.get(f"/api/goals/{x.id}").json()
        assert [g["title"] for g in body["ancestors"]] == ["A", "B"]
        assert set(body["ancestors"][0]) == {"id", "title", "group_id", "kind", "status"}
        assert auth_client.get(f"/api/goals/{a.id}").json()["ancestors"] == []

    def test_parent_must_be_in_the_same_group(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        elsewhere = make_goal(db, user, make_group(db, user, name="Health"))
        r = create(auth_client, group, parent_goal_id=str(elsewhere.id))
        assert r.status_code == 422
        assert r.json()["error"]["details"][0]["loc"] == ["body", "parent_goal_id"]

    def test_parent_must_belong_to_user(
        self, auth_client: TestClient, db: Session, other_user: User, group: GoalGroup
    ) -> None:
        foreign = make_goal(db, other_user)
        assert create(auth_client, group, parent_goal_id=str(foreign.id)).status_code == 404

    def test_no_cycles(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        a = make_goal(db, user, group)
        b = make_goal(db, user, group, parent_goal_id=a.id)
        c = make_goal(db, user, group, parent_goal_id=b.id)
        url = f"/api/goals/{a.id}"
        for bad in (a, c):
            r = auth_client.patch(url, json={"parent_goal_id": str(bad.id)})
            assert r.status_code == 422, bad.title
            assert r.json()["error"]["details"][0]["loc"] == ["body", "parent_goal_id"]

    def test_depth_is_limited(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        chain = [make_goal(db, user, group)]
        for _ in range(MAX_GOAL_DEPTH):  # the deepest allowed goal
            chain.append(make_goal(db, user, group, parent_goal_id=chain[-1].id))
        r = create(auth_client, group, parent_goal_id=str(chain[-1].id))
        assert r.status_code == 422
        assert "levels deep" in r.json()["error"]["details"][0]["msg"]

        # Moving a two-level subtree under the second-deepest goal would also go too deep.
        root = make_goal(db, user, group)
        make_goal(db, user, group, parent_goal_id=root.id)
        r = auth_client.patch(f"/api/goals/{root.id}", json={"parent_goal_id": str(chain[-2].id)})
        assert r.status_code == 422
        r = auth_client.patch(f"/api/goals/{root.id}", json={"parent_goal_id": str(chain[-3].id)})
        assert r.status_code == 200, r.text

    def test_moving_a_goal_to_another_group_moves_its_subtree(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        root = make_goal(db, user, group)
        child = make_goal(db, user, group, parent_goal_id=root.id)
        grandchild = make_goal(db, user, group, parent_goal_id=child.id)
        health = make_group(db, user, name="Health")
        r = auth_client.patch(f"/api/goals/{root.id}", json={"group_id": str(health.id)})
        assert r.status_code == 200, r.text
        for goal in (child, grandchild):
            assert auth_client.get(f"/api/goals/{goal.id}").json()["group_id"] == str(health.id)

    def test_a_subtask_cannot_leave_its_parents_group(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        root = make_goal(db, user, group)
        child = make_goal(db, user, group, parent_goal_id=root.id)
        health = make_group(db, user, name="Health")
        url = f"/api/goals/{child.id}"
        r = auth_client.patch(url, json={"group_id": str(health.id)})
        assert r.status_code == 422
        assert r.json()["error"]["details"][0]["loc"] == ["body", "parent_goal_id"]
        # Detaching from the parent in the same request is fine.
        r = auth_client.patch(url, json={"group_id": str(health.id), "parent_goal_id": None})
        assert r.status_code == 200, r.text
        assert r.json()["parent_goal_id"] is None

    def test_deleting_a_goal_moves_its_subtasks_up_a_level(
        self, auth_client: TestClient, db: Session, user: User, group: GoalGroup
    ) -> None:
        root = make_goal(db, user, group)
        middle = make_goal(db, user, group, parent_goal_id=root.id)
        leaf = make_goal(db, user, group, parent_goal_id=middle.id)
        assert auth_client.delete(f"/api/goals/{middle.id}").status_code == 204
        assert auth_client.get(f"/api/goals/{leaf.id}").json()["parent_goal_id"] == str(root.id)

        assert auth_client.delete(f"/api/goals/{root.id}").status_code == 204
        assert auth_client.get(f"/api/goals/{leaf.id}").json()["parent_goal_id"] is None


def test_editing_a_subtask_in_place_takes_no_locks(
    auth_client: TestClient, db: Session, user: User, group: GoalGroup
) -> None:
    """Re-parent checks (row locks, tree queries) run only when the parent or group changes."""
    parent = make_goal(db, user, group)
    child = make_goal(db, user, group, parent_goal_id=parent.id)
    statements: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *args: Any) -> None:
        statements.append(statement)

    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", record)
    try:
        r = auth_client.patch(f"/api/goals/{child.id}", json={"status": "completed"})
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert r.status_code == 200, r.text
    assert not [s for s in statements if "FOR UPDATE" in s]
