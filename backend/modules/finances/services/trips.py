"""Incomes and expenses bound to trips of the travelling module, and what a trip cost.

Finances never imports travelling: trips are reached through core's entity registry by kind.
Totals: a one-time item counts in full for every trip it is bound to, wherever its date falls
(a flight is booked weeks ahead); a recurring item counts only its occurrences inside the trip.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.entities import Entities
from app.core.errors import field_error
from app.core.modules import EntityProvider, EntityRef
from modules.finances.models import (
    FinItem,
    FinItemTrip,
    FinOccurrenceMark,
    Frequency,
    ItemKind,
    MarkStatus,
)
from modules.finances.schemas import FinTripItemOut, FinTripMoneyOut, FinTripRef
from modules.finances.services.fx import FxConverter
from modules.finances.services.recurrence import occurrences

TRIP = "travelling.trip"
CENT = Decimal("0.01")


def trip_provider(entities: Entities) -> EntityProvider | None:
    return entities.provider(TRIP)


def trip_ref(ref: EntityRef) -> FinTripRef:
    assert ref.start is not None and ref.end is not None  # noqa: S101  (trips are always dated)
    return FinTripRef(id=ref.id, title=ref.title, start_date=ref.start, end_date=ref.end)


def check_trips(
    entities: Entities, db: Session, user_id: uuid.UUID, ids: Sequence[uuid.UUID]
) -> None:
    if not ids:
        return
    provider = trip_provider(entities)
    if provider is None:
        raise field_error("Invalid item", "trip_ids", "Trips are not available")
    if set(ids) - set(provider.get(db, user_id, ids)):
        raise field_error("Invalid item", "trip_ids", "Trip not found")


def trip_ids_by_item(db: Session, item_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, set[uuid.UUID]]:
    out: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    wanted = list(item_ids)
    if wanted:
        rows = db.execute(
            select(FinItemTrip.item_id, FinItemTrip.trip_id).where(FinItemTrip.item_id.in_(wanted))
        )
        for item_id, trip_id in rows:
            out[item_id].add(trip_id)
    return out


def trips_by_item(
    entities: Entities, db: Session, user_id: uuid.UUID, item_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[FinTripRef]]:
    """Each item's existing trips, earliest first; nothing while travelling is off."""
    provider = trip_provider(entities)
    if provider is None:
        return {}
    links = trip_ids_by_item(db, item_ids)
    found = provider.get(db, user_id, {t for ids in links.values() for t in ids})
    return {
        item_id: [
            trip_ref(found[t])
            for t in sorted(ids & found.keys(), key=lambda t: (found[t].start, found[t].title))
        ]
        for item_id, ids in links.items()
    }


def set_item_trips(
    db: Session, user_id: uuid.UUID, item_id: uuid.UUID, trip_ids: Iterable[uuid.UUID]
) -> None:
    db.execute(delete(FinItemTrip).where(FinItemTrip.item_id == item_id))
    db.add_all(
        FinItemTrip(user_id=user_id, item_id=item_id, trip_id=t) for t in dict.fromkeys(trip_ids)
    )
    db.flush()


def prune_item_trips(
    entities: Entities, db: Session, user_id: uuid.UUID, item_id: uuid.UUID
) -> None:
    """Forget links to trips that no longer exist (only knowable while travelling is on)."""
    provider = trip_provider(entities)
    if provider is None:
        return
    linked = trip_ids_by_item(db, [item_id]).get(item_id, set())
    gone = linked - set(provider.get(db, user_id, linked))
    if gone:
        db.execute(
            delete(FinItemTrip).where(FinItemTrip.item_id == item_id, FinItemTrip.trip_id.in_(gone))
        )
        db.flush()


def set_trip_items(
    db: Session, user_id: uuid.UUID, trip_id: uuid.UUID, item_ids: Iterable[uuid.UUID]
) -> None:
    """Replace the items of one trip; their links to other trips stay."""
    db.execute(
        delete(FinItemTrip).where(FinItemTrip.user_id == user_id, FinItemTrip.trip_id == trip_id)
    )
    db.add_all(
        FinItemTrip(user_id=user_id, item_id=i, trip_id=trip_id) for i in dict.fromkeys(item_ids)
    )
    db.flush()


def trip_items(db: Session, user_id: uuid.UUID, trip_id: uuid.UUID) -> Sequence[FinItem]:
    query = (
        select(FinItem)
        .join(FinItemTrip, FinItemTrip.item_id == FinItem.id)
        .where(FinItemTrip.trip_id == trip_id, FinItem.user_id == user_id)
        .order_by(FinItem.kind, FinItem.start_date, FinItem.title, FinItem.id)
    )
    return db.scalars(query).all()


def _item_total(
    item: FinItem,
    days: Sequence[date],
    marks: Mapping[tuple[uuid.UUID, date], FinOccurrenceMark],
    fx: FxConverter,
    base: str,
) -> Decimal | None:
    """What the item adds to the trip in `base`; None when a needed rate is missing."""
    total = Decimal(0)
    for day in days:
        mark = marks.get((item.id, day))
        if mark is not None and mark.status == MarkStatus.SKIPPED:
            continue
        amount = mark.actual_amount if mark and mark.actual_amount else item.amount
        converted = fx.convert(amount, item.currency, base, day)
        if converted is None:
            return None
        total += converted
    return total


def trip_money(
    db: Session,
    user_id: uuid.UUID,
    trip: EntityRef,
    items: Sequence[FinItem],
    fx: FxConverter,
    base: str,
) -> FinTripMoneyOut:
    assert trip.start is not None and trip.end is not None  # noqa: S101
    days: dict[uuid.UUID, list[date]] = {
        i.id: [i.start_date]
        if i.frequency == Frequency.ONCE
        else occurrences(i.frequency, i.start_date, i.end_date, trip.start, trip.end)
        for i in items
    }
    all_days = [d for ds in days.values() for d in ds]
    marks: dict[tuple[uuid.UUID, date], FinOccurrenceMark] = {}
    if all_days:
        fx.prepare(min(all_days), max(all_days), {i.currency for i in items} | {base})
        rows = db.scalars(
            select(FinOccurrenceMark).where(
                FinOccurrenceMark.user_id == user_id,
                FinOccurrenceMark.item_id.in_([i.id for i in items]),
            )
        )
        marks = {(m.item_id, m.occurs_on): m for m in rows}
    spent = earned = Decimal(0)
    missing = 0
    out = []
    for item in items:
        total = _item_total(item, days[item.id], marks, fx, base)
        if total is None:
            missing += 1
        elif item.kind == ItemKind.INCOME:
            earned += total
        else:
            spent += total
        out.append(
            FinTripItemOut(
                id=item.id,
                title=item.title,
                kind=item.kind,
                amount=item.amount,
                currency=item.currency,
                frequency=item.frequency,
                amount_base=total.quantize(CENT) if total is not None else None,
            )
        )
    return FinTripMoneyOut(
        trip_id=trip.id,
        base_currency=base,
        spent=spent.quantize(CENT),
        earned=earned.quantize(CENT),
        missing_rates=missing,
        items=out,
    )
