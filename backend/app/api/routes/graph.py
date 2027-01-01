import uuid

from fastapi import APIRouter

from app.api.deps import DbDep, UserDep
from app.api.routes.goals import goal_outs
from app.repositories.artefacts import ArtefactRefRepo, ArtefactRepo
from app.repositories.goals import GoalRepo
from app.repositories.groups import GroupRepo
from app.repositories.links import LinkRepo
from app.schemas.graph import GraphOut
from app.services.artefact_graph import ArtefactNodeData, add_artefact_layer
from app.services.graph import GoalNodeData, build_graph

router = APIRouter(tags=["graph"])


@router.get("/graph", response_model=GraphOut)
def get_graph(
    db: DbDep, user: UserDep, include_closed: bool = False, include_artefacts: bool = False
) -> GraphOut:
    groups = GroupRepo(db, user.id).list_all()  # archived groups stay out of the graph
    goals = GoalRepo(db, user.id).list_for_groups([g.id for g in groups])
    data = [
        GoalNodeData(o.id, o.group_id, o.parent_goal_id, o.title, o.kind, o.status, o.progress)
        for o in goal_outs(db, user, goals)
    ]
    graph = build_graph(groups, data, LinkRepo(db, user.id).list_all(), include_closed)
    if not include_artefacts:
        return graph
    repo = ArtefactRepo(db, user.id)
    visible = [uuid.UUID(n.id) for n in graph.nodes if n.type == "goal"]
    artefacts = [
        ArtefactNodeData(a.id, a.title, a.goal_id, a.updated_at)
        for a in repo.for_goals(visible) + repo.unattached()
    ]
    return add_artefact_layer(graph, artefacts, ArtefactRefRepo(db, user.id).resolved_pairs())
