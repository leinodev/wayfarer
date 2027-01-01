"""Error monitoring through a self-hosted GlitchTip (Sentry-compatible). Off without SENTRY_DSN.

Nothing personal leaves the server. sentry-sdk's own data collection is switched off (no
user info, cookies, bodies, query strings, SQL parameters or frame variables), and
`scrub_event` / `scrub_breadcrumb` apply allow-lists again as a second layer. Exception
messages are dropped too, because database errors carry the statement's parameters; the
exception type and stack trace stay.
"""

from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit, urlunsplit

import sentry_sdk

from app.core.config import Settings

if TYPE_CHECKING:
    from sentry_sdk._types import DataCollectionUserOptions

ALLOWED_HEADERS = {"user-agent", "x-request-id"}
#: Log extras that are ids, counts or enums (see app.core.logging); anything else is dropped.
ALLOWED_EXTRA = {
    "attempts",
    "constraint",
    "error_type",
    "handlers",
    "job_id",
    "kind",
    "method",
    "module_id",
    "ms",
    "path",
    "request_id",
    "rows",
    "status",
    "user_id",
}
_HTTP_DATA = {"url", "method", "status_code"}
_HTTP_CATEGORIES = {"httplib", "http", "fetch", "xhr"}

DATA_COLLECTION: "DataCollectionUserOptions" = {
    "user_info": False,
    "cookies": {"mode": "off"},
    "http_headers": {"request": {"mode": "allowlist", "terms": sorted(ALLOWED_HEADERS)}},
    "http_bodies": [],
    "url_query_params": {"mode": "off"},
    "database_query_data": False,
    "queues": False,
    "stack_frame_variables": False,
}


def init_monitoring(settings: Settings) -> bool:
    """Start the SDK when a DSN is configured. Returns whether monitoring is on."""
    if not settings.sentry_dsn:
        return False
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment,
        release=settings.app_version,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        max_request_body_size="never",
        data_collection=DATA_COLLECTION,
        before_send=scrub_event,
        before_breadcrumb=scrub_breadcrumb,
    )
    return True


def _strip_query(url: object) -> str:
    parts = urlsplit(str(url))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _drop_frame_vars(holder: Any) -> None:
    if not isinstance(holder, dict):
        return
    for item in holder.get("values", []):
        for frame in (item.get("stacktrace") or {}).get("frames", []):
            frame.pop("vars", None)


def scrub_event(event: Any, hint: Any) -> Any:
    request = event.get("request")
    if isinstance(request, dict):
        clean: dict[str, Any] = {}
        if "url" in request:
            clean["url"] = _strip_query(request["url"])
        if "method" in request:
            clean["method"] = request["method"]
        headers = request.get("headers")
        if isinstance(headers, dict):
            clean["headers"] = {k: v for k, v in headers.items() if k.lower() in ALLOWED_HEADERS}
        event["request"] = clean
    user = event.get("user")
    if isinstance(user, dict):
        event["user"] = {"id": user["id"]} if "id" in user else {}
    exceptions = event.get("exception")
    if isinstance(exceptions, dict):
        for exc in exceptions.get("values", []):
            exc.pop("value", None)
    _drop_frame_vars(exceptions)
    _drop_frame_vars(event.get("threads"))
    logentry = event.get("logentry")
    if isinstance(logentry, dict):
        event["logentry"] = {"message": logentry.get("message", "")}
    extra = event.get("extra")
    if isinstance(extra, dict):
        event["extra"] = {k: v for k, v in extra.items() if k in ALLOWED_EXTRA}
    crumbs = event.get("breadcrumbs")
    if isinstance(crumbs, dict):
        crumbs["values"] = [scrub_breadcrumb(c, None) for c in crumbs.get("values", [])]
    return event


def scrub_breadcrumb(crumb: Any, hint: Any) -> Any:
    category = str(crumb.get("category") or "")
    data = crumb.get("data")
    if category == "query" or category.startswith("db"):
        crumb.pop("data", None)
    elif crumb.get("type") == "http" or category in _HTTP_CATEGORIES:
        if isinstance(data, dict):
            crumb["data"] = {
                k: (_strip_query(v) if k == "url" else v)
                for k, v in data.items()
                if k in _HTTP_DATA
            }
    elif isinstance(data, dict):
        crumb["data"] = {k: v for k, v in data.items() if k in ALLOWED_EXTRA}
    return crumb


def set_user(user_id: str) -> None:
    """Attach the signed-in user's id (only the id) to events from this request."""
    sentry_sdk.set_user({"id": user_id})


def _capture_with_tags(exc: BaseException, tags: dict[str, str]) -> None:
    with sentry_sdk.new_scope() as scope:
        for key, value in tags.items():
            scope.set_tag(key, value)
        sentry_sdk.capture_exception(exc)


def report_job_failure(exc: BaseException, job_id: str, kind: str) -> None:
    """A job gave up. No-op when monitoring is off (the SDK has no client then)."""
    _capture_with_tags(exc, {"job_id": job_id, "kind": kind})
