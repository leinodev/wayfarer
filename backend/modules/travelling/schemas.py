"""Request and response shapes for the travelling module."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.common import OUT_CONFIG
from app.schemas.link import GoalRef

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
CountryCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Lat = Annotated[float, Field(ge=-90, le=90)]
Lon = Annotated[float, Field(ge=-180, le=180)]
TripStatus = Literal["past", "current", "upcoming"]


class PlaceIn(BaseModel):
    """A point with a name: from the place list (geoname_id set) or picked on the globe."""

    name: Name
    country_code: CountryCode | None = None
    lat: Lat
    lon: Lon
    geoname_id: Annotated[int, Field(ge=1)] | None = None


class PlaceOut(BaseModel):
    model_config = OUT_CONFIG

    name: str
    country_code: str | None
    lat: float
    lon: float
    geoname_id: int | None


class PlaceHit(BaseModel):
    """One search result from the bundled place list."""

    model_config = OUT_CONFIG

    geoname_id: int
    name: str
    country_code: str
    country_name: str
    lat: float
    lon: float


class TrvStopIn(BaseModel):
    place: PlaceIn
    arrive_on: date | None = None
    depart_on: date | None = None


class TrvStopOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    position: int
    place: PlaceOut
    arrive_on: date | None
    depart_on: date | None


Stops = Annotated[list[TrvStopIn], Field(min_length=1, max_length=30)]
GoalIds = Annotated[list[UUID], Field(max_length=100)]


class TrvTripIn(BaseModel):
    title: Name
    notes: Notes | None = None
    start_date: date
    end_date: date
    departure: PlaceIn | None = None
    stops: Stops
    destination: PlaceIn | None = None
    goal_ids: GoalIds = []


class TrvTripUpdate(BaseModel):
    """Any subset; `stops` and `goal_ids` replace the stored lists when present.

    `departure` and `destination` replace the stored place when present; null clears it.
    """

    title: Name | None = None
    notes: Notes | None = None
    start_date: date | None = None
    end_date: date | None = None
    departure: PlaceIn | None = None
    stops: Stops | None = None
    destination: PlaceIn | None = None
    goal_ids: GoalIds | None = None


class TrvTripOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    title: str
    notes: str | None
    start_date: date
    end_date: date
    status: TripStatus
    departure: PlaceOut | None
    stops: list[TrvStopOut]
    destination: PlaceOut | None
    goals: list[GoalRef]
    created_at: datetime
    updated_at: datetime


class TrvTripRef(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    title: str
    start_date: date
    end_date: date


class TrvGoalTravelIn(BaseModel):
    """Replaces the goal's place (null clears it) and the set of trips it is bound to."""

    place: PlaceIn | None = None
    trip_ids: Annotated[list[UUID], Field(max_length=100)] = []


class TrvGoalTravelOut(BaseModel):
    model_config = OUT_CONFIG

    place: PlaceOut | None
    trips: list[TrvTripRef]


class TrvGlobeStopOut(BaseModel):
    model_config = OUT_CONFIG

    name: str
    lat: float
    lon: float


class TrvGlobeTripOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    title: str
    start_date: date
    end_date: date
    status: TripStatus
    departure: TrvGlobeStopOut | None
    stops: list[TrvGlobeStopOut]
    destination: TrvGlobeStopOut | None


class TrvGoalPlaceOut(BaseModel):
    model_config = OUT_CONFIG

    place: PlaceOut
    goals: int
    completed: int


class TrvTopPlaceOut(BaseModel):
    model_config = OUT_CONFIG

    name: str
    country_code: str | None
    completed: int


class TrvGlobeOut(BaseModel):
    model_config = OUT_CONFIG

    trips: list[TrvGlobeTripOut]
    goal_places: list[TrvGoalPlaceOut]
    top_places: list[TrvTopPlaceOut]
