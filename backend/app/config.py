from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "CareerOS"
    environment: str = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite+pysqlite:///./storage/careeros.db"
    storage_path: str = "./storage/files"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
