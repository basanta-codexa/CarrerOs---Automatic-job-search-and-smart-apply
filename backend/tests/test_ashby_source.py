import httpx
import pytest

from app.domain.jobs import EmploymentType, SearchQuery, WorkMode
from app.integrations.job_sources.ashby import AshbyJobSource, parse_ashby_jobs
from app.integrations.job_sources.base import JobSourceFetchError, JobSourceParseError

PAYLOAD = {
    "jobs": [
        {
            "id": "job-1",
            "title": "Machine Learning Engineer",
            "applyUrl": "https://jobs.ashbyhq.com/acme/job-1",
            "location": "Remote - India",
            "employmentType": "FullTime",
            "publishedAt": "2026-12-05T09:00:00Z",
            "isListed": True,
            "descriptionHtml": "<p>Build <b>models</b>.</p>",
        },
        {
            "id": "job-2",
            "title": "Data Scientist Intern",
            "jobUrl": "https://jobs.ashbyhq.com/acme/job-2",
            "location": {"name": "Bengaluru"},
            "employmentType": "Internship",
            "publishedAt": "2026-12-01",
            "isListed": True,
            "descriptionPlain": "Analyze data.",
        },
        {
            "id": "job-3",
            "title": "Unpublished Role",
            "applyUrl": "https://jobs.ashbyhq.com/acme/job-3",
            "isListed": False,
        },
        {"id": "job-4", "title": "Missing URL"},
    ]
}


def test_parse_ashby_payload() -> None:
    listings = parse_ashby_jobs(PAYLOAD, "acme")

    assert len(listings) == 2
    first = listings[0]
    assert first.source == "ashby:acme"
    assert first.external_id == "job-1"
    assert first.company == "acme"
    assert first.description == "Build models."
    assert first.location.work_mode == WorkMode.REMOTE
    assert first.employment_type == EmploymentType.FULL_TIME
    assert first.published_at is not None

    second = listings[1]
    assert second.description == "Analyze data."
    assert second.location.city == "Bengaluru"
    assert second.employment_type == EmploymentType.INTERNSHIP


def test_parse_rejects_payload_without_jobs_list() -> None:
    with pytest.raises(JobSourceParseError):
        parse_ashby_jobs({"results": []}, "acme")


def _client(payload: dict, status: int = 200) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/posting-api/job-board/acme"
        return httpx.Response(status, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_search_filters_by_title() -> None:
    source = AshbyJobSource("acme", client=_client(PAYLOAD))

    results = source.search(SearchQuery(titles=["intern"]))

    assert [job.title for job in results] == ["Data Scientist Intern"]
    assert source.info.name == "ashby:acme"


def test_http_error_raises_fetch_error() -> None:
    source = AshbyJobSource("acme", client=_client({}, status=503))

    with pytest.raises(JobSourceFetchError):
        source.search(SearchQuery(titles=["engineer"]))


def test_blank_board_name_rejected() -> None:
    with pytest.raises(ValueError):
        AshbyJobSource("   ")


def test_company_name_override_replaces_board_in_listings() -> None:
    source = AshbyJobSource("acme", company_name="Acme, Inc.", client=_client(PAYLOAD))

    listings = source.search(SearchQuery(titles=["engineer"]))

    assert listings
    assert all(listing.company == "Acme, Inc." for listing in listings)
