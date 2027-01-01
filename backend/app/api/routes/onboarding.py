"""The welcome flow: templates, sample data, the check-in reminder time, and a first log."""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Response
from sqlalchemy import select

from app.api.deps import DbDep, UserDep
from app.core.dates import user_today
from app.core.errors import ConflictError, field_error
from app.models import Goal, GoalKind, NotificationPrefs
from app.onboarding.templates import apply_template, load_templates, template_by_id
from app.schemas.onboarding import DemoOut, FirstLogOut, OnboardingIn, OnboardingOut, TemplateOut
from app.services import demo

logger = logging.getLogger(__name__)
router = APIRouter(tags=["onboarding"])

FIRST_LOG_LIMIT = 3


class AlreadyOnboardedError(ConflictError):
    code = "already_onboarded"


@router.get("/onboarding/templates", response_model=list[TemplateOut])
def list_templates() -> list[TemplateOut]:
    out = []
    for template in load_templates():
        goals = template.all_goals()
        out.append(
            TemplateOut(
                id=template.id,
                area=template.area,
                title=template.title,
                summary=template.summary,
                goal_count=len(goals),
                habit_count=sum(g.kind == "habit" for g in goals),
            )
        )
    return out


def _store_reminder(db: DbDep, user: UserDep, at: str, email: bool) -> None:
    prefs = db.scalar(select(NotificationPrefs).where(NotificationPrefs.user_id == user.id))
    if prefs is None:
        prefs = NotificationPrefs(user_id=user.id, times={})
        db.add(prefs)
    prefs.times = {**(prefs.times or {}), "checkin": at}
    prefs.email = prefs.email or (email and user.email_verified)


@router.post("/onboarding/complete", response_model=OnboardingOut)
def complete(body: OnboardingIn, db: DbDep, user: UserDep) -> OnboardingOut:
    if user.onboarded_at is not None:
        raise AlreadyOnboardedError("Setup is already done")
    templates = []
    for template_id in dict.fromkeys(body.templates):
        template = template_by_id(template_id)
        if template is None:
            raise field_error("Unknown template", "templates", f"Unknown template: {template_id}")
        templates.append(template)

    created: list[Goal] = []
    for template in templates:
        created += apply_template(db, user, template)
    if body.sample_data and not demo.has_demo(db, user):
        demo.create_demo(db, user, user_today(user.timezone))
    if body.checkin_time:
        _store_reminder(db, user, body.checkin_time, body.email_reminder)
    user.onboarded_at = datetime.now(UTC)
    db.flush()
    logger.info(
        "onboarding_completed",
        extra={
            "user_id": str(user.id),
            "templates": len(templates),
            "sample_data": body.sample_data,
            "areas": ",".join(body.areas),
        },
    )
    loggable = [g for g in created if g.parent_goal_id is None and g.kind != GoalKind.MILESTONE]
    return OnboardingOut(
        created_goal_ids=[g.id for g in created],
        first_log=[
            FirstLogOut(id=g.id, title=g.title, kind=g.kind.value, unit=g.unit)
            for g in loggable[:FIRST_LOG_LIMIT]
        ],
    )


@router.post("/onboarding/skip", status_code=204)
def skip(db: DbDep, user: UserDep) -> Response:
    if user.onboarded_at is None:
        user.onboarded_at = datetime.now(UTC)
        db.flush()
        logger.info("onboarding_skipped", extra={"user_id": str(user.id)})
    return Response(status_code=204)


@router.get("/demo", response_model=DemoOut)
def get_demo(db: DbDep, user: UserDep) -> DemoOut:
    return DemoOut(active=demo.has_demo(db, user))


@router.post("/demo", response_model=DemoOut, status_code=201)
def create_demo(db: DbDep, user: UserDep) -> DemoOut:
    demo.create_demo(db, user, user_today(user.timezone))
    return DemoOut(active=True)


@router.delete("/demo", status_code=204)
def remove_demo(db: DbDep, user: UserDep) -> Response:
    demo.remove_demo(db, user)
    return Response(status_code=204)
