from sqlalchemy import select
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.database.models import CandidateProfileRecord, JobRecord, ResumeRecord
from app.database.session import (
    create_db_engine,
    create_session_factory,
    init_db,
    session_scope,
)


def test_init_db_creates_candidate_profiles_table() -> None:
    engine = create_db_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)

    with engine.connect() as connection:
        tables = connection.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).scalars()
        assert {"candidate_profiles", "resumes"} <= set(tables)


def test_job_location_columns_store_multi_city_strings_on_postgres() -> None:
    ddl = str(CreateTable(JobRecord.__table__).compile(dialect=postgresql.dialect()))

    assert "city TEXT" in ddl
    assert "country TEXT" in ddl


def test_resume_record_roundtrip() -> None:
    engine = create_db_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    factory = create_session_factory(engine)

    with session_scope(factory) as session:
        session.add(
            ResumeRecord(
                file_key="a" * 32 + ".pdf",
                file_hash="b" * 64,
                file_type="pdf",
            )
        )

    with session_scope(factory) as session:
        record = session.scalars(select(ResumeRecord)).one()

    assert record.file_type == "pdf"
    assert record.is_original is True
    assert record.created_at is not None


def test_candidate_profile_record_roundtrip() -> None:
    engine = create_db_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    factory = create_session_factory(engine)

    with session_scope(factory) as session:
        session.add(
            CandidateProfileRecord(
                profile_version=1, profile_json={"full_name": "Basanta"}
            )
        )

    with session_scope(factory) as session:
        record = session.scalars(select(CandidateProfileRecord)).one()

    assert record.profile_version == 1
    assert record.profile_json == {"full_name": "Basanta"}
    assert record.created_at is not None
