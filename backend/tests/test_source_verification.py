from app.domain.jobs import JobListing, SearchQuery
from app.integrations.job_sources.base import JobSource, JobSourceFetchError, SourceInfo
from app.integrations.job_sources.fixture import FixtureJobSource
from app.services.source_verification import verify_source


def _listing() -> JobListing:
    return JobListing(
        source="fixture",
        company="Example Co",
        title="Machine Learning Engineer",
        canonical_url="https://example.com/jobs/1",
    )


class FailingSource(JobSource):
    info = SourceInfo(name="failing")

    def search(self, query: SearchQuery) -> list[JobListing]:
        raise JobSourceFetchError("HTTP 404")


def test_verify_ok_returns_sample_title() -> None:
    result = verify_source(
        name="fixture",
        source_type="fixture",
        configuration={},
        builder=lambda **kwargs: FixtureJobSource([_listing(), _listing()]),
    )

    assert result.ok is True
    assert result.source_name == "fixture"
    assert result.fetched_count == 1
    assert result.sample_title == "Machine Learning Engineer"
    assert result.error is None


def test_verify_unknown_type_reports_error() -> None:
    result = verify_source(
        name="custom:x", source_type="carrier_pigeon", configuration={}
    )

    assert result.ok is False
    assert result.fetched_count is None
    assert "unsupported" in result.error


def test_verify_fetch_failure_reported_not_raised() -> None:
    result = verify_source(
        name="failing",
        source_type="fixture",
        configuration={},
        builder=lambda **kwargs: FailingSource(),
    )

    assert result.ok is False
    assert result.error == "HTTP 404"
