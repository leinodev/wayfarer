"""The module's own declarative base: its tables never join core's metadata or migrations."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, MetaData, Numeric
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.db.base import NAMING_CONVENTION


class FinBase(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {
        datetime: DateTime(timezone=True),
        Decimal: Numeric(14, 2),
    }


class FinOwnedMixin:
    """The owner, by id only: no foreign key to `users`, so the module stays independent.

    Every query is scoped by it (UserScopedRepo); rows of deleted users are removed by gc.
    """

    user_id: Mapped[uuid.UUID] = mapped_column(index=True)
