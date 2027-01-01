"""`python -m app.cli create-user`: an operator creates a ready-to-use account (smoke tests,
the first account on a new server) without email. The password comes from stdin."""

import io

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cli import main
from app.core.security import verify_password
from app.models import User
from tests.factories import make_user

GOOD = "operator-password-1"


def run(db: Session, argv: list[str], stdin: str = GOOD + "\n") -> int:
    return main(argv, stdin=io.StringIO(stdin), db=db)


def users(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User)) or 0


def test_creates_a_verified_account_with_that_password(db: Session, capsys) -> None:  # type: ignore[no-untyped-def]
    argv = ["create-user", "--email", "Ops@Example.com", "--name", "Ops"]
    code = run(db, [*argv, "--timezone", "Europe/Paris"])
    assert code == 0
    user = db.scalars(select(User).where(User.email == "ops@example.com")).one()
    assert user.display_name == "Ops"
    assert user.timezone == "Europe/Paris"
    assert user.email_verified
    assert user.password_hash and verify_password(GOOD, user.password_hash)
    out = capsys.readouterr().out
    assert str(user.id) in out
    assert GOOD not in out


def test_timezone_defaults_to_utc(db: Session) -> None:
    assert run(db, ["create-user", "--email", "utc@example.com", "--name", "Utc"]) == 0
    assert db.scalars(select(User).where(User.email == "utc@example.com")).one().timezone == "UTC"


def test_an_existing_email_is_refused(db: Session, capsys) -> None:  # type: ignore[no-untyped-def]
    make_user(db, email="taken@example.com")
    before = users(db)
    assert run(db, ["create-user", "--email", "taken@example.com", "--name", "X"]) == 1
    assert users(db) == before
    assert "already exists" in capsys.readouterr().err


def test_a_short_password_is_refused_without_echoing_it(db: Session, capsys) -> None:  # type: ignore[no-untyped-def]
    before = users(db)
    argv = ["create-user", "--email", "short@example.com", "--name", "X"]
    assert run(db, argv, stdin="tiny\n") == 2
    assert users(db) == before
    err = capsys.readouterr().err
    assert "password" in err
    assert "tiny" not in err


def test_an_invalid_email_is_refused(db: Session) -> None:
    assert run(db, ["create-user", "--email", "not-an-email", "--name", "X"]) == 2


def test_usage(db: Session, capsys) -> None:  # type: ignore[no-untyped-def]
    assert run(db, []) == 2
    assert run(db, ["create-user", "--email", "a@example.com"]) == 2
    assert "usage" in capsys.readouterr().err.lower()


def test_vapid_keys_prints_a_usable_pair(db: Session, capsys) -> None:  # type: ignore[no-untyped-def]
    from py_vapid import Vapid02

    assert run(db, ["vapid-keys"]) == 0
    out = dict(line.split("=", 1) for line in capsys.readouterr().out.split())
    assert len(out["VAPID_PUBLIC_KEY"]) == 87  # base64url of a 65-byte uncompressed P-256 point
    assert Vapid02.from_string(out["VAPID_PRIVATE_KEY"]) is not None


def test_notify_now_sends_one_reminder_to_one_user(db: Session, capsys) -> None:  # type: ignore[no-untyped-def]
    from app.models import NotificationPrefs
    from tests.emails import queued_emails

    user = make_user(db, email="remind@example.com")
    db.add(NotificationPrefs(user_id=user.id, email=True, push=False, times={}, weekly_day=6))
    db.flush()
    assert run(db, ["notify-now", "--email", "remind@example.com", "--kind", "checkin"]) == 0
    [email] = queued_emails(db)
    assert email["params"]["heading"] == "Time for your check-in"
    assert run(db, ["notify-now", "--email", "nobody@example.com", "--kind", "checkin"]) == 1


def test_billing_dev_ends_a_trial_and_resets_founder_seats(  # type: ignore[no-untyped-def]
    db: Session, monkeypatch, capsys
) -> None:
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import select

    from app.core.config import get_settings
    from app.models import BillingCounter

    user = make_user(db, email="trial@example.com")
    assert run(db, ["billing-dev", "--end-trial", "trial@example.com"]) == 0
    db.refresh(user)
    assert user.created_at < datetime.now(UTC) - timedelta(days=get_settings().billing_trial_days)
    assert run(db, ["billing-dev", "--end-trial", "nobody@example.com"]) == 1

    db.execute(BillingCounter.__table__.update().values(used=7))
    assert run(db, ["billing-dev", "--reset-founders"]) == 0
    assert db.scalar(select(BillingCounter.used).where(BillingCounter.name == "founder")) == 0

    monkeypatch.setattr(get_settings(), "app_env", "prod")
    assert run(db, ["billing-dev", "--reset-founders"]) == 2  # never in production
    assert "not available" in capsys.readouterr().err


def test_invites_create_and_list(db: Session, capsys) -> None:  # type: ignore[no-untyped-def]
    assert run(db, ["invites", "create", "--count", "2", "--uses", "3", "--note", "wave 1"]) == 0
    codes = capsys.readouterr().out.split()
    assert len(codes) == 2 and all(code.startswith("WAYF-") for code in codes)
    assert run(db, ["invites", "list"]) == 0
    listed = capsys.readouterr().out
    assert "wave 1" in listed and "0/3" in listed
    assert not any(code in listed for code in codes)


def test_metrics_report(db: Session, capsys) -> None:  # type: ignore[no-untyped-def]
    import json

    make_user(db)
    assert run(db, ["metrics", "--weeks", "2", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 2
    assert set(rows[0]) == {
        "week_start",
        "signups",
        "activated",
        "retained_w1",
        "retained_w4",
        "paid",
        "churned",
    }
    assert rows[-1]["signups"] >= 1
    assert run(db, ["metrics", "--weeks", "2"]) == 0
    assert "week" in capsys.readouterr().out.lower()
