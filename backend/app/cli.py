"""Operator commands.

    python -m app.cli create-user --email E --name N [--timezone TZ] < password
    python -m app.cli purge-user --email E --yes
    python -m app.cli vapid-keys
    python -m app.cli notify-now --email E --kind K

create-user makes a ready-to-use account without email: for the production smoke test and
the first account on a new server. The password is read from stdin so it never shows up in
the process list or the shell history; the email counts as confirmed.

purge-user deletes an account and all its data now, without the grace period (an erasure
request handled by hand). It needs --yes.

vapid-keys prints a new web push key pair for VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY. Changing
the pair later invalidates every browser's subscription.

notify-now delivers one reminder kind (checkin, habits, weekly, finances.bills...) to one
user right away, through their saved channels: for checking email and push on a server.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import TYPE_CHECKING, TextIO

from pydantic import BaseModel, EmailStr, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import User
from app.schemas.common import DisplayName, Password, Timezone

if TYPE_CHECKING:
    from app.core.storage import Storage

USAGE = (
    "usage: python -m app.cli create-user --email EMAIL --name NAME [--timezone TZ] < password\n"
    "       python -m app.cli purge-user --email EMAIL --yes\n"
    "       python -m app.cli vapid-keys\n"
    "       python -m app.cli notify-now --email EMAIL --kind KIND\n"
    "       python -m app.cli invites create --count N [--uses 1] [--days D] [--note TEXT]\n"
    "       python -m app.cli invites list\n"
    "       python -m app.cli metrics [--weeks 8] [--json]\n"
    "       python -m app.cli billing-dev [--end-trial EMAIL] [--reset-founders]  (dev/test only)"
)


class NewUser(BaseModel):
    email: EmailStr
    display_name: DisplayName
    timezone: Timezone
    password: Password

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise ValueError(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="python -m app.cli", add_help=False)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    create = commands.add_parser("create-user", add_help=False)
    create.add_argument("--email", required=True)
    create.add_argument("--name", required=True)
    create.add_argument("--timezone", default="UTC")
    purge = commands.add_parser("purge-user", add_help=False)
    purge.add_argument("--email", required=True)
    purge.add_argument("--yes", action="store_true")
    commands.add_parser("vapid-keys", add_help=False)
    notify = commands.add_parser("notify-now", add_help=False)
    notify.add_argument("--email", required=True)
    notify.add_argument("--kind", required=True)
    inv = commands.add_parser("invites", add_help=False)
    inv.add_argument("action", choices=["create", "list"])
    inv.add_argument("--count", type=int, default=1)
    inv.add_argument("--uses", type=int, default=1)
    inv.add_argument("--days", type=int)
    inv.add_argument("--note")
    report = commands.add_parser("metrics", add_help=False)
    report.add_argument("--weeks", type=int, default=8)
    report.add_argument("--json", action="store_true")
    dev = commands.add_parser("billing-dev", add_help=False)
    dev.add_argument("--end-trial")
    dev.add_argument("--reset-founders", action="store_true")
    return parser


def create_user(db: Session, new: NewUser) -> User | None:
    """The new user, or None when the email is taken."""
    if db.scalar(select(User.id).where(User.email == new.email)) is not None:
        return None
    user = User(
        email=new.email,
        display_name=new.display_name,
        timezone=new.timezone,
        password_hash=hash_password(new.password),
        email_verified_at=datetime.now(UTC),
    )
    db.add(user)
    db.commit()
    return user


def main(
    argv: Sequence[str],
    *,
    stdin: TextIO = sys.stdin,
    db: Session | None = None,
    storage: "Storage | None" = None,
) -> int:
    try:
        args = _parser().parse_args(list(argv))
    except ValueError:
        print(USAGE, file=sys.stderr)
        return 2
    if args.command == "purge-user":
        if not args.yes:
            print(USAGE, file=sys.stderr)
            return 2
        return _with_session(db, lambda s: _purge(s, args.email, storage))
    if args.command == "vapid-keys":
        return _vapid_keys()
    if args.command == "notify-now":
        return _with_session(db, lambda s: _notify_now(s, args.email, args.kind))
    if args.command == "invites":
        return _with_session(db, lambda s: _invites(s, args))
    if args.command == "metrics":
        return _with_session(db, lambda s: _metrics(s, args.weeks, args.json))
    if args.command == "billing-dev":
        return _with_session(db, lambda s: _billing_dev(s, args.end_trial, args.reset_founders))

    try:
        new = NewUser(
            email=args.email,
            display_name=args.name,
            timezone=args.timezone,
            password=stdin.readline().rstrip("\r\n"),
        )
    except ValidationError as exc:
        # Field names and rules only: never the values (one of them is the password).
        for error in exc.errors():
            field = ".".join(str(part) for part in error["loc"])
            print(f"{field}: {error['msg']}", file=sys.stderr)
        return 2

    return _with_session(db, lambda s: _create(s, new))


def _with_session(db: Session | None, work: Callable[[Session], int]) -> int:
    if db is not None:
        return work(db)
    from app.db.session import SessionLocal

    with SessionLocal() as session:
        return work(session)


def _purge(db: Session, email: str, storage: "Storage | None") -> int:
    from app.core.email import get_email_sender
    from app.core.storage import get_job_storage
    from app.services import deletion

    user = db.scalars(select(User).where(User.email == email.strip().lower())).first()
    if user is None:
        print("no user with this email", file=sys.stderr)
        return 1
    user_id = user.id
    deletion.purge_user(
        db, user, deletion.purge_specs(), storage or get_job_storage(), get_email_sender()
    )
    db.commit()
    print(f"purged user {user_id}")
    return 0


def _vapid_keys() -> int:
    from cryptography.hazmat.primitives import serialization
    from py_vapid import Vapid02, b64urlencode

    vapid = Vapid02()
    vapid.generate_keys()
    public = vapid.public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    private = vapid.private_key.private_numbers().private_value.to_bytes(32, "big")
    print(f"VAPID_PUBLIC_KEY={b64urlencode(public)}")
    print(f"VAPID_PRIVATE_KEY={b64urlencode(private)}")
    return 0


def _notify_now(db: Session, email: str, kind: str) -> int:
    from app.core.dates import user_today
    from app.services import notifications

    user = db.scalars(select(User).where(User.email == email.strip().lower())).first()
    if user is None:
        print("no user with this email", file=sys.stderr)
        return 1
    if kind not in notifications.all_kinds(notifications.enabled_specs()):
        print(f"unknown reminder kind: {kind}", file=sys.stderr)
        return 2
    payload = {
        "user_id": str(user.id),
        "kind": kind,
        "local_date": user_today(user.timezone).isoformat(),
    }
    notifications.deliver(db, payload)
    db.commit()
    print(f"delivered {kind} to user {user.id} (nothing is sent when there is nothing due)")
    return 0


def _invites(db: Session, args: argparse.Namespace) -> int:
    from app.services import invites

    if args.action == "list":
        for row in invites.summary(db):
            expires = row["expires_at"].date().isoformat() if row["expires_at"] else "never"
            print(f"{row['uses']}/{row['max_uses']}  expires {expires}  {row['note'] or ''}")
        return 0
    try:
        codes = invites.create(db, args.count, args.uses, args.note, args.days)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    db.commit()
    print("\n".join(codes))
    return 0


def _metrics(db: Session, weeks: int, as_json: bool) -> int:
    import json

    from app.services import metrics

    rows = metrics.weekly(db, weeks=max(1, min(weeks, 104)))
    print(json.dumps([r.as_dict() for r in rows]) if as_json else metrics.format_table(rows))
    return 0


def _billing_dev(db: Session, end_trial: str | None, reset_founders: bool) -> int:
    """E2E helpers for the billing journeys: an account past its trial, founder seats unsold."""
    from datetime import timedelta

    from sqlalchemy import update

    from app.core.config import get_settings
    from app.models import BillingCounter

    settings = get_settings()
    if settings.app_env == "prod":
        print("billing-dev is not available in production", file=sys.stderr)
        return 2
    if end_trial:
        user = db.scalars(select(User).where(User.email == end_trial.strip().lower())).first()
        if user is None:
            print("no user with this email", file=sys.stderr)
            return 1
        user.created_at = datetime.now(UTC) - timedelta(days=settings.billing_trial_days + 1)
    if reset_founders:
        db.execute(update(BillingCounter).where(BillingCounter.name == "founder").values(used=0))
    db.commit()
    return 0


def _create(db: Session, new: NewUser) -> int:
    user = create_user(db, new)
    if user is None:
        print("a user with this email already exists", file=sys.stderr)
        return 1
    print(f"created user {user.id}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
