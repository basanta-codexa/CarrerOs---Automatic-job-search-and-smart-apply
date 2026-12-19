import json

import httpx
import pytest

from app.domain.jobs import EmploymentType, SearchQuery, WorkMode
from app.integrations.job_sources.base import JobSourceFetchError, JobSourceParseError
from app.integrations.job_sources.factory import build_source_from_config
from app.integrations.job_sources.smartrecruiters import (
    SmartRecruitersJobSource,
    parse_smartrecruiters_posting,
)

DETAIL = {
    "id": "744000167831964",
    "name": "AI Engineer",
    "postingUrl": "https://jobs.smartrecruiters.com/Endava/744000167831964-ai-engineer",
    "releasedDate": "2026-12-18T09:20:25.566Z",
    "typeOfEmployment": {"id": "permanent", "label": "Full-time"},
    "location": {
        "city": "London",
        "country": "gb",
        "remote": False,
        "hybrid": True,
    },
    "jobAd": {
        "sections": {
            "companyDescription": {"text": "<p>About Endava</p>"},
            "jobDescription": {"text": "<p>Build <b>ML</b> services.</p>"},
            "qualifications": {"text": "<p>Python &amp; SQL.</p>"},
            "additionalInformation": {"text": "<p>Benefits.</p>"},
        }
    },
}


def test_parse_posting_detail() -> None:
    listing = parse_smartrecruiters_posting(DETAIL, "endava", company_name="Endava")

    assert listing is not None
    assert listing.source == "smartrecruiters:endava"
    assert listing.company == "Endava"
    assert listing.title == "AI Engineer"
    assert listing.external_id == "744000167831964"
    assert listing.description == ("Build ML services.\n\nPython & SQL.\n\nBenefits.")
    assert listing.location.city == "London"
    assert listing.location.country == "gb"
    assert listing.location.work_mode == WorkMode.HYBRID
    assert listing.employment_type == EmploymentType.FULL_TIME
    assert listing.published_at is not None


def test_parse_rejects_non_object_and_missing_url() -> None:
    with pytest.raises(JobSourceParseError):
        parse_smartrecruiters_posting([], "endava")
    assert parse_smartrecruiters_posting({"name": "No URL"}, "endava") is None


def _client(requests_seen: list[str] | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if requests_seen is not None:
            requests_seen.append(request.url.path)
        path = request.url.path
        if path == "/v1/companies/endava/postings":
            return httpx.Response(
                200,
                json={
                    "totalFound": 2,
                    "limit": 100,
                    "offset": 0,
                    "content": [
                        {"id": "1", "name": "AI Engineer"},
                        {"id": "2", "name": "Marketing Manager"},
                    ],
                },
            )
        if path == "/v1/companies/endava/postings/1":
            return httpx.Response(200, json=DETAIL)
        raise AssertionError(f"unexpected request {path}")

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_search_fetches_details_only_for_title_matches() -> None:
    seen: list[str] = []
    source = SmartRecruitersJobSource(
        "endava", company_name="Endava", client=_client(seen)
    )

    results = source.search(SearchQuery(titles=["ai engineer"]))

    assert [job.title for job in results] == ["AI Engineer"]
    assert results[0].company == "Endava"
    assert "/v1/companies/endava/postings/1" in seen
    assert "/v1/companies/endava/postings/2" not in seen
    assert source.info.name == "smartrecruiters:endava"


def test_search_respects_limit_and_remote_filter() -> None:
    source = SmartRecruitersJobSource("endava", client=_client())

    remote = source.search(SearchQuery(titles=["AI Engineer"], remote_only=True))
    assert remote == []

    limited = source.search(SearchQuery(titles=["AI Engineer"], limit=1))
    assert len(limited) == 1


def test_http_error_raises_fetch_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={})

    source = SmartRecruitersJobSource(
        "endava", client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    with pytest.raises(JobSourceFetchError):
        source.search(SearchQuery(titles=["engineer"]))


def test_invalid_list_payload_raises_parse_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=json.dumps({"results": []}))

    source = SmartRecruitersJobSource(
        "endava", client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    with pytest.raises(JobSourceParseError):
        source.search(SearchQuery(titles=["engineer"]))


def test_blank_company_rejected() -> None:
    with pytest.raises(ValueError):
        SmartRecruitersJobSource("   ")


def test_factory_builds_smartrecruiters_source() -> None:
    source = build_source_from_config(
        source_type="smartrecruiters",
        configuration={"company": "endava", "company_name": "Endava"},
    )

    assert isinstance(source, SmartRecruitersJobSource)
    assert source.info.name == "smartrecruiters:endava"
