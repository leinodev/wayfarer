from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.schemas.common import OUT_CONFIG

Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


def _blank_to_none(value: str | None) -> str | None:
    return value or None


class EntryIn(BaseModel):
    value: Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
    note: Note | None = None

    _note = field_validator("note")(_blank_to_none)


class IncrementIn(BaseModel):
    delta: Annotated[Decimal, Field(ge=-1_000_000, le=1_000_000, max_digits=12, decimal_places=2)]
    note: Note | None = None

    _note = field_validator("note")(_blank_to_none)


class EntryOut(BaseModel):
    model_config = OUT_CONFIG

    entry_date: date
    value: float
    note: str | None


class EntryWriteOut(EntryOut):
    """An entry plus the goal's progress after the write, so the UI can update in one round trip."""

    progress: float
    progress_label: str
    target_reached: bool
