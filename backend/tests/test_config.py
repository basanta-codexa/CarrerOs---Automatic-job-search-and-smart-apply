from pathlib import Path

from app.config import Settings

CAREEROS_ROOT = Path(__file__).resolve().parents[2]


def _clear_env(monkeypatch) -> None:
    for name in (
        "APP_NAME",
        "ENVIRONMENT",
        "LOG_LEVEL",
        "DATABASE_URL",
        "STORAGE_PATH",
        "DB_HOST",
        "DB_PORT",
        "DB_NAME",
        "DB_USER",
        "DB_PASSWORD",
        "DB_SSLMODE",
    ):
        monkeypatch.delenv(name, raising=False)


def test_defaults_when_no_env_set(monkeypatch) -> None:
    _clear_env(monkeypatch)

    settings = Settings(_env_file=None)

    assert settings.app_name == "CareerOS"
    assert settings.environment == "development"
    assert settings.log_level == "INFO"
    assert settings.database_url == "sqlite+pysqlite:///./storage/careeros.db"


def test_environment_variables_override_defaults(monkeypatch) -> None:
    monkeypatch.setenv("APP_NAME", "TestOS")
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")

    settings = Settings(_env_file=None)

    assert settings.app_name == "TestOS"
    assert settings.environment == "staging"
    assert settings.log_level == "DEBUG"
    assert settings.database_url == "sqlite+pysqlite:///:memory:"


def test_discrete_db_settings_compose_postgres_url(monkeypatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("DB_HOST", "db.example.com")
    monkeypatch.setenv("DB_PORT", "6543")
    monkeypatch.setenv("DB_NAME", "careeros")
    monkeypatch.setenv("DB_USER", "career_user")
    monkeypatch.setenv("DB_PASSWORD", "p@ss word/with:chars")

    settings = Settings(_env_file=None)

    assert settings.database_url == (
        "postgresql+psycopg://career_user:p%40ss+word%2Fwith%3Achars"
        "@db.example.com:6543/careeros"
    )


def test_db_settings_take_precedence_over_database_url(monkeypatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_NAME", "careeros")
    monkeypatch.setenv("DB_USER", "postgres")

    settings = Settings(_env_file=None)

    assert (
        settings.database_url == "postgresql+psycopg://postgres@localhost:5432/careeros"
    )


def test_partial_db_settings_do_not_override_database_url(monkeypatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_USER", "postgres")

    settings = Settings(_env_file=None)

    assert settings.database_url == "sqlite+pysqlite:///./storage/careeros.db"


def test_db_password_is_secret_and_optional_sslmode_is_appended(monkeypatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_NAME", "careeros")
    monkeypatch.setenv("DB_USER", "postgres")
    monkeypatch.setenv("DB_PASSWORD", "hunter2")
    monkeypatch.setenv("DB_SSLMODE", "require")

    settings = Settings(_env_file=None)

    assert settings.db_password is not None
    assert "hunter2" not in repr(settings)
    assert settings.database_url.endswith("?sslmode=require")


def test_values_load_from_env_file(tmp_path, monkeypatch) -> None:
    _clear_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME=FromFile\nENVIRONMENT=test\n", encoding="utf-8")

    settings = Settings(_env_file=env_file)

    assert settings.app_name == "FromFile"
    assert settings.environment == "test"


def test_dotenv_is_ignored_but_example_template_is_trackable() -> None:
    gitignore_lines = {
        line.strip()
        for line in (CAREEROS_ROOT / ".gitignore")
        .read_text(encoding="utf-8")
        .splitlines()
    }

    assert ".env" in gitignore_lines
    assert ".env.example" not in gitignore_lines


def test_env_example_contains_only_placeholders() -> None:
    placeholders = {
        "",
        "careeros",
        "development",
        "info",
        "staging",
        "sqlite+pysqlite:///./storage/careeros.db",
        "./storage/files",
    }
    values = []
    for line in (
        (CAREEROS_ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    ):
        line = line.strip()
        if line and not line.startswith("#"):
            _, _, value = line.partition("=")
            values.append(value.strip().lower())

    assert values, ".env.example should stay a tracked template"
    assert all(value in placeholders for value in values)
