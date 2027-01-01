import logging

from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from app.api.deps import DbDep, UserDep
from app.api.routes.auth import clear_session_cookie, set_session_cookie
from app.core.errors import ConflictError, NotFoundError, field_error
from app.core.security import bump_sessions, hash_password, verify_password_or_dummy
from app.models import OAuthIdentity, OAuthProvider, User
from app.schemas.auth import (
    DeletionIn,
    DeletionOut,
    EmailChangeIn,
    IdentityOut,
    PasswordChangeIn,
    StatusOut,
    UserOut,
    UserUpdate,
)
from app.services import accounts, deletion

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserOut)
def get_me(user: UserDep) -> User:
    return user


@router.patch("/me", response_model=UserOut)
def update_me(payload: UserUpdate, user: UserDep, db: DbDep) -> User:
    for field, value in payload.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(user, field, value)
    db.flush()
    return user


@router.post("/me/password", status_code=204)
def change_password(
    payload: PasswordChangeIn, user: UserDep, response: Response, db: DbDep
) -> None:
    """Set a first password, or change it. Other sessions end; this one stays signed in."""
    if user.has_password and not verify_password_or_dummy(
        payload.current_password or "", user.password_hash
    ):
        raise field_error(
            "Current password is incorrect", "current_password", "Current password is incorrect"
        )
    user.password_hash = hash_password(payload.new_password)
    bump_sessions(user)
    db.flush()
    set_session_cookie(response, user)
    logger.info("password_changed", extra={"user_id": str(user.id)})


@router.post("/me/email", response_model=StatusOut, status_code=202)
def change_email(
    payload: EmailChangeIn, user: UserDep, request: Request, db: DbDep
) -> dict[str, str]:
    """Send a confirmation link to the new address; nothing changes until it is opened."""
    if user.has_password and not verify_password_or_dummy(
        payload.password or "", user.password_hash
    ):
        raise field_error("Password is incorrect", "password", "Password is incorrect")
    if payload.new_email == user.email:
        raise field_error("That's already your email", "new_email", "That's already your email")
    accounts.limit_email_requests(request, "email-change", str(user.id))
    accounts.start_email_change(db, user, payload.new_email)
    logger.info("email_change_requested", extra={"user_id": str(user.id)})
    return accounts.SENT


def _identities(db: DbDep, user: User) -> list[OAuthIdentity]:
    return list(
        db.scalars(
            select(OAuthIdentity)
            .where(OAuthIdentity.user_id == user.id)
            .order_by(OAuthIdentity.created_at)
        )
    )


@router.get("/me/identities", response_model=list[IdentityOut])
def list_identities(user: UserDep, db: DbDep) -> list[OAuthIdentity]:
    """Connected Google and Apple accounts."""
    return _identities(db, user)


@router.delete("/me/identities/{provider}", status_code=204)
def unlink_identity(provider: OAuthProvider, user: UserDep, db: DbDep) -> None:
    linked = _identities(db, user)
    identity = next((i for i in linked if i.provider == provider), None)
    if identity is None:
        raise NotFoundError("Not connected")
    if not user.has_password and len(linked) == 1:
        raise ConflictError(
            "This is the only way you can sign in. Set a password first, then disconnect it."
        )
    db.delete(identity)
    db.flush()
    logger.info("identity_unlinked", extra={"user_id": str(user.id), "provider": provider.value})


@router.post("/me/deletion", response_model=DeletionOut, status_code=202)
def request_deletion(
    payload: DeletionIn, user: UserDep, response: Response, db: DbDep
) -> DeletionOut:
    """Schedule the account's deletion (password accounts) or email a link to confirm it."""
    if not user.has_password:
        deletion.send_confirmation(db, user)
        return DeletionOut(status="confirm_sent")
    if not verify_password_or_dummy(payload.password or "", user.password_hash):
        raise field_error("Password is incorrect", "password", "Password is incorrect")
    purge_after = deletion.schedule(db, user)
    clear_session_cookie(response)
    return DeletionOut(status="scheduled", purge_after=purge_after)


@router.delete("/me/deletion", response_model=UserOut)
def cancel_deletion(user: UserDep, db: DbDep) -> User:
    deletion.cancel(db, user)
    return user
