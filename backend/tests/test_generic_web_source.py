import json

import httpx
import pytest

from app.domain.jobs import EmploymentType, SearchQuery, WorkMode
from app.integrations.job_sources.generic_web import (
    GenericWebJobSource,
    extract_job_posting,
    find_job_links,
    parse_job_detail,
)
from app.integrations.job_sources.http_fetching import PoliteFetcher

LISTING_HTML = """
<html><body>
  <a href="/jobs/1">ML Engineer</a>
  <a href="/careers/2">Data Scientist</a>
  <a href="/jobs/1/?utm_source=x">Duplicate link</a>
  <a href="/about">About us</a>
  <a href="https://example.com/apply/3">Vision Engineer</a>
</body></html>
"""

JSONLD_PAGE = (
    '<html><head><script type="application/ld+json">'
    + json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "JobPosting",
            "title": "Machine Learning Engineer",
            "description": "<p>Build <b>ML models</b>.</p>",
            "employmentType": "FULL_TIME",
            "datePosted": "2026-12-10",
            "hiringOrganization": {"@type": "Organization", "name": "Acme AI"},
            "jobLocation": {
                "@type": "Place",
                "address": {
                    "@type": "PostalAddress",
                    "addressLocality": "Bengaluru",
                    "addressCountry": "IN",
                },
            },
        }
    )
    + "</script></head><body><h1>Different heading</h1></body></html>"
)

HTML_PAGE = (
    "<html><body><h1>Data Scientist</h1><p>Analyze data with SQL.</p></body></html>"
)


def test_find_job_links_filters_and_dedupes() -> None:
    links = find_job_links(LISTING_HTML, "https://example.com/careers")

    assert links == [
        "https://example.com/jobs/1",
        "https://example.com/careers/2",
        "https://example.com/apply/3",
    ]


def test_extract_job_posting_from_jsonld() -> None:
    posting = extract_job_posting(JSONLD_PAGE)

    assert posting is not None
    assert posting["title"] == "Machine Learning Engineer"


def test_extract_job_posting_from_graph() -> None:
    page = (
        '<script type="application/ld+json">{"@graph": [{"@type": "WebPage"},'
        ' {"@type": "JobPosting", "title": "From Graph"}]}</script>'
    )

    posting = extract_job_posting(page)

    assert posting is not None
    assert posting["title"] == "From Graph"


def test_parse_job_detail_prefers_jsonld() -> None:
    listing = parse_job_detail(
        JSONLD_PAGE,
        "https://example.com/jobs/1",
        company="FallbackCo",
        source="generic:x",
    )

    assert listing is not None
    assert listing.title == "Machine Learning Engineer"
    assert listing.company == "Acme AI"
    assert listing.description == "Build ML models."
    assert listing.employment_type == EmploymentType.FULL_TIME
    assert listing.location.city == "Bengaluru"
    assert listing.location.country == "IN"
    assert listing.published_at is not None
    assert listing.published_at.date().isoformat() == "2026-12-10"


def test_parse_job_detail_html_fallback() -> None:
    listing = parse_job_detail(
        HTML_PAGE, "https://example.com/jobs/2", company="Acme", source="generic:x"
    )

    assert listing is not None
    assert listing.title == "Data Scientist"
    assert "Analyze data with SQL." in listing.description


def test_parse_job_detail_without_heading_returns_none() -> None:
    listing = parse_job_detail(
        "<html><body><p>no heading</p></body></html>",
        "https://example.com/jobs/9",
        company="Acme",
        source="generic:x",
    )

    assert listing is None


def _site_client() -> httpx.Client:
    pages = {
        "/careers": LISTING_HTML,
        "/jobs/1": JSONLD_PAGE,
        "/careers/2": HTML_PAGE,
        "/apply/3": HTML_PAGE.replace("Data Scientist", "Vision Engineer"),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        body = pages.get(request.url.path)
        if body is None:
            return httpx.Response(404)
        return httpx.Response(200, text=body)

    return httpx.Client(
        base_url="https://example.com", transport=httpx.MockTransport(handler)
    )


def test_generic_source_search_end_to_end() -> None:
    fetcher = PoliteFetcher(client=_site_client(), min_interval_seconds=0)
    source = GenericWebJobSource(
        company="Acme",
        careers_url="https://example.com/careers",
        fetcher=fetcher,
    )

    results = source.search(SearchQuery(titles=["engineer"]))

    assert [job.title for job in results] == [
        "Machine Learning Engineer",
        "Vision Engineer",
    ]
    assert results[0].source == "generic:acme"
    assert results[0].location.work_mode == WorkMode.UNKNOWN


def test_generic_source_requires_company_and_url() -> None:
    fetcher = PoliteFetcher(client=_site_client(), min_interval_seconds=0)

    with pytest.raises(ValueError):
        GenericWebJobSource(
            company=" ", careers_url="https://x.io/jobs", fetcher=fetcher
        )
    with pytest.raises(ValueError):
        GenericWebJobSource(company="Acme", careers_url=" ", fetcher=fetcher)
