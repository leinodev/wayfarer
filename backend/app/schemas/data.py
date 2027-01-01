import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models import TransferStatus
from app.schemas.common import OUT_CONFIG


class ExportOut(BaseModel):
    model_config = OUT_CONFIG

    id: uuid.UUID
    status: TransferStatus
    size_bytes: int | None
    created_at: datetime
    finished_at: datetime | None
    expires_at: datetime | None


class DownloadOut(BaseModel):
    url: str


class ImportOut(BaseModel):
    model_config = OUT_CONFIG

    id: uuid.UUID
    status: TransferStatus
    counts: dict[str, int]
    skipped: list[str]
    error_code: str | None
    created_at: datetime
    finished_at: datetime | None


class UploadOut(BaseModel):
    url: str
    fields: dict[str, str]


class ImportCreatedOut(BaseModel):
    id: uuid.UUID
    upload: UploadOut
