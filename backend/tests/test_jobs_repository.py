import pytest

from app.database.repositories.jobs import (
    JobRepository,
    job_fingerprint_for,
    listing_from_record,
)
from app.database.session import (
    create_db_engine,
    create_session_factory,
    init_db,
    session_scope,
)
from app.domain.jobs import (
    EmploymentType,
    JobListing,
    JobLocation,
    Seniority,
    WorkMode,
)


@pytest.fixture
def factory():
    engine = create_db_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    return create_session_factory(engine)


def _listing() -> JobListing:
    return JobListing(
        source="greenhouse:acme",
        external_id="101",
        company="Acme",
        title="ML Engineer",
        description="Build ML models.",
        canonical_url="https://example.com/jobs/101",
        location=JobLocation(
            country="India", city="Bengaluru", work_mode=WorkMode.HYBRID
        ),
        employment_type=EmploymentType.FULL_TIME,
        seniority=Seniority.ENTRY_LEVEL,
    )


def test_add_and_roundtrip_listing(factory) -> None:
    original = _listing()

    with session_scope(factory) as session:
        record = JobRepository(session).add(original)
        job_id = record.id

    with session_scope(factory) as session:
        loaded = JobRepository(session).get(job_id)

    assert loaded.source == "greenhouse:acme"
    assert loaded.fingerprint == job_fingerprint_for(original)
    restored = listing_from_record(loaded)
    assert restored.title == original.title
    assert restored.location.work_mode == WorkMode.HYBRID
    assert restored.seniority == Seniority.ENTRY_LEVEL
    assert restored.employment_type == EmploymentType.FULL_TIME


def test_find_by_source_and_external_id(factory) -> None:
    with session_scope(factory) as session:
        repo = JobRepository(session)
        repo.add(_listing())

    with session_scope(factory) as session:
        repo = JobRepository(session)
        found = repo.find_by_source("greenhouse:acme", "101")
        missing = repo.find_by_source("greenhouse:acme", "999")
        no_id = repo.find_by_source("greenhouse:acme", None)

    assert found is not None
    assert found.title == "ML Engineer"
    assert missing is None
    assert no_id is None


def test_list_returns_all_jobs(factory) -> None:
    other = _listing().model_copy(
        update={"external_id": "102", "title": "Data Scientist"}
    )
    with session_scope(factory) as session:
        repo = JobRepository(session)
        repo.add(_listing())
        repo.add(other)

    with session_scope(factory) as session:
        titles = [record.title for record in JobRepository(session).list()]

    assert titles == ["ML Engineer", "Data Scientist"]
