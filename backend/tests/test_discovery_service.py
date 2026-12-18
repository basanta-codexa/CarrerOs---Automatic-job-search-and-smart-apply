import pytest

from app.database.repositories.job_sources import JobSourceRepository
from app.database.repositories.jobs import JobRepository
from app.database.session import (
    create_db_engine,
    create_session_factory,
    init_db,
    session_scope,
)
from app.domain.jobs import JobListing, JobLocation, SearchQuery
from app.integrations.job_sources.base import (
    JobSource,
    JobSourceFetchError,
    SourceInfo,
)
from app.integrations.job_sources.fixture import FixtureJobSource
from app.services.discovery import DiscoveryService


@pytest.fixture
def factory():
    engine = create_db_engine("sqlite+pysqlite:///:memory:")
    init_db(engine)
    return create_session_factory(engine)


def _job(title: str, external_id: str) -> JobListing:
    return JobListing(
        source="fixture",
        external_id=external_id,
        company="Example Co",
        title=title,
        canonical_url=f"https://example.com/jobs/{external_id}",
        location=JobLocation(country="India"),
    )


class FailingSource(JobSource):
    info = SourceInfo(name="failing", terms_note="test double")

    def search(self, query: SearchQuery) -> list[JobListing]:
        raise JobSourceFetchError("service unavailable")


def test_discover_stores_new_jobs_and_reports_stats(factory) -> None:
    source = FixtureJobSource(
        [
            _job("ML Engineer", "1"),
            _job("ML Engineer", "1"),
            _job("Data Scientist", "2"),
        ]
    )

    with session_scope(factory) as session:
        JobSourceRepository(session).add(name="fixture", source_type="fixture")
        report = DiscoveryService(session).discover([source], SearchQuery(titles=[""]))

    [stats] = report.per_source
    assert stats.fetched == 3
    assert stats.duplicates_within_run == 1
    assert stats.new == 2
    assert stats.existing == 0
    assert stats.error is None
    assert report.new == 2


def test_second_run_counts_existing_and_updates_last_seen(factory) -> None:
    source = FixtureJobSource([_job("ML Engineer", "1")])
    query = SearchQuery(titles=[""])

    with session_scope(factory) as session:
        service = DiscoveryService(session)
        service.discover([source], query)
        first_seen = JobRepository(session).list()[0].last_seen_at
        second = service.discover([source], query)
        record = JobRepository(session).list()[0]

    [stats] = second.per_source
    assert stats.new == 0
    assert stats.existing == 1
    assert record.last_seen_at >= first_seen
    assert record.status == "active"


def test_failing_source_does_not_stop_others_and_is_recorded(factory) -> None:
    good = FixtureJobSource([_job("ML Engineer", "1")])

    with session_scope(factory) as session:
        registry = JobSourceRepository(session)
        registry.add(name="fixture", source_type="fixture")
        registry.add(name="failing", source_type="fixture")
        report = DiscoveryService(session).discover(
            [FailingSource(), good], SearchQuery(titles=[""])
        )
        failing_record = registry.get_by_name("failing")
        fixture_record = registry.get_by_name("fixture")

    assert report.errors == 1
    assert report.new == 1
    assert failing_record.last_error == "service unavailable"
    assert failing_record.last_successful_sync_at is None
    assert fixture_record.last_error is None
    assert fixture_record.last_discovered_count == 1
    assert fixture_record.last_successful_sync_at is not None


def test_no_sources_yields_empty_report(factory) -> None:
    with session_scope(factory) as session:
        report = DiscoveryService(session).discover([], SearchQuery(titles=["ML"]))

    assert report.per_source == ()
    assert report.fetched == 0
    assert report.new == 0
