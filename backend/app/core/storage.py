"""Object storage: artefact files, data exports and imports.

Browsers upload and download directly through presigned URLs; the worker reads and writes
objects itself for exports and imports.
"""

import logging
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import IO, TYPE_CHECKING, Annotated, NamedTuple, Protocol, TypedDict
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi import Depends

from app.core.config import Settings, get_settings

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

logger = logging.getLogger(__name__)

_MISSING = {"404", "NoSuchKey", "NotFound"}
_DELETE_BATCH = 1000  # S3 DeleteObjects limit


class PresignedPost(TypedDict):
    url: str
    fields: dict[str, str]


class StoredObject(NamedTuple):
    size: int
    content_type: str


class Storage(Protocol):
    def presign_upload(self, key: str, content_type: str, max_bytes: int) -> PresignedPost: ...
    def head(self, key: str) -> StoredObject | None: ...
    def presign_download(self, key: str, content_type: str, filename: str, inline: bool) -> str: ...
    def delete(self, keys: Sequence[str]) -> None: ...
    def list_keys(self, prefix: str) -> list[str]: ...
    def download_to(self, key: str, fileobj: IO[bytes]) -> None: ...
    def upload_file(self, key: str, path: Path, content_type: str) -> None: ...


class S3Storage:
    def __init__(self, settings: Settings) -> None:
        cfg = Config(signature_version="s3v4", s3={"addressing_style": "path"})

        def client(endpoint: str) -> "S3Client":
            return boto3.client(
                "s3",
                endpoint_url=endpoint,
                region_name=settings.s3_region,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
                config=cfg,
            )

        # Presigned URLs embed the host they were signed for, so sign with the public one.
        self._api = client(settings.s3_endpoint_url)
        self._signer = client(settings.s3_public_endpoint_url)
        self._bucket = settings.s3_bucket
        self._ttl = settings.presign_ttl_seconds

    def presign_upload(self, key: str, content_type: str, max_bytes: int) -> PresignedPost:
        post = self._signer.generate_presigned_post(
            Bucket=self._bucket,
            Key=key,
            Fields={"Content-Type": content_type},
            Conditions=[{"Content-Type": content_type}, ["content-length-range", 1, max_bytes]],
            ExpiresIn=self._ttl,
        )
        return {"url": post["url"], "fields": dict(post["fields"])}

    def head(self, key: str) -> StoredObject | None:
        try:
            obj = self._api.head_object(Bucket=self._bucket, Key=key)
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in _MISSING:
                return None
            raise
        return StoredObject(obj["ContentLength"], obj.get("ContentType", ""))

    def presign_download(self, key: str, content_type: str, filename: str, inline: bool) -> str:
        disposition = f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(filename)}"
        return self._signer.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self._bucket,
                "Key": key,
                "ResponseContentType": content_type,
                "ResponseContentDisposition": disposition,
            },
            ExpiresIn=self._ttl,
        )

    def delete(self, keys: Sequence[str]) -> None:
        for i in range(0, len(keys), _DELETE_BATCH):
            batch = keys[i : i + _DELETE_BATCH]
            self._api.delete_objects(
                Bucket=self._bucket,
                Delete={"Objects": [{"Key": k} for k in batch], "Quiet": True},
            )

    def list_keys(self, prefix: str) -> list[str]:
        keys: list[str] = []
        for page in self._api.get_paginator("list_objects_v2").paginate(
            Bucket=self._bucket, Prefix=prefix
        ):
            keys.extend(obj["Key"] for obj in page.get("Contents", []))
        return keys

    def download_to(self, key: str, fileobj: IO[bytes]) -> None:
        self._api.download_fileobj(self._bucket, key, fileobj)

    def upload_file(self, key: str, path: Path, content_type: str) -> None:
        # upload_file switches to multipart for large files (exports can be big).
        self._api.upload_file(str(path), self._bucket, key, ExtraArgs={"ContentType": content_type})


def ensure_bucket(settings: Settings) -> None:
    """Create the bucket if needed and allow browser uploads/downloads from the app's origins."""
    s3 = S3Storage(settings)._api
    try:
        s3.head_bucket(Bucket=settings.s3_bucket)
    except ClientError:
        s3.create_bucket(Bucket=settings.s3_bucket)
    s3.put_bucket_cors(
        Bucket=settings.s3_bucket,
        CORSConfiguration={
            "CORSRules": [
                {
                    "AllowedOrigins": settings.cors_origin_list,
                    "AllowedMethods": ["GET", "POST"],
                    "AllowedHeaders": ["*"],
                    "MaxAgeSeconds": 600,
                }
            ]
        },
    )


def delete_objects(storage: Storage, keys: Sequence[str]) -> None:
    """Best-effort removal after the database change has committed (run as a background task).

    A failure leaves orphaned objects under the user's key prefix, never a broken artefact.
    """
    if not keys:
        return
    try:
        storage.delete(keys)
    except Exception:
        logger.warning("artefact_file_delete_failed", extra={"count": len(keys)}, exc_info=True)


@lru_cache
def get_storage() -> Storage:
    """Real storage; tests override this dependency with an in-memory fake."""
    return S3Storage(get_settings())


StorageDep = Annotated[Storage, Depends(get_storage)]

_override: Storage | None = None


def set_storage(storage: Storage | None) -> None:
    """Point background jobs at another storage (tests); None restores the real one."""
    global _override
    _override = storage


def get_job_storage() -> Storage:
    """Storage for background jobs, which run outside FastAPI's dependency injection."""
    return _override if _override is not None else get_storage()
