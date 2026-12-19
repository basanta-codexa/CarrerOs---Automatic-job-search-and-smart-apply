from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_DATABASE_URL = "sqlite+pysqlite:///./storage/careeros.db"


class Settings(BaseSettings):
    app_name: str = "CareerOS"
    environment: str = "development"
    log_level: str = "INFO"
    # repr=False keeps credentials out of logs and tracebacks.
    database_url: str = Field(default=_DEFAULT_DATABASE_URL, repr=False)
    storage_path: str = "./storage/files"

    # When the discrete Postgres settings are present they take precedence
    # over DATABASE_URL and are composed into a single SQLAlchemy URL.
    db_host: str | None = None
    db_port: int = 5432
    db_name: str | None = None
    db_user: str | None = None
    db_password: SecretStr | None = None
    db_sslmode: str | None = None

    # Groq (OpenAI-compatible) powers AI-generated job search queries.
    groq_api_key: SecretStr | None = Field(default=None, repr=False)
    groq_model: str = "openai/gpt-oss-20b"
    groq_api_base: str = "https://api.groq.com/openai/v1"
    groq_timeout_seconds: float = 20.0

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def _compose_postgres_url(self) -> "Settings":
        if not (self.db_host and self.db_name and self.db_user):
            return self
        user = quote_plus(self.db_user)
        password = (
            quote_plus(self.db_password.get_secret_value())
            if self.db_password is not None
            else ""
        )
        credentials = f"{user}:{password}" if password else user
        url = (
            f"postgresql+psycopg://{credentials}@"
            f"{self.db_host}:{self.db_port}/{self.db_name}"
        )
        if self.db_sslmode:
            url = f"{url}?sslmode={quote_plus(self.db_sslmode)}"
        self.database_url = url
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
