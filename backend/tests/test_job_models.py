import pytest
from pydantic import ValidationError

from app.domain.jobs import (
    EmploymentType,
    JobListing,
    JobLocation,
    JobStatus,
    SearchQuery,
    Seniority,
    WorkMode,
)


def test_job_listing_defaults_and_trimming() -> None:
    job = JobListing(
        source=" fixture ",
        company=" Example Co ",
        title=" ML Engineer ",
        canonical_url="https://example.com/jobs/1",
    )

    assert job.source == "fixture"
    assert job.company == "Example Co"
    assert job.title == "ML Engineer"
    assert job.location.work_mode == WorkMode.UNKNOWN
    assert job.employment_type == EmploymentType.UNKNOWN
    assert job.seniority == Seniority.UNKNOWN
    assert job.status == JobStatus.ACTIVE
    assert job.first_seen_at.tzinfo is not None
    assert job.external_id is None


def test_job_listing_rejects_invalid_url() -> None:
    with pytest.raises(ValidationError):
        JobListing(
            source="fixture",
            company="Example Co",
            title="ML Engineer",
            canonical_url="not-a-url",
        )


def test_external_id_numeric_stringified() -> None:
    job = JobListing(
        source="fixture",
        external_id=12345,
        company="Example Co",
        title="ML Engineer",
        canonical_url="https://example.com/jobs/1",
    )

    assert job.external_id == "12345"


def test_job_location_eligibility_fields_default_unknown() -> None:
    location = JobLocation(country="India", city="Bengaluru", work_mode=WorkMode.HYBRID)

    assert location.eligible_countries == []
    assert location.work_authorization_required is None
    assert location.sponsorship_available is None
    assert location.timezone_restrictions == []


def test_search_query_requires_a_title_and_bounds_limit() -> None:
    query = SearchQuery(titles=["ML Engineer"], remote_only=True)

    assert query.limit == 50
    assert query.locations == []

    with pytest.raises(ValidationError):
        SearchQuery(titles=[])
    with pytest.raises(ValidationError):
        SearchQuery(titles=["ML Engineer"], limit=0)
    with pytest.raises(ValidationError):
        SearchQuery(titles=["ML Engineer"], limit=501)
