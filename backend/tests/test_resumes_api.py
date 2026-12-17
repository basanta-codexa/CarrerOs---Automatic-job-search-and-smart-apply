import io

from docx import Document
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_app(tmp_path):
    return create_app(
        Settings(
            _env_file=None,
            database_url="sqlite+pysqlite:///:memory:",
            storage_path=str(tmp_path / "files"),
        )
    )


def _resume_docx_bytes() -> bytes:
    document = Document()
    document.add_heading("Basanta Example", level=1)
    document.add_paragraph("basanta@example.com")
    document.add_heading("Skills", level=1)
    document.add_paragraph("Python, PyTorch")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_upload_resume_returns_created_profile(tmp_path) -> None:
    client = TestClient(_make_app(tmp_path))

    response = client.post(
        "/api/v1/resumes/upload",
        files={
            "file": (
                "resume.docx",
                _resume_docx_bytes(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["resume_id"] == 1
    assert body["profile_version"] == 1
    assert body["profile"]["full_name"] == "Basanta Example"
    assert body["profile"]["email"] == "basanta@example.com"
    assert [skill["canonical_name"] for skill in body["profile"]["skills"]] == [
        "Python",
        "PyTorch",
    ]
    assert body["profile"]["skills"][0]["verification_status"] == (
        "extracted_unreviewed"
    )


def test_list_resumes_empty(tmp_path) -> None:
    client = TestClient(_make_app(tmp_path))

    response = client.get("/api/v1/resumes")

    assert response.status_code == 200
    assert response.json() == []


def test_list_resumes_after_upload(tmp_path) -> None:
    client = TestClient(_make_app(tmp_path))
    client.post(
        "/api/v1/resumes/upload",
        files={"file": ("resume.docx", _resume_docx_bytes())},
    )

    response = client.get("/api/v1/resumes")

    assert response.status_code == 200
    [summary] = response.json()
    assert summary["id"] == 1
    assert summary["file_type"] == "docx"
    assert summary["is_original"] is True
    assert "file_key" not in summary


def test_upload_unsupported_extension_returns_415(tmp_path) -> None:
    client = TestClient(_make_app(tmp_path))

    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("resume.txt", b"plain text", "text/plain")},
    )

    assert response.status_code == 415


def test_upload_corrupt_docx_returns_422(tmp_path) -> None:
    client = TestClient(_make_app(tmp_path))

    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("resume.docx", b"not a docx", "application/octet-stream")},
    )

    assert response.status_code == 422


def test_upload_corrupt_pdf_returns_422(tmp_path) -> None:
    client = TestClient(_make_app(tmp_path))

    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("resume.pdf", b"not a pdf", "application/pdf")},
    )

    assert response.status_code == 422


def test_upload_too_large_returns_413(tmp_path, monkeypatch) -> None:
    import app.api.routes.resumes as resumes_module

    monkeypatch.setattr(resumes_module, "MAX_RESUME_BYTES", 10)
    client = TestClient(_make_app(tmp_path))

    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("resume.pdf", b"x" * 11, "application/pdf")},
    )

    assert response.status_code == 413
