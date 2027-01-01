"""Data exports and imports: one row per request, worked by a background job."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin
from app.models.goal import pg_enum


class TransferStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    READY = "ready"
    FAILED = "failed"
    EXPIRED = "expired"


_status = pg_enum(TransferStatus, "transfer_status")


class DataExport(IdMixin, Base):
    """A ZIP of everything the user has; stored in S3 until `expires_at`."""

    __tablename__ = "data_exports"
    __table_args__ = (Index("ix_data_exports_user_id_created_at", "user_id", "created_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    status: Mapped[TransferStatus] = mapped_column(
        _status, default=TransferStatus.PENDING, server_default=TransferStatus.PENDING.value
    )
    object_key: Mapped[str | None] = mapped_column(String(512))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    error_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]
    expires_at: Mapped[datetime | None]


class DataImport(IdMixin, Base):
    """A Wayfarer export the user uploaded (browser -> S3) to load into their account."""

    __tablename__ = "data_imports"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[TransferStatus] = mapped_column(
        _status, default=TransferStatus.PENDING, server_default=TransferStatus.PENDING.value
    )
    object_key: Mapped[str] = mapped_column(String(512))
    #: Rows imported per table, e.g. {"goals": 12}.
    counts: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    #: Module ids present in the file but switched off here.
    skipped: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    error_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]


__all__ = ["DataExport", "DataImport", "TransferStatus"]
