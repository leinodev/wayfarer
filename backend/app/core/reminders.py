"""Reminder kinds a module can add (ModuleSpec.reminders), next to core's check-in/habits/weekly.

A kind decides at send time whether there is anything to say. Headings and push text are built
from counts and fixed words only: they appear in subjects and on lock screens. What the user
typed (titles) may only appear in `lines`, inside the email body.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session


@dataclass(frozen=True)
class ReminderContent:
    heading: str
    intro: str
    push_body: str
    #: In-app path the email button and a tapped notification open, e.g. "/finances".
    path: str
    lines: tuple[str, ...] = field(default=())


@dataclass(frozen=True)
class ReminderKind:
    label: str
    #: (db, user id, the user's local date) -> what to send, or None for nothing today.
    build: Callable[[Session, uuid.UUID, date], ReminderContent | None]
