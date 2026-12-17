from app.domain.job_dedupe import (
    DuplicateVerdict,
    compare_jobs,
    dedupe_listings,
    find_duplicate,
)
from app.domain.jobs import JobListing, JobLocation


def _job(
    *,
    source: str = "fixture",
    external_id: str | None = None,
    company: str = "Example Co",
    title: str = "ML Engineer",
    url: str = "https://example.com/jobs/1",
    city: str | None = "Bengaluru",
    country: str | None = "India",
) -> JobListing:
    return JobListing(
        source=source,
        external_id=external_id,
        company=company,
        title=title,
        canonical_url=url,
        location=JobLocation(city=city, country=country),
    )


def test_same_source_and_external_id_is_duplicate() -> None:
    first = _job(external_id="101", url="https://example.com/jobs/101")
    second = _job(external_id="101", url="https://example.com/jobs/other")

    assert compare_jobs(first, second) == DuplicateVerdict.DUPLICATE


def test_same_canonical_url_across_sources_is_duplicate() -> None:
    first = _job(source="greenhouse:acme", url="https://www.example.com/jobs/1/")
    second = _job(source="lever:acme", url="https://example.com/jobs/1?utm_source=news")

    assert compare_jobs(first, second) == DuplicateVerdict.DUPLICATE


def test_normalized_company_title_and_location_is_duplicate() -> None:
    first = _job(company="Example Pvt Ltd.", title="ML Engineer", city="Bengaluru")
    second = _job(
        company="example", title=" ml engineer ", city="bengaluru", url="https://x.io/j"
    )

    assert compare_jobs(first, second) == DuplicateVerdict.DUPLICATE


def test_same_company_title_different_city_is_only_possible() -> None:
    first = _job(city="Bengaluru")
    second = _job(city="Pune", url="https://example.com/jobs/2")

    assert compare_jobs(first, second) == DuplicateVerdict.POSSIBLE_DUPLICATE


def test_different_title_is_distinct() -> None:
    first = _job(title="ML Engineer")
    second = _job(title="Data Scientist", url="https://example.com/jobs/2")

    assert compare_jobs(first, second) == DuplicateVerdict.DISTINCT


def test_dedupe_keeps_first_occurrence() -> None:
    original = _job(external_id="1", url="https://example.com/jobs/1")
    duplicate = _job(external_id="1", url="https://example.com/jobs/1-copy")
    other = _job(title="Data Scientist", url="https://example.com/jobs/2")

    unique, duplicates = dedupe_listings([original, duplicate, other])

    assert unique == [original, other]
    assert duplicates == [duplicate]
    assert find_duplicate(duplicate, unique) == original
    assert find_duplicate(other, unique) == other
