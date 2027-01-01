"""Download my data (a ZIP built by a job) and import of such a ZIP (uploaded browser -> S3).

ZIP layout:
    wayfarer.json            everything, see app.services.portability.build_document
    csv/core/<table>.csv     the same rows, one file per table
    csv/<module>/<table>.csv
    files/<artefact file id> the bytes of each stored artefact file
"""

import csv
import json
import logging
import tempfile
import uuid
import zipfile
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.email import send_email
from app.core.errors import AppError, ConflictError, NotFoundError, RateLimitError
from app.core.modules import ModuleSpec
from app.core.storage import PresignedPost, Storage
from app.db.base import Base
from app.jobs import queue
from app.models import DataExport, DataImport, TransferStatus, User
from app.services import portability
from app.services.accounts import link
from app.services.portability import CORE_SKIP, ImportFileError, Remap, owned_tables

logger = logging.getLogger(__name__)

EXPORT_KIND = "data.export"
IMPORT_KIND = "data.import"
PRUNE_KIND = "data.prune_exports"
ZIP_TYPE = "application/zip"

FAILURE_REASONS = {
    "invalid_file": "The file isn't a Wayfarer export, or it is damaged.",
    "unsupported_version": "The file comes from a newer version of Wayfarer than this one.",
    "too_large": "The file is too large to import.",
    "account_not_empty": "Your account already has data. Imports only go into an empty account.",
    "upload_missing": "The upload didn't arrive. Try again.",
}


class ExportLimitedError(RateLimitError):
    code = "export_limited"


class ExportExpiredError(AppError):
    status_code, code = 410, "export_expired"


class AccountNotEmptyError(ConflictError):
    code = "account_not_empty"


class UploadMissingError(AppError):
    code = "upload_missing"


# --- export ----------------------------------------------------------------------------------


def request_export(db: Session, user: User, now: datetime | None = None) -> DataExport:
    now = now or datetime.now(UTC)
    cooldown = timedelta(hours=get_settings().export_cooldown_hours)
    latest = db.scalars(
        select(DataExport)
        .where(DataExport.user_id == user.id, DataExport.status != TransferStatus.FAILED)
        .order_by(DataExport.created_at.desc())
        .limit(1)
    ).first()
    if latest is not None and latest.created_at > now - cooldown:
        retry = int((latest.created_at + cooldown - now).total_seconds()) + 1
        raise ExportLimitedError(
            "You can download your data once a day. Try again later.",
            details={"retry_after": retry},
        )
    export = DataExport(user_id=user.id)
    db.add(export)
    db.flush()
    queue.enqueue(db, EXPORT_KIND, {"export_id": str(export.id)}, dedupe_key=f"export:{export.id}")
    return export


def _csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, list | dict):
        return json.dumps(value)
    return value


