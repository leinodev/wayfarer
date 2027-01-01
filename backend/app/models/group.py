from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin, UserOwnedMixin

if TYPE_CHECKING:
    from app.models.goal import Goal


class GoalGroup(IdMixin, TimestampMixin, UserOwnedMixin, Base):
    __tablename__ = "goal_groups"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(Text)
    color: Mapped[str] = mapped_column(String(16), default="green", server_default="green")
    icon: Mapped[str] = mapped_column(String(40), default="target", server_default="target")
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")
    archived_at: Mapped[datetime | None]
    #: The sample-data topic (Settings > sample data); removing it removes everything in it.
    is_demo: Mapped[bool] = mapped_column(default=False, server_default=false())

    goals: Mapped[list["Goal"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", passive_deletes=True
    )
