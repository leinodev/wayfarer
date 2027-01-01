"""Reminders: when each kind is due, who gets what, and sending by email and web push.

A scheduled `notifications.tick` runs every few minutes. For each user with a channel on it
works out which kinds became due in their timezone, records them in notification_log (one
per user, kind and local day) and queues a `notifications.deliver` job per kind. Delivery
decides at send time whether there is anything to say (already checked in: no reminder).

Logs carry ids, kinds and counts only: never titles, addresses or push endpoints.
"""

import base64
import hashlib
import hmac
import logging
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.email import send_broadcast
from app.core.push import (
    PushGoneError,
    PushMessage,
    PushTarget,
    PushTransportError,
    get_push_sender,
)
from app.core.reminders import ReminderContent, ReminderKind
from app.jobs import queue
from app.models import (
    GoalKind,
    GoalStatus,
    NotificationLog,
    NotificationPrefs,
    PushSubscription,
    User,
)
from app.services.accounts import link

if TYPE_CHECKING:
    from app.core.modules import ModuleSpec

logger = logging.getLogger(__name__)

DELIVER_KIND = "notifications.deliver"
TICK_KIND = "notifications.tick"
LOG_RETENTION = timedelta(days=30)
DEFAULT_TIMES = {"checkin": "21:00", "weekly": "18:00"}
DEFAULT_WEEKLY_DAY = 6
WEEKLY = "weekly"
#: How many insights the weekly email lists.
WEEKLY_INSIGHTS = 5


# --- kinds -------------------------------------------------------------------------------


