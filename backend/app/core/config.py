"""Application configuration for AquaSentinel AI."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project paths (resolved relative to aquasentinel-ai/ root)
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AquaSentinel AI"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    SECRET_KEY: str = "aquasentinel-dev-secret-change-in-production-64bytes-minimum-key"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ALLOW_SELF_REGISTRATION: bool = True
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_SECONDS: int = 300
    ENABLE_DEV_QUICK_LOGIN: bool | None = None

    # Database: PostgreSQL/TimescaleDB in Docker or local SQLite fallback
    DATABASE_URL: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'aquasentinel.db').as_posix()}"

    # Redis & Celery (optional in local mode)
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # Storage paths
    DATA_DIR: Path = PROJECT_ROOT / "data"
    MODELS_DIR: Path = PROJECT_ROOT / "models"
    POLICY_DOCS_DIR: Path = PROJECT_ROOT / "policy_documents"
    CHROMA_PERSIST_DIR: Path = PROJECT_ROOT / "data" / "chroma_policy_index"

    # Optional external APIs (never mandatory; explicit AUTH_REQUIRED/error state when absent)
    BHASHINI_API_KEY: str = ""
    BHASHINI_USER_ID: str = ""
    BHASHINI_PIPELINE_ID: str = ""
    BHASHINI_API_URL: str = "https://dhruva-api.bhashini.gov.in/services/inference/pipeline"
    BHASHINI_ULCA_URL: str = "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"
    GEMINI_API_KEY: str = ""
    IMD_API_KEY: str = ""
    CDS_API_URL: str = "https://cds.climate.copernicus.eu/api"
    CDS_API_KEY: str = ""
    NASA_EARTHDATA_TOKEN: str = ""
    CHIRPS_V3_BASE_URL: str = ""
    GEE_SERVICE_ACCOUNT_JSON: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    @property
    def cors_origins_list(self) -> List[str]:
        return [x.strip() for x in self.CORS_ORIGINS.split(",") if x.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")

    @property
    def demo_quick_login_enabled(self) -> bool:
        if self.ENABLE_DEV_QUICK_LOGIN is not None:
            return bool(self.ENABLE_DEV_QUICK_LOGIN)
        return self.APP_ENV.lower() in {"development", "dev", "local"}


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.DATA_DIR.mkdir(parents=True, exist_ok=True)
    (s.DATA_DIR / "uploads").mkdir(parents=True, exist_ok=True)
    (s.DATA_DIR / "exports").mkdir(parents=True, exist_ok=True)
    (s.DATA_DIR / "field_photos").mkdir(parents=True, exist_ok=True)
    s.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    return s
