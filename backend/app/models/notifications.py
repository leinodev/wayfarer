"""Reminders: what each user wants sent and when, their push devices, and what was sent today."""

import uuid
from datetime import date, datetime, time

from sqlalchemy import Boolean, ForeignKey, SmallInteger, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin


class NotificationPrefs(IdMixin, Base):
    """One row per user who opened the settings. No row: nothing is sent."""

    __tablename__ = "notification_prefs"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    email: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    push: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    #: Reminder kind -> local time "HH:MM". A kind that isn't here is off.
    times: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict, server_default="{}")
    #: Day of the weekly review: 0 = Monday ... 6 = Sunday.
    weekly_day: Mapped[int] = mapped_column(SmallInteger, default=6, server_default="6")
    #: Nothing is sent from quiet_start to quiet_end (local time; may wrap midnight).
    quiet_start: Mapped[time | None]
    quiet_end: Mapped[time | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PushSubscription(IdMixin, Base):
    """A browser that agreed to receive web push. Bound to that browser, so never exported."""

    __tablename__ = "push_subscriptions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh: Mapped[str] = mapped_column(String(255))
    auth: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_success_at: Mapped[datetime | None]


class NotificationLog(IdMixin, Base):
    """Each reminder kind goes out at most once per user and local day."""

    __tablename__ = "notification_log"
    __table_args__ = (UniqueConstraint("user_id", "kind", "local_date"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(64))
    local_date: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