def _user(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def _checkin(db: Session, user_id: uuid.UUID, today: date) -> ReminderContent | None:
    from app.repositories.checkins import CheckinRepo

    if CheckinRepo(db, user_id).get_on(today) is not None:
        return None
    return ReminderContent(
        heading="Time for your check-in",
        intro="Thirty seconds: how did today go? Mood, energy, stress and productivity.",
        push_body="How did today go? It takes thirty seconds.",
        path="/checkin",
    )


def _habits(db: Session, user_id: uuid.UUID, today: date) -> ReminderContent | None:
    from app.repositories.goals import GoalRepo
    from app.repositories.groups import GroupRepo
    from app.services.prioritization import GoalContext, score_goal
    from app.services.progress import GoalSnapshot

    groups = [g.id for g in GroupRepo(db, user_id).list_all()]
    repo = GoalRepo(db, user_id)
    habits = [
        g
        for g in repo.list_for_groups(groups)
        if g.kind == GoalKind.HABIT and g.status == GoalStatus.ACTIVE
    ]
    entries = repo.entries_by_goal([g.id for g in habits])
    due = []
    for goal in habits:
        ctx = GoalContext(snapshot=GoalSnapshot.from_model(goal), priority=goal.priority)
        result = score_goal(ctx, entries.get(goal.id, []), today)
        if result is not None and result.state == "habit_due":
            due.append(goal)
    if not due:
        return None
    n = len(due)
    heading = f"{n} habit{'' if n == 1 else 's'} due today"
    return ReminderContent(
        heading=heading,
        intro="Still open today:",
        push_body="Tap to log them in Wayfarer.",
        path="/today",
        lines=tuple(sorted((g.title for g in due), key=str.lower)),
    )


#: Insight evidence keys shown in the weekly email, labelled as on the Insights page.
EVIDENCE_LABELS = {
    "n": "Days compared",
    "effect": "Effect size",
    "p": "p-value",
    "q": "False-discovery q",
    "idle_days": "Days idle",
    "last_activity": "Last activity",
    "rate": "Recent pace per day",
    "required": "Needed pace per day",
    "days_left": "Days left",
    "projected_finish": "Projected finish",
    "change_per_4_weeks": "Change per 4 weeks",
    "length": "Length",
}


def _evidence(evidence: Mapping[str, Any]) -> str:
    parts = []
    for key, label in EVIDENCE_LABELS.items():
        value = evidence.get(key)
        if value is None:
            continue
        shown = f"{value:.3g}" if isinstance(value, float) else str(value)
        parts.append(f"{label}: {shown}")
    return "; ".join(parts)


def _weekly(db: Session, user_id: uuid.UUID, today: date) -> ReminderContent | None:
    from app.services.insights.engine import generate_insights
    from app.services.insights.frame import build_frame

    user = _user(db, user_id)
    if user is None:
        return None
    insights = generate_insights(build_frame(db, user, 90))[:WEEKLY_INSIGHTS]
    if not insights:
        return None
    lines = []
    for insight in insights:
        evidence = _evidence(insight.evidence)
        lines.append(f"{insight.title} ({evidence})" if evidence else insight.title)
    n = len(lines)
    return ReminderContent(
        heading="Your week in Wayfarer",
        intro="",
        push_body=f"{n} finding{'' if n == 1 else 's'} from your week.",
        path="/insights",
        lines=tuple(lines),
    )


CORE_KINDS: dict[str, ReminderKind] = {
    "checkin": ReminderKind("Check-in reminder", _checkin),
    "habits": ReminderKind("Habits due today", _habits),
    WEEKLY: ReminderKind("Weekly review email", _weekly),
}


def all_kinds(specs: Sequence["ModuleSpec"]) -> dict[str, ReminderKind]:
    kinds = dict(CORE_KINDS)
    for spec in specs:
        for key, kind in spec.reminders.items():
            kinds[f"{spec.id}.{key}"] = kind
    return kinds


def enabled_specs() -> list["ModuleSpec"]:
    from app.core.modules import load_modules

    return load_modules(get_settings().module_list)


# --- schedule ----------------------------------------------------------------------------


def _quiet(prefs: NotificationPrefs, at: time) -> bool:
    start, end = prefs.quiet_start, prefs.quiet_end
    if start is None or end is None or start == end:
        return False
    if start < end:
        return start <= at < end
    return at >= start or at < end  # wraps midnight


def due_kinds(
    prefs: NotificationPrefs,
    tz: str,
    now: datetime,
    sent: set[str],
    catchup: timedelta | None = None,
) -> list[str]:
    """Kinds whose local time passed within the catch-up window and haven't gone out today."""
    window = catchup or timedelta(minutes=get_settings().reminder_catchup_minutes)
    local = now.astimezone(ZoneInfo(tz))
    if _quiet(prefs, local.time()):
        return []
    due = []
    for kind, hhmm in (prefs.times or {}).items():
        if kind in sent:
            continue
        if kind == WEEKLY and local.weekday() != prefs.weekly_day:
            continue
        try:
            hour, minute = (int(x) for x in hhmm.split(":"))
            at = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        except ValueError:
            continue
        if at <= local < at + window:
            due.append(kind)
    return sorted(due)


def tick(db: Session, now: datetime | None = None) -> int:
    """Queue every reminder that just became due. Returns how many were queued."""
    now = now or datetime.now(UTC)
    db.execute(
        delete(NotificationLog).where(NotificationLog.local_date < (now - LOG_RETENTION).date())
    )
    rows = db.execute(
        select(NotificationPrefs, User)
        .join(User, User.id == NotificationPrefs.user_id)
        .where(NotificationPrefs.email | NotificationPrefs.push, User.purge_after.is_(None))
    ).all()
    queued = 0
    for prefs, user in rows:
        if not prefs.push and user.email_verified_at is None:
            continue
        local_date = now.astimezone(ZoneInfo(user.timezone)).date()
        sent = set(
            db.scalars(
                select(NotificationLog.kind).where(
                    NotificationLog.user_id == user.id, NotificationLog.local_date == local_date
                )
            )
        )
        for kind in due_kinds(prefs, user.timezone, now, sent):
            inserted = db.execute(
                pg_insert(NotificationLog)
                .values(user_id=user.id, kind=kind, local_date=local_date)
                .on_conflict_do_nothing()
                .returning(NotificationLog.id)
            ).scalar()
            if inserted is None:
                continue
            payload = {"user_id": str(user.id), "kind": kind, "local_date": local_date.isoformat()}
            queue.enqueue(db, DELIVER_KIND, payload, now=now)
            queued += 1
    if queued:
        logger.info("notifications queued", extra={"count": queued})
    return queued


# --- delivery ----------------------------------------------------------------------------


def unsubscribe_token(user_id: uuid.UUID) -> str:
    sig = _sign(user_id.hex)
    return f"{user_id.hex}.{sig}"


def user_for_unsubscribe(token: str) -> uuid.UUID | None:
    raw, _, sig = token.partition(".")
    try:
        user_id = uuid.UUID(hex=raw)
    except ValueError:
        return None
    return user_id if hmac.compare_digest(sig, _sign(user_id.hex)) else None


def _sign(value: str) -> str:
    key = hashlib.sha256(b"unsubscribe:" + get_settings().jwt_secret.encode()).digest()
    digest = hmac.new(key, value.encode(), hashlib.sha256).digest()[:18]
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def _api_url(path: str) -> str:
    """The API shares the app's origin (Caddy proxies /api), so mail clients can POST here."""
    return f"{get_settings().public_base_url.rstrip('/')}{path}"


def send_email_reminder(db: Session, user: User, content: ReminderContent, template: str) -> None:
    token = unsubscribe_token(user.id)
    params = {
        "heading": content.heading,
        "intro": content.intro,
        "lines": "\n".join(content.lines),
        "link": link(content.path),
        "settings_link": link("/settings#notifications"),
        "unsubscribe_link": link("/unsubscribe", token),
    }
    headers = [
        ("List-Unsubscribe", f"<{_api_url('/api/notifications/unsubscribe')}?token={token}>"),
        ("List-Unsubscribe-Post", "List-Unsubscribe=One-Click"),
    ]
    send_broadcast(db, user.email, template, params, headers)


def send_push(db: Session, user_id: uuid.UUID, msg: PushMessage) -> int:
    """Push to every device of the user; forget devices the push service says are gone."""
    sender = get_push_sender()
    sent = 0
    for sub in list(
        db.scalars(select(PushSubscription).where(PushSubscription.user_id == user_id))
    ):
        try:
            sender.send(PushTarget(sub.endpoint, sub.p256dh, sub.auth), msg)
        except PushGoneError:
            db.delete(sub)
            continue
        except PushTransportError as exc:
            logger.warning("push failed", extra={"subscription_id": str(sub.id), "error": str(exc)})
            continue
        sub.last_success_at = datetime.now(UTC)
        sent += 1
    db.flush()
    return sent


def deliver(
    db: Session, payload: Mapping[str, Any], specs: Sequence["ModuleSpec"] | None = None
) -> None:
    try:
        user_id = uuid.UUID(str(payload["user_id"]))
        kind_id = str(payload["kind"])
        today = date.fromisoformat(str(payload["local_date"]))
    except (KeyError, ValueError):
        return
    kind = all_kinds(enabled_specs() if specs is None else specs).get(kind_id)
    user = _user(db, user_id)
    prefs = db.scalar(select(NotificationPrefs).where(NotificationPrefs.user_id == user_id))
    if kind is None or user is None or prefs is None or user.purge_after is not None:
        return
    content = kind.build(db, user_id, today)
    if content is None:
        return
    if prefs.email and user.email_verified_at is not None:
        send_email_reminder(db, user, content, "weekly_review" if kind_id == WEEKLY else "reminder")
    pushed = 0
    if prefs.push:
        msg = PushMessage(content.heading, content.push_body, content.path, kind_id)
        pushed = send_push(db, user_id, msg)
    logger.info(
        "notification delivered",
        extra={"user_id": str(user_id), "kind": kind_id, "push": pushed, "email": prefs.email},
    )


def send_test(db: Session, user: User) -> tuple[int, bool]:
    """A test on every channel that can work right now: (devices pushed, email queued)."""
    content = ReminderContent(
        heading="Notifications work",
        intro="This is a test from your notification settings. Reminders will look like this.",
        push_body="Reminders from Wayfarer will look like this.",
        path="/settings#notifications",
    )
    pushed = send_push(
        db, user.id, PushMessage(content.heading, content.push_body, content.path, "test")
    )
    emailed = user.email_verified_at is not None
    if emailed:
        send_email_reminder(db, user, content, "reminder")
    return pushed, emailed


def prefs_for(db: Session, user_id: uuid.UUID) -> NotificationPrefs | None:
    return db.scalar(select(NotificationPrefs).where(NotificationPrefs.user_id == user_id))
