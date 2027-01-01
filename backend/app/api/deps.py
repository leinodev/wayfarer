from collections.abc import Iterator
from datetime import date
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.dates import resolve_range, user_today
from app.core.errors import AuthError, ValidationAppError
from app.core.monitoring import set_user
from app.core.security import SESSION_COOKIE, decode_session
from app.db.session import SessionLocal
from app.models import User
from app.repositories.users import UserRepo
from app.services import retention
from app.services.calendar import MAX_CALENDAR_DAYS


def get_db() -> Iterator[Session]:
    """Commit on success, roll back on error. Repositories only flush."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# scope="function" commits before the response is sent, so the client never
# observes a 2xx for data that is not yet durable.
DbDep = Annotated[Session, Depends(get_db, scope="function")]


def get_current_user(request: Request, db: DbDep) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise AuthError("Not authenticated")
    claims = decode_session(token)
    user = UserRepo(db).get(claims.user_id)
    if user is None or not user.is_active or user.token_version != claims.version:
        raise AuthError("Not authenticated")
    request.state.user_id = str(user.id)
    set_user(request.state.user_id)
    retention.touch(db, user)
    return user


UserDep = Annotated[User, Depends(get_current_user, scope="function")]


def _invalid(loc: list[str], msg: str) -> ValidationAppError:
    return ValidationAppError(
        "Invalid request", details=[{"loc": loc, "msg": msg, "type": "value_error"}]
    )


def require_not_future(day: date, user: User, field: str) -> date:
    """Logging is for today or the past, judged in the user's own timezone."""
    if day > user_today(user.timezone):
        raise _invalid(["path", field], "You can't log a future date")
    return day


def calendar_range(start: date, end: date) -> tuple[date, date]:
    """An inclusive, ordered range of fewer than MAX_CALENDAR_DAYS days."""
    if start > end:
        raise _invalid(["query", "from"], "'from' must not be after 'to'")
    if (end - start).days >= MAX_CALENDAR_DAYS:
        raise _invalid(["query", "to"], f"A calendar can span at most {MAX_CALENDAR_DAYS} days")
    return start, end


def query_range(start: date | None, end: date | None, user: User) -> tuple[date, date]:
    try:
        return resolve_range(start, end, user_today(user.timezone))
    except ValueError as exc:
        raise _invalid(["query", "from"], str(exc)) from exc
