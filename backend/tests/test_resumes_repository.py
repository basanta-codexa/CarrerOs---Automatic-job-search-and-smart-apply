import pytest

from app.database.repositories.resumes import ResumeRepository
from app.database.session import (
    create_db_engine,
    create_session_factory,
    init_db,
    session_scope,
)


@pytest.fixture
def factory():
    engine = create_db_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    return create_session_factory(engine)


def test_add_and_get_resume(factory) -> None:
    with session_scope(factory) as session:
        repo = ResumeRepository(session)
        record = repo.add(file_key="k1.pdf", file_hash="h1", file_type="pdf")
        resume_id = record.id

    with session_scope(factory) as session:
        loaded = ResumeRepository(session).get(resume_id)

    assert loaded.file_key == "k1.pdf"
    assert loaded.file_hash == "h1"
    assert loaded.is_original is True


def test_list_is_ordered_by_insertion(factory) -> None:
    with session_scope(factory) as session:
        repo = ResumeRepository(session)
        repo.add(file_key="k1.pdf", file_hash="h1", file_type="pdf")
        repo.add(file_key="k2.docx", file_hash="h2", file_type="docx")

    with session_scope(factory) as session:
        keys = [record.file_key for record in ResumeRepository(session).list()]
        missing = ResumeRepository(session).get(999)

    assert keys == ["k1.pdf", "k2.docx"]
    assert missing is None
