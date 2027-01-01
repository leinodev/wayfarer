import re
from datetime import time
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    field_serializer,
    field_validator,
    model_validator,
)

HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class KindOut(BaseModel):
    kind: str
    label: str


class NotificationPrefsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: bool
    push: bool
    #: Reminder kind -> local time "HH:MM"; a kind left out is off.
    times: dict[str, str] = Field(max_length=20)
    weekly_day: Annotated[int, Field(ge=0, le=6)]
    quiet_start: time | None = None
    quiet_end: time | None = None

    @field_validator("times")
    @classmethod
    def _times(cls, value: dict[str, str]) -> dict[str, str]:
        for kind, at in value.items():
            if not HHMM.match(at):
                raise ValueError(f"{kind}: use a 24-hour time like 21:00")
        return value

    @model_validator(mode="after")
    def _quiet_pair(self) -> "NotificationPrefsIn":
        if (self.quiet_start is None) != (self.quiet_end is None):
            raise ValueError("Set both ends of quiet hours, or neither")
        return self


class NotificationPrefsOut(BaseModel):
    email: bool
    push: bool
    times: dict[str, str]
    weekly_day: int
    quiet_start: time | None
    quiet_end: time | None
    kinds: list[KindOut]

    @field_serializer("quiet_start", "quiet_end")
    def _hhmm(self, value: time | None) -> str | None:
        return value.strftime("%H:%M") if value else None


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=255)
    auth: str = Field(min_length=1, max_length=255)


class PushSubscriptionIn(BaseModel):
    endpoint: HttpUrl
    keys: PushKeys

    @field_validator("endpoint")
    @classmethod
    def _https(cls, value: HttpUrl) -> HttpUrl:
        if value.scheme != "https" or len(str(value)) > 2048:
            raise ValueError("Push endpoints must be https URLs")
        return value


class PushSubscriptionDelete(BaseModel):
    endpoint: str = Field(min_length=1, max_length=2048)


class TestSendOut(BaseModel):
    push: int
    email: bool
