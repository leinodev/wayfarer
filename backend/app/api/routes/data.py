"""Download my data and import a Wayfarer export (the work happens in background jobs)."""

import uuid

from fastapi import APIRouter, Request

from app.api.deps import DbDep, UserDep
from app.core.modules import ModuleSpec
from app.core.storage import StorageDep
from app.models import DataExport, DataImport
from app.schemas.data import DownloadOut, ExportOut, ImportCreatedOut, ImportOut, UploadOut
from app.services import data_transfer as dt

router = APIRouter(prefix="/users/me", tags=["data"])


def _specs(request: Request) -> list[ModuleSpec]:
    specs: list[ModuleSpec] = request.app.state.modules
    return specs


@router.post("/exports", response_model=ExportOut, status_code=202)
def request_export(user: UserDep, db: DbDep) -> DataExport:
    return dt.request_export(db, user)


@router.get("/exports", response_model=list[ExportOut])
def list_exports(user: UserDep, db: DbDep) -> list[DataExport]:
    return dt.list_exports(db, user)


@router.get("/exports/{export_id}/download", response_model=DownloadOut)
def download_export(
    export_id: uuid.UUID, user: UserDep, db: DbDep, storage: StorageDep
) -> DownloadOut:
    return DownloadOut(url=dt.export_download_url(db, user, export_id, storage))


@router.post("/imports", response_model=ImportCreatedOut, status_code=201)
def request_import(
    request: Request, user: UserDep, db: DbDep, storage: StorageDep
) -> ImportCreatedOut:
    record, post = dt.request_import(db, user, _specs(request), storage)
    return ImportCreatedOut(id=record.id, upload=UploadOut(url=post["url"], fields=post["fields"]))


@router.get("/imports/{import_id}", response_model=ImportOut)
def get_import(import_id: uuid.UUID, user: UserDep, db: DbDep) -> DataImport:
    return dt.get_import(db, user, import_id)


@router.post("/imports/{import_id}/start", response_model=ImportOut, status_code=202)
def start_import(import_id: uuid.UUID, user: UserDep, db: DbDep, storage: StorageDep) -> DataImport:
    return dt.start_import(db, user, import_id, storage)
