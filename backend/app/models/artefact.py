"""Artefacts: markdown pages attached to a goal, with files and [[wikilinks]] to each other."""

import uuid
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin, UserOwnedMixin
from app.models.goal import pg_enum

MAX_TITLE_LENGTH = 120
MAX_BODY_LENGTH = 100_000


class ArtefactFileStatus(StrEnum):
    #: Upload URL issued; the object may not exist yet.
    PENDING = "pending"
    #: The API saw the object in storage and it matched what was requested.
    READY = "ready"


class Artefact(IdMixin, TimestampMixin, UserOwnedMixin, Base):
    __tablename__ = "artefacts"
    __table_args__ = (
        CheckConstraint(f"char_length(body) <= {MAX_BODY_LENGTH}", name="body_length"),
        # Wikilinks resolve by title, so titles are unique per user regardless of case.
        Index(
            "uq_artefacts_user_id_title_lower", "user_id", func.lower(text("title")), unique=True
        ),
    )

    # SET NULL: deleting a goal must never destroy the user's writing.
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("goals.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(MAX_TITLE_LENGTH))
    body: Mapped[str] = mapped_column(Text, default="", server_default="")

    files: Mapped[list["ArtefactFile"]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ArtefactFile.created_at",
        lazy="raise",
    )


class ArtefactRef(IdMixin, TimestampMixin, UserOwnedMixin, Base):
    """One distinct [[target]] in a source body; target_artefact_id is NULL while unresolved."""

    __tablename__ = "artefact_refs"
    __table_args__ = (
        UniqueConstraint("source_artefact_id", "target_key"),
        CheckConstraint(
            "target_artefact_id IS NULL OR target_artefact_id <> source_artefact_id",
            name="not_self_ref",
        ),
        Index("ix_artefact_refs_user_id_target_key", "user_id", "target_key"),
    )

    source_artefact_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("artefacts.id", ondelete="CASCADE")
    )
    target_artefact_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("artefacts.id", ondelete="SET NULL"), index=True
    )
    target_title: Mapped[str] = mapped_column(String(MAX_TITLE_LENGTH))
    target_key: Mapped[str] = mapped_column(String(MAX_TITLE_LENGTH))


class ArtefactFile(IdMixin, TimestampMixin, UserOwnedMixin, Base):
    __tablename__ = "artefact_files"
    __table_args__ = (CheckConstraint("size_bytes > 0", name="size_positive"),)

    artefact_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("artefacts.id", ondelete="CASCADE"), index=True
    )
    #: users/{user_id}/artefacts/{artefact_id}/{file_id}; the filename is never part of it.
    storage_key: Mapped[str] = mapped_column(String(300), unique=True)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(127))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[ArtefactFileStatus] = mapped_column(
        pg_enum(ArtefactFileStatus, "artefact_file_status"),
        default=ArtefactFileStatus.PENDING,
        server_default=ArtefactFileStatus.PENDING.value,
    )
