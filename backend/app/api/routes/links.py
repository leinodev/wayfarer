import logging
import uuid

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DbDep, UserDep
from app.core.errors import ConflictError, ValidationAppError, field_error
from app.models import DIRECTED_KINDS, Goal, GoalLink, LinkKind, User, ordered_ends
from app.repositories.goals import GoalRepo
from app.repositories.links import LinkRepo
from app.schemas.link import LinkIn, LinkOut, link_out
from app.services.blocking import sync_blocked

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/goals", tags=["links"])

_VERB = {LinkKind.BLOCKS: "blocks", LinkKind.LEADS_TO: "leads to", LinkKind.SUPPORTS: "supports"}
_DIRECTION_ORDER = {"outgoing": 0, "incoming": 1, "none": 2}


def _invalid(field: str, msg: str) -> ValidationAppError:
    return field_error("Invalid link", field, msg)


def link_outs(db: Session, user: User, goal_id: uuid.UUID) -> list[LinkOut]:
    """The goal's links, outgoing first, then incoming, then undirected; by title within each."""
    links = LinkRepo(db, user.id).for_goal(goal_id)

    def other_id(link: GoalLink) -> uuid.UUID:
        return link.target_goal_id if link.source_goal_id == goal_id else link.source_goal_id

    ids = {other_id(lk) for lk in links}
    others = {
        g.id: g for g in db.scalars(select(Goal).where(Goal.user_id == user.id, Goal.id.in_(ids)))
    }
    outs = [link_out(lk, goal_id, others[other_id(lk)]) for lk in links]
    return sorted(outs, key=lambda o: (_DIRECTION_ORDER[o.direction], o.goal.title.lower()))


@router.post("/{goal_id}/links", response_model=LinkOut, status_code=201)
def create_link(goal_id: uuid.UUID, payload: LinkIn, db: DbDep, user: UserDep) -> LinkOut:
    goals = GoalRepo(db, user.id)
    goal = goals.get(goal_id)
    other = goals.get(payload.target_goal_id)
    if goal.id == other.id:
        raise _invalid("target_goal_id", "A goal can't link to itself")

    repo = LinkRepo(db, user.id)
    if repo.find(*ordered_ends(goal.id, other.id, payload.kind), payload.kind) is not None:
        raise ConflictError("These goals are already linked that way")
    if payload.kind in DIRECTED_KINDS and repo.find(other.id, goal.id, payload.kind) is not None:
        raise _invalid("kind", f"{other.title} already {_VERB[payload.kind]} this goal")
    # A loop of blockers could never be unblocked, however long it is.
    if payload.kind == LinkKind.BLOCKS and repo.path_exists(other.id, goal.id, LinkKind.BLOCKS):
        raise _invalid("kind", f"{other.title} already blocks this goal through other goals")

    link = repo.add(GoalLink(source_goal_id=goal.id, target_goal_id=other.id, kind=payload.kind))
    logger.info("goal_link_created", extra={"link_id": str(link.id), "kind": link.kind.value})
    if link.kind == LinkKind.BLOCKS:
        sync_blocked(db, user.id, [link.target_goal_id])
    return link_out(link, goal.id, other)


@router.delete("/{goal_id}/links/{link_id}", status_code=204)
def delete_link(goal_id: uuid.UUID, link_id: uuid.UUID, db: DbDep, user: UserDep) -> None:
    repo = LinkRepo(db, user.id)
    link = repo.get_for_goal(goal_id, link_id)
    kind, target = link.kind, link.target_goal_id
    repo.delete(link)
    if kind == LinkKind.BLOCKS:
        sync_blocked(db, user.id, [target])
    logger.info("goal_link_deleted", extra={"link_id": str(link_id)})
