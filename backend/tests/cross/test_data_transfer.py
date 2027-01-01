"""Download my data, and import a Wayfarer export: endpoints, jobs and the ZIP itself."""

import csv
import io
import json
import zipfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.modules import ModuleSpec, load_modules
from app.jobs.registry import core_handlers, core_schedules
from app.models import (
    ArtefactFile,
    ArtefactFileStatus,
    DataExport,
    DataImport,
    Goal,
    Job,
    TransferStatus,
    User,
)
from app.services import data_transfer as dt
from scripts.seed_demo import seed_demo, seed_modules
from tests.emails import emails_to
from tests.factories import (
    TEST_PASSWORD,
    make_artefact,
    make_artefact_file,
    make_goal,
    make_user,
)
from tests.fakes import FakeStorage

TODAY = date(2026, 12, 1)
BOTH = ["finances", "travelling"]


def specs() -> list[ModuleSpec]:
    return load_modules(BOTH)


def login(client: TestClient, user: User) -> None:
    r = client.post("/api/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
    assert r.status_code == 200, r.text


@pytest.fixture
def seeded(db: Session, storage: FakeStorage) -> User:
    user = seed_demo(db, TODAY)
    seed_modules(db, user, TODAY, BOTH)
    user.password_hash = make_user(db).password_hash  # sign in with TEST_PASSWORD
    goal = db.scalars(select(Goal).where(Goal.user_id == user.id)).first()
    art = make_artefact(db, goal, user)
    f = make_artefact_file(db, art, status=ArtefactFileStatus.READY, size_bytes=5)
    storage.put(f.storage_key, 5, f.content_type, data=b"hello")
    db.flush()
    return user


def built_export(db: Session, user: User, storage: FakeStorage) -> DataExport:
    export = dt.request_export(db, user)
    dt.run_export(db, export.id, specs(), storage)
    db.refresh(export)
    return export


def zip_of(storage: FakeStorage, key: str) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(storage.data[key]))


# --- jobs are registered ---------------------------------------------------------------------


def test_transfer_jobs_are_registered() -> None:
    handlers = core_handlers()
    for kind in ("data.export", "data.import", "data.prune_exports"):
        assert kind in handlers
    assert "data.prune_exports" in {s.kind for s in core_schedules()}


# --- export ----------------------------------------------------------------------------------


def test_requesting_an_export_queues_it_once_a_day(
    client: TestClient, db: Session, seeded: User
) -> None:
    login(client, seeded)
    r = client.post("/api/users/me/exports")
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["status"] == "pending"
    job = db.scalars(select(Job).where(Job.kind == "data.export")).one()
    assert job.payload == {"export_id": body["id"]}

    again = client.post("/api/users/me/exports")
    assert again.status_code == 429
    assert again.json()["error"]["code"] == "export_limited"
    assert again.json()["error"]["details"]["retry_after"] > 0


def test_a_failed_export_does_not_count_against_the_limit(db: Session, seeded: User) -> None:
    first = dt.request_export(db, seeded)
    first.status = TransferStatus.FAILED
    db.flush()
    assert dt.request_export(db, seeded).id != first.id


def test_the_export_zip_holds_json_csv_and_files(
    db: Session, seeded: User, storage: FakeStorage
) -> None:
    export = built_export(db, seeded, storage)

    assert export.status is TransferStatus.READY
    assert export.object_key == f"users/{seeded.id}/exports/{export.id}.zip"
    assert export.size_bytes == len(storage.data[export.object_key])
    assert export.expires_at is not None
    assert timedelta(hours=23) < export.expires_at - datetime.now(UTC) <= timedelta(hours=24)

    archive = zip_of(storage, export.object_key)
    names = set(archive.namelist())
    document = json.loads(archive.read("wayfarer.json"))
    assert document["format"] == "wayfarer-export"
    goals = list(csv.DictReader(io.StringIO(archive.read("csv/core/goals.csv").decode())))
    assert len(goals) == len(document["core"]["goals"])
    assert {"id", "title"} <= set(goals[0])
    assert "csv/finances/fin_items.csv" in names
    assert "csv/travelling/trv_trips.csv" in names
    file_row = document["core"]["artefact_files"][0]
    assert archive.read(f"files/{file_row['id']}") == b"hello"

    sent = emails_to(db, seeded.email)
    assert sent[-1]["template"] == "export_ready"
    assert sent[-1]["params"]["link"].endswith(f"/settings?export={export.id}")


def test_running_an_export_twice_does_nothing_more(
    db: Session, seeded: User, storage: FakeStorage
) -> None:
    export = built_export(db, seeded, storage)
    dt.run_export(db, export.id, specs(), storage)
    assert [e["template"] for e in emails_to(db, seeded.email)].count("export_ready") == 1


def test_download_needs_the_owner_and_an_unexpired_export(
    client: TestClient, db: Session, seeded: User, storage: FakeStorage
) -> None:
    export = built_export(db, seeded, storage)
    login(client, seeded)
    listed = client.get("/api/users/me/exports").json()
    assert [e["id"] for e in listed] == [str(export.id)]
    r = client.get(f"/api/users/me/exports/{export.id}/download")
    assert r.status_code == 200
    assert export.object_key in r.json()["url"]
    assert "inline=False" in r.json()["url"]

    export.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.flush()
    gone = client.get(f"/api/users/me/exports/{export.id}/download")
    assert gone.status_code == 410
    assert gone.json()["error"]["code"] == "export_expired"

    other = make_user(db)
    client.post("/api/auth/logout")
    login(client, other)
    assert client.get(f"/api/users/me/exports/{export.id}/download").status_code == 404


