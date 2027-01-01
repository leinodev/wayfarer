"""GoalRepo's recursive tree queries: always scoped to the owner, never unbounded."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Goal, GoalGroup, GoalLink, LinkKind, User
from app.repositories.goals import GoalRepo
from app.repositories.links import LinkRepo
from tests.factories import make_goal, make_group, make_user


@pytest.fixture
def tree(db: Session) -> dict[str, Goal]:
    """G -> A -> B -> X, plus a sibling C under A and an unrelated root R."""
    user = make_user(db)
    group = make_group(db, user)
    a = make_goal(db, user, group, title="A")
    b = make_goal(db, user, group, title="B", parent_goal_id=a.id, sort_order=0)
    c = make_goal(db, user, group, title="C", parent_goal_id=a.id, sort_order=1)
    x = make_goal(db, user, group, title="X", parent_goal_id=b.id)
    r = make_goal(db, user, group, title="R")
    return {"A": a, "B": b, "C": c, "X": x, "R": r}


def repo_for(db: Session, goal: Goal) -> GoalRepo:
    return GoalRepo(db, goal.user_id)


def test_subtree_ids_include_the_goal_and_every_descendant(
    db: Session, tree: dict[str, Goal]
) -> None:
    repo = repo_for(db, tree["A"])
    ids = {tree[k].id for k in "ABCX"}
    assert repo.subtree_ids(tree["A"].id) == ids
    assert repo.subtree_ids(tree["X"].id) == {tree["X"].id}


def test_subtree_height(db: Session, tree: dict[str, Goal]) -> None:
    repo = repo_for(db, tree["A"])
    assert repo.subtree_height(tree["A"].id) == 2
    assert repo.subtree_height(tree["B"].id) == 1
    assert repo.subtree_height(tree["X"].id) == 0


def test_ancestors_are_ordered_from_the_root(db: Session, tree: dict[str, Goal]) -> None:
    repo = repo_for(db, tree["A"])
    assert [g.title for g in repo.ancestors(tree["X"].id)] == ["A", "B"]
    assert repo.ancestors(tree["A"].id) == []
    assert repo.depth_of(tree["X"].id) == 2
    assert repo.depth_of(tree["A"].id) == 0


def test_children_are_direct_and_ordered(db: Session, tree: dict[str, Goal]) -> None:
    repo = repo_for(db, tree["A"])
    assert [g.title for g in repo.children(tree["A"].id)] == ["B", "C"]
    assert repo.children(tree["X"].id) == []


def test_move_subtree_moves_every_descendant(db: Session, tree: dict[str, Goal]) -> None:
    user = db.get(User, tree["A"].user_id)
    assert user is not None
    other: GoalGroup = make_group(db, user, name="Elsewhere")
    repo = repo_for(db, tree["A"])
    repo.move_subtree(tree["B"].id, other.id)
    groups = dict(db.execute(select(Goal.title, Goal.group_id)).tuples().all())
    assert groups["B"] == groups["X"] == other.id
    assert groups["A"] == groups["C"] == tree["A"].group_id


def test_tree_queries_never_see_another_users_goals(db: Session, tree: dict[str, Goal]) -> None:
    stranger = GoalRepo(db, make_user(db).id)
    assert stranger.subtree_ids(tree["A"].id) == set()
    assert stranger.ancestors(tree["X"].id) == []
    assert stranger.children(tree["A"].id) == []


def test_link_repo_stores_related_links_in_id_order(db: Session, tree: dict[str, Goal]) -> None:
    low, high = sorted((tree["A"], tree["R"]), key=lambda g: g.id)
    link = LinkRepo(db, low.user_id).add(
        GoalLink(source_goal_id=high.id, target_goal_id=low.id, kind=LinkKind.RELATED)
    )
    assert (link.source_goal_id, link.target_goal_id) == (low.id, high.id)
