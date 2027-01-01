"""Export, import and deletion of one user's data across core and both modules."""

import json
import uuid
from datetime import date
from typing import Any

import pytest
from sqlalchemy import MetaData, func, select
from sqlalchemy.orm import Session

from app.core.modules import KNOWN_MODULES, ModuleSpec, load_modules
from app.db.base import Base
from app.models import ArtefactFile, Goal, User
from app.services import portability as p
from modules.finances.models import FinItem
from scripts.seed_demo import seed_demo, seed_modules
from tests.factories import make_artefact, make_artefact_file, make_goal, make_step, make_user

TODAY = date(2026, 12, 1)
BOTH = ["finances", "travelling"]


def specs() -> list[ModuleSpec]:
    return load_modules(BOTH)


def metadatas() -> list[MetaData]:
    return [Base.metadata, *(s.metadata for s in specs())]


def owned_counts(db: Session, user_id: uuid.UUID) -> dict[str, int]:
    counts: dict[str, int] = {}
    for md in metadatas():
        for table in md.sorted_tables:
            if "user_id" in table.c and table.name not in p.CORE_SKIP:
                n = db.scalar(select(func.count()).where(table.c.user_id == user_id)) or 0
                counts[table.name] = n
    return counts


@pytest.fixture
def seeded(db: Session) -> User:
    user = seed_demo(db, TODAY)
    seed_modules(db, user, TODAY, BOTH)
    goal = db.scalars(select(Goal).where(Goal.user_id == user.id)).first()
    assert goal is not None
    art = make_artefact(db, goal, user)
    make_artefact_file(db, art)
    db.flush()
    return user


def roundtrip(document: dict[str, Any]) -> dict[str, Any]:
    """What the ZIP stores and the importer reads back."""
    loaded: dict[str, Any] = json.loads(json.dumps(document))
    return loaded


def test_every_module_has_the_data_rights_hooks() -> None:
    for spec in load_modules(KNOWN_MODULES):
        assert spec.export is not None, spec.id
        assert spec.import_rows is not None, spec.id
        assert spec.delete_user is not None, spec.id


def test_export_holds_every_owned_table_and_only_this_user(db: Session, seeded: User) -> None:
    other = make_user(db)
    make_step(db, make_goal(db, other))
    document = roundtrip(p.build_document(db, seeded, specs()))

    assert document["format"] == "wayfarer-export"
    assert document["version"] == 1
    assert document["account"]["email"] == seeded.email
    counts = owned_counts(db, seeded.id)
    exported = {
        **document["core"],
        **{t: r for m in document["modules"].values() for t, r in m.items()},
    }
    assert {t: len(rows) for t, rows in exported.items()} == counts
    assert sum(counts.values()) > 100  # the demo seed touches every table
    for rows in exported.values():
        assert all(row["user_id"] == str(seeded.id) for row in rows)
    for skipped in ("users", "email_tokens", "oauth_identities", "jobs", "data_exports"):
        assert skipped not in document["core"]
    assert "fin_fx_rates" not in document["modules"]["finances"]


def test_import_into_an_empty_account_reproduces_every_count(db: Session, seeded: User) -> None:
    document = roundtrip(p.build_document(db, seeded, specs()))
    target = make_user(db)

    result = p.import_document(db, target, document, specs())

    assert result.skipped == []
    assert owned_counts(db, target.id) == owned_counts(db, seeded.id)
    assert result.counts == owned_counts(db, target.id)


def test_imported_rows_get_new_ids_and_point_inside_the_new_account(
    db: Session, seeded: User
) -> None:
    document = roundtrip(p.build_document(db, seeded, specs()))
    target = make_user(db)
    p.import_document(db, target, document, specs())

    old_goals = set(db.scalars(select(Goal.id).where(Goal.user_id == seeded.id)))
    new_goals = set(db.scalars(select(Goal.id).where(Goal.user_id == target.id)))
    assert new_goals and not (old_goals & new_goals)

    parents = db.scalars(
        select(Goal.parent_goal_id).where(
            Goal.user_id == target.id, Goal.parent_goal_id.is_not(None)
        )
    ).all()
    assert parents and set(parents) <= new_goals

    linked = db.scalars(
        select(FinItem.goal_id).where(FinItem.user_id == target.id, FinItem.goal_id.is_not(None))
    ).all()
    assert linked and set(linked) <= new_goals

    keys = db.scalars(
        select(ArtefactFile.storage_key).where(ArtefactFile.user_id == target.id)
    ).all()
    assert keys and all(k.startswith(f"users/{target.id}/") for k in keys)


