"""Phase 3 schema: exports, imports, deletion and retention columns."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DataExport, DataImport, EmailTokenPurpose, TransferStatus, User
from tests.factories import make_user


def test_new_users_start_active_and_not_scheduled(db: Session) -> None:
    user = make_user(db)
    db.refresh(user)
    assert user.last_active_at is not None
    assert user.inactivity_notice == 0
    assert user.purge_after is None
    assert user.deletion_requested_at is None
    assert user.deletion_scheduled is False


def test_deletion_scheduled_follows_purge_after(db: Session) -> None:
    user = make_user(db)
    user.purge_after = datetime.now(UTC) + timedelta(days=7)
    assert user.deletion_scheduled is True


def test_exports_and_imports_belong_to_a_user_and_go_with_them(db: Session) -> None:
    user = make_user(db)
    export = DataExport(user_id=user.id)
    imported = DataImport(user_id=user.id, object_key=f"users/{user.id}/imports/x.zip")
    db.add_all([export, imported])
    db.flush()
    db.refresh(export)
    db.refresh(imported)
    assert export.status is TransferStatus.PENDING
    assert imported.status is TransferStatus.PENDING
    assert export.created_at is not None

    db.delete(user)
    db.flush()
    db.expunge_all()
    assert db.scalars(select(DataExport).where(DataExport.id == export.id)).first() is None
    assert db.scalars(select(DataImport).where(DataImport.id == imported.id)).first() is None


def test_deletion_token_purposes_exist() -> None:
    assert EmailTokenPurpose.CONFIRM_DELETION.value == "confirm_deletion"
    assert EmailTokenPurpose.CANCEL_DELETION.value == "cancel_deletion"


def test_user_count_query_still_works(db: Session) -> None:
    make_user(db)
    assert db.scalars(select(User)).first() is not None
