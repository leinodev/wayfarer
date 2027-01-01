from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import OUT_CONFIG
from app.schemas.progress import Note

Rating = Annotated[int, Field(ge=1, le=5)]
SleepHours = Annotated[Decimal, Field(ge=0, le=24, max_digits=3, decimal_places=1)]


class CheckinIn(BaseModel):
    mood: Rating | None = None
    energy: Rating | None = None
    stress: Rating | None = None
    productivity: Rating | None = None
    sleep_hours: SleepHours | None = None
    note: Note | None = None

    @field_validator("note")
    @classmethod
    def _blank_note(cls, value: str | None) -> str | None:
        return value or None

    @model_validator(mode="after")
    def _not_empty(self) -> "CheckinIn":
        if all(v is None for v in self.model_dump().values()):
            raise ValueError("Fill in at least one field")
        return self


class CheckinOut(BaseModel):
    model_config = OUT_CONFIG

    checkin_date: date
    mood: int | None
    energy: int | None
    stress: int | None
    productivity: int | None
    sleep_hours: float | None
    note: str | None
