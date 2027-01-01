"""Files on artefacts: the browser uploads straight to S3 with a presigned POST, then the API
checks the object before marking it ready. Downloads redirect to a short-lived presigned GET."""

import uuid
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Artefact, ArtefactFile, ArtefactFileStatus, User
from tests.factories import make_artefact, make_artefact_file, make_goal
from tests.fakes import FakeStorage


def request(
    client: TestClient,
    artefact: Artefact,
    name: str = "plan.pdf",
    ct: str = "application/pdf",
    size: int = 2048,
) -> httpx.Response:
    return client.post(
        f"/api/artefacts/{artefact.id}/files",
        json={"filename": name, "content_type": ct, "size_bytes": size},
    )


def upload(
    client: TestClient, artefact: Artefact, storage: FakeStorage, **kw: Any
) -> dict[str, Any]:
    r = request(client, artefact, **kw)
    assert r.status_code == 201, r.text
    f = r.json()["file"]
    key = r.json()["upload"]["fields"]["key"]
    storage.put(key, f["size_bytes"], f["content_type"])
    done = client.post(f"/api/artefacts/{artefact.id}/files/{f['id']}/complete")
    assert done.status_code == 200, done.text
    return done.json()


def test_request_signs_an_upload_for_the_declared_type_and_size(
    auth_client: TestClient, db: Session, user: User, storage: FakeStorage
) -> None:
    artefact = make_artefact(db, make_goal(db, user))
    r = request(auth_client, artefact, size=2048)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["file"]["status"] == "pending"
    assert body["file"]["filename"] == "plan.pdf"
    key = body["upload"]["fields"]["key"]
    assert key == f"users/{user.id}/artefacts/{artefact.id}/{body['file']['id']}"
    assert storage.uploads[key] == ("application/pdf", 2048)
    assert body["upload"]["url"] == "http://fake-s3/wayfarer"


def test_rejects_unsupported_types_and_oversized_files(
    auth_client: TestClient, db: Session, user: User
) -> None:
    artefact = make_artefact(db, make_goal(db, user))
    for ct in ["image/svg+xml", "text/html", "application/x-msdownload"]:
        r = request(auth_client, artefact, ct=ct)
        assert r.status_code == 422, ct
        assert r.json()["error"]["details"][0]["loc"] == ["body", "content_type"]
    r = request(auth_client, artefact, size=25 * 1024 * 1024 + 1)
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["loc"] == ["body", "size_bytes"]
    assert request(auth_client, artefact, size=0).status_code == 422


def test_an_artefact_holds_at_most_50_files(
    auth_client: TestClient, db: Session, user: User
) -> None:
    artefact = make_artefact(db, make_goal(db, user))
    for _ in range(50):
        make_artefact_file(db, artefact)
    r = request(auth_client, artefact)
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["msg"] == "An artefact can hold 50 files"


def test_complete_without_the_object_keeps_it_pending(
    auth_client: TestClient, db: Session, user: User
) -> None:
    artefact = make_artefact(db, make_goal(db, user))
    file_id = request(auth_client, artefact).json()["file"]["id"]
    r = auth_client.post(f"/api/artefacts/{artefact.id}/files/{file_id}/complete")
    assert r.status_code == 422
    assert r.json()["error"]["message"] == "Upload not found. Try again."
    f = db.scalar(select(ArtefactFile).where(ArtefactFile.id == uuid.UUID(file_id)))
    assert f is not None
    assert f.status == ArtefactFileStatus.PENDING


def test_completed_upload_is_ready_and_listed(
    auth_client: TestClient, db: Session, user: User, storage: FakeStorage
) -> None:
    artefact = make_artefact(db, make_goal(db, user))
    before = artefact.updated_at
    done = upload(auth_client, artefact, storage)
    assert done["status"] == "ready"
    detail = auth_client.get(f"/api/artefacts/{artefact.id}").json()
    assert [f["filename"] for f in detail["files"]] == ["plan.pdf"]
    assert detail["updated_at"] >= before.isoformat()
    # Completing again is harmless.
    again = auth_client.post(f"/api/artefacts/{artefact.id}/files/{done['id']}/complete")
    assert again.status_code == 200
    assert again.json()["status"] == "ready"


