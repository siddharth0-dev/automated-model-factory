from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="AMF_",
        extra="ignore",
    )

    app_name: str = "Automated Model Factory"
    environment: str = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+asyncpg://amf:change-me@postgres:5432/amf"
    redis_url: str = "redis://redis:6379/0"
    artifact_root: str = "/tmp/amf-artifacts"
    auth_mode: str = "development"
    api_bearer_token: str | None = None
    api_bearer_subject: str = "production-user"
    rate_limit_per_minute: int = 120
    scheduler_interval_seconds: int = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()
