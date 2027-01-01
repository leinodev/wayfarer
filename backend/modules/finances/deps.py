from typing import Annotated

from fastapi import Depends
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import DbDep, UserDep
from app.core.dates import user_today
from modules.finances.config import get_finance_settings
from modules.finances.models import FinSettings
from modules.finances.services.fx import FrankfurterProvider, FxConverter, FxProvider


def get_fx_provider() -> FxProvider | None:
    """Overridden in tests so no request ever leaves the machine."""
    settings = get_finance_settings()
    if settings.fx_provider == "off":
        return None
    return FrankfurterProvider(settings.fx_url, settings.fx_timeout_seconds)


FxProviderDep = Annotated[FxProvider | None, Depends(get_fx_provider)]


def get_converter(db: DbDep, user: UserDep, provider: FxProviderDep) -> FxConverter:
    return FxConverter(db, provider, today=user_today(user.timezone))


FxDep = Annotated[FxConverter, Depends(get_converter)]


def get_fin_settings(db: DbDep, user: UserDep) -> FinSettings:
    settings = db.get(FinSettings, user.id)
    if settings is None:
        # A new user's first page fires several requests at once; each may try to create the row.
        db.execute(
            insert(FinSettings)
            .values(user_id=user.id, base_currency="EUR")
            .on_conflict_do_nothing(index_elements=[FinSettings.user_id])
        )
        settings = db.get_one(FinSettings, user.id)
    return settings


FinSettingsDep = Annotated[FinSettings, Depends(get_fin_settings)]
