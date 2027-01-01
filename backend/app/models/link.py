import uuid
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin, UserOwnedMixin
from app.models.goal import pg_enum


class LinkKind(StrEnum):
    BLOCKS = "blocks"
    LEADS_TO = "leads_to"
    SUPPORTS = "supports"
    RELATED = "related"


#: Kinds read as "source <kind> target"; `related` has no direction.
DIRECTED_KINDS = frozenset({LinkKind.BLOCKS, LinkKind.LEADS_TO, LinkKind.SUPPORTS})


def ordered_ends(
    source_id: uuid.UUID, target_id: uuid.UUID, kind: LinkKind
) -> tuple[uuid.UUID, uuid.UUID]:
    """A `related` link has no direction, so it is always stored lowest id first."""
    if kind == LinkKind.RELATED and source_id > target_id:
        return target_id, source_id
    return source_id, target_id


class GoalLink(IdMixin, TimestampMixin, UserOwnedMixin, Base):
    __tablename__ = "goal_links"
    __table_args__ = (
        UniqueConstraint("source_goal_id", "target_goal_id", "kind"),
        CheckConstraint("source_goal_id <> target_goal_id", name="not_self_link"),
        # An undirected link is stored once, so A-B and B-A can never both exist.
        CheckConstraint(
            "kind <> 'related' OR source_goal_id < target_goal_id", name="related_is_ordered"
        ),
    )

    source_goal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"))
    target_goal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[LinkKind] = mapped_column(pg_enum(LinkKind, "goal_link_kind"))
