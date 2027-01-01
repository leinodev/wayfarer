"""In-memory stand-ins for external services."""

from collections.abc import Sequence
from pathlib import Path
from typing import IO
from urllib.parse import urlencode

from app.core.storage import PresignedPost, StoredObject


class FakeStorage:
    """Records what the API asked of S3; tests `put` objects to simulate a browser upload."""

    def __init__(self) -> None:
        self.objects: dict[str, StoredObject] = {}
        self.uploads: dict[str, tuple[str, int]] = {}  # key -> (content_type, max_bytes)
        self.deleted: list[str] = []
        self.data: dict[str, bytes] = {}

    def put(self, key: str, size: int, content_type: str, data: bytes = b"") -> None:
        self.objects[key] = StoredObject(size, content_type)
        self.data[key] = data

    def presign_upload(self, key: str, content_type: str, max_bytes: int) -> PresignedPost:
        self.uploads[key] = (content_type, max_bytes)
        return {
            "url": "http://fake-s3/wayfarer",
            "fields": {"key": key, "Content-Type": content_type},
        }

    def head(self, key: str) -> StoredObject | None:
        return self.objects.get(key)

    def presign_download(self, key: str, content_type: str, filename: str, inline: bool) -> str:
        query = urlencode({"type": content_type, "name": filename, "inline": inline})
        return f"http://fake-s3/wayfarer/{key}?{query}"

    def delete(self, keys: Sequence[str]) -> None:
        for key in keys:
            self.objects.pop(key, None)
            self.data.pop(key, None)
            self.deleted.append(key)

    def list_keys(self, prefix: str) -> list[str]:
        return sorted(k for k in self.objects if k.startswith(prefix))

    def download_to(self, key: str, fileobj: IO[bytes]) -> None:
        if key not in self.objects:
            raise FileNotFoundError(key)
        fileobj.write(self.data.get(key, b""))

    def upload_file(self, key: str, path: Path, content_type: str) -> None:
        data = path.read_bytes()
        self.put(key, len(data), content_type, data)