def test_expired_exports_are_pruned(db: Session, seeded: User, storage: FakeStorage) -> None:
    export = built_export(db, seeded, storage)
    key = export.object_key
    assert key is not None
    assert dt.prune_exports(db, storage, now=datetime.now(UTC) + timedelta(hours=25)) == 1
    db.refresh(export)
    assert export.status is TransferStatus.EXPIRED
    assert key not in storage.objects


# --- import ----------------------------------------------------------------------------------


def upload(storage: FakeStorage, key: str, data: bytes) -> None:
    storage.put(key, len(data), "application/zip", data=data)


def test_import_flow_through_the_api(
    client: TestClient, db: Session, seeded: User, storage: FakeStorage
) -> None:
    export = built_export(db, seeded, storage)
    assert export.object_key is not None
    target = make_user(db)
    login(client, target)

    r = client.post("/api/users/me/imports")
    assert r.status_code == 201, r.text
    created = r.json()
    key = created["upload"]["fields"]["key"]
    assert key == f"users/{target.id}/imports/{created['id']}.zip"
    assert storage.uploads[key][0] == "application/zip"

    early = client.post(f"/api/users/me/imports/{created['id']}/start")
    assert early.status_code == 400
    assert early.json()["error"]["code"] == "upload_missing"

    upload(storage, key, storage.data[export.object_key])
    started = client.post(f"/api/users/me/imports/{created['id']}/start")
    assert started.status_code == 202
    job = db.scalars(select(Job).where(Job.kind == "data.import")).one()

    dt.run_import(db, job.payload["import_id"], specs(), storage)
    status = client.get(f"/api/users/me/imports/{created['id']}").json()
    assert status["status"] == "ready"
    assert status["counts"]["goals"] == db.scalar(
        select(func.count()).select_from(Goal).where(Goal.user_id == seeded.id)
    )
    assert key not in storage.objects  # the upload is removed once read
    new_file = db.scalars(select(ArtefactFile).where(ArtefactFile.user_id == target.id)).one()
    assert storage.data[new_file.storage_key] == b"hello"
    assert emails_to(db, target.email)[-1]["template"] == "import_done"


def test_imports_need_an_empty_account(client: TestClient, db: Session, user: User) -> None:
    make_goal(db, user)
    login(client, user)
    r = client.post("/api/users/me/imports")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "account_not_empty"


def bad_zip(tmp_path: Path, members: dict[str, bytes]) -> bytes:
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return path.read_bytes()


@pytest.mark.parametrize(
    ("members", "code"),
    [
        ({"../evil.txt": b"x", "wayfarer.json": b"{}"}, "invalid_file"),
        ({"notes.txt": b"no json here"}, "invalid_file"),
        ({"wayfarer.json": b"not json"}, "invalid_file"),
        (
            {"wayfarer.json": json.dumps({"format": "wayfarer-export", "version": 7}).encode()},
            "unsupported_version",
        ),
    ],
)
def test_bad_files_fail_cleanly(
    db: Session, storage: FakeStorage, tmp_path: Path, members: dict[str, bytes], code: str
) -> None:
    target = make_user(db)
    imp, _ = dt.request_import(db, target, specs(), storage)
    upload(storage, imp.object_key, bad_zip(tmp_path, members))
    dt.start_import(db, target, imp.id, storage)
    dt.run_import(db, imp.id, specs(), storage)
    db.refresh(imp)
    assert imp.status is TransferStatus.FAILED
    assert imp.error_code == code
    assert db.scalar(select(func.count()).select_from(Goal).where(Goal.user_id == target.id)) == 0
    assert emails_to(db, target.email)[-1]["template"] == "import_failed"


def test_not_a_zip_fails(db: Session, storage: FakeStorage) -> None:
    target = make_user(db)
    imp, _ = dt.request_import(db, target, specs(), storage)
    upload(storage, imp.object_key, b"plain text")
    dt.start_import(db, target, imp.id, storage)
    dt.run_import(db, imp.id, specs(), storage)
    db.refresh(imp)
    assert imp.error_code == "invalid_file"


def test_zip_limits_are_checked_before_reading(
    db: Session, storage: FakeStorage, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "import_max_entries", 2)
    target = make_user(db)
    imp, _ = dt.request_import(db, target, specs(), storage)
    members = {"wayfarer.json": b"{}", "files/a": b"1", "files/b": b"2"}
    upload(storage, imp.object_key, bad_zip(tmp_path, members))
    dt.start_import(db, target, imp.id, storage)
    dt.run_import(db, imp.id, specs(), storage)
    db.refresh(imp)
    assert imp.error_code == "too_large"


def test_import_status_belongs_to_its_owner(
    client: TestClient, db: Session, storage: FakeStorage
) -> None:
    owner = make_user(db)
    imp, _ = dt.request_import(db, owner, specs(), storage)
    login(client, make_user(db))
    assert client.get(f"/api/users/me/imports/{imp.id}").status_code == 404
    assert client.post(f"/api/users/me/imports/{imp.id}/start").status_code == 404


def test_handlers_ignore_unknown_and_empty_payloads(db: Session) -> None:
    handlers = core_handlers()
    for kind in ("data.export", "data.import"):
        handlers[kind](db, {})
    assert db.scalar(select(func.count()).select_from(DataImport)) == 0