def _write_csv(archive: zipfile.ZipFile, name: str, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    buf = _CsvBuffer()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows({k: _csv_value(v) for k, v in row.items()} for row in rows)
    archive.writestr(name, buf.getvalue())


class _CsvBuffer:
    def __init__(self) -> None:
        self._parts: list[str] = []

    def write(self, s: str) -> int:
        self._parts.append(s)
        return len(s)

    def getvalue(self) -> str:
        return "".join(self._parts)


def _write_zip(path: Path, document: dict[str, Any], storage: Storage) -> int:
    """Write the archive; returns how many artefact files went in."""
    files = 0
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("wayfarer.json", json.dumps(document, ensure_ascii=False))
        for table, rows in document["core"].items():
            _write_csv(archive, f"csv/core/{table}.csv", rows)
        for module_id, tables in document["modules"].items():
            for table, rows in tables.items():
                _write_csv(archive, f"csv/{module_id}/{table}.csv", rows)
        for row in document["core"].get("artefact_files", []):
            if storage.head(row["storage_key"]) is None:
                continue
            with archive.open(f"files/{row['id']}", "w") as out:
                storage.download_to(row["storage_key"], out)
            files += 1
    return files


def run_export(
    db: Session,
    export_id: uuid.UUID | str,
    specs: Sequence[ModuleSpec],
    storage: Storage,
    now: datetime | None = None,
) -> None:
    export = db.get(DataExport, uuid.UUID(str(export_id)))
    if export is None or export.status not in (TransferStatus.PENDING, TransferStatus.RUNNING):
        return
    user = db.get(User, export.user_id)
    if user is None:
        return
    export.status = TransferStatus.RUNNING
    db.flush()

    document = portability.build_document(db, user, specs)
    key = f"users/{user.id}/exports/{export.id}.zip"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "export.zip"
        files = _write_zip(path, document, storage)
        storage.upload_file(key, path, ZIP_TYPE)
        size = path.stat().st_size

    now = now or datetime.now(UTC)
    export.status = TransferStatus.READY
    export.object_key = key
    export.size_bytes = size
    export.finished_at = now
    export.expires_at = now + timedelta(hours=get_settings().export_ttl_hours)
    db.flush()
    send_email(
        db,
        user.email,
        "export_ready",
        {"name": user.display_name, "link": link(f"/settings?export={export.id}")},
    )
    logger.info("export_ready", extra={"export_id": str(export.id), "bytes": size, "files": files})


def list_exports(db: Session, user: User) -> list[DataExport]:
    return list(
        db.scalars(
            select(DataExport)
            .where(DataExport.user_id == user.id)
            .order_by(DataExport.created_at.desc())
            .limit(10)
        )
    )


def export_download_url(
    db: Session, user: User, export_id: uuid.UUID, storage: Storage, now: datetime | None = None
) -> str:
    export = db.get(DataExport, export_id)
    if export is None or export.user_id != user.id:
        raise NotFoundError("Export not found")
    now = now or datetime.now(UTC)
    expired = export.status is TransferStatus.EXPIRED or (
        export.expires_at is not None and export.expires_at <= now
    )
    if expired:
        raise ExportExpiredError("This download has expired. Ask for a new one.")
    if export.status is not TransferStatus.READY or export.object_key is None:
        raise ConflictError("This export isn't ready yet")
    filename = f"wayfarer-export-{export.created_at.date().isoformat()}.zip"
    return storage.presign_download(export.object_key, ZIP_TYPE, filename, inline=False)


def prune_exports(db: Session, storage: Storage, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    due = list(
        db.scalars(
            select(DataExport).where(
                DataExport.status == TransferStatus.READY, DataExport.expires_at <= now
            )
        )
    )
    keys = [e.object_key for e in due if e.object_key]
    if keys:
        storage.delete(keys)
    for export in due:
        export.status = TransferStatus.EXPIRED
    db.flush()
    return len(due)


# --- import ----------------------------------------------------------------------------------


def account_is_empty(db: Session, user: User, specs: Sequence[ModuleSpec]) -> bool:
    existing = set(inspect(db.connection()).get_table_names())
    metadatas = [(Base.metadata, CORE_SKIP), *((s.metadata, frozenset()) for s in specs)]
    for metadata, skip in metadatas:
        for table in owned_tables(metadata, skip):
            if table.name not in existing:
                continue
            found = db.scalar(select(func.count()).where(table.c.user_id == user.id))
            if found:
                return False
    return True


def request_import(
    db: Session, user: User, specs: Sequence[ModuleSpec], storage: Storage
) -> tuple[DataImport, PresignedPost]:
    if not account_is_empty(db, user, specs):
        raise AccountNotEmptyError(FAILURE_REASONS["account_not_empty"])
    import_id = uuid.uuid4()
    record = DataImport(
        id=import_id, user_id=user.id, object_key=f"users/{user.id}/imports/{import_id}.zip"
    )
    db.add(record)
    db.flush()
    post = storage.presign_upload(record.object_key, ZIP_TYPE, get_settings().import_max_bytes)
    return record, post


def get_import(db: Session, user: User, import_id: uuid.UUID) -> DataImport:
    record = db.get(DataImport, import_id)
    if record is None or record.user_id != user.id:
        raise NotFoundError("Import not found")
    return record


def start_import(db: Session, user: User, import_id: uuid.UUID, storage: Storage) -> DataImport:
    record = get_import(db, user, import_id)
    if record.status is not TransferStatus.PENDING:
        return record
    if storage.head(record.object_key) is None:
        raise UploadMissingError(FAILURE_REASONS["upload_missing"])
    queue.enqueue(db, IMPORT_KIND, {"import_id": str(record.id)}, dedupe_key=f"import:{record.id}")
    record.status = TransferStatus.RUNNING
    db.flush()
    return record


def _safe_name(name: str) -> bool:
    path = PurePosixPath(name)
    return not (name.startswith("/") or "\\" in name or ".." in path.parts)


def _open_archive(path: Path) -> tuple[zipfile.ZipFile, dict[str, Any]]:
    settings = get_settings()
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ImportFileError("invalid_file") from exc
    entries = archive.infolist()
    if len(entries) > settings.import_max_entries:
        raise ImportFileError("too_large")
    if sum(e.file_size for e in entries) > settings.import_max_uncompressed_bytes:
        raise ImportFileError("too_large")
    if not all(_safe_name(e.filename) for e in entries):
        raise ImportFileError("invalid_file")
    try:
        document = json.loads(archive.read("wayfarer.json"))
    except (KeyError, ValueError) as exc:
        raise ImportFileError("invalid_file") from exc
    return archive, document


def _copy_files(
    archive: zipfile.ZipFile, document: Mapping[str, Any], remap: Remap, storage: Storage, tmp: Path
) -> list[str]:
    """Upload each imported file under its new key. Returns the keys written."""
    written: list[str] = []
    names = set(archive.namelist())
    for row in (document.get("core") or {}).get("artefact_files") or []:
        if not isinstance(row, dict):
            continue
        member = f"files/{row.get('id')}"
        new_id = remap.ref(row.get("id"))
        if member not in names or new_id is None or not isinstance(row.get("storage_key"), str):
            continue
        new_key = remap.deep(row["storage_key"])
        local = tmp / new_id
        local.write_bytes(archive.read(member))
        storage.upload_file(
            new_key, local, str(row.get("content_type") or "application/octet-stream")
        )
        written.append(new_key)
    return written


def _fail(db: Session, record: DataImport, user: User, code: str) -> None:
    record.status = TransferStatus.FAILED
    record.error_code = code
    record.finished_at = datetime.now(UTC)
    db.flush()
    send_email(
        db,
        user.email,
        "import_failed",
        {"name": user.display_name, "reason": FAILURE_REASONS.get(code, "")},
    )
    logger.info("import_failed", extra={"import_id": str(record.id), "error_code": code})


def run_import(
    db: Session, import_id: uuid.UUID | str, specs: Sequence[ModuleSpec], storage: Storage
) -> None:
    record = db.get(DataImport, uuid.UUID(str(import_id)))
    if record is None or record.status not in (TransferStatus.PENDING, TransferStatus.RUNNING):
        return
    user = db.get(User, record.user_id)
    if user is None:
        return
    if not account_is_empty(db, user, specs):
        _fail(db, record, user, "account_not_empty")
        return

    written: list[str] = []
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        local = tmp / "import.zip"
        try:
            with local.open("wb") as out:
                storage.download_to(record.object_key, out)
        except FileNotFoundError:
            _fail(db, record, user, "upload_missing")
            return
        savepoint = db.begin_nested()
        try:
            archive, document = _open_archive(local)
            with archive:
                result = portability.import_document(db, user, document, specs)
                written = _copy_files(archive, document, result.remap, storage, tmp)
        except ImportFileError as exc:
            savepoint.rollback()
            if written:
                storage.delete(written)
            _fail(db, record, user, exc.code)
            return
        except Exception:
            savepoint.rollback()
            if written:
                storage.delete(written)
            raise
        savepoint.commit()

    storage.delete([record.object_key])
    record.status = TransferStatus.READY
    record.counts = result.counts
    record.skipped = result.skipped
    record.finished_at = datetime.now(UTC)
    db.flush()
    total = sum(result.counts.values())
    send_email(db, user.email, "import_done", {"name": user.display_name, "count": str(total)})
    logger.info(
        "import_done",
        extra={
            "import_id": str(record.id),
            "rows": total,
            "files": len(written),
            "skipped": len(result.skipped),
        },
    )
