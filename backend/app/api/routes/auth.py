import logging

from fastapi import APIRouter, Request, Response

from app.api.deps import DbDep, UserDep
from app.core.config import get_settings
from app.core.errors import AuthError, RateLimitError
from app.core.security import (
    SESSION_COOKIE,
    bump_sessions,
    create_access_token,
    verify_password_or_dummy,
)
from app.models import User
from app.repositories.users import UserRepo
from app.schemas.auth import (
    CompleteSignupIn,
    DeletionOut,
    EmailIn,
    LoginIn,
    RegisterIn,
    ResetPasswordIn,
    StatusOut,
    TokenIn,
    UserOut,
)
from app.services import accounts, deletion

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


def set_session_cookie(response: Response, user: User) -> None:
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        create_access_token(user.id, version=user.token_version),
        max_age=settings.jwt_expire_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/", samesite="lax", httponly=True)


@router.post("/register", response_model=StatusOut, status_code=202)
def register(payload: RegisterIn, request: Request, db: DbDep) -> dict[str, str]:
    """Always 202: a new address gets a link to finish signing up, a registered one a note."""
    accounts.limit_email_requests(request, "register", payload.email)
    accounts.start_signup(
        db, payload.email, payload.display_name, payload.timezone, payload.invite_code
    )
    logger.info("signup_requested")
    return accounts.SENT


@router.post("/register/complete", response_model=UserOut, status_code=201)
def complete_registration(payload: CompleteSignupIn, response: Response, db: DbDep) -> User:
    user = accounts.complete_signup(db, payload.token, payload.password)
    set_session_cookie(response, user)
    logger.info("user_registered", extra={"user_id": str(user.id)})
    return user


@router.post("/login", response_model=UserOut)
def login(payload: LoginIn, request: Request, response: Response, db: DbDep) -> User:
    limiter = request.app.state.login_limiter
    key = (accounts.client_ip(request), payload.email)
    wait = limiter.retry_after(key)
    if wait is not None:
        logger.warning("login_rate_limited")
        minutes = max(1, round(wait / 60))
        raise RateLimitError(
            f"Too many failed sign-in attempts. Try again in about {minutes} min.",
            details={"retry_after": wait},
        )
    user = UserRepo(db).get_by_email(payload.email)
    ok = verify_password_or_dummy(payload.password, user.password_hash if user else None)
    if user is None or not ok or not user.is_active:
        limiter.record_failure(key)
        logger.info("login_failed")
        raise AuthError("Invalid email or password")
    limiter.reset(key)
    set_session_cookie(response, user)
    logger.info("login_succeeded", extra={"user_id": str(user.id)})
    return user


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    clear_session_cookie(response)


@router.post("/sessions/revoke", status_code=204)
def sign_out_everywhere(user: UserDep, response: Response) -> None:
    """End every session, this one included."""
    bump_sessions(user)
    clear_session_cookie(response)
    logger.info("sessions_revoked", extra={"user_id": str(user.id)})


@router.post("/verify/resend", response_model=StatusOut, status_code=202)
def resend_verification(user: UserDep, request: Request, db: DbDep) -> dict[str, str]:
    accounts.limit_email_requests(request, "verify", str(user.id))
    accounts.send_verification(db, user)
    return accounts.SENT


@router.post("/verify", response_model=StatusOut)
def verify_email(payload: TokenIn, db: DbDep) -> dict[str, str]:
    """Works without a session: the link may open in another browser."""
    user = accounts.verify_email(db, payload.token)
    logger.info("email_verified", extra={"user_id": str(user.id)})
    return {"status": "verified"}


@router.post("/password/forgot", response_model=StatusOut, status_code=202)
def forgot_password(payload: EmailIn, request: Request, db: DbDep) -> dict[str, str]:
    """Always 202, whether or not the address has an account."""
    accounts.limit_email_requests(request, "reset", payload.email)
    accounts.start_password_reset(db, payload.email)
    logger.info("password_reset_requested")
    return accounts.SENT


@router.post("/password/reset", response_model=UserOut)
def reset_password(payload: ResetPasswordIn, response: Response, db: DbDep) -> User:
    """Sets the password, ends every session and signs this browser in again."""
    user = accounts.reset_password(db, payload.token, payload.password)
    set_session_cookie(response, user)
    logger.info("password_reset", extra={"user_id": str(user.id)})
    return user


@router.post("/email/confirm", response_model=UserOut)
def confirm_email_change(payload: TokenIn, response: Response, db: DbDep) -> User:
    user = accounts.confirm_email_change(db, payload.token)
    set_session_cookie(response, user)
    logger.info("email_changed", extra={"user_id": str(user.id)})
    return user


@router.post("/deletion/confirm", response_model=DeletionOut)
def confirm_deletion(payload: TokenIn, response: Response, db: DbDep) -> DeletionOut:
    """The emailed link for accounts without a password: starts the grace period."""
    _, purge_after = deletion.confirm_with_token(db, payload.token)
    clear_session_cookie(response)
    return DeletionOut(status="scheduled", purge_after=purge_after)


@router.post("/deletion/cancel", response_model=StatusOut)
def cancel_deletion(payload: TokenIn, db: DbDep) -> dict[str, str]:
    deletion.cancel_with_token(db, payload.token)
    return {"status": "cancelled"}
