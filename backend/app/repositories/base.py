import uuid
from typing import Any, Protocol

from sqlalchemy import Select, select
from sqlalchemy.orm import Mapped, Session

from app.core.errors import NotFoundError


class _Owned(Protocol):
    id: Mapped[uuid.UUID]
    user_id: Mapped[uuid.UUID]


class UserScopedRepo[M: _Owned]:
    """Data access that can only ever see the owner's rows.

    Another user's row is indistinguishable from a missing one (404), so ids never leak.
    """

    model: type[M]
    label: str = "Resource"

    def __init__(self, db: Session, user_id: uuid.UUID):
        self.db = db
        self.user_id = user_id

    def _select(self) -> Select[M]:
        return select(self.model).where(self.model.user_id == self.user_id)

    def get(self, obj_id: uuid.UUID, *options: Any) -> M:
        obj = self.db.scalar(self._select().where(self.model.id == obj_id).options(*options))
        if obj is None:
            raise NotFoundError(f"{self.label} not found")
        return obj

    def add(self, obj: M) -> M:
        obj.user_id = self.user_id  # type: ignore[assignment]
        self.db.add(obj)
        self.db.flush()
        return obj

    def delete(self, obj: M) -> None:
        self.db.delete(obj)
        self.db.flush()
