from pydantic import BaseModel

from app.schemas.common import OUT_CONFIG


class ModuleOut(BaseModel):
    """An enabled pluggable module; the web app shows its tab and slots only when listed."""

    model_config = OUT_CONFIG

    id: str
    label: str
