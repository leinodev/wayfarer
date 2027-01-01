"""The demo seed fills the shadow graph: notes on linked goals, resolved and pending [[links]]."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Artefact, ArtefactRef, Goal, GoalLink
from scripts.seed_demo import seed_demo


def test_seed_writes_artefacts_on_linked_goals_with_wikilinks(db: Session) -> None:
    user = seed_demo(db, date(2026, 10, 14))
    artefacts = list(db.scalars(select(Artefact).where(Artefact.user_id == user.id)))
    assert len(artefacts) == 5
    goals = {a.goal_id for a in artefacts}
    assert len(goals) == 3 and None not in goals

    # Two of those goals are linked, so the graph derives artefact-artefact edges between them.
    links = db.scalars(select(GoalLink).where(GoalLink.user_id == user.id))
    assert any({lk.source_goal_id, lk.target_goal_id} <= goals for lk in links)

    refs = list(db.scalars(select(ArtefactRef).where(ArtefactRef.user_id == user.id)))
    assert len([r for r in refs if r.target_artefact_id is not None]) == 3
    assert [r.target_title for r in refs if r.target_artefact_id is None] == ["Interview prep"]
    titles = {g.id: g.title for g in db.scalars(select(Goal).where(Goal.user_id == user.id))}
    assert all(titles[g] for g in goals if g)  # every artefact sits on a real demo goal
