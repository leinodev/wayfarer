"""Closed-beta invite codes. Only a hash of each code is stored; the CLI shows codes once."""

from datetime import datetime

from sqlalchemy import Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin


class InviteCode(IdMixin, Base):
    __tablename__ = "invite_codes"

    #: SHA-256 of the normalized code (upper case, no spaces or dashes).
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    #: The operator's label for a batch ("r/selfhosted wave 1"); never shown to users.
    note: Mapped[str | None] = mapped_column(String(200))
    max_uses: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    uses: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    expires_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
