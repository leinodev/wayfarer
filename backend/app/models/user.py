from datetime import datetime

from sqlalchemy import SmallInteger, String, Text, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True)
    #: None for accounts that only sign in with Google or Apple.
    password_hash: Mapped[str | None] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(String(80))
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", server_default="UTC")
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    #: When the current address was proved by an emailed link (or a provider). None: unproved.
    email_verified_at: Mapped[datetime | None]
    #: Every session token carries this; bumping it signs the user out everywhere.
    token_version: Mapped[int] = mapped_column(default=0, server_default="0")
    #: When the user asked to delete the account, and when the purge job may run.
    deletion_requested_at: Mapped[datetime | None]
    purge_after: Mapped[datetime | None] = mapped_column(index=True)
    #: Refreshed at most once a day by authenticated requests (retention policy).
    last_active_at: Mapped[datetime] = mapped_column(server_default=func.now())
    #: Inactivity warnings sent since the last activity: 0, 1 or 2.
    inactivity_notice: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    #: When the welcome flow was finished or skipped; None sends the user to /welcome.
    onboarded_at: Mapped[datetime | None]

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None

    @property
    def onboarded(self) -> bool:
        return self.onboarded_at is not None

    @property
    def deletion_scheduled(self) -> bool:
        return self.purge_after is not None

    @property
    def has_password(self) -> bool:
        return self.password_hash is not None
