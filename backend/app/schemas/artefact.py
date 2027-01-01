import datetime as dt
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, StringConstraints

from app.models import ArtefactFileStatus
from app.models.artefact import MAX_BODY_LENGTH, MAX_TITLE_LENGTH
from app.schemas.common import OUT_CONFIG
from app.schemas.link import GoalRef
from app.services.wikilinks import FORBIDDEN_TITLE_CHARS, normalize_title

Direction = Literal["outgoing", "incoming", "none"]


def _check_title(title: str) -> str:
    if FORBIDDEN_TITLE_CHARS & set(title):
        raise ValueError("Titles can't contain [ ] | or #")
    return normalize_title(title)


ArtefactTitle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TITLE_LENGTH),
    AfterValidator(_check_title),
]
Body = Annotated[str, StringConstraints(max_length=MAX_BODY_LENGTH)]


class ArtefactIn(BaseModel):
    goal_id: UUID
    title: ArtefactTitle
    body: Body = ""


class ArtefactUpdate(BaseModel):
    """Only the fields sent change; `goal_id: null` detaches the artefact from its goal."""

    title: ArtefactTitle | None = None
    body: Body | None = None
    goal_id: UUID | None = None


class ArtefactRefOut(BaseModel):
    """Just enough of an artefact to name and link to it."""

    model_config = OUT_CONFIG

    id: UUID
    title: str
    goal_id: UUID | None


class WikiRefOut(BaseModel):
    """A [[link]] as written in the body; `artefact` is null while nothing has that title."""

    model_config = OUT_CONFIG

    title: str
    key: str
    artefact: ArtefactRefOut | None


class ArtefactFileOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    status: ArtefactFileStatus
    created_at: dt.datetime


class RelatedArtefactOut(BaseModel):
    """An artefact on a goal connected to this artefact's goal, and how the goals connect."""

    model_config = OUT_CONFIG

    artefact: ArtefactRefOut
    goal: GoalRef
    via: str  # "subtask" or a link kind
    direction: Direction


class ArtefactOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    title: str
    body: str
    goal: GoalRef | None
    created_at: dt.datetime
    updated_at: dt.datetime
    files: list[ArtefactFileOut]
    refs: list[WikiRefOut]
    backlinks: list[ArtefactRefOut]
    related: list[RelatedArtefactOut]


class ArtefactSummaryOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    title: str
    goal: GoalRef | None
    updated_at: dt.datetime
    excerpt: str
    file_count: int
