from fastapi import APIRouter

from app.api.deps import DbDep
from modules.finances.deps import FinSettingsDep
from modules.finances.schemas import FinSettingsIn, FinSettingsOut
from modules.finances.services.fx import CURRENCIES

router = APIRouter(prefix="/finances", tags=["finances"])


@router.get("/settings", response_model=FinSettingsOut)
def get_settings(settings: FinSettingsDep) -> FinSettingsOut:
    return FinSettingsOut.model_validate(settings)


@router.put("/settings", response_model=FinSettingsOut)
def put_settings(body: FinSettingsIn, settings: FinSettingsDep, db: DbDep) -> FinSettingsOut:
    settings.base_currency = body.base_currency
    db.flush()
    return FinSettingsOut.model_validate(settings)


@router.get("/currencies", response_model=list[str])
def list_currencies() -> list[str]:
    return sorted(CURRENCIES)