def test_a_mismatched_upload_is_rejected_and_removed(
    auth_client: TestClient, db: Session, user: User, storage: FakeStorage
) -> None:
    artefact = make_artefact(db, make_goal(db, user))
    r = request(auth_client, artefact, size=100)
    f, key = r.json()["file"], r.json()["upload"]["fields"]["key"]
    storage.put(key, 999, "application/pdf")
    done = auth_client.post(f"/api/artefacts/{artefact.id}/files/{f['id']}/complete")
    assert done.status_code == 422
    assert key not in storage.objects
    assert db.scalar(select(ArtefactFile).where(ArtefactFile.id == uuid.UUID(f["id"]))) is None

    r = request(auth_client, artefact, ct="image/png")
    f, key = r.json()["file"], r.json()["upload"]["fields"]["key"]
    storage.put(key, f["size_bytes"], "text/html")
    assert (
        auth_client.post(f"/api/artefacts/{artefact.id}/files/{f['id']}/complete").status_code
        == 422
    )


def test_download_redirects_to_a_presigned_url(
    auth_client: TestClient, db: Session, user: User, storage: FakeStorage
) -> None:
    artefact = make_artefact(db, make_goal(db, user))
    png = upload(auth_client, artefact, storage, name="chart.png", ct="image/png")
    r = auth_client.get(
        f"/api/artefacts/{artefact.id}/files/{png['id']}/content", follow_redirects=False
    )
    assert r.status_code == 307
    assert r.headers["cache-control"] == "private, max-age=60"
    query = parse_qs(urlparse(r.headers["location"]).query)
    assert query == {"type": ["image/png"], "name": ["chart.png"], "inline": ["True"]}

    zipped = upload(auth_client, artefact, storage, name="data.zip", ct="application/zip")
    r = auth_client.get(
        f"/api/artefacts/{artefact.id}/files/{zipped['id']}/content", follow_redirects=False
    )
    assert parse_qs(urlparse(r.headers["location"]).query)["inline"] == ["False"]


def test_pending_files_cannot_be_downloaded(
    auth_client: TestClient, db: Session, user: User
) -> None:
    artefact = make_artefact(db, make_goal(db, user))
    file_id = request(auth_client, artefact).json()["file"]["id"]
    r = auth_client.get(
        f"/api/artefacts/{artefact.id}/files/{file_id}/content", follow_redirects=False
    )
    assert r.status_code == 404


def test_delete_removes_the_object(
    auth_client: TestClient, db: Session, user: User, storage: FakeStorage
) -> None:
    artefact = make_artefact(db, make_goal(db, user))
    f = upload(auth_client, artefact, storage)
    assert auth_client.delete(f"/api/artefacts/{artefact.id}/files/{f['id']}").status_code == 204
    assert storage.objects == {}
    assert auth_client.get(f"/api/artefacts/{artefact.id}").json()["files"] == []


def test_files_are_scoped_to_their_artefact_and_owner(
    auth_client: TestClient, db: Session, user: User, other_user: User, storage: FakeStorage
) -> None:
    mine = make_artefact(db, make_goal(db, user))
    other_of_mine = make_artefact(db, make_goal(db, user))
    theirs = make_artefact(db, make_goal(db, other_user))
    their_file = make_artefact_file(db, theirs)
    my_file = make_artefact_file(db, mine)

    assert request(auth_client, theirs).status_code == 404
    for artefact_id, file_id in [(theirs.id, their_file.id), (other_of_mine.id, my_file.id)]:
        base = f"/api/artefacts/{artefact_id}/files/{file_id}"
        assert auth_client.post(f"{base}/complete").status_code == 404
        assert auth_client.get(f"{base}/content", follow_redirects=False).status_code == 404
        assert auth_client.delete(base).status_code == 404
    assert storage.deleted == []
