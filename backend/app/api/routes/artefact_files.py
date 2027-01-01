"""Artefact files. Bytes never pass through the API: the browser POSTs straight to S3 with a
presigned policy pinned to the declared type and size, then calls `complete`, which checks
the stored object before the file becomes visible."""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func

from app.api.deps import DbDep, UserDep
from app.billing import service as billing
from app.core.config import get_settings
from app.core.errors import NotFoundError, ValidationAppError, error_response, field_error
from app.core.storage import PresignedPost, StorageDep, delete_objects
from app.models import ArtefactFile, ArtefactFileStatus
from app.repositories.artefacts import ArtefactFileRepo, ArtefactRepo
from app.schemas.artefact import ArtefactFileOut
from app.schemas.common import OUT_CONFIG

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/artefacts/{artefact_id}/files", tags=["artefacts"])

#: No SVG or HTML: both can run script when opened inline.
ALLOWED_TYPES = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/gif",
        "image/webp",
        "application/pdf",
        "text/plain",
        "text/markdown",
        "text/csv",
        "application/json",
        "application/zip",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    }
)
INLINE_TYPES = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf"})
MAX_FILES_PER_ARTEFACT = 50


class FileRequestIn(BaseModel):
    filename: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
    content_type: Annotated[str, StringConstraints(max_length=127)]
    size_bytes: Annotated[int, Field(gt=0)]


class UploadOut(BaseModel):
    url: str
    fields: dict[str, str]


class FileUploadOut(BaseModel):
    model_config = OUT_CONFIG

    file: ArtefactFileOut
    upload: UploadOut


def _invalid(field: str, msg: str) -> ValidationAppError:
    return field_error("Invalid file", field, msg)


@router.post("", response_model=FileUploadOut, status_code=201)
def request_upload(
    artefact_id: uuid.UUID, payload: FileRequestIn, db: DbDep, user: UserDep, storage: StorageDep
) -> FileUploadOut:
    artefact = ArtefactRepo(db, user.id).get(artefact_id)
    files, max_bytes = ArtefactFileRepo(db, user.id), get_settings().max_upload_bytes
    if payload.content_type not in ALLOWED_TYPES:
        raise _invalid("content_type", "That file type isn't supported")
    if payload.size_bytes > max_bytes:
        raise _invalid("size_bytes", f"Files can be at most {max_bytes // 1_048_576} MB")
    billing.require_storage(db, user, payload.size_bytes)
    if files.count_for(artefact.id) >= MAX_FILES_PER_ARTEFACT:
        raise _invalid("filename", f"An artefact can hold {MAX_FILES_PER_ARTEFACT} files")

    file_id = uuid.uuid4()
    f = files.add(
        ArtefactFile(
            id=file_id,
            artefact_id=artefact.id,
            # The key is ours alone; the user's filename is display-only.
            storage_key=f"users/{user.id}/artefacts/{artefact.id}/{file_id}",
            filename=payload.filename,
            content_type=payload.content_type,
            size_bytes=payload.size_bytes,
            status=ArtefactFileStatus.PENDING,
        )
    )
    post: PresignedPost = storage.presign_upload(f.storage_key, f.content_type, f.size_bytes)
    logger.info("artefact_file_requested", extra={"file_id": str(f.id), "size": f.size_bytes})
    return FileUploadOut(file=ArtefactFileOut.model_validate(f), upload=UploadOut(**post))


@router.post(
    "/{file_id}/complete",
    response_model=ArtefactFileOut,
    responses={422: {"description": "The upload is missing or doesn't match the request"}},
)
def complete_upload(
    artefact_id: uuid.UUID,
    file_id: uuid.UUID,
    db: DbDep,
    user: UserDep,
    storage: StorageDep,
    background: BackgroundTasks,
) -> ArtefactFileOut | JSONResponse:
    artefact = ArtefactRepo(db, user.id).get(artefact_id)
    files = ArtefactFileRepo(db, user.id)
    f = files.get_for_artefact(artefact.id, file_id)
    if f.status == ArtefactFileStatus.READY:
        return ArtefactFileOut.model_validate(f)

    stored = storage.head(f.storage_key)
    if stored is None:
        # Stays pending, so a retried upload can still complete.
        raise ValidationAppError("Upload not found. Try again.")
    if stored.size != f.size_bytes or stored.content_type != f.content_type:
        reason = "size" if stored.size != f.size_bytes else "type"
        background.add_task(delete_objects, storage, [f.storage_key])
        files.delete(f)
        logger.warning("artefact_file_rejected", extra={"file_id": str(file_id), "reason": reason})
        # Returned, not raised: raising would roll back the row's deletion along with the request.
        return error_response(
            422,
            "validation_error",
            "The uploaded file didn't match what was declared. Try again.",
        )

    f.status = ArtefactFileStatus.READY
    artefact.updated_at = func.now()  # only the file row changed
    db.flush()
    db.refresh(f)
    logger.info("artefact_file_uploaded", extra={"file_id": str(f.id), "size": f.size_bytes})
    return ArtefactFileOut.model_validate(f)


@router.get("/{file_id}/content", response_class=RedirectResponse, status_code=307)
def download(
    artefact_id: uuid.UUID, file_id: uuid.UUID, db: DbDep, user: UserDep, storage: StorageDep
) -> RedirectResponse:
    f = ArtefactFileRepo(db, user.id).get_for_artefact(artefact_id, file_id)
    if f.status != ArtefactFileStatus.READY:
        raise NotFoundError("File not found")
    url = storage.presign_download(
        f.storage_key, f.content_type, f.filename, inline=f.content_type in INLINE_TYPES
    )
    # Cached for less time than the presigned URL lives (PRESIGN_TTL_SECONDS, default 300 s).
    return RedirectResponse(url, status_code=307, headers={"Cache-Control": "private, max-age=60"})


@router.delete("/{file_id}", status_code=204)
def delete_file(
    artefact_id: uuid.UUID,
    file_id: uuid.UUID,
    db: DbDep,
    user: UserDep,
    storage: StorageDep,
    background: BackgroundTasks,
) -> None:
    files = ArtefactFileRepo(db, user.id)
    f = files.get_for_artefact(artefact_id, file_id)
    key = f.storage_key
    files.delete(f)
    background.add_task(delete_objects, storage, [key])
    logger.info("artefact_file_deleted", extra={"file_id": str(file_id)})
