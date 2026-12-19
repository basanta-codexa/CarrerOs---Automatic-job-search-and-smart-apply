import httpx
import pytest

from app.domain.jobs import EmploymentType, SearchQuery, WorkMode
from app.integrations.job_sources.base import JobSourceFetchError, JobSourceParseError
from app.integrations.job_sources.lever import LeverJobSource, parse_lever_postings

PAYLOAD = [
    {
        "id": "abc-123",
        "text": "Deep Learning Engineer",
        "hostedUrl": "https://jobs.lever.co/acme/abc-123",
        "createdAt": 1767225600000,
        "categories": {
            "location": "Remote",
            "commitment": "Full-time",
        },
        "descriptionPlain": "Train deep learning models.",
        "additionalPlain": "Work with PyTorch.",
    },
    {
        "id": "def-456",
        "text": "Data Science Intern",
        "hostedUrl": "https://jobs.lever.co/acme/def-456",
        "createdAt": "not-a-number",
        "categories": {"location": "Pune", "commitment": "Internship"},
    },
    {"id": "no-title", "hostedUrl": "https://jobs.lever.co/acme/x"},
    {"id": "no-url", "text": "Missing URL"},
]


def test_parse_lever_postings() -> None:
    listings = parse_lever_postings(PAYLOAD, "acme")

    assert len(listings) == 2
    first = listings[0]
    assert first.source == "lever:acme"
    assert first.external_id == "abc-123"
    assert first.company == "acme"
    assert first.description == "Train deep learning models. Work with PyTorch."
    assert first.location.work_mode == WorkMode.REMOTE
    assert first.employment_type == EmploymentType.FULL_TIME
    assert first.published_at is not None

    second = listings[1]
    assert second.employment_type == EmploymentType.INTERNSHIP
    assert second.location.work_mode == WorkMode.UNKNOWN
    assert second.published_at is None


def test_parse_rejects_non_list_payload() -> None:
    with pytest.raises(JobSourceParseError):
        parse_lever_postings({"postings": []}, "acme")


def _client(payload, status: int = 200) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v0/postings/acme"
        assert request.url.params["mode"] == "json"
        return httpx.Response(status, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_search_filters_by_title() -> None:
    source = LeverJobSource("acme", client=_client(PAYLOAD))

    results = source.search(SearchQuery(titles=["intern"]))

    assert [job.title for job in results] == ["Data Science Intern"]


def test_http_error_raises_fetch_error() -> None:
    source = LeverJobSource("acme", client=_client([], status=404))

    with pytest.raises(JobSourceFetchError):
        source.search(SearchQuery(titles=["engineer"]))


def test_blank_site_rejected() -> None:
    with pytest.raises(ValueError):
        LeverJobSource("  ")


def test_company_name_override_replaces_site_in_listings() -> None:
    source = LeverJobSource("acme", company_name="Acme, Inc.", client=_client(PAYLOAD))

    listings = source.search(SearchQuery(titles=["engineer"]))

    assert listings
    assert all(listing.company == "Acme, Inc." for listing in listings)
