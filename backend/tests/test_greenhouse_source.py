import httpx
import pytest

from app.domain.jobs import SearchQuery, WorkMode
from app.integrations.job_sources.base import JobSourceFetchError, JobSourceParseError
from app.integrations.job_sources.greenhouse import (
    GreenhouseJobSource,
    parse_greenhouse_jobs,
)

PAYLOAD = {
    "jobs": [
        {
            "id": 101,
            "title": "Machine Learning Engineer",
            "absolute_url": "https://boards.greenhouse.io/acme/jobs/101",
            "location": {"name": "Remote - India"},
            "updated_at": "2026-12-01T10:00:00-05:00",
            "content": "&lt;p&gt;Build &lt;b&gt;models&lt;/b&gt;&lt;/p&gt;",
        },
        {
            "id": 102,
            "title": "Data Scientist",
            "absolute_url": "https://boards.greenhouse.io/acme/jobs/102",
            "location": {"name": "Bengaluru"},
            "updated_at": "not-a-date",
            "content": "<p>Analyze data</p>",
        },
        {"id": 103, "title": "", "absolute_url": "https://example.com/103"},
        {"id": 104, "title": "Missing URL"},
    ]
}


def test_parse_greenhouse_payload() -> None:
    listings = parse_greenhouse_jobs(PAYLOAD, "acme")

    assert len(listings) == 2
    first = listings[0]
    assert first.source == "greenhouse:acme"
    assert first.external_id == "101"
    assert first.company == "acme"
    assert first.description == "Build models"
    assert first.location.work_mode == WorkMode.REMOTE
    assert first.location.city == "Remote - India"
    assert first.published_at is not None
    assert first.published_at.utcoffset() is not None
    assert listings[1].location.work_mode == WorkMode.UNKNOWN
    assert listings[1].published_at is None


def test_parse_rejects_payload_without_jobs_list() -> None:
    with pytest.raises(JobSourceParseError):
        parse_greenhouse_jobs({"jobs": "nope"}, "acme")


def _client(payload: dict, status: int = 200) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/boards/acme/jobs"
        assert request.url.params["content"] == "true"
        return httpx.Response(status, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_search_filters_and_limits() -> None:
    source = GreenhouseJobSource("acme", client=_client(PAYLOAD))

    results = source.search(SearchQuery(titles=["engineer"]))

    assert [job.title for job in results] == ["Machine Learning Engineer"]
    assert source.info.name == "greenhouse:acme"


def test_http_error_raises_fetch_error() -> None:
    source = GreenhouseJobSource("acme", client=_client({}, status=500))

    with pytest.raises(JobSourceFetchError):
        source.search(SearchQuery(titles=["engineer"]))


def test_network_error_raises_fetch_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    source = GreenhouseJobSource("acme", client=client)

    with pytest.raises(JobSourceFetchError):
        source.search(SearchQuery(titles=["engineer"]))


def test_blank_board_token_rejected() -> None:
    with pytest.raises(ValueError):
        GreenhouseJobSource("   ")


def test_company_name_override_replaces_token_in_listings() -> None:
    source = GreenhouseJobSource(
        "acme", company_name="Acme, Inc.", client=_client(PAYLOAD)
    )

    listings = source.search(SearchQuery(titles=["engineer"]))

    assert listings
    assert all(listing.company == "Acme, Inc." for listing in listings)
    assert parse_greenhouse_jobs(PAYLOAD, "acme")[0].company == "acme"
