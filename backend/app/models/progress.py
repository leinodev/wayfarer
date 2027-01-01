import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin, UserOwnedMixin


class ProgressEntry(IdMixin, TimestampMixin, UserOwnedMixin, Base):
    __tablename__ = "progress_entries"
    __table_args__ = (
        UniqueConstraint("goal_id", "entry_date"),
        CheckConstraint("value >= 0", name="value_non_negative"),
        Index("ix_progress_entries_user_id_entry_date", "user_id", "entry_date"),
    )

    goal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"))
    entry_date: Mapped[date]
    value: Mapped[Decimal]
    note: Mapped[str | None] = mapped_column(Text)
