"""A core goal's travel details, kept in this module: an optional place and its trips."""

import logging
import uuid

from fastapi import APIRouter
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.deps import DbDep, UserDep
from app.core.errors import field_error
from app.models import User
from app.repositories.goals import GoalRepo
from modules.travelling.models import TrvGoalPlace, TrvTrip, TrvTripGoal
from modules.travelling.schemas import TrvGoalTravelIn, TrvGoalTravelOut, TrvTripRef
from modules.travelling.services.trips import place_columns, place_out

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/travelling", tags=["travelling"])


def _out(db: Session, user: User, goal_id: uuid.UUID) -> TrvGoalTravelOut:
    place = db.scalar(
        select(TrvGoalPlace).where(TrvGoalPlace.goal_id == goal_id, TrvGoalPlace.user_id == user.id)
    )
    trips = db.scalars(
        select(TrvTrip)
        .join(TrvTripGoal, TrvTripGoal.trip_id == TrvTrip.id)
        .where(TrvTripGoal.goal_id == goal_id, TrvTrip.user_id == user.id)
        .order_by(TrvTrip.start_date, TrvTrip.id)
    )
    return TrvGoalTravelOut(
        place=place_out(place) if place else None,
        trips=[TrvTripRef.model_validate(t) for t in trips],
    )


@router.get("/goals/{goal_id}", response_model=TrvGoalTravelOut)
def get_goal_travel(goal_id: uuid.UUID, db: DbDep, user: UserDep) -> TrvGoalTravelOut:
    GoalRepo(db, user.id).get(goal_id)
    return _out(db, user, goal_id)


@router.put("/goals/{goal_id}", response_model=TrvGoalTravelOut)
def put_goal_travel(
    goal_id: uuid.UUID, body: TrvGoalTravelIn, db: DbDep, user: UserDep
) -> TrvGoalTravelOut:
    GoalRepo(db, user.id).get(goal_id)
    wanted = set(body.trip_ids)
    owned = (
        set(
            db.scalars(select(TrvTrip.id).where(TrvTrip.user_id == user.id, TrvTrip.id.in_(wanted)))
        )
        if wanted
        else set()
    )
    if wanted - owned:
        raise field_error("Invalid goal travel", "trip_ids", "Trip not found")

    place = db.scalar(
        select(TrvGoalPlace).where(TrvGoalPlace.goal_id == goal_id, TrvGoalPlace.user_id == user.id)
    )
    if body.place is None:
        if place is not None:
            db.delete(place)
    elif place is None:
        db.add(TrvGoalPlace(user_id=user.id, goal_id=goal_id, **place_columns(body.place)))
    else:
        for key, value in place_columns(body.place).items():
            setattr(place, key, value)

    have = set(
        db.scalars(
            select(TrvTripGoal.trip_id).where(
                TrvTripGoal.goal_id == goal_id, TrvTripGoal.user_id == user.id
            )
        )
    )
    if have - wanted:
        db.execute(
            delete(TrvTripGoal).where(
                TrvTripGoal.goal_id == goal_id,
                TrvTripGoal.user_id == user.id,
                TrvTripGoal.trip_id.in_(have - wanted),
            )
        )
    db.add_all(
        TrvTripGoal(user_id=user.id, trip_id=trip_id, goal_id=goal_id)
        for trip_id in sorted(wanted - have)
    )
    db.flush()
    db.expire_all()
    logger.info(
        "trv_goal_travel_saved",
        extra={"goal_id": str(goal_id), "place": body.place is not None, "trips": len(wanted)},
    )
    return _out(db, user, goal_id)
