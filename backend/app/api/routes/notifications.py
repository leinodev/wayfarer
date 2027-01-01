"""Notification settings, this browser's push subscription, one-click unsubscribe, a test send."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.api.deps import DbDep, UserDep
from app.core.errors import AppError, field_error
from app.models import NotificationPrefs, PushSubscription
from app.schemas.notifications import (
    KindOut,
    NotificationPrefsIn,
    NotificationPrefsOut,
    PushSubscriptionDelete,
    PushSubscriptionIn,
    TestSendOut,
)
from app.services import notifications
from app.services.accounts import limit_email_requests

router = APIRouter(prefix="/notifications", tags=["notifications"])


class InvalidTokenError(AppError):
    status_code, code = 400, "invalid_token"


def _kinds(request: Request) -> dict[str, str]:
    specs = getattr(request.app.state, "modules", None)
    kinds = notifications.all_kinds(specs if specs is not None else [])
    return {key: kind.label for key, kind in kinds.items()}


def _out(prefs: NotificationPrefs | None, kinds: dict[str, str]) -> NotificationPrefsOut:
    kind_list = [KindOut(kind=k, label=label) for k, label in kinds.items()]
    if prefs is None:
        return NotificationPrefsOut(
            email=False,
            push=False,
            times=dict(notifications.DEFAULT_TIMES),
            weekly_day=notifications.DEFAULT_WEEKLY_DAY,
            quiet_start=None,
            quiet_end=None,
            kinds=kind_list,
        )
    return NotificationPrefsOut(
        email=prefs.email,
        push=prefs.push,
        times={k: v for k, v in prefs.times.items() if k in kinds},
        weekly_day=prefs.weekly_day,
        quiet_start=prefs.quiet_start,
        quiet_end=prefs.quiet_end,
        kinds=kind_list,
    )


@router.get("/prefs", response_model=NotificationPrefsOut)
def get_prefs(request: Request, db: DbDep, user: UserDep) -> NotificationPrefsOut:
    return _out(notifications.prefs_for(db, user.id), _kinds(request))


@router.put("/prefs", response_model=NotificationPrefsOut)
def put_prefs(
    body: NotificationPrefsIn, request: Request, db: DbDep, user: UserDep
) -> NotificationPrefsOut:
    kinds = _kinds(request)
    unknown = sorted(set(body.times) - set(kinds))
    if unknown:
        raise field_error("Unknown reminder", "times", f"Unknown reminder kind: {unknown[0]}")
    if body.email and not user.email_verified:
        raise field_error("Confirm your email first", "email", "Confirm your email address first")
    if body.push:
        has_device = db.scalar(
            select(PushSubscription.id).where(PushSubscription.user_id == user.id).limit(1)
        )
        if has_device is None:
            raise field_error("No device", "push", "Allow notifications on this device first")
    prefs = notifications.prefs_for(db, user.id)
    if prefs is None:
        prefs = NotificationPrefs(user_id=user.id)
        db.add(prefs)
    prefs.email, prefs.push = body.email, body.push
    prefs.times = dict(body.times)
    prefs.weekly_day = body.weekly_day
    prefs.quiet_start, prefs.quiet_end = body.quiet_start, body.quiet_end
    db.flush()
    return _out(prefs, kinds)


@router.post("/push-subscriptions", status_code=204)
def add_push_subscription(body: PushSubscriptionIn, db: DbDep, user: UserDep) -> Response:
    values = {
        "user_id": user.id,
        "endpoint": str(body.endpoint),
        "p256dh": body.keys.p256dh,
        "auth": body.keys.auth,
    }
    stmt = pg_insert(PushSubscription).values(**values)
    # A browser keeps its endpoint across accounts: the latest sign-in owns it.
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=[PushSubscription.endpoint],
            set_={"user_id": user.id, "p256dh": body.keys.p256dh, "auth": body.keys.auth},
        )
    )
    db.expire_all()
    return Response(status_code=204)


@router.delete("/push-subscriptions", status_code=204)
def remove_push_subscription(body: PushSubscriptionDelete, db: DbDep, user: UserDep) -> Response:
    db.execute(
        delete(PushSubscription).where(
            PushSubscription.user_id == user.id, PushSubscription.endpoint == body.endpoint
        )
    )
    remaining = db.scalar(
        select(PushSubscription.id).where(PushSubscription.user_id == user.id).limit(1)
    )
    prefs = notifications.prefs_for(db, user.id)
    if remaining is None and prefs is not None:
        prefs.push = False
    db.flush()
    return Response(status_code=204)


@router.post("/unsubscribe")
def unsubscribe(db: DbDep, token: Annotated[str, Query(max_length=128)] = "") -> dict[str, str]:
    """RFC 8058 one-click unsubscribe; also used by the /unsubscribe page. GET does nothing."""
    user_id = notifications.user_for_unsubscribe(token)
    if user_id is None:
        raise InvalidTokenError("This unsubscribe link is not valid")
    prefs = notifications.prefs_for(db, user_id)
    if prefs is not None:
        prefs.email = False
        db.flush()
    return {"status": "ok"}


@router.post("/test", response_model=TestSendOut)
def send_test(request: Request, db: DbDep, user: UserDep) -> TestSendOut:
    limit_email_requests(request, "notifications-test", user.id)
    pushed, emailed = notifications.send_test(db, user)
    return TestSendOut(push=pushed, email=emailed)
