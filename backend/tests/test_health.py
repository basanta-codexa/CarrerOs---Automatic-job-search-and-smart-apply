from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_app(tmp_path):
    settings = Settings(
        _env_file=None,
        database_url="sqlite+pysqlite:///:memory:",
        storage_path=str(tmp_path / "files"),
    )
    return create_app(settings)


def test_health_returns_ok(tmp_path) -> None:
    client = TestClient(_make_app(tmp_path))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_app_factory_wires_state(tmp_path) -> None:
    app = _make_app(tmp_path)

    assert app.state.settings.app_name == "CareerOS"
    assert app.state.session_factory is not None
    assert app.state.storage.root == (tmp_path / "files").resolve()
