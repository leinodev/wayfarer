"""Trips as other modules see them: the "travelling.trip" entity kind (see app.core.entities)."""

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.modules import EntityRef
from modules.travelling.models import TrvTrip

KIND = "travelling.trip"


def _ref(trip: TrvTrip) -> EntityRef:
    return EntityRef(id=trip.id, title=trip.title, start=trip.start_date, end=trip.end_date)


class TripEntities:
    def __init__(self, limit: int = 200) -> None:
        self.limit = limit

    def list(self, db: Session, user_id: uuid.UUID) -> list[EntityRef]:
        """The user's trips, latest first (for pickers)."""
        query = (
            select(TrvTrip)
            .where(TrvTrip.user_id == user_id)
            .order_by(TrvTrip.start_date.desc(), TrvTrip.created_at.desc(), TrvTrip.id)
            .limit(self.limit)
        )
        return [_ref(t) for t in db.scalars(query)]

    def get(
        self, db: Session, user_id: uuid.UUID, ids: Iterable[uuid.UUID]
    ) -> dict[uuid.UUID, EntityRef]:
        wanted = set(ids)
        if not wanted:
            return {}
        query = select(TrvTrip).where(TrvTrip.user_id == user_id, TrvTrip.id.in_(wanted))
        return {t.id: _ref(t) for t in db.scalars(query)}
