import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin, UserOwnedMixin

if TYPE_CHECKING:
    from app.models.group import GoalGroup
    from app.models.progress import ProgressEntry


class GoalKind(StrEnum):
    MILESTONE = "milestone"
    TARGET = "target"
    HABIT = "habit"


class GoalStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    BLOCKED = "blocked"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


#: Still to be done: these count in groups and block the goals they're linked to.
OPEN_STATUSES = frozenset({GoalStatus.ACTIVE, GoalStatus.PAUSED, GoalStatus.BLOCKED})
CLOSED_STATUSES = frozenset({GoalStatus.COMPLETED, GoalStatus.CANCELLED, GoalStatus.FAILED})


class Effort(StrEnum):
    S = "S"
    M = "M"
    L = "L"


class Cadence(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


def pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda e: [m.value for m in e])


class Goal(IdMixin, TimestampMixin, UserOwnedMixin, Base):
    __tablename__ = "goals"
    __table_args__ = (
        CheckConstraint("priority BETWEEN 1 AND 4", name="priority_range"),
        CheckConstraint(
            "kind <> 'target' OR (target_value IS NOT NULL AND target_value > 0)",
            name="target_requires_value",
        ),
        CheckConstraint(
            "kind <> 'habit' OR (cadence IS NOT NULL AND cadence_target IS NOT NULL"
            " AND cadence_target > 0)",
            name="habit_requires_cadence",
        ),
        CheckConstraint("deadline IS NULL OR deadline >= start_date", name="deadline_after_start"),
        CheckConstraint(
            "manual_progress IS NULL OR manual_progress BETWEEN 0 AND 100",
            name="manual_progress_range",
        ),
        CheckConstraint("parent_goal_id IS NULL OR parent_goal_id <> id", name="not_own_parent"),
        Index("ix_goals_user_id_status", "user_id", "status"),
    )

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("goal_groups.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    why: Mapped[str | None] = mapped_column(Text)
    success_criteria: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[GoalKind] = mapped_column(pg_enum(GoalKind, "goal_kind"))
    status: Mapped[GoalStatus] = mapped_column(
        pg_enum(GoalStatus, "goal_status"), default=GoalStatus.ACTIVE, server_default="active"
    )
    priority: Mapped[int] = mapped_column(SmallInteger, default=3, server_default="3")
    effort: Mapped[Effort | None] = mapped_column(pg_enum(Effort, "effort"))
    unit: Mapped[str | None] = mapped_column(String(32))
    target_value: Mapped[Decimal | None]
    cadence: Mapped[Cadence | None] = mapped_column(pg_enum(Cadence, "cadence"))
    cadence_target: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    min_daily_value: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    manual_progress: Mapped[int | None] = mapped_column(SmallInteger)
    start_date: Mapped[date] = mapped_column(server_default=func.current_date())
    deadline: Mapped[date | None]
    # A subtask lives in its parent's group (enforced by the API). SET NULL is only a safety
    # net: deleting a goal re-parents its children explicitly first.
    parent_goal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("goals.id", ondelete="SET NULL"), index=True
    )
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=text("'{}'::text[]")
    )
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")
    completed_at: Mapped[datetime | None]
    #: Why the goal has its current status (required for blocked, cancelled and failed).
    status_note: Mapped[str | None] = mapped_column(String(500))
    #: Blocked automatically by open `blocks` links; lifted when the last one closes.
    blocked_by_links: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    #: The status to return to once the links no longer block.
    resume_status: Mapped[GoalStatus | None] = mapped_column(pg_enum(GoalStatus, "goal_status"))
    #: The goal whose status this subtask took; `resume_status` is what it returns to.
    resume_note: Mapped[str | None] = mapped_column(String(500))
    inherited_from: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("goals.id", ondelete="SET NULL"), index=True
    )

    group: Mapped["GoalGroup"] = relationship(back_populates="goals")
    steps: Mapped[list["GoalStep"]] = relationship(
        back_populates="goal",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="GoalStep.sort_order",
    )
    entries: Mapped[list["ProgressEntry"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="raise"
    )
    # lazy="raise": the tree is always read through GoalRepo's queries, never walked lazily.
    parent: Mapped["Goal | None"] = relationship(
        remote_side="Goal.id",
        foreign_keys="Goal.parent_goal_id",
        back_populates="children",
        lazy="raise",
    )
    children: Mapped[list["Goal"]] = relationship(
        foreign_keys="Goal.parent_goal_id",
        back_populates="parent",
        passive_deletes=True,
        lazy="raise",
    )


class GoalStep(IdMixin, TimestampMixin, UserOwnedMixin, Base):
    __tablename__ = "goal_steps"

    goal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")
    done_at: Mapped[datetime | None]

    goal: Mapped[Goal] = relationship(back_populates="steps")


class GoalStatusChange(IdMixin, TimestampMixin, UserOwnedMixin, Base):
    """One status change of a goal, with the reason given (or written for an automatic one)."""

    __tablename__ = "goal_status_changes"

    goal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"), index=True
    )
    from_status: Mapped[GoalStatus] = mapped_column(pg_enum(GoalStatus, "goal_status"))
    to_status: Mapped[GoalStatus] = mapped_column(pg_enum(GoalStatus, "goal_status"))
    comment: Mapped[str | None] = mapped_column(String(500))
    automatic: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
