import html
import re
from datetime import datetime
from typing import Any

import httpx

from app.domain.jobs import JobListing, JobLocation, SearchQuery, WorkMode
from app.integrations.job_sources.base import (
    JobSource,
    JobSourceFetchError,
    JobSourceParseError,
    SourceInfo,
)
from app.integrations.job_sources.filtering import filter_listings

_API_BASE = "https://boards-api.greenhouse.io/v1/boards"
_TAG_RE = re.compile(r"<[^>]+>")


class GreenhouseJobSource(JobSource):
    """Reads a company's public Greenhouse job board.

    Greenhouse boards do not expose the employer name, so the board token is
    used as the company until the candidate or a later enrichment step
    confirms the real name.
    """

    def __init__(
        self,
        board_token: str,
        *,
        company_name: str | None = None,
        client: httpx.Client | None = None,
        timeout: float = 15.0,
    ) -> None:
        token = board_token.strip()
        if not token:
            raise ValueError("board_token is required")
        self._board_token = token
        self._company = (company_name or "").strip() or token
        self._client = client or httpx.Client(timeout=timeout)
        self.info = SourceInfo(
            name=f"greenhouse:{token}",
            rate_limit_per_minute=60,
            supports_pagination=False,
            terms_note="Greenhouse public job board API",
        )

    def search(self, query: SearchQuery) -> list[JobListing]:
        try:
            response = self._client.get(
                f"{_API_BASE}/{self._board_token}/jobs",
                params={"content": "true"},
            )
        except httpx.HTTPError as exc:
            raise JobSourceFetchError(f"greenhouse request failed: {exc}") from exc
        if response.status_code >= 400:
            raise JobSourceFetchError(
                f"greenhouse returned HTTP {response.status_code}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise JobSourceParseError("greenhouse response was not JSON") from exc
        listings = parse_greenhouse_jobs(
            payload, self._board_token, company_name=self._company
        )
        return filter_listings(listings, query)


def parse_greenhouse_jobs(
    payload: dict[str, Any],
    board_token: str,
    *,
    company_name: str | None = None,
) -> list[JobListing]:
    jobs = payload.get("jobs")
    if not isinstance(jobs, list):
        raise JobSourceParseError("greenhouse payload is missing a 'jobs' list")

    listings: list[JobListing] = []
    for raw in jobs:
        if not isinstance(raw, dict):
            continue
        title = _clean_text(raw.get("title"))
        absolute_url = raw.get("absolute_url")
        if not title or not isinstance(absolute_url, str):
            continue

        location = raw.get("location")
        location_name = (
            _clean_text(location.get("name")) if isinstance(location, dict) else ""
        )
        remote = "remote" in f"{title} {location_name}".lower()

        listings.append(
            JobListing(
                source=f"greenhouse:{board_token}",
                external_id=raw.get("id"),
                company=company_name or board_token,
                title=title,
                description=_html_to_text(raw.get("content")),
                canonical_url=absolute_url,
                location=JobLocation(
                    city=location_name or None,
                    work_mode=WorkMode.REMOTE if remote else WorkMode.UNKNOWN,
                ),
                published_at=_parse_datetime(raw.get("updated_at")),
            )
        )
    return listings


def _clean_text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _html_to_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    unescaped = html.unescape(value)
    return " ".join(_TAG_RE.sub(" ", unescaped).split())


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