def test_references_outside_the_file_are_dropped_or_cleared(db: Session, seeded: User) -> None:
    """A crafted file must not point at someone else's rows."""
    victim_goal = make_goal(db, make_user(db))
    document = roundtrip(p.build_document(db, seeded, specs()))
    items = document["modules"]["finances"]["fin_items"]
    assert items
    items[0]["goal_id"] = str(victim_goal.id)  # nullable: cleared
    steps = document["core"]["goal_steps"]
    assert steps
    steps[0]["goal_id"] = str(victim_goal.id)  # required: the row is dropped
    stranger = str(uuid.uuid4())
    for row in document["core"]["goal_groups"]:
        row["user_id"] = stranger  # ignored: rows always belong to the importer

    target = make_user(db)
    result = p.import_document(db, target, document, specs())

    assert db.scalar(select(func.count()).select_from(Goal).where(Goal.id == victim_goal.id)) == 1
    assert result.counts["goal_steps"] == len(steps) - 1
    cleared = db.scalars(select(FinItem).where(FinItem.user_id == target.id)).all()
    assert victim_goal.id not in {i.goal_id for i in cleared}
    assert result.counts["goal_groups"] == len(document["core"]["goal_groups"])


def test_module_data_for_a_module_that_is_off_is_skipped(db: Session, seeded: User) -> None:
    document = roundtrip(p.build_document(db, seeded, specs()))
    target = make_user(db)
    result = p.import_document(db, target, document, load_modules(["finances"]))
    assert result.skipped == ["travelling"]
    assert "trv_trips" not in result.counts
    # Links to trips that weren't imported go with them.
    assert result.counts.get("fin_item_trips", 0) == 0


def test_unknown_format_or_version_is_refused(db: Session) -> None:
    target = make_user(db)
    with pytest.raises(p.ImportFileError) as bad:
        p.import_document(db, target, {"format": "other", "version": 1}, specs())
    assert bad.value.code == "invalid_file"
    with pytest.raises(p.ImportFileError) as newer:
        p.import_document(db, target, {"format": "wayfarer-export", "version": 99}, specs())
    assert newer.value.code == "unsupported_version"


def test_deleting_module_data_leaves_nothing_with_the_user_id(db: Session, seeded: User) -> None:
    other = make_user(db)
    make_goal(db, other)
    # Every known module, enabled or not (data stays when a module is switched off).
    removed = p.delete_module_data(db, seeded.id, load_modules(KNOWN_MODULES))
    assert removed > 0
    for spec in specs():
        for table in spec.metadata.sorted_tables:
            if "user_id" in table.c:
                left = db.scalar(select(func.count()).where(table.c.user_id == seeded.id))
                assert left == 0, table.name
    assert owned_counts(db, other.id)["goals"] == 1


def test_notification_settings_travel_but_devices_and_send_history_do_not(db: Session) -> None:
    from app.models import NotificationLog, NotificationPrefs, PushSubscription

    user = make_user(db)
    db.add(
        NotificationPrefs(
            user_id=user.id, email=True, push=True, times={"checkin": "20:00"}, weekly_day=2
        )
    )
    db.add(
        PushSubscription(user_id=user.id, endpoint="https://push.example/a", p256dh="k", auth="a")
    )
    db.add(NotificationLog(user_id=user.id, kind="checkin", local_date=TODAY))
    db.flush()

    document = roundtrip(p.build_document(db, user, specs()))
    assert [r["times"] for r in document["core"]["notification_prefs"]] == [{"checkin": "20:00"}]
    # A push subscription belongs to one browser; a new account must subscribe again.
    assert "push_subscriptions" not in document["core"]
    assert "notification_log" not in document["core"]

    target = make_user(db)
    p.import_document(db, target, document, specs())
    imported = db.scalar(select(NotificationPrefs).where(NotificationPrefs.user_id == target.id))
    assert imported is not None
    assert imported.weekly_day == 2
