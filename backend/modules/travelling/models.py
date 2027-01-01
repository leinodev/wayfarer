"""Trips (departure, ordered stops, final destination), their goals, and a goal's optional place.

Goal ids have no FK.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import IdMixin, TimestampMixin
from modules.travelling.db import TrvBase, TrvOwnedMixin

Coordinate = Numeric(8, 5)


class PlaceColumns:
    """A place embedded in a row: a name and a point, plus where it came from (if the list)."""

    place_name: Mapped[str] = mapped_column(String(120))
    country_code: Mapped[str | None] = mapped_column(String(2))
    lat: Mapped[Decimal] = mapped_column(Coordinate)
    lon: Mapped[Decimal] = mapped_column(Coordinate)
    geoname_id: Mapped[int | None] = mapped_column(Integer)


class TrvTrip(IdMixin, TimestampMixin, TrvOwnedMixin, TrvBase):
    __tablename__ = "trv_trips"
    __table_args__ = (CheckConstraint("end_date >= start_date", name="dates_ordered"),)

    title: Mapped[str] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date]
    end_date: Mapped[date]

    stops: Mapped[list["TrvStop"]] = relationship(
        back_populates="trip",
        order_by="TrvStop.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    goal_links: Mapped[list["TrvTripGoal"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    ends: Mapped[list["TrvTripEnd"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )

    def end(self, role: "EndRole") -> "TrvTripEnd | None":
        return next((e for e in self.ends if e.role == role), None)


class TrvStop(IdMixin, PlaceColumns, TrvOwnedMixin, TrvBase):
    __tablename__ = "trv_stops"
    __table_args__ = (
        UniqueConstraint("trip_id", "position"),
        CheckConstraint("lat BETWEEN -90 AND 90", name="lat_range"),
        CheckConstraint("lon BETWEEN -180 AND 180", name="lon_range"),
        CheckConstraint("depart_on >= arrive_on", name="stop_dates_ordered"),
    )

    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trv_trips.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(SmallInteger)
    arrive_on: Mapped[date | None]
    depart_on: Mapped[date | None]

    trip: Mapped[TrvTrip] = relationship(back_populates="stops")


EndRole = Literal["departure", "destination"]


class TrvTripEnd(PlaceColumns, TrvOwnedMixin, TrvBase):
    """Where a trip starts from and where it finally ends (each optional, at most one)."""

    __tablename__ = "trv_trip_ends"
    __table_args__ = (
        CheckConstraint("role IN ('departure', 'destination')", name="role_known"),
        CheckConstraint("lat BETWEEN -90 AND 90", name="lat_range"),
        CheckConstraint("lon BETWEEN -180 AND 180", name="lon_range"),
    )

    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trv_trips.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(11), primary_key=True)


class TrvTripGoal(TrvOwnedMixin, TrvBase):
    __tablename__ = "trv_trip_goals"

    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trv_trips.id", ondelete="CASCADE"), primary_key=True
    )
    #: A core goal, by id only (no foreign key): rows of deleted goals are skipped and gc'd.
    goal_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, index=True)


class TrvGoalPlace(PlaceColumns, TimestampMixin, TrvOwnedMixin, TrvBase):
    __tablename__ = "trv_goal_places"
    __table_args__ = (
        CheckConstraint("lat BETWEEN -90 AND 90", name="lat_range"),
        CheckConstraint("lon BETWEEN -180 AND 180", name="lon_range"),
    )

    #: Where this core goal is to be done (one place per goal; no foreign key).
    goal_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
