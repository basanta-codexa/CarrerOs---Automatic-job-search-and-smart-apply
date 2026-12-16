import io

import pytest
from docx import Document

from app.database.repositories.candidate_profiles import CandidateProfileRepository
from app.database.repositories.resumes import ResumeRepository
from app.database.session import (
    create_db_engine,
    create_session_factory,
    init_db,
    session_scope,
)
from app.services.file_storage import LocalFileStorage
from app.services.resume_upload import (
    ResumeTooLargeError,
    ResumeUploadError,
    UnsupportedResumeFileError,
    upload_resume,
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


@pytest.fixture
def env(tmp_path):
    engine = create_db_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    factory = create_session_factory(engine)
    storage = LocalFileStorage(tmp_path / "storage")
    return factory, storage


def test_upload_persists_file_profile_and_resume(env) -> None:
    factory, storage = env
    data = _resume_docx_bytes()

    with session_scope(factory) as session:
        result = upload_resume(
            session=session,
            storage=storage,
            filename="Basanta_Resume.DOCX",
            data=data,
        )

    assert result.profile.full_name == "Basanta Example"
    assert result.profile.profile_version == 1
    assert result.profile_version == 1

    with session_scope(factory) as session:
        resume = ResumeRepository(session).get(result.resume_id)
        profile = CandidateProfileRepository(session).latest()

    assert resume.file_type == "docx"
    assert resume.is_original is True
    assert storage.read_bytes(resume.file_key) == data
    assert profile.full_name == "Basanta Example"
    assert [skill.canonical_name for skill in profile.skills] == ["Python", "PyTorch"]


def test_unsupported_extension_rejected_without_storing(env) -> None:
    factory, storage = env

    with session_scope(factory) as session:
        with pytest.raises(UnsupportedResumeFileError):
            upload_resume(
                session=session, storage=storage, filename="resume.txt", data=b"x"
            )
        assert ResumeRepository(session).list() == []

    assert list(storage.root.iterdir()) == []


def test_empty_file_rejected(env) -> None:
    factory, storage = env

    with session_scope(factory) as session:
        with pytest.raises(ResumeUploadError):
            upload_resume(
                session=session, storage=storage, filename="resume.pdf", data=b""
            )


def test_oversized_file_rejected(env) -> None:
    factory, storage = env

    with session_scope(factory) as session:
        with pytest.raises(ResumeTooLargeError):
            upload_resume(
                session=session,
                storage=storage,
                filename="resume.pdf",
                data=b"x" * 11,
                max_bytes=10,
            )

    assert list(storage.root.iterdir()) == []


def test_corrupt_docx_rejected_and_stored_file_cleaned_up(env) -> None:
    factory, storage = env

    with session_scope(factory) as session:
        with pytest.raises(ResumeUploadError):
            upload_resume(
                session=session,
                storage=storage,
                filename="resume.docx",
                data=b"not really a docx",
            )
        assert CandidateProfileRepository(session).latest() is None

    assert list(storage.root.iterdir()) == []
