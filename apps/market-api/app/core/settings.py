from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


APP_NAME_DEFAULT = "AtlasFinance Market API"
APP_VERSION_DEFAULT = "0.1.0"
API_PREFIX_DEFAULT = "/api/v1"

# app/core/settings.py -> core -> app -> market-api -> apps -> atlasfinance
REPO_ROOT = Path(__file__).resolve().parents[4]
FRONTEND_DIST = REPO_ROOT / "apps" / "frontend-shell" / "dist"
SERVICE_ROOT = REPO_ROOT / "apps" / "market-api"

_DEFAULT_DEV_CORS_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
]


def _parse_origin_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            raw = json.loads(text)
            if isinstance(raw, list):
                return [str(item).strip() for item in raw if str(item).strip()]
        except Exception:
            pass
    return [part.strip() for part in text.split(",") if part.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", SERVICE_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_ENV: Literal["dev", "prod", "test"] = "dev"

    APP_NAME: str = APP_NAME_DEFAULT
    APP_VERSION: str = APP_VERSION_DEFAULT
    API_PREFIX: str = API_PREFIX_DEFAULT

    CORS_ALLOWED_ORIGINS: list[str] = Field(default_factory=list)
    CORS_ALLOW_CREDENTIALS: bool = False

    FINRA_PROVIDER_MODE: str = "hybrid"

    FINRA_PUBLIC_REF_URL: str = (
        "https://services-dynarep.ddwa.finra.org/public/reporting/v2/group/Firm/name/ActiveIndividual/dynamiclookup/examCode"
    )
    FINRA_PUBLIC_DATA_BASE_URL: str = (
        "https://services-dynarep.ddwa.finra.org/public/reporting/v2/data/group/FixedIncomeMarket/name"
    )

    FINRA_OAUTH_TOKEN_URL: str = (
        "https://ews.fip.finra.org/fip/rest/ews/oauth2/access_token?grant_type=client_credentials"
    )
    FINRA_API_BASE_URL: str = "https://api.finra.org/data/group/FixedIncomeMarket/name"
    FINRA_API_CLIENT_ID: str = ""
    FINRA_API_CLIENT_SECRET: str = ""

    CHART_MODULE_ENABLED: bool = True
    ATLAS_FUND_CATALOG_PATH: str = ""
    ATLAS_ENABLED_DATA_MODULES: str = ""
    FRED_API_KEY: str = ""

    ALPACA_API_KEY_ID: str = ""
    ALPACA_API_SECRET_KEY: str = ""
    ALPACA_TRADING_BASE_URL: str = "https://paper-api.alpaca.markets"
    ALPACA_DATA_BASE_URL: str = "https://data.alpaca.markets"
    ALPACA_DEFAULT_FEED: str = "delayed_sip"

    BAHA_BASE_URL: str = "https://www.baha.com"
    BAHA_SUGGEST_COOKIE: str = ""
    BAHA_SUGGEST_CULTURE: str = "en-Inter"
    BAHA_TIMEOUT_SECONDS: int = 20

    @field_validator("CORS_ALLOWED_ORIGINS", mode="before")
    @classmethod
    def _normalize_cors_allowed_origins(cls, value: Any) -> list[str]:
        return _parse_origin_list(value)

    @field_validator("FINRA_PROVIDER_MODE", mode="before")
    @classmethod
    def _normalize_provider_mode(cls, value: Any) -> str:
        return str(value or "hybrid").strip().lower()

    @field_validator("ALPACA_DEFAULT_FEED", mode="before")
    @classmethod
    def _normalize_alpaca_default_feed(cls, value: Any) -> str:
        return str(value or "delayed_sip").strip().lower()

    @field_validator("BAHA_BASE_URL", mode="before")
    @classmethod
    def _normalize_baha_base_url(cls, value: Any) -> str:
        return str(value or "https://www.baha.com").strip().rstrip("/")

    @model_validator(mode="after")
    def _apply_defaults_and_validate(self) -> "Settings":
        if not self.CORS_ALLOWED_ORIGINS and self.APP_ENV == "dev":
            self.CORS_ALLOWED_ORIGINS = list(_DEFAULT_DEV_CORS_ORIGINS)
        if self.CORS_ALLOW_CREDENTIALS and "*" in self.CORS_ALLOWED_ORIGINS:
            raise ValueError(
                "Configuracao invalida de CORS: nao use '*' em CORS_ALLOWED_ORIGINS com CORS_ALLOW_CREDENTIALS=true."
            )
        return self


settings = Settings()
