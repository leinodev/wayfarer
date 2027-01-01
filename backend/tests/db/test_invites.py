import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import InviteCode
from app.services import invites

CODE = re.compile(r"WAYF-[A-HJKMNP-Z2-9]{4}-[A-HJKMNP-Z2-9]{4}")


def test_codes_are_readable_unique_and_stored_hashed(db: Session) -> None:
    codes = invites.create(db, count=5, uses=1, note="reddit", days=30)
    assert len(set(codes)) == 5
    assert all(CODE.fullmatch(code) for code in codes)
    rows = list(db.scalars(select(InviteCode)))
    assert len(rows) == 5
    assert all(len(row.code_hash) == 64 for row in rows)
    stored = " ".join(f"{row.code_hash} {row.note}" for row in rows)
    assert not any(code.split("-", 1)[1].replace("-", "") in stored for code in codes)
    assert not hasattr(InviteCode, "code")


def test_typing_is_forgiving(db: Session) -> None:
    [code] = invites.create(db, count=1)
    sloppy = code.lower().replace("-", " ")
    assert invites.find_valid(db, sloppy) is not None
    assert invites.find_valid(db, code.replace("-", "")) is not None


@pytest.mark.parametrize("code", ["", "WAYF-AAAA-AAAA", "nonsense", "x" * 200])
def test_unknown_codes(db: Session, code: str) -> None:
    invites.create(db, count=1)
    assert invites.find_valid(db, code) is None


def test_expired_codes(db: Session) -> None:
    [code] = invites.create(db, count=1, days=1)
    later = datetime.now(UTC) + timedelta(days=2)
    assert invites.find_valid(db, code, now=later) is None


def test_consuming_stops_at_the_limit(db: Session) -> None:
    [code] = invites.create(db, count=1, uses=2)
    invite = invites.find_valid(db, code)
    assert invite is not None
    invites.consume(db, invite.id)
    invites.consume(db, invite.id)
    with pytest.raises(invites.InviteUsedUpError):
        invites.consume(db, invite.id)
    assert invites.find_valid(db, code) is None


def test_the_summary_never_shows_codes(db: Session) -> None:
    codes = invites.create(db, count=2, uses=3, note="beta wave 1")
    invites.consume(db, invites.find_valid(db, codes[0]).id)  # type: ignore[union-attr]
    summary = invites.summary(db)
    assert sorted((s["note"], s["uses"], s["max_uses"]) for s in summary) == [
        ("beta wave 1", 0, 3),
        ("beta wave 1", 1, 3),
    ]
    assert all(set(s) == {"note", "uses", "max_uses", "expires_at", "created_at"} for s in summary)


@pytest.mark.parametrize(("count", "uses"), [(0, 1), (1, 0), (1001, 1)])
def test_bad_arguments(db: Session, count: int, uses: int) -> None:
    with pytest.raises(ValueError):
        invites.create(db, count=count, uses=uses)
