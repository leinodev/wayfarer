"""Account tokens and Google/Apple identities."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin
from app.models.goal import pg_enum


class EmailTokenPurpose(StrEnum):
    SIGNUP = "signup"
    VERIFY_EMAIL = "verify_email"
    RESET_PASSWORD = "reset_password"  # noqa: S105  (a purpose name, not a secret)
    CHANGE_EMAIL = "change_email"
    OAUTH_LINK = "oauth_link"
    CONFIRM_DELETION = "confirm_deletion"
    CANCEL_DELETION = "cancel_deletion"


class EmailToken(IdMixin, Base):
    """A single-use link token. Only its SHA-256 is stored, never the token itself."""

    __tablename__ = "email_tokens"
    __table_args__ = (Index("ix_email_tokens_email_purpose", "email", "purpose"),)

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    purpose: Mapped[EmailTokenPurpose] = mapped_column(
        pg_enum(EmailTokenPurpose, "email_token_purpose")
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    #: The address the link was sent to (the new address for an email change).
    email: Mapped[str] = mapped_column(String(320))
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OAuthProvider(StrEnum):
    GOOGLE = "google"
    APPLE = "apple"


class OAuthIdentity(IdMixin, Base):
    """A Google or Apple account linked to a user, keyed by the provider's stable subject."""

    __tablename__ = "oauth_identities"
    __table_args__ = (
        UniqueConstraint("provider", "subject", name="uq_oauth_identities_subject"),
        #: One Google and one Apple account per user.
        UniqueConstraint("user_id", "provider", name="uq_oauth_identities_user_provider"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[OAuthProvider] = mapped_column(pg_enum(OAuthProvider, "oauth_provider"))
    subject: Mapped[str] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(320))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


__all__ = ["EmailToken", "EmailTokenPurpose", "OAuthIdentity", "OAuthProvider"]
