"""Trips of the travelling module seen from finances: the picker, a trip's items and its cost.

Answers only while travelling is enabled (trips come from core's entity registry by kind).
"""

import logging
import uuid

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DbDep, UserDep
from app.core.entities import EntitiesDep
from app.core.errors import NotFoundError, field_error
from app.core.modules import EntityRef
from app.models import User
from modules.finances.deps import FxDep, get_fin_settings
from modules.finances.models import FinItem
from modules.finances.schemas import FinTripItemsIn, FinTripMoneyOut, FinTripRef
from modules.finances.services.trips import (
    set_trip_items,
    trip_items,
    trip_money,
    trip_provider,
    trip_ref,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/finances/trips", tags=["finances"])


def _trip(entities: EntitiesDep, db: DbDep, user: User, trip_id: uuid.UUID) -> EntityRef:
    provider = trip_provider(entities)
    found = provider.get(db, user.id, [trip_id]) if provider else {}
    if trip_id not in found:
        raise NotFoundError("Trip not found")
    return found[trip_id]


@router.get("", response_model=list[FinTripRef])
def list_trip_options(db: DbDep, user: UserDep, entities: EntitiesDep) -> list[FinTripRef]:
    provider = trip_provider(entities)
    return [trip_ref(t) for t in provider.list(db, user.id)] if provider else []


@router.get("/{trip_id}/money", response_model=FinTripMoneyOut)
def get_trip_money(
    trip_id: uuid.UUID,
    db: DbDep,
    user: UserDep,
    entities: EntitiesDep,
    fx: FxDep,
) -> FinTripMoneyOut:
    trip = _trip(entities, db, user, trip_id)
    items = trip_items(db, user.id, trip_id)
    base = get_fin_settings(db, user).base_currency  # only once the trip is known to be theirs
    return trip_money(db, user.id, trip, items, fx, base)


@router.put("/{trip_id}/items", response_model=FinTripMoneyOut)
def set_trip_items_route(
    trip_id: uuid.UUID,
    body: FinTripItemsIn,
    db: DbDep,
    user: UserDep,
    entities: EntitiesDep,
    fx: FxDep,
) -> FinTripMoneyOut:
    trip = _trip(entities, db, user, trip_id)
    wanted = set(body.item_ids)
    owned = set(
        db.scalars(select(FinItem.id).where(FinItem.user_id == user.id, FinItem.id.in_(wanted)))
    )
    if wanted - owned:
        raise field_error("Invalid trip items", "item_ids", "Item not found")
    set_trip_items(db, user.id, trip_id, body.item_ids)
    logger.info("fin_trip_items_set", extra={"trip_id": str(trip_id), "items": len(wanted)})
    items = trip_items(db, user.id, trip_id)
    return trip_money(db, user.id, trip, items, fx, get_fin_settings(db, user).base_currency)
