import logging
import time
import uuid
from collections.abc import Awaitable, Callable, Sequence

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    artefact_files,
    artefacts,
    auth,
    billing,
    calendar,
    checkins,
    dashboard,
    data,
    goals,
    graph,
    groups,
    health,
    insights,
    links,
    notifications,
    oauth,
    onboarding,
    progress,
    today,
    users,
)
from app.api.routes import (
    modules as modules_route,
)
from app.core.config import Settings, get_settings
from app.core.errors import error_response, register_error_handlers
from app.core.logging import configure_logging
from app.core.modules import load_modules
from app.core.monitoring import init_monitoring
from app.core.rate_limit import (
    EMAIL_WINDOW_SECONDS,
    FailureLimiter,
    Limiter,
    PgFailureLimiter,
)

logger = logging.getLogger("wayfarer")

_STATE_CHANGING = {"POST", "PUT", "PATCH", "DELETE"}
#: Generous for JSON (the largest legit payload is a goal with long notes).
MAX_BODY_BYTES = 1_048_576
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}
#: JSON-only API: nothing may load or frame it. (/docs is left alone so Swagger UI works.)
API_CSP = "default-src 'none'; frame-ancestors 'none'"


def _has_body(request: Request) -> bool:
    length = request.headers.get("content-length")
    return (length is not None and length != "0") or "transfer-encoding" in request.headers


#: Apple posts its sign-in answer as a form (response_mode=form_post); the signed state cookie
#: protects that callback instead.
FORM_POST_PATHS = frozenset(
    {
        "/api/auth/oauth/apple/callback",
        # RFC 8058 one-click unsubscribe from mail clients; authorised by its signed token.
        "/api/notifications/unsubscribe",
    }
)


def _is_json(request: Request) -> bool:
    return request.headers.get("content-type", "").split(";")[0].strip() == "application/json"


def _login_limiter(settings: Settings) -> Limiter:
    if settings.rate_limit_backend == "postgres":
        from app.db.session import SessionLocal

        return PgFailureLimiter(SessionLocal, settings.rate_limit_secret)
    return FailureLimiter()


def _email_limiters(settings: Settings) -> tuple[Limiter, Limiter]:
    """(per address, per client IP) limits for endpoints that send email."""
    window = EMAIL_WINDOW_SECONDS
    per_address, per_ip = settings.email_requests_per_address, settings.email_requests_per_ip
    if settings.rate_limit_backend == "postgres":
        from app.db.session import SessionLocal

        secret = settings.rate_limit_secret
        return (
            PgFailureLimiter(SessionLocal, secret, max_failures=per_address, window_seconds=window),
            PgFailureLimiter(SessionLocal, secret, max_failures=per_ip, window_seconds=window),
        )
    return FailureLimiter(per_address, window), FailureLimiter(per_ip, window)


def create_app(modules: Sequence[str] | None = None) -> FastAPI:
    """`modules` overrides the MODULES setting (tests pass it explicitly)."""
    settings = get_settings()
    configure_logging(settings.log_format)
    init_monitoring(settings)

    app = FastAPI(title="Wayfarer API", version="0.1.0")
    app.state.login_limiter = _login_limiter(settings)
    app.state.address_limiter, app.state.ip_limiter = _email_limiters(settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def require_json_bodies(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # CSRF defence in depth (with SameSite=Lax): HTML forms cannot send JSON,
        # and a cross-origin JSON request needs a CORS preflight we do not grant.
        if (
            request.method in _STATE_CHANGING
            and _has_body(request)
            and not _is_json(request)
            and request.url.path not in FORM_POST_PATHS
        ):
            return error_response(415, "unsupported_media_type", "Request body must be JSON")
        length = request.headers.get("content-length")
        if length is not None and length.isdigit() and int(length) > MAX_BODY_BYTES:
            return error_response(413, "payload_too_large", "Request body is too large")
        response = await call_next(request)
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        if request.url.path.startswith("/api"):
            response.headers.setdefault("Content-Security-Policy", API_CSP)
        return response

    @app.middleware("http")
    async def log_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "ms": round((time.perf_counter() - start) * 1000, 1),
                "request_id": request_id,
                "user_id": getattr(request.state, "user_id", None),
            },
        )
        return response

    register_error_handlers(app)
    for module in (
        health,
        auth,
        oauth,
        users,
        groups,
        goals,
        links,
        artefacts,
        artefact_files,
        graph,
        calendar,
        progress,
        checkins,
        today,
        insights,
        dashboard,
        data,
        notifications,
        onboarding,
        billing,
        modules_route,
    ):
        app.include_router(module.router, prefix="/api")

    loaded = []
    for spec in load_modules(settings.module_list if modules is None else modules):
        try:
            for router in spec.routers:
                app.include_router(router, prefix="/api")
        except Exception:
            logger.exception("module_load_failed", extra={"module_id": spec.id})
            continue
        loaded.append(spec)
    app.state.modules = loaded
    return app


app = create_app()
