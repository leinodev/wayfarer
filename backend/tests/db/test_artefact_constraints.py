"""Schema guarantees for artefacts, their wikilink refs and their files."""

import uuid
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Artefact, ArtefactFile, ArtefactFileStatus, ArtefactRef
from tests.factories import make_artefact, make_artefact_file, make_goal, make_user


def assert_rejected(db: Session, obj: Any) -> None:
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(obj)
        db.flush()


def test_defaults(db: Session) -> None:
    goal = make_goal(db, make_user(db))
    artefact = make_artefact(db, goal, title="Syllabus")
    assert artefact.body == ""
    assert artefact.created_at is not None
    f = make_artefact_file(db, artefact, status=None)
    db.refresh(f)
    assert f.status == ArtefactFileStatus.PENDING


def test_titles_are_unique_per_user_ignoring_case(db: Session) -> None:
    user = make_user(db)
    goal = make_goal(db, user)
    make_artefact(db, goal, title="Course Syllabus")
    assert_rejected(db, Artefact(user_id=user.id, goal_id=goal.id, title="course syllabus"))
    other = make_goal(db, make_user(db))
    make_artefact(db, other, title="Course Syllabus")  # another user may reuse it


def test_body_is_capped(db: Session) -> None:
    goal = make_goal(db, make_user(db))
    too_long = "x" * 100_001
    assert_rejected(db, Artefact(user_id=goal.user_id, goal_id=goal.id, title="Big", body=too_long))
    make_artefact(db, goal, title="Just fits", body="x" * 100_000)


def test_file_size_must_be_positive(db: Session) -> None:
    artefact = make_artefact(db, make_goal(db, make_user(db)))
    assert_rejected(
        db,
        ArtefactFile(
            user_id=artefact.user_id,
            artefact_id=artefact.id,
            storage_key=f"k/{uuid.uuid4()}",
            filename="empty.txt",
            content_type="text/plain",
            size_bytes=0,
        ),
    )


def test_a_ref_cannot_point_at_its_own_source(db: Session) -> None:
    artefact = make_artefact(db, make_goal(db, make_user(db)), title="Self")
    ref = ArtefactRef(
        user_id=artefact.user_id,
        source_artefact_id=artefact.id,
        target_artefact_id=artefact.id,
        target_title="Self",
        target_key="self",
    )
    assert_rejected(db, ref)


def test_one_ref_per_target_per_source(db: Session) -> None:
    a = make_artefact(db, make_goal(db, make_user(db)))
    kw = {"user_id": a.user_id, "source_artefact_id": a.id, "target_title": "X", "target_key": "x"}
    db.add(ArtefactRef(**kw))
    db.flush()
    assert_rejected(db, ArtefactRef(**kw))


def test_deleting_a_goal_keeps_its_artefacts_unattached(db: Session) -> None:
    goal = make_goal(db, make_user(db))
    artefact = make_artefact(db, goal, title="Keep me")
    db.delete(goal)
    db.flush()
    db.expire_all()
    kept = db.scalar(select(Artefact).where(Artefact.id == artefact.id))
    assert kept is not None
    assert kept.goal_id is None


def test_deleting_an_artefact_removes_files_and_unresolves_refs(db: Session) -> None:
    goal = make_goal(db, make_user(db))
    source = make_artefact(db, goal, title="Source")
    target = make_artefact(db, goal, title="Target")
    make_artefact_file(db, target)
    ref = ArtefactRef(
        user_id=goal.user_id,
        source_artefact_id=source.id,
        target_artefact_id=target.id,
        target_title="Target",
        target_key="target",
    )
    db.add(ref)
    db.flush()
    db.delete(target)
    db.flush()
    db.expire_all()
    assert db.scalars(select(ArtefactFile)).all() == []
    kept = db.scalar(select(ArtefactRef).where(ArtefactRef.id == ref.id))
    assert kept is not None
    assert kept.target_artefact_id is None
