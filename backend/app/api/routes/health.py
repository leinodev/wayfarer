import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbDep
from app.core import oauth
from app.core.config import Settings, get_settings
from app.core.errors import error_response
from app.jobs.queue import worker_last_seen
from app.schemas.meta import AnalyticsOut, MetaOut, ReadyOut

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness: the process answers. No database call."""
    return {"status": "ok"}


@router.get("/health/ready", response_model=ReadyOut, responses={503: {}})
def ready(db: DbDep) -> ReadyOut | JSONResponse:
    """Readiness: the database answers. Also reports the worker heartbeat for uptime checks."""
    try:
        db.execute(text("SELECT 1"))
        last_seen = worker_last_seen(db)
    except SQLAlchemyError as exc:
        logger.warning("ready_check_failed", extra={"error_type": type(exc).__name__})
        return error_response(503, "unavailable", "Database unavailable")
    return ReadyOut(status="ok", worker_last_seen=last_seen)


@router.get("/meta", response_model=MetaOut)
def meta(settings: Annotated[Settings, Depends(get_settings)]) -> MetaOut:
    """Public: the running version and where to get its source (AGPL section 13)."""
    return MetaOut(
        version=settings.app_version,
        source_url=settings.source_url_for_version,
        sign_in_providers=list(oauth.providers(settings)),
        push_public_key=settings.vapid_public_key if settings.push_enabled else None,
        invite_only=settings.invite_only,
        feedback_url=settings.feedback_url or None,
        analytics=AnalyticsOut(
            script_url=settings.umami_script_url, website_id=settings.umami_website_id
        )
        if settings.umami_script_url and settings.umami_website_id
        else None,
    )
