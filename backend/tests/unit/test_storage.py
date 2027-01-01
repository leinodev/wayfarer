"""Storage additions for exports and imports: list a prefix, download, upload."""

import io
from pathlib import Path
from unittest.mock import MagicMock

from app.core import storage as storage_mod
from app.core.config import Settings
from app.core.storage import S3Storage, get_job_storage, set_storage
from tests.fakes import FakeStorage


def s3() -> S3Storage:
    store = S3Storage(Settings(s3_bucket="b"))
    store._api = MagicMock()  # type: ignore[assignment]
    return store


def test_list_keys_follows_pagination() -> None:
    store = s3()
    paginator = MagicMock()
    paginator.paginate.return_value = [
        {"Contents": [{"Key": "users/u/a"}, {"Key": "users/u/b"}]},
        {"Contents": [{"Key": "users/u/c"}]},
        {},
    ]
    store._api.get_paginator.return_value = paginator  # type: ignore[attr-defined]
    assert store.list_keys("users/u/") == ["users/u/a", "users/u/b", "users/u/c"]
    paginator.paginate.assert_called_once_with(Bucket="b", Prefix="users/u/")


def test_download_and_upload_use_the_bucket(tmp_path: Path) -> None:
    store = s3()
    out = io.BytesIO()
    store.download_to("k", out)
    store._api.download_fileobj.assert_called_once_with("b", "k", out)  # type: ignore[attr-defined]

    path = tmp_path / "x.zip"
    path.write_bytes(b"zip")
    store.upload_file("users/u/exports/e.zip", path, "application/zip")
    store._api.upload_file.assert_called_once_with(  # type: ignore[attr-defined]
        str(path), "b", "users/u/exports/e.zip", ExtraArgs={"ContentType": "application/zip"}
    )


def test_fake_storage_keeps_bytes(tmp_path: Path) -> None:
    fake = FakeStorage()
    fake.put("users/u/artefacts/a/f", 3, "text/plain", data=b"abc")
    fake.put("users/v/x", 1, "text/plain")
    assert fake.list_keys("users/u/") == ["users/u/artefacts/a/f"]
    out = io.BytesIO()
    fake.download_to("users/u/artefacts/a/f", out)
    assert out.getvalue() == b"abc"

    path = tmp_path / "e.zip"
    path.write_bytes(b"PK")
    fake.upload_file("users/u/exports/e.zip", path, "application/zip")
    assert fake.data["users/u/exports/e.zip"] == b"PK"
    obj = fake.head("users/u/exports/e.zip")
    assert obj is not None and obj.size == 2 and obj.content_type == "application/zip"


def test_jobs_use_the_override_when_set() -> None:
    fake = FakeStorage()
    set_storage(fake)
    try:
        assert get_job_storage() is fake
    finally:
        set_storage(None)
    assert storage_mod._override is None
