import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DbDep, UserDep
from app.api.routes.links import link_outs
from app.core.errors import ConflictError, field_error
from app.core.storage import StorageDep, delete_objects
from app.models import Artefact, ArtefactFileStatus, Goal, User
from app.repositories.artefacts import ArtefactRefRepo, ArtefactRepo
from app.repositories.goals import GoalRepo
from app.schemas.artefact import (
    ArtefactFileOut,
    ArtefactIn,
    ArtefactOut,
    ArtefactRefOut,
    ArtefactSummaryOut,
    ArtefactUpdate,
    RelatedArtefactOut,
    WikiRefOut,
)
from app.schemas.link import GoalRef
from app.services.artefact_graph import Neighbour, related_artefacts
from app.services.wikilinks import excerpt, extract_wikilinks, title_key

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/artefacts", tags=["artefacts"])

SearchQuery = Annotated[str | None, Query(max_length=200)]


def _save_refs(db: Session, user: User, artefact: Artefact) -> int:
    links = extract_wikilinks(artefact.body)
    targets = ArtefactRepo(db, user.id).ids_by_keys([link.key for link in links])
    ArtefactRefRepo(db, user.id).replace_for(artefact, links, targets)
    return len(links)


def _check_unique(repo: ArtefactRepo, title: str, exclude: uuid.UUID | None = None) -> None:
    other = repo.find_by_key(title_key(title))
    if other is not None and other.id != exclude:
        raise ConflictError(f"You already have an artefact called {other.title}")


def _goal_refs(db: Session, user: User, ids: set[uuid.UUID]) -> dict[uuid.UUID, GoalRef]:
    if not ids:
        return {}
    goals = db.scalars(select(Goal).where(Goal.user_id == user.id, Goal.id.in_(ids)))
    return {g.id: GoalRef.model_validate(g) for g in goals}


def _neighbours(db: Session, user: User, goal_id: uuid.UUID) -> list[Neighbour]:
    goals = GoalRepo(db, user.id)
    out = [Neighbour(lk.goal, lk.kind.value, lk.direction) for lk in link_outs(db, user, goal_id)]
    out += [
        Neighbour(GoalRef.model_validate(p), "subtask", "incoming")
        for p in goals.ancestors(goal_id)[-1:]
    ]
    out += [
        Neighbour(GoalRef.model_validate(c), "subtask", "outgoing") for c in goals.children(goal_id)
    ]
    return out


def artefact_detail(db: Session, user: User, artefact: Artefact) -> ArtefactOut:
    repo, refs = ArtefactRepo(db, user.id), ArtefactRefRepo(db, user.id)
    goal = (
        _goal_refs(db, user, {artefact.goal_id}).get(artefact.goal_id) if artefact.goal_id else None
    )

    outgoing = refs.outgoing(artefact.id)
    targets = repo.by_ids([r.target_artefact_id for r in outgoing if r.target_artefact_id])
    wiki = [
        WikiRefOut(
            title=r.target_title,
            key=r.target_key,
            artefact=(
                ArtefactRefOut.model_validate(targets[r.target_artefact_id])
                if r.target_artefact_id in targets
                else None
            ),
        )
        for r in outgoing
    ]

    related: list[RelatedArtefactOut] = []
    if goal is not None:
        neighbours = _neighbours(db, user, goal.id)
        by_goal: dict[uuid.UUID, list[Artefact]] = {}
        for a in repo.for_goals(list({n.goal.id for n in neighbours})):
            if a.goal_id is not None:
                by_goal.setdefault(a.goal_id, []).append(a)
        related = [
            RelatedArtefactOut(
                artefact=ArtefactRefOut.model_validate(r.artefact),
                goal=r.goal,
                via=r.via,
                direction=r.direction,
            )
            for r in related_artefacts(neighbours, by_goal)
        ]

    return ArtefactOut(
        id=artefact.id,
        title=artefact.title,
        body=artefact.body,
        goal=goal,
        created_at=artefact.created_at,
        updated_at=artefact.updated_at,
        files=[
            ArtefactFileOut.model_validate(f)
            for f in artefact.files
            if f.status == ArtefactFileStatus.READY
        ],
        refs=wiki,
        backlinks=[ArtefactRefOut.model_validate(a) for a in refs.backlinks(artefact.id)],
        related=related,
    )


