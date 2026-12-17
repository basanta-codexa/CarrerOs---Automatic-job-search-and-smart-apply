import io

from docx import Document
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_client(tmp_path) -> TestClient:
    app = create_app(
        Settings(
            _env_file=None,
            database_url="sqlite+pysqlite:///:memory:",
            storage_path=str(tmp_path / "files"),
        )
    )
    return TestClient(app)


def _resume_docx_bytes() -> bytes:
    document = Document()
    document.add_heading("Basanta Example", level=1)
    document.add_paragraph("basanta@example.com")
    document.add_heading("Skills", level=1)
    document.add_paragraph("Python, PyTorch")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _seed(client: TestClient) -> None:
    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("resume.docx", _resume_docx_bytes())},
    )
    assert response.status_code == 201


def test_get_profile_404_before_upload(tmp_path) -> None:
    client = _make_client(tmp_path)

    assert client.get("/api/v1/profile").status_code == 404


def test_confirm_profile_404_before_upload(tmp_path) -> None:
    client = _make_client(tmp_path)

    assert client.post("/api/v1/profile/confirm").status_code == 404


def test_get_profile_returns_draft(tmp_path) -> None:
    client = _make_client(tmp_path)
    _seed(client)

    response = client.get("/api/v1/profile")

    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "Basanta Example"
    assert body["profile_version"] == 1
    assert body["skills"][0]["verification_status"] == "extracted_unreviewed"


def test_confirm_profile_saves_confirmed_version(tmp_path) -> None:
    client = _make_client(tmp_path)
    _seed(client)

    response = client.post("/api/v1/profile/confirm")

    assert response.status_code == 200
    body = response.json()
    assert body["profile_version"] == 2
    assert {skill["verification_status"] for skill in body["skills"]} == {
        "candidate_confirmed"
    }

    reloaded = client.get("/api/v1/profile").json()
    assert reloaded["profile_version"] == 2
    assert reloaded["skills"][0]["verification_status"] == "candidate_confirmed"
