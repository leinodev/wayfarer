from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import ROOT_ENV_FILE


class FinancesSettings(BaseSettings):
    """FINANCES_* settings. Only read when the module is enabled."""

    model_config = SettingsConfigDict(
        env_prefix="FINANCES_", env_file=ROOT_ENV_FILE, extra="ignore"
    )

    #: "off" never calls out; items in other currencies then lack a rate until one is cached.
    fx_provider: Literal["frankfurter", "off"] = "frankfurter"
    fx_url: str = "https://api.frankfurter.dev/v2"
    fx_timeout_seconds: float = Field(default=5, gt=0, le=30)


@lru_cache
def get_finance_settings() -> FinancesSettings:
    return FinancesSettings()