@router.get("", response_model=list[ArtefactSummaryOut])
def list_artefacts(
    db: DbDep,
    user: UserDep,
    goal_id: uuid.UUID | None = None,
    q: SearchQuery = None,
    unattached: bool = False,
) -> list[ArtefactSummaryOut]:
    repo = ArtefactRepo(db, user.id)
    artefacts = repo.list_filtered(
        goal_id=goal_id, q=(q or "").strip() or None, unattached=unattached
    )
    counts = repo.file_counts([a.id for a in artefacts])
    goals = _goal_refs(db, user, {a.goal_id for a in artefacts if a.goal_id})
    return [
        ArtefactSummaryOut(
            id=a.id,
            title=a.title,
            goal=goals.get(a.goal_id) if a.goal_id else None,
            updated_at=a.updated_at,
            excerpt=excerpt(a.body),
            file_count=counts.get(a.id, 0),
        )
        for a in artefacts
    ]


@router.post("", response_model=ArtefactOut, status_code=201)
def create_artefact(payload: ArtefactIn, db: DbDep, user: UserDep) -> ArtefactOut:
    GoalRepo(db, user.id).get(payload.goal_id)
    repo = ArtefactRepo(db, user.id)
    _check_unique(repo, payload.title)
    artefact = repo.add(Artefact(goal_id=payload.goal_id, title=payload.title, body=payload.body))
    refs = _save_refs(db, user, artefact)
    ArtefactRefRepo(db, user.id).resolve_pending(artefact)
    logger.info("artefact_created", extra={"artefact_id": str(artefact.id), "refs": refs})
    return artefact_detail(db, user, repo.get_with_files(artefact.id))


@router.get("/{artefact_id}", response_model=ArtefactOut)
def get_artefact(artefact_id: uuid.UUID, db: DbDep, user: UserDep) -> ArtefactOut:
    return artefact_detail(db, user, ArtefactRepo(db, user.id).get_with_files(artefact_id))


@router.patch("/{artefact_id}", response_model=ArtefactOut)
def update_artefact(
    artefact_id: uuid.UUID, payload: ArtefactUpdate, db: DbDep, user: UserDep
) -> ArtefactOut:
    repo = ArtefactRepo(db, user.id)
    artefact = repo.get(artefact_id)
    changes = payload.model_dump(exclude_unset=True)
    for field in ("title", "body"):
        if field in changes and changes[field] is None:
            raise field_error("Invalid artefact", field, "This field can't be empty")

    if "goal_id" in changes:
        if payload.goal_id is not None:
            GoalRepo(db, user.id).get(payload.goal_id)
        artefact.goal_id = payload.goal_id
    if payload.title is not None and payload.title != artefact.title:
        _check_unique(repo, payload.title, exclude=artefact.id)
        artefact.title = payload.title
        db.flush()
        ArtefactRefRepo(db, user.id).resolve_pending(artefact)
    refs = None
    if payload.body is not None:
        artefact.body = payload.body
        db.flush()
        refs = _save_refs(db, user, artefact)
    db.flush()
    logger.info(
        "artefact_updated",
        extra={"artefact_id": str(artefact.id), "fields": sorted(changes), "refs": refs},
    )
    return artefact_detail(db, user, repo.get_with_files(artefact.id))


@router.delete("/{artefact_id}", status_code=204)
def delete_artefact(
    artefact_id: uuid.UUID,
    db: DbDep,
    user: UserDep,
    storage: StorageDep,
    background: BackgroundTasks,
) -> None:
    repo = ArtefactRepo(db, user.id)
    artefact = repo.get_with_files(artefact_id)
    keys = [f.storage_key for f in artefact.files]
    repo.delete(artefact)
    # Runs after the response, i.e. after the transaction committed.
    background.add_task(delete_objects, storage, keys)
    logger.info("artefact_deleted", extra={"artefact_id": str(artefact_id), "files": len(keys)})
