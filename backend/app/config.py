from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CareerPilot AI"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "change-me-to-a-long-random-secret-key"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7

    database_url: str = (
        "postgresql+asyncpg://careerpilot:careerpilot@localhost:5432/careerpilot"
    )
    database_url_sync: str = (
        "postgresql://careerpilot:careerpilot@localhost:5432/careerpilot"
    )

    redis_url: str = "redis://localhost:6379/0"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"

    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "careerpilot"
    s3_region: str = "us-east-1"

    cors_origins: str = "http://localhost:3000"
    job_discovery_interval_minutes: int = 45

    google_sheets_credentials_json: str = ""
    google_sheets_spreadsheet_id: str = ""

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
