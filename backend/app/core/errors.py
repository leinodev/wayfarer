import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

_HTTP_CODES = {
    400: "bad_request",
    401: "unauthorized",
    402: "plan_limit",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    429: "rate_limited",
}


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, details: Any = None):
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(AppError):
    status_code, code = 404, "not_found"


class ConflictError(AppError):
    status_code, code = 409, "conflict"


class AuthError(AppError):
    status_code, code = 401, "unauthorized"


class ValidationAppError(AppError):
    status_code, code = 422, "validation_error"


class PlanLimitError(AppError):
    """Over a Free plan limit: the web app shows an upgrade prompt."""

    status_code, code = 402, "plan_limit"


class RateLimitError(AppError):
    status_code, code = 429, "rate_limited"


def field_detail(field: str, msg: str) -> dict[str, Any]:
    """One request-body field error, shaped like FastAPI's so the UI maps it onto the field."""
    return {"loc": ["body", field], "msg": msg, "type": "value_error"}


def field_error(title: str, field: str, msg: str) -> ValidationAppError:
    return ValidationAppError(title, details=[field_detail(field, msg)])


def error_response(status_code: int, code: str, message: str, details: Any = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details}},
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def _app_error(_: Request, exc: AppError) -> JSONResponse:
        response = error_response(exc.status_code, exc.code, exc.message, exc.details)
        if isinstance(exc, RateLimitError) and isinstance(exc.details, dict):
            response.headers["Retry-After"] = str(exc.details.get("retry_after", 60))
        return response

    @app.exception_handler(RequestValidationError)
    def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = jsonable_encoder(
            [{k: v for k, v in e.items() if k in ("loc", "msg", "type")} for e in exc.errors()]
        )
        return error_response(422, "validation_error", "Invalid request", details)

    @app.exception_handler(IntegrityError)
    def _integrity(_: Request, exc: IntegrityError) -> JSONResponse:
        # Never log str(exc.orig): Postgres puts the conflicting values (emails, titles) in it.
        diag = getattr(exc.orig, "diag", None)
        logger.warning(
            "integrity_error",
            extra={
                "constraint": getattr(diag, "constraint_name", None),
                "error_type": type(exc.orig).__name__,
            },
        )
        return error_response(409, "conflict", "Conflicts with existing data")

    @app.exception_handler(StarletteHTTPException)
    def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_CODES.get(exc.status_code, "http_error")
        return error_response(exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_error", extra={"path": request.url.path})
        return error_response(500, "internal_error", "Internal server error")
